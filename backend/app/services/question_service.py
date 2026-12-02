"""Question CRUD and generation persistence helpers."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import GenerationStatus
from app.models.question import Question
from app.services.document_service import update_generation_status, utcnow
from app.core.config import settings
def create_question(
    db: Session,
    *,
    doc_id: int,
    chunk_id: int,
    question_type: str,
    stem: str,
    answer: str,
    options: list[dict[str, Any]] | None = None,
    analysis: str | None = None,
    source_ref: dict[str, Any] | None = None,
    difficulty: int | None = None,
    knowledge_category: str | None = None,
    user_id: int = settings.default_user_id,
) -> Question:
    now = utcnow()
    source = dict(source_ref or {})
    source.pop("category", None)
    row = Question(
        user_id=user_id,
        doc_id=int(doc_id),
        chunk_id=int(chunk_id),
        type=str(question_type),
        stem=stem,
        options_json=options,
        answer=answer,
        analysis=analysis,
        source_ref_json=source,
        difficulty=difficulty,
        knowledge_category=knowledge_category,
        mastered=False,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_questions(
    db: Session,
    *,
    doc_id: int | None = None,
    question_type: str | None = None,
    user_id: int = settings.default_user_id,
    limit: int = 100,
) -> list[Question]:
    statement = select(Question).where(Question.user_id == user_id, Question.is_active.is_(True))
    if doc_id is not None:
        statement = statement.where(Question.doc_id == int(doc_id))
    if question_type:
        statement = statement.where(Question.type == str(question_type))
    return list(db.scalars(statement.order_by(Question.id.asc()).limit(max(1, int(limit)))))


def update_question(db: Session, question_id: int, *, user_id: int = settings.default_user_id, **fields: Any) -> Question | None:
    row = db.scalar(select(Question).where(Question.id == question_id, Question.user_id == user_id))
    if row is None:
        return None
    for key, value in fields.items():
        if hasattr(row, key) and value is not None:
            setattr(row, key, value)
    row.updated_at = utcnow()
    db.commit()
    db.refresh(row)
    return row


def soft_delete_question(db: Session, question_id: int, *, user_id: int = settings.default_user_id) -> bool:
    row = update_question(db, question_id, user_id=user_id, is_active=False)
    return row is not None


def replace_document_questions(
    db: Session,
    document_id: int,
    rows: list[dict[str, Any]],
    *,
    user_id: int = settings.default_user_id,
) -> int:
    """Idempotent regeneration: drop old active questions before writing new ones."""
    from app.models.answer import AnswerRecord
    from app.models.wrong import WrongItem

    existing = list_questions(db, doc_id=document_id, user_id=user_id, limit=100000)
    old_ids = [int(row.id) for row in existing]
    for row in existing:
        row.is_active = False
        row.updated_at = utcnow()
    if old_ids:
        db.query(WrongItem).filter(WrongItem.question_id.in_(old_ids)).delete(synchronize_session=False)
        db.query(AnswerRecord).filter(AnswerRecord.question_id.in_(old_ids)).delete(synchronize_session=False)
    created = 0
    now = utcnow()
    for item in rows:
        stem = str(item.get("stem") or "")
        answer = str(item.get("answer") or "")
        source = dict(item.get("source_ref") or {})
        source.pop("category", None)
        db.add(
            Question(
                user_id=user_id,
                doc_id=int(document_id),
                chunk_id=int(item.get("chunk_id") or 0),
                type=str(item.get("type") or "qa"),
                stem=stem,
                options_json=item.get("options"),
                answer=answer,
                analysis=item.get("analysis"),
                source_ref_json=source,
                difficulty=item.get("difficulty"),
                knowledge_category=None,
                mastered=False,
                is_active=True,
                created_at=now,
                updated_at=now,
            )
        )
        created += 1
    db.commit()
    return created


def mark_generation(db: Session, document_id: int, status: GenerationStatus | str, *, error_message: str | None = None, user_id: int = settings.default_user_id) -> None:
    update_generation_status(db, document_id, status, error_message=error_message, user_id=user_id)
