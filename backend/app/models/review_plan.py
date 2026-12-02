from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import UserMixin


class ReviewPlan(UserMixin, Base):
    __tablename__ = "review_plans"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    plan_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    plan_type: Mapped[str] = mapped_column(String(16), nullable=False, default="daily", server_default="daily")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", server_default="pending", index=True)
    generated_by: Mapped[str] = mapped_column(String(16), nullable=False, default="system", server_default="system")
    strategy_key: Mapped[str] = mapped_column(String(32), nullable=False, default="balanced")
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    focus_label: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(3), nullable=False)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(3), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(3), nullable=True)


class ReviewPlanItem(Base):
    __tablename__ = "review_plan_items"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("review_plans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    item_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    knowledge_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    estimated_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=2, server_default="2")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", server_default="pending")
    doc_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    extra: Mapped[str | None] = mapped_column(Text, nullable=True)
