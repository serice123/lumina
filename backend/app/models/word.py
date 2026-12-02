from sqlalchemy import BigInteger, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import DatetimeMixin, UserMixin


class Word(UserMixin, DatetimeMixin, Base):
    __tablename__ = "words"
    __table_args__ = (
        UniqueConstraint("user_id", "word", name="uk_user_word"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    doc_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    word: Mapped[str] = mapped_column(String(255), nullable=False)
    phonetic: Mapped[str | None] = mapped_column(String(255), nullable=True)
    meaning: Mapped[str | None] = mapped_column(String(500), nullable=True)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    audio_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
