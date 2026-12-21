import logging
from app.agent.learner import Learner
from app.services.llm_service import groq_json

logger = logging.getLogger(__name__)

PROMPT = """\
You are generating a cheatsheet artifact for a student.

Concept: {concept_name}
Description: {concept_description}

Context from their documents:
{context}

{learner}

Return ONLY valid JSON — a list of term/definition pairs covering the key ideas:
{{
  "entries": [
    {{"term": "<key term>", "definition": "<clear definition>"}},
    ...
  ]
}}

Write {how_many} entries. Focus on what a student would need to remember at a glance.
"""


def generate_cheatsheet(concept: dict, context: str, learner: Learner = Learner()) -> dict:
    prompt = PROMPT.format(
        concept_name=concept.get("name", ""),
        how_many=learner.how_many("cheatsheet"),
        learner=learner.instructions(),
        concept_description=concept.get("description", ""),
        context=context[:3000],
    )
    data = groq_json(prompt, temperature=0.3)
    logger.info("Cheatsheet raw keys: %s", list(data.keys()) if data else "empty")
    entries = data.get("entries", [])
    if not entries:
        logger.warning("Cheatsheet: no entries for concept %s — raw: %s", concept.get("name"), str(data)[:200])
    return {"type": "cheatsheet", "entries": entries}
