"""Turn a document's chunks into concepts and the links between them."""

import logging
import uuid

import networkx as nx

from app.services.llm_service import groq_json

logger = logging.getLogger(__name__)

MAX_CHUNKS = 30  # what fits comfortably in one prompt

EXTRACTION_PROMPT = """\
Given the following text chunks from an uploaded document, extract the key concepts
and relationships. Return ONLY valid JSON with no markdown, no code fences:

{{
  "concepts": [
    {{
      "id": "<uuid>",
      "name": "<concept name>",
      "description": "<1-2 sentence explanation>",
      "chunk_ids": ["<chunk_id>"]
    }}
  ],
  "relationships": [
    {{
      "from": "<concept_id>",
      "to": "<concept_id>",
      "type": "prerequisite | related | part_of | example_of"
    }}
  ]
}}

Rules:
- Each concept must have a unique UUID as its id.
- chunk_ids must be actual IDs from the chunks listed below.
- Extract 5–15 concepts. Focus on the core ideas, not minor details.
- Relationship direction rules (IMPORTANT — follow exactly):
  - "prerequisite": `from` must be learned BEFORE `to`. Edge means "learn FROM first, then TO".
    Example: {{"from": "variables_id", "to": "functions_id", "type": "prerequisite"}}
    (variables must be understood before functions)
  - "part_of": `from` is a component/sub-part of `to`.
    Example: {{"from": "neuron_id", "to": "neural_network_id", "type": "part_of"}}
  - "example_of": `from` is a concrete example/instance of `to`.
    Example: {{"from": "bubble_sort_id", "to": "sorting_algorithm_id", "type": "example_of"}}
  - "related": bidirectional association, neither depends on the other.
- Use "prerequisite" generously — learners need a clear order. Prefer prerequisite over related when one concept builds on another.
- Do NOT create cycles (e.g. A→B and B→A of the same type).

Chunks:
{chunks}
"""


RELATIONSHIP_TYPES = {"prerequisite", "related", "part_of", "example_of"}


def clean_extraction(data: dict, chunk_ids: set[str]) -> tuple[list[dict], list[dict]]:
    """Keep only what's usable from the model's answer.

    The model is never trusted with identity: concepts get fresh ids, since one
    it invents (or reads in a malicious document) could match another user's.
    Concepts must cite real chunks, and prerequisites can't form a loop, which
    would leave every concept in the loop locked forever.
    """
    new_ids: dict[str, str] = {}
    concepts: list[dict] = []
    for c in data.get("concepts") or []:
        if not isinstance(c, dict) or not str(c.get("name") or "").strip():
            continue
        cited = [i for i in (c.get("chunk_ids") or []) if i in chunk_ids]
        if not cited:
            continue
        new_id = str(uuid.uuid4())
        new_ids[str(c.get("id"))] = new_id
        concepts.append({
            "id": new_id,
            "name": str(c["name"]).strip(),
            "description": str(c.get("description") or ""),
            "chunk_ids": list(dict.fromkeys(cited)),
        })

    graph = nx.DiGraph()
    graph.add_nodes_from(new_ids.values())
    seen: set[tuple[str, str]] = set()
    relationships: list[dict] = []
    for r in data.get("relationships") or []:
        if not isinstance(r, dict):
            continue
        a, b = new_ids.get(str(r.get("from"))), new_ids.get(str(r.get("to")))
        if not a or not b or a == b or (a, b) in seen:
            continue
        kind = r.get("type") if r.get("type") in RELATIONSHIP_TYPES else "related"
        if kind == "prerequisite":
            if nx.has_path(graph, b, a):
                continue
            graph.add_edge(a, b)
        seen.add((a, b))
        relationships.append({"from": a, "to": b, "type": kind})
    return concepts, relationships


def extract_concepts(chunks: list[dict]) -> tuple[list[dict], list[dict]]:
    """[{id, text}, ...] -> (concepts, relationships), checked and ready to save.

    The model sees short labels (c0, c1, ...) instead of the real chunk ids.
    Real ids are long, and a model copying them makes small typos, which would
    make the check below drop the concept for citing a chunk that doesn't exist.
    """
    if not chunks:
        return [], []
    used = chunks[:MAX_CHUNKS]
    real_id = {f"c{i}": c["id"] for i, c in enumerate(used)}
    chunks_text = "\n\n".join(f"[chunk_id: c{i}]\n{c['text']}" for i, c in enumerate(used))
    data = groq_json(EXTRACTION_PROMPT.format(chunks=chunks_text), temperature=0.2)
    concepts, relationships = clean_extraction(data, set(real_id))
    for c in concepts:
        c["chunk_ids"] = [real_id[i] for i in c["chunk_ids"]]
    proposed = len(data.get("concepts") or []) if isinstance(data, dict) else 0
    if proposed > len(concepts):
        logger.warning("Extraction: kept %d of %d proposed concepts", len(concepts), proposed)
    return concepts, relationships
