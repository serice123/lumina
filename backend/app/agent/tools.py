"""Agent 第一批读工具：知识库 / 抽题评分 / 术语 / 错题列表 / TTS / 长期记忆。"""

from __future__ import annotations

import json
import random
from typing import Any, Optional

from langchain_core.tools import tool

from app.core.config import settings


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def _load_routes():
    from app.api import routes
    from app.db_store import load_from_db

    load_from_db(routes)
    return routes


def _chunk_text_for_doc(doc: dict[str, Any], chunk_index: int) -> str:
    try:
        from app.services import chunk_service, parse_service

        path = doc.get("stored_path") or ""
        blocks = parse_service.extract_page_text(path, doc.get("filename"))
        drafts: list[dict[str, Any]] = []
        for page, text in blocks:
            drafts.extend(
                chunk_service.chunk_document_text(
                    text,
                    source=doc.get("filename") or "",
                    page=page,
                )
            )
        for draft in drafts:
            if int(draft.get("chunk_index") or -1) == int(chunk_index):
                return str(draft.get("content") or "").strip()
    except Exception:
        return ""
    return ""


@tool
def search_knowledge_base(
    query: str,
    doc_id: Optional[int] = None,
    limit: int = 5,
) -> str:
    """按自然语言查询召回知识库切片与题库问答（稠密+BM25 混合召回，RRF 融合后重排）。可限定 doc_id。找不到时明确说明，禁止编造。"""
    q = (query or "").strip()
    if not q:
        return _json({"ok": False, "message": "查询不能为空", "hits": []})
    try:
        from app.services import hybrid_retrieval_service

        result = hybrid_retrieval_service.hybrid_search(
            q,
            doc_id=int(doc_id) if doc_id is not None else None,
            top_k=max(1, min(int(limit or 5), 10)),
        )
    except Exception as exc:
        return _json({"ok": False, "message": f"检索失败：{exc}", "hits": []})
    if not result.get("ok"):
        return _json({"ok": False, "message": result.get("message") or "检索失败", "hits": []})
    hits = result.get("hits") or []
    if not hits:
        return _json({"ok": True, "message": "知识库中未找到相关内容", "hits": []})
    return _json(
        {
            "ok": True,
            "message": f"召回 {len(hits)} 条",
            "hits": hits,
            "references": result.get("references") or [],
        }
    )


@tool
def search_news(query: str = "", days: int = 30, limit: int = 10) -> str:
    """检索已同步的 AI 新闻（标题/摘要关键词，可限定最近天数）。新闻只作补充信息，不参与复习题生成。"""
    from app.core.database import SessionLocal
    from app.services import news_service

    db = SessionLocal()
    try:
        items = news_service.search_articles(
            db,
            query=query or "",
            days=int(days or 0),
            limit=int(limit or 10),
        )
    except Exception as exc:
        return _json({"ok": False, "message": f"新闻检索失败：{exc}", "items": []})
    finally:
        db.close()
    if not items:
        return _json({"ok": True, "message": "没有匹配的新闻", "items": []})
    return _json({"ok": True, "message": f"命中 {len(items)} 条", "items": items})


@tool
def get_news_detail(news_id: int) -> str:
    """按 id 读取一条 AI 新闻的标题、摘要、正文与原文链接。"""
    from app.core.database import SessionLocal
    from app.services import news_service

    db = SessionLocal()
    try:
        article = news_service.get_article_content(db, int(news_id))
    except Exception as exc:
        return _json({"ok": False, "message": f"读取新闻失败：{exc}"})
    finally:
        db.close()
    if article is None:
        return _json({"ok": False, "message": "新闻不存在"})
    # 统一字段名：后端正文用 content_text，LLM 侧习惯 content
    payload = {
        "id": article.get("id"),
        "title": article.get("title"),
        "summary": article.get("summary"),
        "content": article.get("content_text") or article.get("content") or "",
        "source_url": article.get("source_url"),
        "published_at": article.get("published_at"),
    }
    return _json({"ok": True, "article": payload})


