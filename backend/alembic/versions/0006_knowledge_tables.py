"""store chunks and the concept graph in Postgres

Revision ID: 0006_knowledge_tables
Revises: 0005_add_source_ids_to_goals
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0006_knowledge_tables"
down_revision = "0005_add_source_ids_to_goals"
branch_labels = None
depends_on = None


def _user_id() -> sa.Column:
    return sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "document_chunks",
        sa.Column("id", sa.Text(), primary_key=True),
        _user_id(),
        sa.Column("source_id", sa.Text(), nullable=False),
        sa.Column("doc_name", sa.Text(), nullable=False),
        sa.Column("page", sa.Integer()),
        sa.Column("text", sa.Text(), nullable=False),
    )
    op.create_index("ix_document_chunks_user_id", "document_chunks", ["user_id"])
    op.create_index("ix_document_chunks_source_id", "document_chunks", ["source_id"])
    op.create_table(
        "concepts",
        sa.Column("id", sa.Text(), primary_key=True),
        _user_id(),
        sa.Column("source_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("chunk_ids", JSONB(), nullable=False),
    )
    op.create_index("ix_concepts_user_id", "concepts", ["user_id"])
    op.create_table(
        "concept_edges",
        sa.Column("from_id", sa.Text(), sa.ForeignKey("concepts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("to_id", sa.Text(), sa.ForeignKey("concepts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("type", sa.Text(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("concept_edges")
    op.drop_table("concepts")
    op.drop_table("document_chunks")
