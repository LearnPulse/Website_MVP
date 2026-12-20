"""The API against a real Postgres, with Google sign-in and the model faked."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.agent import concept_extractor
from app.agent.artifacts import quiz as quiz_module
from app.api import auth_routes
from app.core.config import DEFAULT_JWT_SECRET, settings
from app.db import session as db
from app.main import app


def fake_extraction(prompt, **_):
    chunk = prompt.split("[chunk_id: ")[1].split("]")[0]
    return {
        # Every user gets the same ids from the "model" on purpose.
        "concepts": [
            {"id": "1", "name": "Variables", "chunk_ids": [chunk]},
            {"id": "2", "name": "Functions", "chunk_ids": [chunk]},
        ],
        "relationships": [{"from": "1", "to": "2", "type": "prerequisite"}],
    }


@pytest.fixture
def api(monkeypatch):
    assert settings.database_url.endswith("_test")

    async def clear():
        engine = create_async_engine(settings.database_url)
        async with engine.begin() as connection:
            await connection.execute(text("TRUNCATE users CASCADE"))
        await engine.dispose()

    asyncio.run(clear())
    monkeypatch.setattr(
        auth_routes, "validate_google_token",
        lambda token: {"sub": token, "email": f"{token}@example.com", "name": token},
    )
    monkeypatch.setattr(concept_extractor, "groq_json", fake_extraction)
    monkeypatch.setattr(quiz_module, "groq_json", lambda *a, **k: {"questions": [
        {"stem": "q", "options": ["a", "b", "c", "d"], "correct_index": 0}]})
    monkeypatch.setattr(db, "_engine", None)
    monkeypatch.setattr(db, "_session_maker", None)
    with TestClient(app) as client:
        yield client


def sign_in(api, name: str) -> dict:
    body = api.post("/auth/google", json={"id_token": name}).json()
    return {"id": body["user_id"], "headers": {"Authorization": f"Bearer {body['access_token']}"}}


def upload(api, user, name="notes.txt", data=b"Variables come before functions."):
    return api.post("/ingest", headers=user["headers"], files={"file": (name, data)}, data={"user_id": "ignored"})


def concepts(api, user) -> list[dict]:
    return api.get(f"/progress/{user['id']}", headers=user["headers"]).json()["concepts"]


def test_upload_learn_and_unlock(api) -> None:
    ana = sign_in(api, "ana")
    assert upload(api, ana).json()["concept_count"] == 2
    first, second = concepts(api, ana)
    assert [(c["name"], c["state"]) for c in (first, second)] == [("Variables", "active"), ("Functions", "locked")]

    quiz = api.post("/ask", headers=ana["headers"], json={"concept_id": first["id"], "goal": "", "artifact_type": "quiz"})
    assert quiz.status_code == 200 and len(quiz.json()["payload"]["questions"]) == 1
    for _ in range(2):
        api.post("/mastery/update", headers=ana["headers"], json={"concept_id": first["id"], "source": "quiz_pass"})
    assert [c["state"] for c in concepts(api, ana)] == ["done", "active"]


def test_users_only_see_their_own_documents(api) -> None:
    ana, ben = sign_in(api, "ana"), sign_in(api, "ben")
    upload(api, ana)
    assert concepts(api, ben) == []
    upload(api, ben)
    assert len(concepts(api, ana)) == len(concepts(api, ben)) == 2
    stolen = api.post("/ask", headers=ben["headers"], json={
        "concept_id": concepts(api, ana)[0]["id"], "goal": "", "artifact_type": "quiz"})
    assert stolen.status_code == 404
    assert api.get("/graph", headers=ben["headers"]).json()["nodes"][0]["name"] == "Variables"


def test_data_survives_a_restart(api) -> None:
    ana = sign_in(api, "ana")
    upload(api, ana)
    before = concepts(api, ana)
    db._engine = db._session_maker = None
    with TestClient(app) as restarted:
        assert concepts(restarted, ana) == before


@pytest.mark.parametrize(("name", "data", "status"), [
    ("../../app/main.py", b"x", 415),
    ("photo.png", b"x", 415),
    ("empty.txt", b"  ", 422),
    ("broken.pdf", b"not a pdf", 422),
    ("big.txt", b"a" * (10 * 1024 * 1024 + 1), 413),
])
def test_bad_uploads_are_refused(api, name, data, status) -> None:
    assert upload(api, sign_in(api, "ana"), name, data).status_code == status


def test_refuses_to_start_in_production_with_the_default_key(monkeypatch) -> None:
    monkeypatch.setenv("K_SERVICE", "learnpulse")
    monkeypatch.setattr(settings, "jwt_secret_key", DEFAULT_JWT_SECRET)
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        with TestClient(app):
            pass


def test_neon_connection_strings_work(monkeypatch) -> None:
    monkeypatch.setattr(settings, "database_url", "postgresql+asyncpg://u:p%40ss@h/d?sslmode=require&channel_binding=require")
    assert db.engine_args() == ("postgresql+asyncpg://u:p%40ss@h/d", {"ssl": True})


def test_unrelated_document_stays_out_of_the_prompt(api, monkeypatch) -> None:
    """Test case 4 in the evaluation plan."""
    ana = sign_in(api, "ana")
    upload(api, ana, "course.txt", b"Variables hold values.")
    upload(api, ana, "recipe.txt", b"Simmer the lentils.")
    prompts = []
    monkeypatch.setattr(quiz_module, "groq_json", lambda prompt, **k: prompts.append(prompt) or {
        "questions": [{"stem": "q", "options": ["a", "b", "c", "d"], "correct_index": 0}]})
    for concept in concepts(api, ana):
        api.post("/ask", headers=ana["headers"], json={"concept_id": concept["id"], "goal": "", "artifact_type": "quiz"})
    assert len(prompts) == 4
    assert all(("Variables hold" in p) != ("lentils" in p) for p in prompts)


def test_state_is_kept_per_user_and_used(api, monkeypatch) -> None:
    """Criterion 3 in the plan: preferences persist and never mix between users."""
    ana, ben = sign_in(api, "ana"), sign_in(api, "ben")
    for user, length in ((ana, "deep"), (ben, "standard")):
        upload(api, user)
        api.post("/preferences", headers=user["headers"], json={
            "preferred_formats": ["quiz"], "detail_level": "concise", "session_length": length})
    ana, ben = sign_in(api, "ana"), sign_in(api, "ben")  # a new session
    prompts = []
    monkeypatch.setattr(quiz_module, "groq_json", lambda prompt, **k: prompts.append(prompt) or {
        "questions": [{"stem": "q", "options": ["a", "b", "c", "d"], "correct_index": 0}]})
    for user in (ana, ben):
        concept = concepts(api, user)[0]
        api.post("/mastery/update", headers=ana["headers"], json={"concept_id": concept["id"], "source": "quiz_pass"})
        api.post("/ask", headers=user["headers"], json={"concept_id": concept["id"], "goal": "", "artifact_type": "quiz"})
    assert "with 5 multiple" in prompts[0] and "partway" in prompts[0]
    assert "with 4 multiple" in prompts[1] and "beginner" in prompts[1]