@tool
def get_document_context(
    doc_id: int,
    chunk_index: Optional[int] = None,
    page: Optional[int] = None,
    paragraph: Optional[int] = None,
    stem: Optional[str] = None,
    qa_no: Optional[str] = None,
) -> str:
    """按文档与出处参数取原文上下文。优先用题干/题号定位。"""
    routes = _load_routes()
    doc = routes.DOCS.get(int(doc_id))
    if not doc:
        return _json({"ok": False, "message": "文档不存在"})
    try:
        from app.services import parse_service, source_locate_service

        path = doc.get("stored_path") or ""
        blocks = parse_service.extract_page_text(path, doc.get("filename"))
        full_text = "\n\n".join(str(text or "") for _, text in blocks).strip()
        if stem or qa_no:
            located = source_locate_service.locate_passage(
                full_text,
                stem=stem,
                qa_no=qa_no,
                context_radius=1,
            )
            if located and located.get("content"):
                return _json(
                    {
                        "ok": True,
                        "doc_id": doc_id,
                        "doc_name": doc.get("filename"),
                        "section": located.get("section"),
                        "content": located.get("content"),
                    }
                )
        if chunk_index is not None:
            content = _chunk_text_for_doc(doc, int(chunk_index))
            if content:
                return _json(
                    {
                        "ok": True,
                        "doc_id": doc_id,
                        "doc_name": doc.get("filename"),
                        "chunk_index": chunk_index,
                        "content": content,
                    }
                )
        if page is not None and blocks:
            matched = [text for p, text in blocks if int(p or 0) == int(page)]
            if matched:
                return _json(
                    {
                        "ok": True,
                        "doc_id": doc_id,
                        "doc_name": doc.get("filename"),
                        "page": page,
                        "paragraph": paragraph,
                        "content": "\n\n".join(matched)[:3000],
                    }
                )
        return _json({"ok": False, "message": "未在原文中定位到内容"})
    except Exception as exc:
        return _json({"ok": False, "message": f"取原文失败：{exc}"})


@tool
def fetch_quiz_question(
    question_type: Optional[str] = None,
    doc_id: Optional[int] = None,
    from_wrong_book: bool = False,
) -> str:
    """按条件抽一题。question_type 可选 qa/fill_blank/choice；from_wrong_book=true 只抽未掌握错题。"""
    routes = _load_routes()
    items = [q for q in routes.QUESTIONS.values() if q.get("is_active", True)]
    if doc_id is not None:
        items = [q for q in items if int(q.get("doc_id") or 0) == int(doc_id)]
    if question_type in {"qa", "fill_blank", "choice"}:
        items = [q for q in items if q.get("type") == question_type]
    wrong_item = None
    if from_wrong_book:
        wrong_candidates = [w for w in routes.WRONG_ITEMS.values() if not w.get("mastered")]
        wrong_ids = {int(w["question_id"]) for w in wrong_candidates}
        items = [q for q in items if int(q["id"]) in wrong_ids]
        if not items:
            return _json({"ok": False, "message": "没有符合条件的题目"})
        q = random.choice(items)
        wrong_item = next(
            (w for w in wrong_candidates if int(w.get("question_id") or 0) == int(q["id"])),
            None,
        )
    else:
        if not items:
            return _json({"ok": False, "message": "没有符合条件的题目"})
        q = random.choice(items)
    src = q.get("source_ref") or {}
    payload = {
        "ok": True,
        "question_id": q["id"],
        "type": q.get("type"),
        "stem": q.get("stem") or q.get("question"),
        "options": q.get("options"),
        "doc_id": q.get("doc_id"),
        "from_wrong_book": bool(from_wrong_book),
        "source_ref": {
            "doc_name": src.get("doc_name"),
            "page": src.get("page"),
            "paragraph": src.get("paragraph"),
            "section": src.get("section"),
            "qa_no": src.get("qa_no"),
        },
        "hint": "请用户作答后调用 evaluate_answer(question_id, user_answer)",
    }
    if from_wrong_book:
        payload["wrong_book"] = {
            "wrong_id": wrong_item.get("id") if wrong_item else None,
            "wrong_count": wrong_item.get("wrong_count") if wrong_item else None,
            "mastered": bool(wrong_item.get("mastered")) if wrong_item else False,
            "next_review_at": wrong_item.get("next_review_at") if wrong_item else None,
        }
        payload["verified_from_wrong_book"] = any(
            int(w.get("question_id") or 0) == int(q["id"])
            for w in routes.WRONG_ITEMS.values()
            if not w.get("mastered")
        )
    return _json(payload)


