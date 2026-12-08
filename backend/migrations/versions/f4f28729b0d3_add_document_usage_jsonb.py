"""add_document_usage_jsonb

Revision ID: f4f28729b0d3
Revises: da76cb8ef244
Create Date: 2026-12-08 16:55:35.998542

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f4f28729b0d3'
down_revision: Union[str, Sequence[str], None] = 'da76cb8ef244'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    from sqlalchemy import Column
    from sqlalchemy.dialects.postgresql import JSONB

    op.add_column("documents", Column("usage", JSONB(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("documents", "usage")
