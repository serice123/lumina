"""AI 新闻镜像表：保存从源站 RSS 同步的文章与同步状态。"""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import DatetimeMixin

# SQLite 仅 INTEGER PRIMARY KEY 支持自增；测试用 sqlite，线上仍是 MySQL BIGINT
_ID_TYPE = BigInteger().with_variant(Integer, "sqlite")


class NewsArticle(DatetimeMixin, Base):
    __tablename__ = "news_articles"

    id: Mapped[int] = mapped_column(_ID_TYPE, primary_key=True, autoincrement=True)
    # 源站文章唯一标识（RSS guid），用于同步去重
    external_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 已做白名单清洗的 HTML 正文（仅允许基础排版标签）
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 站内页面链接（aihot.news/items/...）
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    # 原文链接（阅读原文指向的外部站点）
    original_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    cover_image_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    category: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    author: Mapped[str | None] = mapped_column(String(255), nullable=True)
    published_at: Mapped[datetime] = mapped_column(DateTime(3), nullable=False, index=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(3), nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    is_bookmarked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")


class NewsSyncState(Base):
    """单行同步状态（id=1），供前端展示最后同步时间与失败次数。"""

    __tablename__ = "news_sync_state"

    id: Mapped[int] = mapped_column(_ID_TYPE, primary_key=True, autoincrement=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(3), nullable=True)
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(3), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    last_new_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(3), nullable=True)
