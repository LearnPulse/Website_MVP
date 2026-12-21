import asyncio
import logging
from pathlib import PurePath
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, Field, StringConstraints
from pypdf.errors import PyPdfError
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import enforce_daily_limit, get_current_user
from app.core.config import settings
from app.db.session import get_session
from app.services.llm_service import groq_text
from app.knowledge_graph import (
    get_all_concepts,
    get_concept_with_context,
    get_ordered_concepts,
    load_user_graph,
    save_document,
)
from app.models.user import User, UserConcept, UserGoal, UserPreferences
from app.agent.learner import Learner
from app.models.knowledge import Concept
from app.usage import first_time_today
from app.agent.orchestrator import GenerationFailed, generate_artifact
from app.rag.ingest import process_document

router = APIRouter()
logger = logging.getLogger(__name__)

# The browser enforces GOAL and MESSAGE too: see frontend/lib/limits.ts.
MAX_GOAL_CHARS = 1000
MAX_MESSAGE_CHARS = 4000
MAX_REPLY_CHARS = 20_000  # our own earlier answers, sent back as history
MAX_HISTORY = 20

# Ids and option names. Nothing legitimate comes close to this.
ShortText = Annotated[str, StringConstraints(max_length=100)]


# ── Knowledge Graph export ────────────────────────────────────────────────

