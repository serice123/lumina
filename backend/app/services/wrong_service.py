"""Wrong-item service; delegates stage transitions to review_service."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.services import review_service
from app.core.config import settings


def add_wrong(db: Session, *, question_id: int, user_id: int = settings.default_user_id):
    return review_service.schedule_wrong(db, question_id=question_id, user_id=user_id)


def apply_review_result(db: Session, *, question_id: int, is_correct: bool, user_id: int = settings.default_user_id):
    return review_service.record_review_result(
        db, question_id=question_id, is_correct=is_correct, user_id=user_id
    )


def review_queue(db: Session, *, user_id: int = settings.default_user_id, limit: int = 100):
    return review_service.due_review_items(db, user_id=user_id, limit=limit)


def master_wrong(db: Session, *, wrong_id: int, user_id: int = settings.default_user_id):
    return review_service.mark_mastered(db, wrong_id=wrong_id, user_id=user_id)
