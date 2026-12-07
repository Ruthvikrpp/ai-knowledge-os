"""embedding vector(1536)

Revision ID: 9d5fc14f3a24
Revises: c25b281c2c77
Create Date: 2026-12-07

"""
from alembic import op

revision = "9d5fc14f3a24"
down_revision = "c25b281c2c77"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE document_chunks ALTER COLUMN embedding TYPE vector(1536)")


def downgrade() -> None:
    op.execute("ALTER TABLE document_chunks ALTER COLUMN embedding TYPE vector")
