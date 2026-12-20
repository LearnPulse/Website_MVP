"""A user's uploaded text and the concept graph extracted from it.

These live in Postgres rather than on the container's disk: Cloud Run wipes
local files on every redeploy and doesn't share them between instances.
"""

import uuid

from sqlalchemy import ForeignKey, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    source_id: Mapped[str] = mapped_column(Text, index=True)
    doc_name: Mapped[str] = mapped_column(Text)
    page: Mapped[int | None] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)


class Concept(Base):
    __tablename__ = "concepts"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    source_id: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    chunk_ids: Mapped[list] = mapped_column(JSONB)


class ConceptEdge(Base):
    __tablename__ = "concept_edges"

    from_id: Mapped[str] = mapped_column(
        Text, ForeignKey("concepts.id", ondelete="CASCADE"), primary_key=True
    )
    to_id: Mapped[str] = mapped_column(
        Text, ForeignKey("concepts.id", ondelete="CASCADE"), primary_key=True
    )
    type: Mapped[str] = mapped_column(Text)
