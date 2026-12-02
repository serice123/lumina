from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Index,
    Integer,
    JSON,
    SmallInteger,
    String,
    Text,
    false as sa_false,
    true as sa_true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import DatetimeMixin, UserMixin


class Question(UserMixin, DatetimeMixin, Base):
    __tablename__ = "questions"
    __table_args__ = (
        Index(
            "idx_user_doc_type",
            "user_id",
            "doc_id",
            "type",
            "is_active",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    doc_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    chunk_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    stem: Mapped[str] = mapped_column(Text, nullable=False)
    options_json: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    analysis: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_ref_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    difficulty: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa_true(),
    )
    knowledge_category: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    mastered: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa_false(),
        index=True,
    )