@router.get("/graph")
async def get_graph(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Return this user's knowledge graph with per-concept mastery scores for visualization."""
    G = await load_user_graph(session, current_user.id)

    result = await session.execute(
        select(UserConcept).where(UserConcept.user_id == current_user.id)
    )
    mastery_rows = {str(r.concept_id): r.mastery_score for r in result.scalars().all()}

    nodes = [
        {
            "id": nid,
            "name": attrs.get("name", nid),
            "description": attrs.get("description", ""),
            "mastery_score": mastery_rows.get(nid, 0),
            "source_id": attrs.get("source_id", ""),
        }
        for nid, attrs in G.nodes(data=True)
    ]

    edges = [
        {"source": u, "target": v, "type": d.get("type", "related")}
        for u, v, d in G.edges(data=True)
    ]

    return {"nodes": nodes, "edges": edges}


# ── Ingest ────────────────────────────────────────────────────────────────

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
UPLOAD_TYPES = (".pdf", ".txt", ".md")


@router.post("/ingest")
async def ingest(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    name = PurePath(file.filename or "").name
    if not name.lower().endswith(UPLOAD_TYPES):
        raise HTTPException(status_code=415, detail="Upload a PDF, TXT or MD file")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Files can be up to 10 MB")

    await enforce_daily_limit(session, current_user, "ingest")
    user_id = current_user.id
    try:
        doc = await asyncio.to_thread(process_document, data, name)
    except PyPdfError as exc:
        raise HTTPException(status_code=422, detail="Couldn't read that PDF") from exc
    if not doc["chunks"]:
        raise HTTPException(status_code=422, detail="No text found. Scanned PDFs aren't supported yet")
    if not doc["concepts"]:
        raise HTTPException(status_code=502, detail="Couldn't extract concepts. Please try again")

    await save_document(session, user_id=user_id, doc_name=name, **doc)
    return {
        "status": "ok",
        "source_id": doc["source_id"],
        "chunks": len(doc["chunks"]),
        "concept_count": len(doc["concepts"]),
    }


# ── Ask ───────────────────────────────────────────────────────────────────

class AskRequest(BaseModel):
    concept_id: ShortText
    goal: str = Field(default="", max_length=MAX_GOAL_CHARS)
    artifact_type: Literal["cheatsheet", "flashcards", "quiz", "diagram", "audio"]


@router.post("/ask")
async def ask(
    payload: AskRequest,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    found = await get_concept_with_context(session, current_user.id, payload.concept_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Concept not found")
    await enforce_daily_limit(session, current_user, "ask")
    concept, context = found
    prefs = await session.get(UserPreferences, current_user.id)
    mastery = await session.scalar(
        select(UserConcept.mastery_score).where(
            UserConcept.user_id == current_user.id,
            UserConcept.concept_id == payload.concept_id,
        )
    )
    learner = Learner(
        goal=payload.goal,
        session_length=prefs.session_length if prefs else "micro",
        detail_level=prefs.detail_level if prefs else "concise",
        mastery=mastery or 0,
    )
    try:
        artifact = await asyncio.to_thread(
            generate_artifact, concept, context, payload.artifact_type, learner
        )
    except GenerationFailed as exc:
        logger.error("Generation failed: %s", exc)
        raise HTTPException(status_code=502, detail="Couldn't generate that. Please try again") from exc
    return {
        "artifact_type": payload.artifact_type,
        "concept_id": payload.concept_id,
        "payload": artifact,
    }


# ── Progress ──────────────────────────────────────────────────────────────

@router.get("/progress/{user_id}")
async def get_progress(
    user_id: str,
    goal_id: str | None = None,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    if str(current_user.id) != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")

    # Load mastery from Postgres
    result = await session.execute(
        select(UserConcept).where(UserConcept.user_id == current_user.id)
    )
    mastery_rows = {str(r.concept_id): r.mastery_score for r in result.scalars().all()}

    # Load preferences
    prefs_result = await session.execute(
        select(UserPreferences).where(UserPreferences.user_id == current_user.id)
    )
    prefs = prefs_result.scalar_one_or_none()
    preferred_formats = prefs.preferred_formats if prefs else ["cheatsheet"]

    # Load goal — specific goal_id or latest
    if goal_id:
        goal_result = await session.execute(
            select(UserGoal).where(UserGoal.id == goal_id, UserGoal.user_id == current_user.id)
        )
        active_goal = goal_result.scalar_one_or_none()
    else:
        goal_result = await session.execute(
            select(UserGoal)
            .where(UserGoal.user_id == current_user.id)
            .order_by(UserGoal.created_at.desc())
            .limit(1)
        )
        active_goal = goal_result.scalar_one_or_none()

    goal_text = active_goal.goal_text if active_goal else ""
    source_ids = set(active_goal.source_ids or []) if active_goal else set()

    # Build ordered concept list — scoped to this user only, then optionally
    # narrowed to a specific goal's source_ids.
    G = await load_user_graph(session, current_user.id)
    ordered_ids = get_ordered_concepts(G)
    all_nodes = {c["id"]: c for c in get_all_concepts(G)}

    # If the goal has source_ids, narrow further to those uploads
    if source_ids:
        all_nodes = {
            cid: node for cid, node in all_nodes.items()
            if node.get("source_id", "") in source_ids
        }
        ordered_ids = [cid for cid in ordered_ids if cid in all_nodes]

    concepts = []
    for cid in ordered_ids:
        if cid not in all_nodes:
            continue
        node = all_nodes[cid]
        mastery = mastery_rows.get(cid, 0)

        # Determine state — only "prerequisite" edges gate unlocking.
        # "related", "part_of", "example_of" are structural and must not lock a concept.
        prereqs = [
            p for p in G.predecessors(cid)
            if G.edges[p, cid].get("type") == "prerequisite"
        ]
        prereqs_met = all(mastery_rows.get(p, 0) >= 50 for p in prereqs)
        if mastery >= 70:
            state = "done"
        elif mastery > 0 or prereqs_met or not prereqs:
            state = "active"
        else:
            state = "locked"

        concepts.append({
            "id": cid,
            "name": node.get("name", cid),
            "description": node.get("description", ""),
            "mastery_score": mastery,
            "state": state,
            "preferred_formats": preferred_formats,
            "viewed_formats": [],
        })

    mastered_count = sum(1 for c in concepts if c["state"] == "done")
    return {
        "goal_text": goal_text,
        "concepts": concepts,
        "mastered_count": mastered_count,
        "total_count": len(concepts),
    }


# ── Mastery update ────────────────────────────────────────────────────────

# Mastery is earned by kinds of practice, and each kind counts once per concept
# per UTC day. Without that, retrying the same quiz would farm points. A passed
# quiz (55) alone unlocks what comes next (50 or more); "done" (70 or more) also needs
# another kind of practice. Points never go above 100.
MASTERY_POINTS = {"view": 8, "flashcard": 15, "quiz_pass": 55, "quiz_fail": 10}
CREDIT_KIND = {"view": "view", "flashcard": "flashcard", "quiz_pass": "quiz", "quiz_fail": "quiz"}
MAX_MASTERY = 100


class MasteryUpdateRequest(BaseModel):
    concept_id: ShortText
    source: Literal["view", "flashcard", "quiz_pass", "quiz_fail"]


@router.post("/mastery/update")
async def mastery_update(
    payload: MasteryUpdateRequest,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    concept = await session.get(Concept, payload.concept_id)
    if concept is None or concept.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Concept not found")

    kind = CREDIT_KIND[payload.source]
    if not await first_time_today(session, current_user.id, f"credit:{kind}:{concept.id}"):
        await session.commit()
        return {"status": "ok", "delta": 0}

    delta = MASTERY_POINTS[payload.source]
    now = datetime.now(timezone.utc)
    await session.execute(
        pg_insert(UserConcept)
        .values(user_id=current_user.id, concept_id=concept.id, mastery_score=delta,
                review_count=1, last_reviewed_at=now)
        .on_conflict_do_update(
            constraint="uq_user_concept",
            set_={
                "mastery_score": func.least(UserConcept.mastery_score + delta, MAX_MASTERY),
                "review_count": UserConcept.review_count + 1,
                "last_reviewed_at": now,
            },
        )
    )
    await session.commit()
    return {"status": "ok", "delta": delta}


# ── Goals + Preferences ────────────────────────────────────────────────────

class UserGoalIn(BaseModel):
    goal_text: str = Field(max_length=MAX_GOAL_CHARS)
    target_concept_id: ShortText | None = None


@router.get("/goals")
async def list_goals(
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Return all learning paths (goals) for the current user, newest first."""
    result = await session.execute(
        select(UserGoal)
        .where(UserGoal.user_id == current_user.id)
        .order_by(UserGoal.created_at.desc())
    )
    goals = result.scalars().all()

    # Use user-scoped graph so counts are accurate per-user
    G = await load_user_graph(session, current_user.id)
    all_nodes = {c["id"]: c for c in get_all_concepts(G)}
    mastery_result = await session.execute(
        select(UserConcept).where(UserConcept.user_id == current_user.id)
    )
    mastery_rows = {str(r.concept_id): r.mastery_score for r in mastery_result.scalars().all()}

    out = []
    for g in goals:
        source_ids = set(g.source_ids or [])
        if source_ids:
            concepts = [n for n in all_nodes.values() if n.get("source_id", "") in source_ids]
        else:
            concepts = list(all_nodes.values())
        total = len(concepts)
        mastered = sum(1 for c in concepts if mastery_rows.get(c["id"], 0) >= 70)
        out.append({
            "id": str(g.id),
            "goal_text": g.goal_text,
            "source_ids": g.source_ids or [],
            "created_at": g.created_at.isoformat(),
            "total_count": total,
            "mastered_count": mastered,
        })
    return out


@router.post("/goals")
async def save_goal(
    payload: UserGoalIn,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    existing_result = await session.execute(
        select(UserGoal)
        .where(UserGoal.user_id == current_user.id, UserGoal.goal_text == payload.goal_text)
        .limit(1)
    )
    existing = existing_result.scalar_one_or_none()
    if existing:
        return {"id": str(existing.id), "existing": True}

    goal = UserGoal(
        user_id=current_user.id,
        goal_text=payload.goal_text,
        target_concept_id=payload.target_concept_id,
    )
    session.add(goal)
    await session.commit()
    await session.refresh(goal)
    return {"id": str(goal.id)}


class GoalSourcesIn(BaseModel):
    source_ids: list[ShortText] = Field(max_length=100)


@router.patch("/goals/{goal_id}/sources")
async def update_goal_sources(
    goal_id: str,
    payload: GoalSourcesIn,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Link uploaded source_ids to a goal so its concepts can be filtered."""
    result = await session.execute(
        select(UserGoal).where(UserGoal.id == goal_id, UserGoal.user_id == current_user.id)
    )
    goal = result.scalar_one_or_none()
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")
    existing = set(goal.source_ids or [])
    goal.source_ids = list(existing | set(payload.source_ids))
    await session.commit()
    return {"status": "ok", "source_ids": goal.source_ids}


class UserPreferencesIn(BaseModel):
    preferred_formats: list[ShortText] = Field(max_length=10)
    detail_level: ShortText = "concise"
    session_length: ShortText = "micro"


@router.post("/preferences")
async def save_preferences(
    payload: UserPreferencesIn,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    stmt = (
        pg_insert(UserPreferences)
        .values(
            user_id=current_user.id,
            preferred_formats=payload.preferred_formats,
            detail_level=payload.detail_level,
            session_length=payload.session_length,
        )
        .on_conflict_do_update(
            index_elements=["user_id"],
            set_={
                "preferred_formats": payload.preferred_formats,
                "detail_level": payload.detail_level,
                "session_length": payload.session_length,
            },
        )
    )
    await session.execute(stmt)
    await session.commit()
    return {"status": "ok"}


# ── Stats ─────────────────────────────────────────────────────────────────

@router.get("/stats")
async def get_stats(
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Return gamification stats: total XP, coins, streak, concepts mastered."""
    from sqlalchemy import func as sqlfunc
    xp_result = await session.execute(
        select(sqlfunc.sum(UserConcept.mastery_score)).where(UserConcept.user_id == current_user.id)
    )
    total_xp = int(xp_result.scalar() or 0)

    mastered_result = await session.execute(
        select(sqlfunc.count()).select_from(UserConcept).where(
            UserConcept.user_id == current_user.id,
            UserConcept.mastery_score >= 70,
        )
    )
    mastered_count = int(mastered_result.scalar() or 0)

    reviewed_result = await session.execute(
        select(sqlfunc.count()).select_from(UserConcept).where(
            UserConcept.user_id == current_user.id,
            UserConcept.review_count > 0,
        )
    )
    reviewed_count = int(reviewed_result.scalar() or 0)

    return {
        "total_xp": total_xp,
        "coins": total_xp // 10,
        "mastered_count": mastered_count,
        "reviewed_count": reviewed_count,
    }


# ── Chat ──────────────────────────────────────────────────────────────────

class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=MAX_REPLY_CHARS)

class ChatRequest(BaseModel):
    message: str = Field(max_length=MAX_MESSAGE_CHARS)
    history: list[ChatMessage] = Field(default=[], max_length=MAX_HISTORY)


@router.post("/chat")
async def chat(
    payload: ChatRequest,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    await enforce_daily_limit(session, current_user, "chat")
    # Load user goal for context
    goal_result = await session.execute(
        select(UserGoal)
        .where(UserGoal.user_id == current_user.id)
        .order_by(UserGoal.created_at.desc())
        .limit(1)
    )
    latest_goal = goal_result.scalar_one_or_none()
    goal_text = latest_goal.goal_text if latest_goal else ""

    system = f"You are a helpful learning assistant for LearnPulse. Student's current learning goal: {goal_text or 'Not set yet.'}. Respond concisely and helpfully. When relevant, suggest what to study next based on their goal."
    history = [{"role": "system", "content": system}]
    for msg in payload.history[-6:]:
        history.append({"role": msg.role, "content": msg.content})

    reply = await asyncio.to_thread(groq_text, payload.message, 0.5, history)
    if not reply:
        reply = "Something went wrong. Please try again in a moment."

    return {"reply": reply}


# ── Text-to-Speech ────────────────────────────────────────────────────────────

class TTSRequest(BaseModel):
    text: str = Field(max_length=MAX_REPLY_CHARS)
    # Other voice families cost several times more per character.
    voice: str = Field(default="en-US-Journey-F", pattern=r"^en-US-(Journey|Neural2)-[A-Z]$")


@router.post("/tts")
async def text_to_speech(
    payload: TTSRequest,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Synthesize text to MP3 using Google Cloud TTS. Returns raw audio/mpeg bytes."""
    await enforce_daily_limit(session, current_user, "tts")
    try:
        from google.cloud import texttospeech
        from google.oauth2 import service_account
        from pathlib import Path

        # Prefer an explicit service-account JSON when running locally.
        # In production (e.g. Cloud Run), it's better to use the runtime service
        # account via Application Default Credentials (no JSON file needed).
        key_path = Path(settings.google_tts_key_path) if settings.google_tts_key_path else None
        if key_path and key_path.exists():
            credentials = service_account.Credentials.from_service_account_file(
                str(key_path),
                scopes=["https://www.googleapis.com/auth/cloud-platform"],
            )
            client = texttospeech.TextToSpeechClient(credentials=credentials)
        else:
            client = texttospeech.TextToSpeechClient()

        synthesis_input = texttospeech.SynthesisInput(text=payload.text[:4500])
        voice = texttospeech.VoiceSelectionParams(
            language_code="en-US",
            name=payload.voice,
        )
        audio_config = texttospeech.AudioConfig(
            audio_encoding=texttospeech.AudioEncoding.MP3,
            speaking_rate=0.95,
        )
        response = client.synthesize_speech(
            input=synthesis_input, voice=voice, audio_config=audio_config
        )
        headers = {"Content-Disposition": 'attachment; filename="learnpulse.mp3"'}
        return Response(content=response.audio_content, media_type="audio/mpeg", headers=headers)
    except Exception as exc:
        logger.error("TTS synthesis failed: %s", exc)
        raise HTTPException(status_code=500, detail="TTS synthesis failed")
