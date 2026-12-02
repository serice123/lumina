"""Accuracy and weak-point aggregation over answer records."""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import Integer, func, select
from sqlalchemy.orm import Session

from app.models.answer import AnswerRecord
from app.models.question import Question
from app.schemas.stats import AccuracyGroup, AccuracyOut, WeakPoint, WeakPointsOut
from app.core.config import settings


def accuracy_by_group(
    db: Session,
    *,
    group_by: str = "doc",
    doc_id: int | None = None,
    user_id: int = settings.default_user_id,
) -> AccuracyOut:
    statement = (
        select(
            Question.doc_id,
            Question.type,
            func.count(AnswerRecord.id).label("total"),
            func.sum(func.cast(AnswerRecord.is_correct, Integer)).label("correct"),
        )
        .join(Question, Question.id == AnswerRecord.question_id)
        .where(AnswerRecord.user_id == user_id)
        .group_by(Question.doc_id, Question.type)
    )
    if doc_id is not None:
        statement = statement.where(Question.doc_id == int(doc_id))
    buckets: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for row in db.execute(statement):
        key = (
            "doc:" + str(row.doc_id)
            if group_by == "doc"
            else ("type:" + str(row.type) if group_by == "type" else str(row.doc_id))
        )
        buckets[key][0] += int(row.total or 0)
        buckets[key][1] += int(row.correct or 0)
    groups = [
        AccuracyGroup(
            key=key,
            total=values[0],
            correct=values[1],
            accuracy=round(values[1] / values[0], 4) if values[0] else 0.0,
        )
        for key, values in sorted(buckets.items())
    ]
    return AccuracyOut(groups=groups)


def weak_points(db: Session, *, top_n: int = 10, user_id: int = settings.default_user_id) -> WeakPointsOut:
    statement = (
        select(
            Question.stem,
            func.count(AnswerRecord.id).label("total"),
            func.sum(func.cast(AnswerRecord.is_correct, Integer)).label("correct"),
        )
        .join(Question, Question.id == AnswerRecord.question_id)
        .where(AnswerRecord.user_id == user_id)
        .group_by(Question.id, Question.stem)
        .order_by(func.count(AnswerRecord.id).desc())
        .limit(max(1, int(top_n)))
    )
    points = []
    for row in db.execute(statement):
        total = int(row.total or 0)
        correct = int(row.correct or 0)
        points.append(
            WeakPoint(
                key="question:" + str(row.stem)[:60],
                name=str(row.stem)[:120],
                total=total,
                wrong_count=total - correct,
                accuracy=round(correct / total, 4) if total else None,
            )
        )
    return WeakPointsOut(points=points)
