"""
Revision ID: ${revision}
Revises: ${down_revision or None}
Create Date: ${create_date}
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = ${revision!r}
down_revision: Union[str, None] = ${down_revision!r}
branch_labels: Union[str, Sequence[str], None] = ${branch_labels!r}
depends_on: Union[str, Sequence[str], None] = ${depends_on!r}


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
