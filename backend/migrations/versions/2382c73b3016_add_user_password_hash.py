"""add user password hash

Revision ID: 2382c73b3016
Revises: 8bd5593f73d1
Create Date: 2026-12-07

"""
from alembic import op
import sqlalchemy as sa

revision = "2382c73b3016"
down_revision = "8bd5593f73d1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_hash", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "password_hash")
