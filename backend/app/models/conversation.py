from datetime import datetime

from sqlalchemy import BigInteger, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import UserMixin


class Conversation(UserMixin, Base):
    __tablename__ = "conversations"

    thread_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="新对话")
    last_message_preview: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(3), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(3), nullable=False)


class UserMemory(UserMixin, Base):
    """跨会话长期记忆（显式工具写入）。"""

    __tablename__ = "user_memories"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    memory_key: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(3), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(3), nullable=False)
