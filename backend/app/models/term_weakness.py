from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import UserMixin


class TermWeakness(UserMixin, Base):
    __tablename__ = "term_weakness"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    term_name: Mapped[str] = mapped_column(String(255), nullable=False)
    doc_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    question_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    total_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    wrong_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(3), nullable=False)
