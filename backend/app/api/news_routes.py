"""AI 新闻 API：列表、详情、已读/收藏、手动同步与同步状态。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.api.routes import err, ok
from app.core.database import SessionLocal
from app.services import news_service

news_router = APIRouter(prefix="/api/news", tags=["news"])


class NewsUpdatePayload(BaseModel):
    is_read: bool | None = None
    is_bookmarked: bool | None = None


def _db():
    return SessionLocal()


@news_router.get("/sync/status")
def news_sync_status() -> Any:
    db = _db()
    try:
        return ok(news_service.state_to_dict(news_service.get_state(db)))
    finally:
        db.close()


@news_router.post("/sync")
def news_sync_now() -> Any:
    db = _db()
    try:
        result = news_service.sync_news(db)
    finally:
        db.close()
    if result.get("busy"):
        return err(1006, "同步正在进行中，请稍后再试")
    if not result.get("ok"):
        return err(1007, str(result.get("message") or "同步失败"))
    return ok(result)


@news_router.get("")
def list_news(
    filter: str = Query("all", pattern="^(all|unread|bookmarked)$"),
    keyword: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> Any:
    db = _db()
    try:
        return ok(
            news_service.list_articles(
                db,
                filter_type=filter,
                keyword=(keyword or "").strip() or None,
                page=page,
                page_size=page_size,
            )
        )
    finally:
        db.close()


@news_router.get("/{news_id}")
def get_news(news_id: int) -> Any:
    db = _db()
    try:
        article = news_service.get_article(db, news_id, with_content=True)
    finally:
        db.close()
    if article is None:
        return err(1002, "新闻不存在")
    return ok(article)


@news_router.patch("/{news_id}")
def update_news(news_id: int, payload: NewsUpdatePayload) -> Any:
    db = _db()
    try:
        article = news_service.update_article(
            db,
            news_id,
            is_read=payload.is_read,
            is_bookmarked=payload.is_bookmarked,
        )
    finally:
        db.close()
    if article is None:
        return err(1002, "新闻不存在")
    return ok(article)
