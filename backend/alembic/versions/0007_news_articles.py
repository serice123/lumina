"""news articles

Revision ID: 0007_news_articles
Revises: 0006_word_explanation
Create Date: 2026-11-30
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007_news_articles"
down_revision: Union[str, None] = "0006_word_explanation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "news_articles",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("external_id", sa.String(length=128), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("source_url", sa.String(length=1000), nullable=False),
        sa.Column("original_url", sa.String(length=1000), nullable=True),
        sa.Column("cover_image_url", sa.String(length=1000), nullable=True),
        sa.Column("category", sa.String(length=100), nullable=True),
        sa.Column("author", sa.String(length=255), nullable=True),
        sa.Column("published_at", sa.DateTime(3), nullable=False),
        sa.Column("fetched_at", sa.DateTime(3), nullable=False),
        sa.Column("is_read", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("is_bookmarked", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(3), nullable=False),
        sa.Column("updated_at", sa.DateTime(3), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("external_id", name="uk_news_external_id"),
    )
    op.create_index("ix_news_articles_external_id", "news_articles", ["external_id"])
    op.create_index("ix_news_articles_published_at", "news_articles", ["published_at"])
    op.create_index("ix_news_articles_category", "news_articles", ["category"])

    op.create_table(
        "news_sync_state",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("last_success_at", sa.DateTime(3), nullable=True),
        sa.Column("last_attempt_at", sa.DateTime(3), nullable=True),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column("consecutive_failures", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_new_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("next_run_at", sa.DateTime(3), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("news_sync_state")
    op.drop_index("ix_news_articles_category", table_name="news_articles")
    op.drop_index("ix_news_articles_published_at", table_name="news_articles")
    op.drop_index("ix_news_articles_external_id", table_name="news_articles")
    op.drop_table("news_articles")
