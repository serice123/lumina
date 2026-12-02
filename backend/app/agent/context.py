"""请求级上下文：当前会话 thread_id。"""

from __future__ import annotations

from contextvars import ContextVar

current_thread_id: ContextVar[str | None] = ContextVar("agent_thread_id", default=None)
