from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import DatetimeMixin, UserMixin


class Document(UserMixin, DatetimeMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (
        Index(
            "idx_user_status",
            "user_id",
            "parse_status",
            "generation_status",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(500), nullable=False)
    format: Mapped[str] = mapped_column(String(16), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(3), nullable=False)
    study_time: Mapped[datetime | None] = mapped_column(DateTime(3), nullable=True, index=True)
    parse_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    generation_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    chunk_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    # qa_extract | llm | None — how the latest question set was produced
    generation_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
