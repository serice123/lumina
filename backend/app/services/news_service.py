"""AI 新闻镜像同步：拉取 aihot.news RSS，清洗后落 MySQL，供新闻页与 Agent 检索。

同步方式为方案 A（RSS 订阅源）：源站负责采集聚合，本项目只做镜像与本地阅读状态。
"""

from __future__ import annotations

import hashlib
import html
import re
import threading
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.news import NewsArticle, NewsSyncState

CONTENT_NS = "http://purl.org/rss/1.0/modules/content/"

_ALLOWED_TAGS = {
    "p", "br", "hr", "a", "strong", "b", "em", "i", "u", "blockquote",
    "ul", "ol", "li", "h1", "h2", "h3", "h4", "code", "pre", "img",
}
_VOID_TAGS = {"br", "hr", "img"}
_ALLOWED_ATTRS = {"a": {"href", "title"}, "img": {"src", "alt", "title"}}
_BLOCKED_TAGS = {
    "script", "style", "iframe", "object", "embed", "noscript", "svg",
    "form", "input", "textarea", "select", "button",
}
_HREF_RE = re.compile(r"""href=["']([^"']+)["']""", re.I)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")

# 同一进程内串行同步，避免调度器与手动刷新并发写库
_SYNC_LOCK = threading.Lock()


