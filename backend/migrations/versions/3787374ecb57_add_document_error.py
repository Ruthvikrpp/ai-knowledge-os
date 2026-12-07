"""add document error

Revision ID: 3787374ecb57
Revises: 9d5fc14f3a24
Create Date: 2026-12-07

"""
from alembic import op
import sqlalchemy as sa

revision = "3787374ecb57"
down_revision = "9d5fc14f3a24"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("error", sa.String(length=1024), nullable=True))


def downgrade() -> None:
    op.drop_column("documents", "error")
