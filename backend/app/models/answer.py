from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Index,
    Integer,
    JSON,
    Text,
    false as sa_false,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import UserMixin


class AnswerRecord(UserMixin, Base):
    __tablename__ = "answer_records"
    __table_args__ = (
        Index(
            "idx_user_question_time",
            "user_id",
            "question_id",
            "answered_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    question_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    user_answer: Mapped[str] = mapped_column(Text, nullable=False)
    voice_input: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa_false(),
    )
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    feedback_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    answered_at: Mapped[datetime] = mapped_column(
        DateTime(3),
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(3), nullable=False)