class _Sanitizer(HTMLParser):
    """仅保留基础排版标签的白名单清洗器，防止源站 HTML 带入脚本。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in _BLOCKED_TAGS:
            self._skip += 1
            return
        if self._skip or tag not in _ALLOWED_TAGS:
            return
        allowed = _ALLOWED_ATTRS.get(tag, set())
        kept = []
        for key, value in attrs:
            key = key.lower()
            if key not in allowed or not value:
                continue
            if key in {"href", "src"} and not _is_safe_url(value):
                continue
            kept.append(f' {key}="{html.escape(value, quote=True)}"')
        self.parts.append(f"<{tag}{''.join(kept)}>")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _BLOCKED_TAGS:
            if self._skip:
                self._skip -= 1
            return
        if self._skip or tag not in _ALLOWED_TAGS or tag in _VOID_TAGS:
            return
        self.parts.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(html.escape(data))

    def result(self) -> str:
        return "".join(self.parts)


def _is_safe_url(value: str) -> bool:
    try:
        parsed = urlparse(value.strip())
    except ValueError:
        return False
    return parsed.scheme.lower() in {"http", "https", "mailto"}


def sanitize_html(value: str | None) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    parser = _Sanitizer()
    try:
        parser.feed(text)
        parser.close()
        return parser.result()
    except Exception:
        return ""


def html_to_text(value: str | None) -> str:
    text = _TAG_RE.sub(" ", html.unescape(value or ""))
    return _WS_RE.sub(" ", text).strip()


def _truncate(text: str, limit: int) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "…"


def _clean_summary(description_html: str | None, limit: int = 300) -> str:
    text = html_to_text(description_html)
    text = re.sub(r"🔗\s*阅读原文.*", "", text)
    text = re.sub(r"via AIHOT.*", "", text)
    text = re.sub(r"本文由 AIHOT 聚合整理.*", "", text)
    return _truncate(_WS_RE.sub(" ", text).strip(), limit)


def _first_external_url(description_html: str | None) -> str | None:
    for raw in _HREF_RE.findall(description_html or ""):
        url = html.unescape(raw).strip()
        if not _is_safe_url(url):
            continue
        host = urlparse(url).netloc.lower()
        if "aihot.news" in host:
            continue
        return url
    return None


def _node_text(node: ET.Element | None) -> str:
    if node is None or node.text is None:
        return ""
    return node.text.strip()


def _parse_pub_date(raw: str) -> datetime | None:
    if not raw:
        return None
    try:
        value = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        return None
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def parse_feed(xml_text: str) -> list[dict[str, Any]]:
    """解析 RSS 2.0，返回已清洗的文章字段列表。"""
    root = ET.fromstring(xml_text)
    channel = root.find("channel")
    if channel is None:
        channel = root
    items: list[dict[str, Any]] = []
    for node in channel.findall("item"):
        title = _node_text(node.find("title"))
        link = _node_text(node.find("link"))
        guid = _node_text(node.find("guid"))
        if not title:
            continue
        external_id = guid or hashlib.sha1((link or title).encode("utf-8")).hexdigest()
        description = _node_text(node.find("description"))
        content = _node_text(node.find(f"{{{CONTENT_NS}}}encoded")) or description
        items.append(
            {
                "external_id": external_id[:128],
                "title": title[:500],
                "summary": _clean_summary(description),
                "content": sanitize_html(content),
                "source_url": link or f"https://aihot.news/items/{external_id}",
                "original_url": _first_external_url(description),
                "cover_image_url": None,
                "category": _node_text(node.find("category"))[:100] or None,
                "author": _node_text(node.find("author"))[:255] or None,
                "published_at": _parse_pub_date(_node_text(node.find("pubDate"))),
            }
        )
    return items


def fetch_feed(url: str | None = None, timeout: float | None = None) -> str:
    response = httpx.get(
        url or settings.news_feed_url,
        timeout=timeout or settings.news_feed_timeout,
        follow_redirects=True,
        headers={
            "User-Agent": "StudyReviewNewsSync/1.0 (+local study workspace)",
            "Accept": "application/rss+xml, application/xml, text/xml",
        },
    )
    response.raise_for_status()
    return response.text


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc).isoformat(timespec="seconds")


def get_state(db: Session) -> NewsSyncState:
    state = db.get(NewsSyncState, 1)
    if state is None:
        state = NewsSyncState(id=1, consecutive_failures=0, last_new_count=0)
        db.add(state)
        db.commit()
        db.refresh(state)
    return state


def state_to_dict(state: NewsSyncState | None) -> dict[str, Any]:
    return {
        "enabled": bool(settings.news_sync_enabled),
        "healthy": bool(state is None or state.consecutive_failures < 3),
        "last_success_at": _iso(state.last_success_at) if state else None,
        "last_attempt_at": _iso(state.last_attempt_at) if state else None,
        "last_error": state.last_error if state else None,
        "consecutive_failures": int(state.consecutive_failures) if state else 0,
        "last_new_count": int(state.last_new_count) if state else 0,
        "next_run_at": _iso(state.next_run_at) if state else None,
        "interval_minutes": int(settings.news_sync_interval_minutes),
        "feed_url": settings.news_feed_url,
    }


def sync_news(db: Session, *, feed_url: str | None = None, timeout: float | None = None) -> dict[str, Any]:
    """执行一次同步：按 external_id 去重，只插入新文章。失败保留既有数据。"""
    if not _SYNC_LOCK.acquire(blocking=False):
        return {"ok": False, "busy": True, "inserted": 0, "skipped": 0, "message": "同步正在进行中"}
    now = _utcnow()
    try:
        xml_text = fetch_feed(feed_url, timeout)
        items = parse_feed(xml_text)
        existing: set[str] = set()
        if items:
            ids = [item["external_id"] for item in items]
            existing = set(
                db.scalars(select(NewsArticle.external_id).where(NewsArticle.external_id.in_(ids))).all()
            )
        inserted = 0
        for item in items:
            if item["external_id"] in existing:
                continue
            db.add(
                NewsArticle(
                    external_id=item["external_id"],
                    title=item["title"],
                    summary=item["summary"],
                    content=item["content"] or None,
                    source_url=item["source_url"],
                    original_url=item["original_url"],
                    cover_image_url=item["cover_image_url"],
                    category=item["category"],
                    author=item["author"],
                    published_at=item["published_at"] or now,
                    fetched_at=now,
                    is_read=False,
                    is_bookmarked=False,
                    created_at=now,
                    updated_at=now,
                )
            )
            inserted += 1
        skipped = len(items) - inserted
        state = get_state(db)
        state.last_success_at = now
        state.last_attempt_at = now
        state.last_error = None
        state.consecutive_failures = 0
        state.last_new_count = inserted
        state.next_run_at = now + timedelta(minutes=max(5, int(settings.news_sync_interval_minutes)))
        db.commit()
        return {
            "ok": True,
            "inserted": inserted,
            "skipped": skipped,
            "total": len(items),
            "fetched_at": _iso(now),
            "message": f"同步完成，新增 {inserted} 条",
        }
    except Exception as exc:  # 单次失败不中断后续调度
        db.rollback()
        message = str(exc)[:300] or exc.__class__.__name__
        try:
            state = get_state(db)
            state.last_attempt_at = now
            state.last_error = message
            state.consecutive_failures = int(state.consecutive_failures or 0) + 1
            state.next_run_at = now + timedelta(minutes=max(5, int(settings.news_sync_interval_minutes)))
            state.last_new_count = 0
            db.commit()
        except Exception:
            db.rollback()
        return {"ok": False, "inserted": 0, "skipped": 0, "message": f"同步失败：{message}"}
    finally:
        _SYNC_LOCK.release()


def article_to_dict(row: NewsArticle, *, with_content: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": row.id,
        "external_id": row.external_id,
        "title": row.title,
        "summary": row.summary,
        "source_url": row.source_url,
        "original_url": row.original_url,
        "cover_image_url": row.cover_image_url,
        "category": row.category,
        "author": row.author,
        "published_at": _iso(row.published_at),
        "fetched_at": _iso(row.fetched_at),
        "is_read": bool(row.is_read),
        "is_bookmarked": bool(row.is_bookmarked),
    }
    if with_content:
        data["content"] = row.content or ""
    return data


def list_articles(
    db: Session,
    *,
    filter_type: str = "all",
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    stmt = select(NewsArticle)
    if filter_type == "unread":
        stmt = stmt.where(NewsArticle.is_read.is_(False))
    elif filter_type == "bookmarked":
        stmt = stmt.where(NewsArticle.is_bookmarked.is_(True))
    if keyword:
        like = f"%{keyword.strip()}%"
        stmt = stmt.where(or_(NewsArticle.title.like(like), NewsArticle.summary.like(like)))
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 100))
    rows = db.scalars(
        stmt.order_by(NewsArticle.published_at.desc(), NewsArticle.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    unread_count = int(
        db.scalar(select(func.count()).select_from(NewsArticle).where(NewsArticle.is_read.is_(False))) or 0
    )
    bookmarked_count = int(
        db.scalar(select(func.count()).select_from(NewsArticle).where(NewsArticle.is_bookmarked.is_(True))) or 0
    )
    return {
        "items": [article_to_dict(row) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "unread_count": unread_count,
        "bookmarked_count": bookmarked_count,
        "sync": state_to_dict(get_state(db)),
    }


def get_article(db: Session, news_id: int, *, with_content: bool = True) -> dict[str, Any] | None:
    row = db.get(NewsArticle, int(news_id))
    if row is None:
        return None
    return article_to_dict(row, with_content=with_content)


def update_article(
    db: Session,
    news_id: int,
    *,
    is_read: bool | None = None,
    is_bookmarked: bool | None = None,
) -> dict[str, Any] | None:
    row = db.get(NewsArticle, int(news_id))
    if row is None:
        return None
    if is_read is not None:
        row.is_read = bool(is_read)
    if is_bookmarked is not None:
        row.is_bookmarked = bool(is_bookmarked)
    row.updated_at = _utcnow()
    db.commit()
    db.refresh(row)
    return article_to_dict(row)


def search_articles(
    db: Session,
    *,
    query: str = "",
    days: int | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    stmt = select(NewsArticle)
    text = (query or "").strip()
    if text:
        like = f"%{text}%"
        stmt = stmt.where(or_(NewsArticle.title.like(like), NewsArticle.summary.like(like)))
    if days and int(days) > 0:
        cutoff = _utcnow() - timedelta(days=int(days))
        stmt = stmt.where(NewsArticle.published_at >= cutoff)
    rows = db.scalars(
        stmt.order_by(NewsArticle.published_at.desc(), NewsArticle.id.desc())
        .limit(max(1, min(int(limit or 10), 30)))
    ).all()
    return [article_to_dict(row) for row in rows]


def get_article_content(db: Session, news_id: int, *, limit: int = 4000) -> dict[str, Any] | None:
    row = db.get(NewsArticle, int(news_id))
    if row is None:
        return None
    data = article_to_dict(row, with_content=False)
    data["content_text"] = _truncate(html_to_text(row.content), max(200, int(limit)))
    return data
