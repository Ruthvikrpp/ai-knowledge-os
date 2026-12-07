"""add document status pending enum value

Revision ID: 96879b65a712
Revises: f19bc64529c5
Create Date: 2026-12-07

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "96879b65a712"
down_revision: Union[str, Sequence[str], None] = "f19bc64529c5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("ALTER TYPE document_status ADD VALUE IF NOT EXISTS 'pending'")


def downgrade() -> None:
    """Downgrade schema."""
    # PostgreSQL does not support removing a single enum value; keep as no-op.
    pass
