"""把 LangGraph astream_events 转成前端 SSE 事件。"""

from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncIterator

from langchain_core.messages import HumanMessage

from app.agent.context import current_thread_id
from app.core.config import settings


def sse_pack(event: str, data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False, default=str)
    return f"event: {event}\ndata: {payload}\n\n"


async def _flush() -> None:
    # 让出事件循环，避免 uvicorn 把多段 SSE 粘成一次写出
    await asyncio.sleep(0)


def _parse_tool_payload(text: Any) -> dict[str, Any] | None:
    raw = getattr(text, "content", None)
    if raw is None:
        raw = text
    if not isinstance(raw, str):
        raw = str(raw or "")
    raw = raw.strip()
    if not raw.startswith("{"):
        return None
    try:
        data = json.loads(raw)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def _tool_result_summary(name: str, payload: dict[str, Any] | None, preview: str) -> str:
    """把工具 JSON 结果压成一句人话，避免把原始 JSON 暴露在“工具过程”里。"""
    if not payload:
        return preview
    if name == "evaluate_answer" and "score" in payload:
        verdict = "通过" if payload.get("is_correct") else "未通过"
        parts = [f"评分 {payload.get('score')} 分，{verdict}"]
        feedback = payload.get("feedback") if isinstance(payload.get("feedback"), dict) else {}
        analysis = str(payload.get("analysis") or feedback.get("analysis") or "").strip()
        if analysis:
            parts.append(analysis)
        missing = payload.get("missing_points") or feedback.get("missing_points") or []
        if isinstance(missing, list) and missing:
            parts.append("待补：" + "；".join(str(m) for m in missing[:2]))
        return "；".join(parts)
    if payload.get("confirm_required"):
        return str(payload.get("summary") or payload.get("message") or "需要确认")
    for key in ("message", "summary", "title"):
        if payload.get(key):
            return str(payload[key])
    if "ok" in payload:
        return "完成" if payload.get("ok") else ("失败：" + str(payload.get("message") or ""))
    return preview


async def stream_agent_chat(
    *,
    thread_id: str,
    message: str,
    user_id: int = settings.default_user_id,
) -> AsyncIterator[str]:
    from app.agent.graph import get_agent_graph

    token = current_thread_id.set(thread_id)
    graph = await get_agent_graph()
    config = {
        "configurable": {
            "thread_id": thread_id,
            "user_id": user_id,
        }
    }
    inputs = {"messages": [HumanMessage(content=message)]}

    try:
        async for event in graph.astream_events(inputs, config=config, version="v2"):
            kind = event.get("event")
            name = event.get("name") or ""
            data = event.get("data") or {}

            if kind == "on_chat_model_stream":
                chunk = data.get("chunk")
                if chunk is None:
                    continue
                additional = getattr(chunk, "additional_kwargs", None) or {}
                reasoning = additional.get("reasoning_content")
                if reasoning:
                    yield sse_pack("thinking", {"text": str(reasoning)})
                content = getattr(chunk, "content", None)
                if isinstance(content, list):
                    text = "".join(
                        str(part.get("text") or "") if isinstance(part, dict) else str(part)
                        for part in content
                    )
                else:
                    text = str(content or "")
                if text:
                    yield sse_pack("content", {"text": text})
                    await _flush()
                continue

            if kind == "on_tool_start":
                raw_input = data.get("input")
                summary = raw_input
                if isinstance(raw_input, dict):
                    summary = {k: raw_input[k] for k in list(raw_input)[:6]}
                yield sse_pack("tool_start", {"tool": name, "input": summary})
                await _flush()
                continue

            if kind == "on_tool_end":
                output = data.get("output")
                payload = _parse_tool_payload(output)
                raw_preview = str(getattr(output, "content", None) if hasattr(output, "content") else output)
                if len(raw_preview) > 2000:
                    raw_preview = raw_preview[:2000] + "…"
                preview = _tool_result_summary(name, payload, raw_preview)
                if len(preview) > 800:
                    preview = preview[:800] + "…"
                yield sse_pack("tool_result", {"tool": name, "output": preview})
                await _flush()
                if payload and payload.get("confirm_required"):
                    yield sse_pack(
                        "confirm_required",
                        {
                            "action_id": payload.get("action_id"),
                            "action_type": payload.get("action_type"),
                            "target": payload.get("target"),
                            "summary": payload.get("summary"),
                            "impact": payload.get("impact"),
                            "tool": name,
                        },
                    )
                    await _flush()
                if payload and payload.get("review_plans") and payload.get("plans"):
                    yield sse_pack(
                        "review_plans",
                        {
                            "tool": name,
                            "plans": payload.get("plans") or [],
                        },
                    )
                    await _flush()
                continue

        yield sse_pack("done", {"thread_id": thread_id})
    except Exception as exc:
        yield sse_pack("error", {"message": str(exc)})
    finally:
        current_thread_id.reset(token)


async def stream_action_resolve(
    *,
    action_id: str,
    confirmed: bool,
) -> AsyncIterator[str]:
    from app.services.agent_action_service import resolve_action

    try:
        result = resolve_action(action_id, confirmed=confirmed)
        status = "确认成功" if confirmed and result.get("ok") else (
            "已取消" if not confirmed else "执行失败"
        )
        text = f"{status}：{result.get('message') or ''}".strip("：")
        if result.get("action_type"):
            text = f"【{result['action_type']}】{text}"
        # 确认回执也拆成小块，保持流式观感
        for i in range(0, len(text), 8):
            yield sse_pack("content", {"text": text[i : i + 8]})
            await _flush()
        if not result.get("ok") and confirmed:
            yield sse_pack("error", {"message": result.get("message") or "执行失败"})
        yield sse_pack(
            "done",
            {
                "action_id": action_id,
                "result": result.get("result"),
                "ok": result.get("ok"),
            },
        )
    except Exception as exc:
        yield sse_pack("error", {"message": str(exc)})
        yield sse_pack("done", {"action_id": action_id, "result": "failed", "ok": False})
