"""会话元信息 CRUD（MySQL conversations）。"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.conversation import Conversation, UserMemory
from app.core.config import settings


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _row_to_dict(row: Conversation) -> dict[str, Any]:
    return {
        "thread_id": row.thread_id,
        "title": row.title,
        "last_message_preview": row.last_message_preview,
        "created_at": row.created_at.isoformat(timespec="seconds") if row.created_at else None,
        "updated_at": row.updated_at.isoformat(timespec="seconds") if row.updated_at else None,
    }


def list_conversations(*, user_id: int = settings.default_user_id) -> list[dict[str, Any]]:
    db = SessionLocal()
    try:
        rows = db.scalars(
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.updated_at.desc())
        ).all()
        return [_row_to_dict(row) for row in rows]
    finally:
        db.close()


def create_conversation(*, user_id: int = settings.default_user_id, title: str = "新对话") -> dict[str, Any]:
    db = SessionLocal()
    try:
        now = _utcnow()
        row = Conversation(
            thread_id=str(uuid.uuid4()),
            user_id=user_id,
            title=(title or "新对话").strip()[:200] or "新对话",
            last_message_preview=None,
            created_at=now,
            updated_at=now,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return _row_to_dict(row)
    finally:
        db.close()


def get_conversation(thread_id: str, *, user_id: int = settings.default_user_id) -> dict[str, Any] | None:
    db = SessionLocal()
    try:
        row = db.get(Conversation, thread_id)
        if row is None or int(row.user_id) != int(user_id):
            return None
        return _row_to_dict(row)
    finally:
        db.close()


def rename_conversation(thread_id: str, title: str, *, user_id: int = settings.default_user_id) -> dict[str, Any] | None:
    db = SessionLocal()
    try:
        row = db.get(Conversation, thread_id)
        if row is None or int(row.user_id) != int(user_id):
            return None
        row.title = (title or "").strip()[:200] or row.title
        row.updated_at = _utcnow()
        db.commit()
        db.refresh(row)
        return _row_to_dict(row)
    finally:
        db.close()


def touch_conversation(
    thread_id: str,
    *,
    preview: str | None = None,
    title: str | None = None,
    user_id: int = settings.default_user_id,
) -> dict[str, Any] | None:
    db = SessionLocal()
    try:
        row = db.get(Conversation, thread_id)
        if row is None or int(row.user_id) != int(user_id):
            return None
        if preview is not None:
            row.last_message_preview = str(preview).strip()[:500] or None
        if title and row.title in {"新对话", "New chat", ""}:
            row.title = title.strip()[:200]
        row.updated_at = _utcnow()
        db.commit()
        db.refresh(row)
        return _row_to_dict(row)
    finally:
        db.close()


def delete_conversation(thread_id: str, *, user_id: int = settings.default_user_id) -> bool:
    db = SessionLocal()
    try:
        row = db.get(Conversation, thread_id)
        if row is None or int(row.user_id) != int(user_id):
            return False
        db.delete(row)
        db.commit()
        return True
    finally:
        db.close()


def save_memory(*, memory_key: str, content: str, user_id: int = settings.default_user_id) -> dict[str, Any]:
    db = SessionLocal()
    try:
        now = _utcnow()
        key = (memory_key or "note").strip()[:120] or "note"
        text = (content or "").strip()
        existing = db.scalars(
            select(UserMemory).where(
                UserMemory.user_id == user_id,
                UserMemory.memory_key == key,
            )
        ).first()
        if existing:
            existing.content = text
            existing.updated_at = now
            row = existing
        else:
            row = UserMemory(
                user_id=user_id,
                memory_key=key,
                content=text,
                created_at=now,
                updated_at=now,
            )
            db.add(row)
        db.commit()
        db.refresh(row)
        return {"id": row.id, "memory_key": row.memory_key, "content": row.content}
    finally:
        db.close()


def search_memories(*, query: str = "", user_id: int = settings.default_user_id, limit: int = 10) -> list[dict[str, Any]]:
    db = SessionLocal()
    try:
        rows = db.scalars(
            select(UserMemory)
            .where(UserMemory.user_id == user_id)
            .order_by(UserMemory.updated_at.desc())
            .limit(100)
        ).all()
        needle = (query or "").strip().casefold()
        items = []
        for row in rows:
            blob = f"{row.memory_key}\n{row.content}".casefold()
            if needle and needle not in blob:
                continue
            items.append(
                {
                    "id": row.id,
                    "memory_key": row.memory_key,
                    "content": row.content,
                    "updated_at": row.updated_at.isoformat(timespec="seconds") if row.updated_at else None,
                }
            )
            if len(items) >= max(1, limit):
                break
        return items
    finally:
        db.close()
