"""Agent 会话 CRUD + SSE 对话。"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.agent.memory import delete_thread_checkpoints
from app.agent.streamer import stream_action_resolve, stream_agent_chat
from app.services import conversation_service as conv_svc
from app.services.agent_action_service import get_pending
from app.core.config import settings

logger = logging.getLogger(__name__)

agent_router = APIRouter(prefix="/api/agent", tags=["agent"])


def ok(data: Any = None, message: str = "ok") -> dict:
    return {"code": 0, "message": message, "data": data}


def err(code: int, message: str, http_status: int = 400) -> JSONResponse:
    return JSONResponse(
        status_code=http_status,
        content={"code": code, "message": message, "data": None},
    )


class ChatRequest(BaseModel):
    thread_id: str = Field(..., min_length=8)
    message: str = Field(..., min_length=1)


class RenameRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)


@agent_router.get("/tools")
def list_agent_tools():
    from app.agent.tools import AGENT_TOOLS

    return ok([getattr(t, "name", str(t)) for t in AGENT_TOOLS])


@agent_router.get("/conversations")
def list_conversations():
    return ok(conv_svc.list_conversations(user_id=settings.default_user_id))


@agent_router.post("/conversations")
def create_conversation():
    return ok(conv_svc.create_conversation(user_id=settings.default_user_id))


@agent_router.patch("/conversations/{thread_id}")
def rename_conversation(thread_id: str, payload: RenameRequest):
    row = conv_svc.rename_conversation(thread_id, payload.title, user_id=settings.default_user_id)
    if not row:
        return err(1002, "会话不存在", 404)
    return ok(row)


@agent_router.delete("/conversations/{thread_id}")
async def delete_conversation(thread_id: str):
    if not conv_svc.get_conversation(thread_id, user_id=settings.default_user_id):
        return err(1002, "会话不存在", 404)
    conv_svc.delete_conversation(thread_id, user_id=settings.default_user_id)
    try:
        await delete_thread_checkpoints(thread_id)
    except Exception:
        logger.warning("failed to delete checkpoints for conversation %s", thread_id, exc_info=True)
    return ok({"thread_id": thread_id, "deleted": True})


@agent_router.get("/conversations/{thread_id}/messages")
async def list_conversation_messages(thread_id: str):
    """从 LangGraph checkpoint 回放历史消息，转成前端 ChatMessage 兼容结构。"""
    conv = conv_svc.get_conversation(thread_id, user_id=settings.default_user_id)
    if not conv:
        return err(1002, "会话不存在", 404)

    from app.agent.graph import get_agent_graph

    graph = await get_agent_graph()
    config = {"configurable": {"thread_id": thread_id, "user_id": settings.default_user_id}}
    try:
        snapshot = await graph.aget_state(config)
    except Exception as exc:
        return err(1008, f"读取会话历史失败：{exc}", 500)

    messages = getattr(snapshot, "values", None) or {}
    raw_msgs = messages.get("messages") if isinstance(messages, dict) else None
    if not raw_msgs:
        return ok({"items": [], "total": 0})

    items: list[dict[str, Any]] = []
    for msg in raw_msgs:
        cls_name = msg.__class__.__name__
        role = "assistant"
        if cls_name == "HumanMessage":
            role = "user"
        elif cls_name == "AIMessage":
            role = "assistant"
        elif cls_name == "ToolMessage":
            # 工具内部消息一律跳过，让 AI 总结/自然语言回复呈现给用户
            continue
        elif cls_name == "SystemMessage":
            continue

        content = getattr(msg, "content", None)
        if isinstance(content, list):
            # AIMessage 可能有多模态 content，这里 flatten 成纯文本
            text_parts = []
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    text_parts.append(part.get("text") or "")
                elif isinstance(part, str):
                    text_parts.append(part)
            content = "".join(text_parts)
        content = str(content or "").strip()

        if not content:
            continue

        # AIMessage 如果有 tool_calls 但 content 只是工具占位，跳过
        tool_calls = getattr(msg, "tool_calls", None)
        if tool_calls and not content:
            continue

        # 跳过 Agent 输出的原始 JSON 片段（LLM 思考过程的工具输出）
        if role == "assistant" and content.startswith("{") and content.endswith("}"):
            continue

        items.append({
            "role": role,
            "content": content,
        })

    return ok({"items": items, "total": len(items)})


@agent_router.post("/chat/stream")
async def chat_stream(payload: ChatRequest):
    thread = conv_svc.get_conversation(payload.thread_id, user_id=settings.default_user_id)
    if not thread:
        return err(1002, "会话不存在", 404)

    message = payload.message.strip()
    if not message:
        return err(1001, "消息不能为空")

    # 首轮自动用用户消息截断作标题；预览同步更新
    title_hint = None
    if thread.get("title") in {None, "", "新对话"}:
        compact = " ".join(message.split())
        if any(token in compact for token in ("delete_wrong_question", "mark_mastered", "wrong_id", "调用工具")):
            title_hint = "学习会话"
        else:
            title_hint = compact[:16]
    conv_svc.touch_conversation(
        payload.thread_id,
        preview=message,
        title=title_hint,
        user_id=settings.default_user_id,
    )

    async def event_gen():
        final_preview = message
        async for chunk in stream_agent_chat(
            thread_id=payload.thread_id,
            message=message,
            user_id=settings.default_user_id,
        ):
            if chunk.startswith("event: content"):
                # 粗略保留末段文本给预览；完整预览在 done 后再 touch 一次
                try:
                    line = chunk.split("data: ", 1)[1].strip()
                    import json

                    text = json.loads(line).get("text") or ""
                    if text:
                        final_preview = (final_preview + text)[-200:]
                except Exception:
                    logger.debug("failed to parse preview from content event", exc_info=True)
            yield chunk
        conv_svc.touch_conversation(
            payload.thread_id,
            preview=final_preview[:200],
            user_id=settings.default_user_id,
        )

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _sse_headers() -> dict[str, str]:
    return {
        "Cache-Control": "no-cache, no-transform",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
        "Content-Type": "text/event-stream; charset=utf-8",
    }


@agent_router.post("/actions/{action_id}/confirm/stream")
async def confirm_action_stream(action_id: str):
    if not get_pending(action_id):
        return err(1002, "确认已过期或不存在", 404)
    return StreamingResponse(
        stream_action_resolve(action_id=action_id, confirmed=True),
        media_type="text/event-stream",
        headers=_sse_headers(),
    )


@agent_router.post("/actions/{action_id}/cancel/stream")
async def cancel_action_stream(action_id: str):
    if not get_pending(action_id):
        return err(1002, "确认已过期或不存在", 404)
    return StreamingResponse(
        stream_action_resolve(action_id=action_id, confirmed=False),
        media_type="text/event-stream",
        headers=_sse_headers(),
    )
