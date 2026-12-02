"""进程内新闻同步调度器：启动即同步一次，之后按配置间隔轮询 RSS。"""

from __future__ import annotations

import logging
import os
import threading

from app.core.config import settings
from app.core.database import SessionLocal

logger = logging.getLogger(__name__)

_stop = threading.Event()
_thread: threading.Thread | None = None
_start_lock = threading.Lock()


def _run_once() -> None:
    from app.services import news_service

    db = SessionLocal()
    try:
        news_service.sync_news(db)
    finally:
        db.close()


def _loop(initial_delay: float) -> None:
    if initial_delay > 0 and _stop.wait(initial_delay):
        return
    while not _stop.is_set():
        try:
            _run_once()
        except Exception:
            # 调度循环不因单次异常退出，状态由 news_sync_state 记录
            logger.warning("news sync iteration failed, will retry after interval", exc_info=True)
        interval = max(5, int(settings.news_sync_interval_minutes)) * 60
        if _stop.wait(interval):
            break


def start_scheduler() -> None:
    global _thread
    if not settings.news_sync_enabled:
        return
    # pytest 等测试环境不主动联网
    if os.environ.get("STUDY_REVIEW_TEST_MODE") == "1":
        return
    with _start_lock:
        if _thread is not None and _thread.is_alive():
            return
        _stop.clear()
        _thread = threading.Thread(target=_loop, args=(1.0,), name="news-sync", daemon=True)
        _thread.start()


def stop_scheduler() -> None:
    _stop.set()
