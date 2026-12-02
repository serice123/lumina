"""LLM helpers for question generation and answer feedback via SiliconFlow."""

from __future__ import annotations

import json
import re
from typing import Any

from app.core.config import settings
from app.services.retry import retry_call

_SYSTEM_PROMPT = "你是中文学习资料出题与评分助手，只输出严格 JSON。"
_QUESTION_SCHEMA = {
    "qa": (
        "{\"questions\":[{\"stem\":\"面试风格的问题\","
        "\"answer\":\"一段完整口述回答（约80-200字，把概念、原理、场景讲清楚）\","
        "\"analysis\":\"采分点或补充说明\"}]}"
    ),
    "fill_blank": "{\"questions\":[{\"stem\":\"含____的题干\",\"answer\":\"填空答案\"}]}",
    "choice": "{\"questions\":[{\"stem\":\"问题\",\"options\":[{\"key\":\"A\",\"text\":\"选项\"}],\"answer\":\"A\"}]}",
    "all": "{\"questions\":[{\"type\":\"qa|fill_blank|choice\",\"stem\":\"题干\",\"answer\":\"答案\"}]}",
}


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    # Prefer the outermost JSON object; avoid truncating nested braces.
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        return {}
    candidate = cleaned[start : end + 1]
    try:
        value = json.loads(candidate)
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def get_chat_model():
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(
        model=settings.llm_model,
        base_url=settings.siliconflow_base_url,
        api_key=settings.siliconflow_api_key or "EMPTY",
        temperature=0.35,
        timeout=90,
        max_retries=0,
        max_tokens=2048,
    )


def invoke_json(prompt: str, system_prompt: str = _SYSTEM_PROMPT) -> dict[str, Any]:
    model = get_chat_model()
    response = retry_call(lambda: model.invoke([("system", system_prompt), ("human", prompt)]))
    return _extract_json(getattr(response, "content", ""))


