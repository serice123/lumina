"""Wrong-item spaced repetition queue (1 / 3 / 7 days)."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.enums import ReviewStage
from app.models.wrong import WrongItem
from app.services.document_service import utcnow

_STAGE_ORDER = {
    ReviewStage.stage_1.value: ReviewStage.stage_2.value,
    ReviewStage.stage_2.value: ReviewStage.stage_3.value,
    ReviewStage.stage_3.value: ReviewStage.mastered.value,
}


def review_intervals() -> list[int]:
    return list(settings.review_interval_days_list or [1, 3, 7])


def next_stage(stage: str) -> str:
    return _STAGE_ORDER.get(str(stage), ReviewStage.stage_1.value)


def schedule_wrong(db: Session, *, question_id: int, user_id: int = settings.default_user_id, now: datetime | None = None) -> WrongItem:
    current = now or utcnow()
    item = db.scalar(select(WrongItem).where(WrongItem.user_id == user_id, WrongItem.question_id == question_id))
    if item is None:
        item = WrongItem(
            user_id=user_id,
            question_id=question_id,
            wrong_count=1,
            stage=ReviewStage.stage_1.value,
            next_review_at=current + timedelta(days=review_intervals()[0]),
            mastered=False,
            last_wrong_at=current,
            created_at=current,
            updated_at=current,
        )
        db.add(item)
    else:
        item.wrong_count = int(item.wrong_count or 0) + 1
        item.stage = ReviewStage.stage_1.value
        item.next_review_at = current + timedelta(days=review_intervals()[0])
        item.mastered = False
        item.last_wrong_at = current
        item.updated_at = current
    db.commit()
    db.refresh(item)
    return item


def _interval_for_stage(stage: str) -> int:
    intervals = review_intervals()
    if stage == ReviewStage.stage_2.value:
        return intervals[min(1, len(intervals) - 1)]
    if stage == ReviewStage.stage_3.value:
        return intervals[min(2, len(intervals) - 1)]
    if stage == ReviewStage.mastered.value:
        return 0
    return intervals[0]


def record_review_result(
    db: Session,
    *,
    question_id: int,
    is_correct: bool,
    user_id: int = settings.default_user_id,
    now: datetime | None = None,
) -> WrongItem | None:
    current = now or utcnow()
    item = db.scalar(select(WrongItem).where(WrongItem.user_id == user_id, WrongItem.question_id == question_id))
    if item is None:
        if is_correct:
            return None
        return schedule_wrong(db, question_id=question_id, user_id=user_id, now=current)
    if is_correct:
        stage = next_stage(item.stage)
        item.stage = stage
        item.mastered = stage == ReviewStage.mastered.value
        item.next_review_at = current + timedelta(days=_interval_for_stage(stage))
    else:
        item.stage = ReviewStage.stage_1.value
        item.wrong_count = int(item.wrong_count or 0) + 1
        item.next_review_at = current + timedelta(days=review_intervals()[0])
        item.mastered = False
        item.last_wrong_at = current
    item.updated_at = current
    db.commit()
    db.refresh(item)
    return item


def due_review_items(db: Session, *, user_id: int = settings.default_user_id, now: datetime | None = None, limit: int = 100) -> list[WrongItem]:
    current = now or utcnow()
    return list(
        db.scalars(
            select(WrongItem)
            .where(
                WrongItem.user_id == user_id,
                WrongItem.mastered.is_(False),
                WrongItem.next_review_at <= current,
            )
            .order_by(WrongItem.next_review_at.asc())
            .limit(max(1, int(limit)))
        )
    )


def mark_mastered(db: Session, *, wrong_id: int, user_id: int = settings.default_user_id) -> WrongItem | None:
    item = db.scalar(select(WrongItem).where(WrongItem.id == wrong_id, WrongItem.user_id == user_id))
    if item is None:
        return None
    item.mastered = True
    item.stage = ReviewStage.mastered.value
    item.updated_at = utcnow()
    db.commit()
    db.refresh(item)
    return item