@tool
def draw_wrong_book_question() -> str:
    """从当前未掌握错题里随机抽一题，数据直接来自错题本，不经过全题库过滤。"""
    routes = _load_routes()
    candidates = [w for w in routes.WRONG_ITEMS.values() if not w.get("mastered")]
    if not candidates:
        return _json({"ok": False, "message": "错题本里没有未掌握题目"})
    w = random.choice(candidates)
    qid = int(w.get("question_id") or 0)
    q = routes.QUESTIONS.get(qid)
    if q is None:
        return _json({"ok": False, "message": "错题关联题目不存在，数据不一致"})
    src = q.get("source_ref") or {}
    return _json(
        {
            "ok": True,
            "question_id": qid,
            "type": q.get("type"),
            "stem": q.get("stem") or q.get("question"),
            "options": q.get("options"),
            "doc_id": q.get("doc_id"),
            "from_wrong_book": True,
            "wrong_book": {
                "wrong_id": w.get("id"),
                "wrong_count": w.get("wrong_count"),
                "mastered": False,
                "next_review_at": w.get("next_review_at"),
                "last_wrong_at": w.get("last_wrong_at"),
            },
            "source_ref": {
                "doc_name": src.get("doc_name"),
                "page": src.get("page"),
                "paragraph": src.get("paragraph"),
                "section": src.get("section"),
                "qa_no": src.get("qa_no"),
            },
            "hint": "这是错题本原题，请用户作答后调用 evaluate_answer(question_id, user_answer)",
        }
    )


@tool
def evaluate_answer(question_id: int, user_answer: str) -> str:
    """对用户作答评分；结果写入统一答题记录，低分进入错题本（与练习页同源）。"""
    routes = _load_routes()
    question = routes.QUESTIONS.get(int(question_id))
    if not question:
        return _json({"ok": False, "message": "题目不存在"})
    answer = (user_answer or "").strip()
    if not answer:
        return _json({"ok": False, "message": "答案不能为空"})

    from app.db_store import sync_from_db
    from app.services import llm_service

    src = question.get("source_ref") or {}
    try:
        graded = llm_service.grade_answer(question=question, user_answer=answer, source_ref=src)
    except Exception as exc:
        graded = {
            "score": 0,
            "is_correct": False,
            "analysis": f"评分失败：{exc}",
            "feedback": {"suggestions": ["请稍后重试"]},
            "source_ref": src,
        }

    score = int(graded.get("score") or 0)
    is_correct = bool(graded.get("is_correct", score >= settings.wrong_answer_threshold))
    detail = graded.get("feedback") if isinstance(graded.get("feedback"), dict) else {}
    feedback = {
        "correct_points": detail.get("correct_points") or [],
        "missing_points": detail.get("missing_points") or [],
        "inaccurate_points": detail.get("inaccurate_points") or [],
        "suggestions": detail.get("suggestions") or [],
        "analysis": graded.get("analysis") or question.get("analysis") or "",
        "source_name": src.get("doc_name", ""),
        "source_locator": "",
        "source_excerpt": question.get("answer") or "",
    }
    answer_id = routes.next_id(routes.ANSWERS)
    now = routes.now_iso()
    routes.ANSWERS[answer_id] = {
        "id": answer_id,
        "user_id": settings.default_user_id,
        "question_id": int(question_id),
        "doc_id": question.get("doc_id"),
        "type": question.get("type"),
        "user_answer": answer,
        "voice_input": False,
        "score": score,
        "is_correct": is_correct,
        "feedback": feedback,
        "answered_at": now,
    }
    wrong_item_id = None
    if not is_correct:
        existing = next(
            (w for w in routes.WRONG_ITEMS.values() if int(w["question_id"]) == int(question_id)),
            None,
        )
        if existing:
            existing["wrong_count"] = int(existing.get("wrong_count") or 0) + 1
            existing["last_wrong_at"] = now
            existing["mastered"] = False
            wrong_item_id = existing["id"]
        else:
            wrong_item_id = routes.next_id(routes.WRONG_ITEMS)
            routes.WRONG_ITEMS[wrong_item_id] = {
                "id": wrong_item_id,
                "user_id": settings.default_user_id,
                "question_id": int(question_id),
                "wrong_count": 1,
                "stage": "stage_1",
                "next_review_at": now,
                "mastered": False,
                "last_wrong_at": now,
            }
    sync_from_db(routes)
    plan_progress = None
    try:
        from app.services import review_plan_service as plan_svc

        updated_plan = plan_svc.mark_done_by_answer(
            question_id=int(question_id),
            wrong_item_id=int(wrong_item_id) if wrong_item_id is not None else None,
            user_id=settings.default_user_id,
        )
        if updated_plan:
            plan_progress = {
                "plan_id": updated_plan.get("id"),
                "title": updated_plan.get("title"),
                "done": (updated_plan.get("progress") or {}).get("done"),
                "total": (updated_plan.get("progress") or {}).get("total"),
            }
    except Exception:
        plan_progress = None
    return _json(
        {
            "ok": True,
            "answer_id": answer_id,
            "score": score,
            "is_correct": is_correct,
            "analysis": feedback["analysis"],
            "suggestions": feedback["suggestions"],
            "source_ref": src,
            "wrong_item_id": wrong_item_id,
            "plan_progress": plan_progress,
        }
    )


