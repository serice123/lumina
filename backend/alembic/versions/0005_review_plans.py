"""review plans

Revision ID: 0005_review_plans
Revises: 0004_agent_audit
Create Date: 2026-11-28
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_review_plans"
down_revision: Union[str, None] = "0004_agent_audit"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "review_plans",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column("plan_date", sa.Date(), nullable=False),
        sa.Column("plan_type", sa.String(length=16), nullable=False, server_default="daily"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("generated_by", sa.String(length=16), nullable=False, server_default="system"),
        sa.Column("strategy_key", sa.String(length=32), nullable=False, server_default="balanced"),
        sa.Column("title", sa.String(length=80), nullable=False),
        sa.Column("focus_label", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=False), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=False), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=False), nullable=True),
    )
    op.create_index("ix_review_plans_user_id", "review_plans", ["user_id"], unique=False)
    op.create_index("ix_review_plans_plan_date", "review_plans", ["plan_date"], unique=False)
    op.create_index("ix_review_plans_status", "review_plans", ["status"], unique=False)
    op.create_index("ix_review_plans_user_date", "review_plans", ["user_id", "plan_date"], unique=False)

    op.create_table(
        "review_plan_items",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("plan_id", sa.BigInteger(), sa.ForeignKey("review_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_type", sa.String(length=32), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("knowledge_category", sa.String(length=64), nullable=True),
        sa.Column("estimated_minutes", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("doc_id", sa.BigInteger(), nullable=True),
        sa.Column("extra", sa.Text(), nullable=True),
    )
    op.create_index("ix_review_plan_items_plan_id", "review_plan_items", ["plan_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_review_plan_items_plan_id", table_name="review_plan_items")
    op.drop_table("review_plan_items")
    op.drop_index("ix_review_plans_user_date", table_name="review_plans")
    op.drop_index("ix_review_plans_status", table_name="review_plans")
    op.drop_index("ix_review_plans_plan_date", table_name="review_plans")
    op.drop_index("ix_review_plans_user_id", table_name="review_plans")
    op.drop_table("review_plans")
