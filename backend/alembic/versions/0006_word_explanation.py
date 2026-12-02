"""word explanation

Revision ID: 0006_word_explanation
Revises: 0005_review_plans
Create Date: 2026-11-30
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006_word_explanation"
down_revision: Union[str, None] = "0005_review_plans"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("words", sa.Column("explanation", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("words", "explanation")
