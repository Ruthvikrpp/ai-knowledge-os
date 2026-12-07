"""add citations and hnsw index

Revision ID: 8bd5593f73d1
Revises: 3787374ecb57
Create Date: 2026-12-07

"""
from alembic import op
import sqlalchemy as sa

revision = "8bd5593f73d1"
down_revision = "3787374ecb57"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("citations", sa.dialects.postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.create_index(
        "ix_document_chunks_embedding_hnsw",
        "document_chunks",
        ["embedding"],
        unique=False,
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_document_chunks_embedding_hnsw", table_name="document_chunks")
    op.drop_column("messages", "citations")