@tool
def query_term(name: str) -> str:
    """查询术语或英文单词释义与出处。不存在时明确告知，禁止编造。"""
    routes = _load_routes()
    needle = (name or "").strip()
    if not needle:
        return _json({"ok": False, "message": "术语名不能为空"})
    low = needle.casefold()
    terms = []
    for t in routes.TERMS.values():
        if low in str(t.get("name") or "").casefold():
            terms.append(
                {
                    "kind": "term",
                    "id": t.get("id"),
                    "name": t.get("name"),
                    "definition": t.get("definition") or t.get("explanation"),
                    "source_ref": t.get("source_ref"),
                    "tts_text": t.get("name"),
                }
            )
    words = []
    for w in routes.WORDS.values():
        if low in str(w.get("word") or "").casefold():
            words.append(
                {
                    "kind": "word",
                    "id": w.get("id"),
                    "name": w.get("word"),
                    "phonetic": w.get("phonetic"),
                    "definition": w.get("meaning"),
                    "audio_url": w.get("audio_url"),
                    "tts_text": w.get("word"),
                }
            )
    if not terms and not words:
        return _json({"ok": True, "message": f"未找到术语或单词「{needle}」", "items": []})
    return _json({"ok": True, "items": (terms + words)[:10]})


@tool
def list_wrong_questions(limit: int = 10, only_unmastered: bool = True) -> str:
    """查询错题本列表，默认只返回未掌握项。"""
    routes = _load_routes()
    items = []
    for w in routes.WRONG_ITEMS.values():
        if only_unmastered and w.get("mastered"):
            continue
        q = routes.QUESTIONS.get(int(w.get("question_id") or 0), {})
        items.append(
            {
                "wrong_id": w.get("id"),
                "question_id": w.get("question_id"),
                "wrong_count": w.get("wrong_count"),
                "stage": w.get("stage"),
                "mastered": w.get("mastered"),
                "stem": (q.get("stem") or q.get("question") or "")[:160],
                "type": q.get("type"),
            }
        )
    items.sort(key=lambda x: int(x.get("wrong_count") or 0), reverse=True)
    total = len(items)
    page_size = max(1, min(int(limit or 10), 100))
    return _json({
        "ok": True,
        "total": total,
        "returned": min(len(items), page_size),
        "truncated": total > page_size,
        "items": items[:page_size],
    })


@tool
def text_to_speech(text: str) -> str:
    """为文本生成 TTS 播放地址（可缓存）。返回可请求的音频 URL 路径。"""
    value = (text or "").strip()
    if not value:
        return _json({"ok": False, "message": "文本不能为空"})
    # 复用现有 /api/tts 查询接口；前端可用 downloadUrl 拼完整地址
    return _json(
        {
            "ok": True,
            "text": value[:200],
            "audio_path": "/api/tts?word=" + value[:80],
            "hint": "前端用该 path 请求音频播放",
        }
    )


