"""agent audit logs

Revision ID: 0004_agent_audit
Revises: 0003_agent
Create Date: 2026-11-28
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_agent_audit"
down_revision: Union[str, None] = "0003_agent"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agent_audit_logs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column("action_id", sa.String(length=36), nullable=False),
        sa.Column("action_type", sa.String(length=64), nullable=False),
        sa.Column("target", sa.String(length=255), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=True),
        sa.Column("result", sa.String(length=32), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("thread_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=False), nullable=False),
    )
    op.create_index("ix_agent_audit_logs_user_id", "agent_audit_logs", ["user_id"], unique=False)
    op.create_index("ix_agent_audit_logs_action_id", "agent_audit_logs", ["action_id"], unique=False)
    op.create_index("ix_agent_audit_logs_action_type", "agent_audit_logs", ["action_type"], unique=False)
    op.create_index("ix_agent_audit_logs_thread_id", "agent_audit_logs", ["thread_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_agent_audit_logs_thread_id", table_name="agent_audit_logs")
    op.drop_index("ix_agent_audit_logs_action_type", table_name="agent_audit_logs")
    op.drop_index("ix_agent_audit_logs_action_id", table_name="agent_audit_logs")
    op.drop_index("ix_agent_audit_logs_user_id", table_name="agent_audit_logs")
    op.drop_table("agent_audit_logs")
