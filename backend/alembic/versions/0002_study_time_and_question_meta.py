"""add study_time and question knowledge meta

Revision ID: 0002_study_meta
Revises: 0001_initial
Create Date: 2026-11-27
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_study_meta"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("study_time", sa.DateTime(3), nullable=True))
    op.create_index("ix_documents_study_time", "documents", ["study_time"], unique=False)

    op.add_column(
        "questions",
        sa.Column("knowledge_category", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "questions",
        sa.Column("mastered", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_questions_knowledge_category", "questions", ["knowledge_category"], unique=False)
    op.create_index("ix_questions_mastered", "questions", ["mastered"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_questions_mastered", table_name="questions")
    op.drop_index("ix_questions_knowledge_category", table_name="questions")
    op.drop_column("questions", "mastered")
    op.drop_column("questions", "knowledge_category")
    op.drop_index("ix_documents_study_time", table_name="documents")
    op.drop_column("documents", "study_time")
