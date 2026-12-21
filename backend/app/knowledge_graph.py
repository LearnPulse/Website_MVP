"""Each user's concept graph: saved in Postgres, walked with NetworkX."""

import uuid

import networkx as nx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge import Concept, ConceptEdge, DocumentChunk


async def save_document(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    source_id: str,
    doc_name: str,
    chunks: list[dict],
    concepts: list[dict],
    relationships: list[dict],
) -> None:
    """Save one upload's text, concepts and links together, or none of it."""
    session.add_all(
        DocumentChunk(
            id=c["id"], user_id=user_id, source_id=source_id,
            doc_name=doc_name, page=c["page"], text=c["text"],
        )
        for c in chunks
    )
    session.add_all(
        Concept(
            id=c["id"], user_id=user_id, source_id=source_id,
            name=c["name"], description=c["description"], chunk_ids=c["chunk_ids"],
        )
        for c in concepts
    )
    await session.flush()
    session.add_all(
        ConceptEdge(from_id=r["from"], to_id=r["to"], type=r["type"])
        for r in relationships
    )
    await session.commit()


async def load_user_graph(session: AsyncSession, user_id: uuid.UUID) -> nx.DiGraph:
    graph = nx.DiGraph()
    concepts = await session.execute(select(Concept).where(Concept.user_id == user_id))
    for c in concepts.scalars():
        graph.add_node(
            c.id, name=c.name, description=c.description,
            chunk_ids=c.chunk_ids, source_id=c.source_id,
        )
    edges = await session.execute(
        select(ConceptEdge)
        .join(Concept, Concept.id == ConceptEdge.from_id)
        .where(Concept.user_id == user_id)
    )
    for e in edges.scalars():
        graph.add_edge(e.from_id, e.to_id, type=e.type)
    return graph


async def get_concept_with_context(
    session: AsyncSession, user_id: uuid.UUID, concept_id: str
) -> tuple[dict, str] | None:
    """The concept and its source text, or None if this user doesn't own it."""
    concept = await session.get(Concept, concept_id)
    if concept is None or concept.user_id != user_id:
        return None
    rows = await session.execute(
        select(DocumentChunk.id, DocumentChunk.text).where(
            DocumentChunk.id.in_(concept.chunk_ids), DocumentChunk.user_id == user_id
        )
    )
    text_by_id = dict(rows.tuples().all())
    context = "\n\n".join(text_by_id[i] for i in concept.chunk_ids if i in text_by_id)
    return {"id": concept.id, "name": concept.name, "description": concept.description}, context


def get_all_concepts(graph: nx.DiGraph) -> list[dict]:
    return [{"id": node_id, **attrs} for node_id, attrs in graph.nodes(data=True)]


def get_ordered_concepts(graph: nx.DiGraph) -> list[str]:
    """Prerequisites first. Other link types don't affect the order."""
    order = nx.DiGraph()
    order.add_nodes_from(graph.nodes)
    order.add_edges_from(
        (a, b) for a, b, d in graph.edges(data=True) if d["type"] == "prerequisite"
    )
    return list(nx.topological_sort(order))
