"""Document upload, parsing dispatch and status helpers."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.document import Document
from app.models.enums import GenerationStatus, ParseStatus

logger = logging.getLogger(__name__)

TEXT_SUFFIXES = {"md", "markdown", "txt"}
MEDIA_SUFFIXES = {"png", "jpg", "jpeg", "mp4", "mov"}
ALLOWED_SUFFIXES = TEXT_SUFFIXES | {"pdf", "docx"} | MEDIA_SUFFIXES


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def normalize_suffix(filename: str) -> str:
    return Path(filename).suffix.lstrip(".").lower()


def validate_upload(filename: str, size_bytes: int) -> None:
    suffix = normalize_suffix(filename)
    if suffix not in ALLOWED_SUFFIXES:
        raise ValueError("unsupported file format: " + suffix)
    if size_bytes < 0 or size_bytes > settings.max_upload_mb * 1024 * 1024:
        raise ValueError("file size out of allowed range")


def build_stored_filename(document_id: int | None, filename: str) -> str:
    safe_suffix = normalize_suffix(filename)
    digest = hashlib.sha256(filename.encode("utf-8")).hexdigest()[:12]
    prefix = document_id if document_id is not None else "tmp"
    return str(prefix) + "_" + digest + "." + safe_suffix


def register_upload(
    db: Session,
    *,
    filename: str,
    size_bytes: int,
    stored_path: str,
    user_id: int = settings.default_user_id,
) -> Document:
    """Persist a newly uploaded document with the uploaded status."""
    validate_upload(filename, size_bytes)
    now = utcnow()
    document = Document(
        user_id=user_id,
        filename=filename,
        stored_path=stored_path,
        format=normalize_suffix(filename),
        size_bytes=int(size_bytes),
        uploaded_at=now,
        parse_status=ParseStatus.uploaded.value,
        generation_status=GenerationStatus.idle.value,
        chunk_count=0,
        error_message=None,
        created_at=now,
        updated_at=now,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


def get_document(db: Session, document_id: int, user_id: int = settings.default_user_id) -> Document | None:
    return db.scalar(
        select(Document).where(Document.id == document_id, Document.user_id == user_id)
    )


def update_parse_status(
    db: Session,
    document_id: int,
    status: ParseStatus | str,
    *,
    error_message: str | None = None,
    chunk_count: int | None = None,
    user_id: int = settings.default_user_id,
) -> Document | None:
    document = get_document(db, document_id, user_id)
    if document is None:
        return None
    document.parse_status = getattr(status, "value", str(status))
    document.error_message = error_message
    if chunk_count is not None:
        document.chunk_count = int(chunk_count)
    document.updated_at = utcnow()
    db.commit()
    db.refresh(document)
    return document


def update_generation_status(
    db: Session,
    document_id: int,
    status: GenerationStatus | str,
    *,
    error_message: str | None = None,
    generation_mode: str | None = None,
    user_id: int = settings.default_user_id,
) -> Document | None:
    document = get_document(db, document_id, user_id)
    if document is None:
        return None
    document.generation_status = getattr(status, "value", str(status))
    if error_message is not None:
        document.error_message = error_message
    if generation_mode is not None:
        try:
            document.generation_mode = str(generation_mode)
        except Exception:
            logger.warning("failed to set generation_mode for document %s", document_id, exc_info=True)
    document.updated_at = utcnow()
    db.commit()
    db.refresh(document)
    return document


def dispatch_parse(document_id: int) -> dict:
    """Queue the parse task without importing the task module at import time."""
    from app.tasks.document_tasks import process_document

    result = process_document.delay(int(document_id))
    return {"document_id": int(document_id), "task_id": getattr(result, "id", None)}


def dispatch_generation(document_id: int, question_type: str = "all", regenerate: bool = False) -> dict:
    """Queue question generation without creating an import cycle."""
    from app.tasks.question_tasks import generate_questions

    result = generate_questions.delay(int(document_id), question_type, regenerate)
    return {
        "document_id": int(document_id),
        "question_type": question_type,
        "task_id": getattr(result, "id", None),
        "regenerate": bool(regenerate),
    }