@tool
def save_user_memory(memory_key: str, content: str) -> str:
    """写入长期记忆（跨会话生效）。用于学习偏好或用户明确要求记住的事项。"""
    from app.services.conversation_service import save_memory

    row = save_memory(memory_key=memory_key, content=content, user_id=settings.default_user_id)
    return _json({"ok": True, "saved": row})


@tool
def search_user_memory(query: str = "") -> str:
    """检索长期记忆。query 为空则返回最近若干条。"""
    from app.services.conversation_service import search_memories

    items = search_memories(query=query, user_id=settings.default_user_id, limit=10)
    return _json({"ok": True, "items": items})


@tool
def mark_mastered(wrong_id: Optional[int] = None, question_id: Optional[int] = None) -> str:
    """申请将错题标记为已掌握。不会立刻执行，会返回 confirm_required 供用户确认。"""
    from app.agent.context import current_thread_id
    from app.services.agent_action_service import create_pending

    routes = _load_routes()
    item = None
    if wrong_id is not None:
        item = routes.WRONG_ITEMS.get(int(wrong_id))
    if item is None and question_id is not None:
        item = next(
            (w for w in routes.WRONG_ITEMS.values() if int(w.get("question_id") or 0) == int(question_id)),
            None,
        )
    if not item:
        return _json({"ok": False, "message": "错题不存在，无法标记掌握"})
    q = routes.QUESTIONS.get(int(item["question_id"]), {})
    stem = (q.get("stem") or q.get("question") or "")[:80]
    card = create_pending(
        action_type="mark_mastered",
        target=f"wrong_id={item['id']}",
        payload={"wrong_id": item["id"], "question_id": item["question_id"]},
        summary=f"标记掌握：{stem or ('题目 #' + str(item['question_id']))}",
        thread_id=current_thread_id.get(),
        user_id=settings.default_user_id,
    )
    return _json({"ok": True, **card, "hint": "请等待用户在界面点击确认后再继续。"})


@tool
def delete_wrong_question(wrong_id: int) -> str:
    """申请从错题本硬删除一条记录（不可恢复）。不会立刻执行，需用户确认。"""
    from app.agent.context import current_thread_id
    from app.services.agent_action_service import create_pending

    routes = _load_routes()
    item = routes.WRONG_ITEMS.get(int(wrong_id))
    if not item:
        return _json({"ok": False, "message": "错题不存在，无法删除"})
    q = routes.QUESTIONS.get(int(item["question_id"]), {})
    stem = (q.get("stem") or q.get("question") or "")[:80]
    card = create_pending(
        action_type="delete_wrong_question",
        target=f"wrong_id={item['id']}",
        payload={"wrong_id": item["id"], "question_id": item["question_id"]},
        summary=f"删除错题：{stem or ('题目 #' + str(item['question_id']))}",
        thread_id=current_thread_id.get(),
        user_id=settings.default_user_id,
    )
    return _json({"ok": True, **card, "hint": "请等待用户在界面点击确认后再继续。"})


def _plan_summary(plan: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": plan.get("id"),
        "title": plan.get("title"),
        "focus_label": plan.get("focus_label"),
        "strategy_key": plan.get("strategy_key"),
        "status": plan.get("status"),
        "item_count": plan.get("item_count"),
        "total_minutes": plan.get("total_minutes"),
        "categories": plan.get("categories") or [],
        "progress": plan.get("progress"),
    }


@tool
def generate_review_plans() -> str:
    """根据错题、近期学习与术语薄弱点生成 2–3 个今日可选复习方案。只读生成，不自动激活。"""
    from app.services import review_plan_service as plan_svc

    plans = plan_svc.generate_plans(user_id=settings.default_user_id, generated_by="agent")
    if not plans:
        return _json({"ok": False, "message": "数据不足，无法生成方案", "plans": []})
    return _json(
        {
            "ok": True,
            "review_plans": True,
            "plans": [_plan_summary(p) for p in plans],
            "hint": "请向用户简述各方案差异，并说明可在界面点选或回复「选第几个」。",
        }
    )


