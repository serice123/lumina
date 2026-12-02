"""Checkpointer（短期记忆）：异步 Sqlite，供 SSE astream 使用。"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)

_saver: Any = None
_cm: Any = None


def _checkpoint_path() -> Path:
    path = Path(settings.agent_checkpointer_path)
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[2] / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


async def get_checkpointer():
    """返回 AsyncSqliteSaver（进程内复用）。"""
    global _saver, _cm
    if _saver is not None:
        return _saver
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

    _cm = AsyncSqliteSaver.from_conn_string(str(_checkpoint_path()))
    _saver = await _cm.__aenter__()
    return _saver


async def delete_thread_checkpoints(thread_id: str) -> None:
    saver = await get_checkpointer()
    try:
        if hasattr(saver, "adelete_thread"):
            await saver.adelete_thread(thread_id)
            return
        if hasattr(saver, "delete_thread"):
            saver.delete_thread(thread_id)
            return
    except Exception:
        logger.warning("failed to delete thread checkpoints via saver, thread=%s", thread_id, exc_info=True)
    # 兜底：直接删 sqlite 行
    import aiosqlite

    async with aiosqlite.connect(str(_checkpoint_path())) as db:
        for table in ("checkpoints", "checkpoint_writes", "checkpoint_blobs"):
            try:
                await db.execute(f"DELETE FROM {table} WHERE thread_id = ?", (thread_id,))
            except Exception:
                logger.warning("failed to delete checkpoints from table %s, thread=%s", table, thread_id, exc_info=True)
        await db.commit()
