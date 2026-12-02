from sqlalchemy import BigInteger, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import DatetimeMixin, UserMixin


class Term(UserMixin, DatetimeMixin, Base):
    __tablename__ = "terms"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uk_user_term"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    doc_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    definition: Mapped[str] = mapped_column(Text, nullable=False)
    source_ref_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
