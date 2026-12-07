"""add_document_chunks_tsv_gin_index

Revision ID: f19bc64529c5
Revises: 2382c73b3016
Create Date: 2026-12-07 19:58:15.820847

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f19bc64529c5'
down_revision: Union[str, Sequence[str], None] = '2382c73b3016'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("CREATE INDEX IF NOT EXISTS ix_document_chunks_content_tsv ON document_chunks USING gin (to_tsvector('english', content))")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP INDEX IF EXISTS ix_document_chunks_content_tsv")