@tool
def get_active_plan() -> str:
    """查询今日已激活的复习计划及执行进度。"""
    from app.services import review_plan_service as plan_svc

    plan = plan_svc.get_active_plan(user_id=settings.default_user_id)
    if not plan:
        return _json({"ok": True, "active": None, "message": "当前没有激活的复习计划"})
    pending_items = [
        {
            "id": i["id"],
            "sort_order": i["sort_order"],
            "item_type": i["item_type"],
            "title": i["title"],
            "status": i["status"],
        }
        for i in plan.get("items") or []
        if i.get("status") == "pending"
    ][:8]
    return _json(
        {
            "ok": True,
            "active": _plan_summary(plan),
            "pending_items": pending_items,
        }
    )


@tool
def get_plan_items(plan_id: int) -> str:
    """查询某复习计划的条目列表。"""
    from app.services import review_plan_service as plan_svc

    plan = plan_svc.get_plan(int(plan_id), user_id=settings.default_user_id)
    if not plan:
        return _json({"ok": False, "message": "计划不存在"})
    items = [
        {
            "id": i["id"],
            "sort_order": i["sort_order"],
            "item_type": i["item_type"],
            "title": i["title"],
            "knowledge_category": i.get("knowledge_category"),
            "estimated_minutes": i.get("estimated_minutes"),
            "status": i["status"],
        }
        for i in plan.get("items") or []
    ]
    return _json({"ok": True, "plan": _plan_summary(plan), "items": items})


@tool
def activate_review_plan(plan_id: int) -> str:
    """申请激活指定复习方案。不会立刻执行，需用户确认。"""
    from app.agent.context import current_thread_id
    from app.services import review_plan_service as plan_svc
    from app.services.agent_action_service import create_pending

    plan = plan_svc.get_plan(int(plan_id), user_id=settings.default_user_id)
    if not plan or plan.get("status") not in {"pending", "active"}:
        return _json({"ok": False, "message": "计划不存在或不可激活"})
    card = create_pending(
        action_type="activate_review_plan",
        target=f"plan_id={plan_id}",
        payload={"plan_id": int(plan_id)},
        summary=f"激活方案「{plan.get('title')}」（{plan.get('item_count')} 项 / 约 {plan.get('total_minutes')} 分钟）",
        thread_id=current_thread_id.get(),
        user_id=settings.default_user_id,
    )
    return _json({"ok": True, **card, "hint": "请等待用户在界面点击确认后再继续。"})


@tool
def cancel_review_plan(plan_id: int = 0) -> str:
    """申请取消今日复习计划。plan_id=0 时取消当前激活计划。需用户确认。"""
    from app.agent.context import current_thread_id
    from app.services import review_plan_service as plan_svc
    from app.services.agent_action_service import create_pending

    plan = None
    if int(plan_id or 0) > 0:
        plan = plan_svc.get_plan(int(plan_id), user_id=settings.default_user_id)
    else:
        plan = plan_svc.get_active_plan(user_id=settings.default_user_id)
    if not plan or plan.get("status") not in {"pending", "active"}:
        return _json({"ok": False, "message": "没有可取消的计划"})
    card = create_pending(
        action_type="cancel_review_plan",
        target=f"plan_id={plan['id']}",
        payload={"plan_id": int(plan["id"])},
        summary=f"取消计划「{plan.get('title')}」",
        thread_id=current_thread_id.get(),
        user_id=settings.default_user_id,
    )
    return _json({"ok": True, **card, "hint": "请等待用户在界面点击确认后再继续。"})


@tool
def mark_plan_item_done(item_id: int) -> str:
    """将计划条目标记为已完成。"""
    from app.services import review_plan_service as plan_svc

    plan = plan_svc.update_item_status(int(item_id), "done", user_id=settings.default_user_id)
    if not plan:
        return _json({"ok": False, "message": "条目不存在"})
    return _json({"ok": True, "message": "已标记完成", "plan": _plan_summary(plan)})


