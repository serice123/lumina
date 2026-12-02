from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Index,
    Integer,
    String,
    UniqueConstraint,
    false as sa_false,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import DatetimeMixin, UserMixin


class WrongItem(UserMixin, DatetimeMixin, Base):
    __tablename__ = "wrong_items"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "question_id",
            name="uk_user_question",
        ),
        Index("idx_next_review", "user_id", "next_review_at", "mastered"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    question_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    wrong_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )
    stage: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="stage_1",
        server_default="stage_1",
    )
    next_review_at: Mapped[datetime] = mapped_column(
        DateTime(3),
        nullable=False,
        index=True,
    )
    mastered: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa_false(),
    )
    last_wrong_at: Mapped[datetime] = mapped_column(DateTime(3), nullable=False)