def generate_questions(*, content: str, question_type: str = "qa", count: int = 1, source_ref: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    qtype = str(question_type or "qa")
    if qtype not in {"qa", "fill_blank", "choice", "all"}:
        qtype = "qa"
    sample = _QUESTION_SCHEMA.get(qtype, _QUESTION_SCHEMA["qa"])
    qa_rule = ""
    if qtype in {"qa", "all"}:
        qa_rule = (
            "对问答(qa)题：假设你是候选人、用户是面试官。"
            "answer 必须是一段正常的面试口述回答（不要关键词堆砌、不要只回几个词），"
            "用完整句子讲清「是什么 / 为什么 / 怎么用或注意点」，大约 80～200 字；"
            "可以分 2～3 句，但要连贯成一段话。\n"
        )
    prompt = (
        "请严格依据下面「原文」出题，禁止编造原文没有的概念。"
        "题干和答案都必须能从原文找到依据。\n"
        + qa_rule
        + "题型：" + qtype + "，数量：" + str(max(1, count)) + "。\n"
        "只输出 JSON，格式：" + sample + "\n"
        "出处元数据：" + json.dumps(source_ref or {}, ensure_ascii=False) + "\n"
        "原文：\n" + content[:6000]
    )
    payload = invoke_json(prompt)
    raw = payload.get("questions")
    if isinstance(raw, dict):
        raw = [raw]
    questions: list[dict[str, Any]] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        stem = str(item.get("stem") or "").strip()
        answer = str(item.get("answer") or "").strip()
        if not stem or not answer:
            continue
        # Reject schema-echo / placeholder stems the model sometimes copies.
        if "含____的题干" in stem or stem in {"问题", "题干"}:
            continue
        if answer in {"填空答案", "参考答案", "A"} and qtype != "choice":
            continue
        normalized = dict(item)
        resolved_type = str(normalized.pop("type", qtype))
        if resolved_type == "all":
            resolved_type = "qa"
        resolved_type = resolved_type if resolved_type in {"qa", "fill_blank", "choice"} else "qa"
        # Reject ultra-short QA answers; interviewer-style replies need a paragraph.
        if resolved_type == "qa" and len(answer) < 40:
            continue
        normalized["type"] = resolved_type
        normalized["stem"] = stem
        normalized["answer"] = answer
        normalized["source_ref"] = normalized.get("source_ref") or source_ref or {}
        options = _normalize_options(normalized.get("options"))
        if options is not None:
            normalized["options"] = options
        elif "options" in normalized:
            normalized.pop("options", None)
        questions.append(normalized)
    if questions:
        return questions
    return [_fallback_question(content, qtype, source_ref)]


def _fallback_question(content: str, qtype: str, source_ref: dict[str, Any] | None) -> dict[str, Any]:
    text = re.sub(r"\s+", " ", content).strip() or "本切片暂无正文"
    sentence = next((s for s in re.split(r"[。！？.!?]", text) if len(s.strip()) >= 8), text)
    sentence = sentence.strip()[:180]
    if qtype == "fill_blank":
        token = sentence[: max(4, len(sentence) // 3)]
        return {"type": "fill_blank", "stem": token + "____", "answer": token, "analysis": "占位题：模型不可用。", "source_ref": source_ref or {}}
    if qtype == "choice":
        return {"type": "choice", "stem": "关于原文正确的说法是？", "options": [{"key": "A", "text": sentence}, {"key": "B", "text": "与原文无关"}], "answer": "A", "analysis": "占位题：模型不可用。", "source_ref": source_ref or {}}
    return {"type": "qa", "stem": "根据原文说明：" + sentence[:60], "answer": sentence, "analysis": "占位题：模型不可用。", "source_ref": source_ref or {}}


def _normalize_options(options: Any) -> list[str] | None:
    if not isinstance(options, list) or not options:
        return None
    normalized: list[str] = []
    for item in options:
        if isinstance(item, str):
            text = item.strip()
            if text:
                normalized.append(text)
            continue
        if isinstance(item, dict):
            key = str(item.get("key") or "").strip()
            text = str(item.get("text") or item.get("label") or "").strip()
            if key and text:
                normalized.append(f"{key}. {text}" if not text.startswith(key) else text)
            elif text:
                normalized.append(text)
    return normalized or None


def grade_answer(*, question: dict[str, Any], user_answer: str, source_ref: dict[str, Any] | None = None) -> dict[str, Any]:
    prompt = (
        "按百分制评分用户作答。语义正确即可给高分，不要只做字面匹配。"
        "只输出 JSON："
        "{\"score\":0,\"is_correct\":false,\"analysis\":\"一句话点评\","
        "\"feedback\":{\"correct_points\":[],\"missing_points\":[],\"inaccurate_points\":[],\"suggestions\":[]}}\n"
        + "题目：" + str(question.get("stem") or question.get("question") or "") + "\n"
        + "参考答案：" + str(question.get("answer") or question.get("reference_answer") or "") + "\n"
        + "用户答案：" + str(user_answer)
    )
    payload = invoke_json(prompt, "你是严格的中文阅卷助手，只输出严格 JSON。")
    score = payload.get("score")
    try:
        score = max(0, min(100, int(score)))
    except (TypeError, ValueError):
        score = 100 if str(user_answer).strip() == str(question.get("answer") or "").strip() else 0
    feedback = payload.get("feedback") if isinstance(payload.get("feedback"), dict) else {}
    suggestions = feedback.get("suggestions") or []
    if isinstance(suggestions, str):
        suggestions = [suggestions]
    analysis = str(payload.get("analysis") or question.get("analysis") or "").strip()
    return {
        "score": score,
        "is_correct": bool(payload.get("is_correct", score >= settings.wrong_answer_threshold)),
        "analysis": analysis,
        "feedback": {
            "correct_points": feedback.get("correct_points") or [],
            "missing_points": feedback.get("missing_points") or [],
            "inaccurate_points": feedback.get("inaccurate_points") or [],
            "suggestions": suggestions,
        },
        "source_ref": source_ref or question.get("source_ref") or {},
    }
