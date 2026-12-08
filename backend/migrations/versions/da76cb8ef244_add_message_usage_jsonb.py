"""add_message_usage_jsonb

Revision ID: da76cb8ef244
Revises: 96879b65a712
Create Date: 2026-12-08 16:01:21.534673

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'da76cb8ef244'
down_revision: Union[str, Sequence[str], None] = '96879b65a712'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    from sqlalchemy import Column
    from sqlalchemy.dialects.postgresql import JSONB

    op.add_column("messages", Column("usage", JSONB(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("messages", "usage")