@tool
def remove_plan_item(item_id: int) -> str:
    """申请从计划中移除某条目。不会立刻执行，需用户确认。"""
    from app.agent.context import current_thread_id
    from app.services import review_plan_service as plan_svc
    from app.services.agent_action_service import create_pending

    # 通过历史列表粗查条目所属计划
    active = plan_svc.get_active_plan(user_id=settings.default_user_id)
    candidates = plan_svc.list_today_candidates(user_id=settings.default_user_id)
    plans = ([active] if active else []) + [p for p in candidates if not active or p["id"] != active["id"]]
    found = None
    for plan in plans:
        for item in plan.get("items") or []:
            if int(item["id"]) == int(item_id):
                found = (plan, item)
                break
        if found:
            break
    if not found:
        return _json({"ok": False, "message": "条目不存在"})
    plan, item = found
    card = create_pending(
        action_type="remove_plan_item",
        target=f"item_id={item_id}",
        payload={"item_id": int(item_id)},
        summary=f"移除计划条目：{item.get('title') or ('#' + str(item_id))}",
        thread_id=current_thread_id.get(),
        user_id=settings.default_user_id,
    )
    return _json({"ok": True, **card, "hint": "请等待用户在界面点击确认后再继续。"})


AGENT_TOOLS = [
    search_knowledge_base,
    search_news,
    get_news_detail,
    get_document_context,
    fetch_quiz_question,
    draw_wrong_book_question,
    evaluate_answer,
    query_term,
    list_wrong_questions,
    text_to_speech,
    save_user_memory,
    search_user_memory,
    mark_mastered,
    delete_wrong_question,
    generate_review_plans,
    get_active_plan,
    get_plan_items,
    activate_review_plan,
    cancel_review_plan,
    mark_plan_item_done,
    remove_plan_item,
]

# 兼容旧名
READ_TOOLS = AGENT_TOOLS

SYSTEM_PROMPT = """你是「复习与学习」网页里的学习助手，单用户场景。
你只能通过工具访问知识库、题目、术语、错题本、复习计划与长期记忆，禁止编造资料中不存在的内容。

能力：
- 知识库问答：先 search_knowledge_base，必要时 get_document_context；只依据工具返回的资料作答，不编造。
- AI 新闻：search_news 按关键词/时间检索已同步新闻；get_news_detail 读取正文。新闻只作补充信息，不进入复习链路。
- 抽题与评分：fetch_quiz_question → 等用户作答 → evaluate_answer。用户说「从错题本抽一题考我」「错题本抽题」时必须调用 draw_wrong_book_question，只能用它的返回题面，不能调用 fetch_quiz_question(from_wrong_book=true) 代替，也不能自己挑题。
- 术语：query_term，可附带 text_to_speech。
- 错题：list_wrong_questions 查询，返回的 total 是未掌握错题总数，items 只是默认 10 条的切片（最多 100 条），用户问「多少道」时只能说 total，不能数 items；mark_mastered / delete_wrong_question 为写操作。
- 复习计划：generate_review_plans 生成今日 2–3 套方案；get_active_plan / get_plan_items 查进度；
  activate_review_plan / cancel_review_plan / remove_plan_item 为写操作；mark_plan_item_done 可直接标记完成。
- 长期记忆：save_user_memory / search_user_memory。

写操作规则（重要）：
1. mark_mastered、delete_wrong_question、activate_review_plan、cancel_review_plan、remove_plan_item
   只会发起「待确认」请求，不会立刻改数据。
2. 工具返回 confirm_required=true 时，用一两句话告诉用户：请在界面点击「确认」或「取消」。
3. 不要假装已经执行写操作；等用户确认后系统会执行。
4. 不支持修改题目本身（update_question 未开放）。
5. 删除错题是硬删除、不可恢复，说明影响后再发起工具。
6. 用户说「今天复习什么」「给我几个方案」时：先 get_active_plan；若无激活计划再 generate_review_plans。
7. 用户说「选第几个」时调用 activate_review_plan；说「取消今天计划」时调用 cancel_review_plan。

其他规则：
1. 检索不到就明确说「知识库中未找到相关内容」，不要编造。
2. 术语不存在就明确告知。
3. 用中文简洁回答，不写「出处」「来源」「doc_id」「第几页第几段」等定位字样，不输出资料元数据或数字编号。
4. 答案要有自己的组织：回答简答题先给结论，再分点说清关键机制或步骤，必要时补一句使用场景；区分“资料原文”和“你的解释”，让用户一眼看懂在考什么。
5. 回答控制在 3–8 句，别堆砌，别把整段资料抄上来；术语、概念先一句话定义，再展开一两句。
6. 说话自然、口语化，不套模板，不写空泛的收尾。
7. 不要输出任何工具调用痕迹或内部字段。
"""
