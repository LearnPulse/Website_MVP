"""Generate one study artifact for a concept, and check it before returning it."""

import logging

from app.agent.artifacts.audio import generate_audio
from app.agent.artifacts.cheatsheet import generate_cheatsheet
from app.agent.artifacts.diagram import generate_diagram
from app.agent.artifacts.flashcards import generate_flashcards
from app.agent.artifacts.quiz import generate_quiz
from app.agent.checks import artifact_problems
from app.agent.learner import Learner

logger = logging.getLogger(__name__)

ARTIFACT_FNS = {
    "cheatsheet": generate_cheatsheet,
    "flashcards": generate_flashcards,
    "quiz": generate_quiz,
    "diagram": generate_diagram,
    "audio": generate_audio,
}
ATTEMPTS = 2


class GenerationFailed(Exception):
    """The model didn't produce a usable artifact."""


def generate_artifact(concept: dict, context: str, artifact_type: str, learner: Learner = Learner()) -> dict:
    if not context.strip():
        # Without source text the model would answer from memory and the
        # student would think it came from their document.
        raise GenerationFailed("this concept has no source text")
    problems: list[str] = []
    for attempt in range(1, ATTEMPTS + 1):
        payload = ARTIFACT_FNS[artifact_type](concept, context, learner)
        problems = artifact_problems(payload)
        if not problems:
            return payload
        logger.warning("%s attempt %d rejected: %s", artifact_type, attempt, problems)
    raise GenerationFailed("; ".join(problems))
