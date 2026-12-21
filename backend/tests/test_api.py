"""The API against a real Postgres, with Google sign-in and the model faked."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.agent import concept_extractor
from app.agent.artifacts import quiz as quiz_module
from app.api import auth_routes, routes
from app.core.config import DEFAULT_JWT_SECRET, settings
from app.db import session as db
from app.main import app
from app.usage import DAILY_LIMITS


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
    api.post("/mastery/update", headers=ana["headers"], json={"concept_id": first["id"], "source": "quiz_pass"})
    assert [c["state"] for c in concepts(api, ana)] == ["active", "active"]  # a pass unlocks the next
    api.post("/mastery/update", headers=ana["headers"], json={"concept_id": first["id"], "source": "flashcard"})
    assert [c["state"] for c in concepts(api, ana)] == ["done", "active"]


def test_repeating_practice_does_not_farm_mastery(api) -> None:
    ana, ben = sign_in(api, "ana"), sign_in(api, "ben")
    upload(api, ana)
    first = concepts(api, ana)[0]
    gains = [
        api.post("/mastery/update", headers=ana["headers"],
                 json={"concept_id": first["id"], "source": source}).json()["delta"]
        for source in ("quiz_pass", "quiz_pass", "quiz_fail", "view", "view")
    ]
    assert gains == [50, 0, 0, 8, 0]
    assert concepts(api, ana)[0]["mastery_score"] == 58
    taken = api.post("/mastery/update", headers=ben["headers"], json={"concept_id": first["id"], "source": "view"})
    assert taken.status_code == 404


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


def pdf_saying(message: str) -> bytes:
    """The smallest valid one-page PDF with this text on it."""
    stream = f"BT /F1 12 Tf 72 720 Td ({message}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R"
        b" /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    table = b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return out + b"xref\n0 6\n0000000000 65535 f \n%strailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (table, len(out))


def test_text_is_read_from_a_real_pdf(api, monkeypatch) -> None:
    prompts = []
    monkeypatch.setattr(concept_extractor, "groq_json", lambda prompt, **k: prompts.append(prompt) or fake_extraction(prompt))
    assert upload(api, sign_in(api, "ana"), "notes.pdf", pdf_saying("Cats purr loudly")).status_code == 200
    assert "Cats purr loudly" in prompts[0]


@pytest.mark.parametrize(("key", "algorithm", "minutes"), [
    (settings.jwt_secret_key, "HS256", -1),  # expired
    ("an-attackers-own-signing-key-32-bytes", "HS256", 5),
    (None, "none", 5),  # unsigned
])
def test_bad_tokens_are_refused(api, key, algorithm, minutes) -> None:
    claims = {"sub": sign_in(api, "ana")["id"], "exp": datetime.now(timezone.utc) + timedelta(minutes=minutes)}
    token = jwt.encode(claims, key, algorithm=algorithm)
    assert api.get("/goals", headers={"Authorization": f"Bearer {token}"}).status_code == 401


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


@pytest.fixture
def one_a_day(monkeypatch):
    for action in DAILY_LIMITS:
        monkeypatch.setitem(DAILY_LIMITS, action, 1)


def test_going_over_a_daily_limit_is_refused(api, one_a_day, monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(routes, "groq_text", lambda *a: calls.append(a) or "hi")
    ana, ben = sign_in(api, "ana"), sign_in(api, "ben")
    assert upload(api, ana).status_code == 200
    ask = {"concept_id": concepts(api, ana)[0]["id"], "artifact_type": "quiz"}

    def post(user, path, body):
        return api.post(path, headers=user["headers"], json=body)

    assert post(ana, "/ask", ask).status_code == 200
    assert post(ana, "/chat", {"message": "hi"}).status_code == 200
    over = [upload(api, ana), post(ana, "/ask", ask), post(ana, "/chat", {"message": "hi"})]
    assert [r.status_code for r in over] == [429, 429, 429]
    assert "today's limit of 1" in over[0].json()["detail"]
    assert len(calls) == 1  # the refused chat never reached the model
    assert post(ben, "/chat", {"message": "hi"}).status_code == 200  # limits aren't shared


def test_speech_has_a_daily_limit(api, monkeypatch) -> None:
    monkeypatch.setitem(DAILY_LIMITS, "tts", 0)  # so a mistake here can't call Google
    ana = sign_in(api, "ana")
    assert api.post("/tts", headers=ana["headers"], json={"text": "hi"}).status_code == 429


def test_requests_sent_together_cannot_beat_the_limit(api, monkeypatch) -> None:
    monkeypatch.setitem(DAILY_LIMITS, "chat", 3)
    monkeypatch.setattr(routes, "groq_text", lambda *a: "hi")
    ana = sign_in(api, "ana")
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(
            lambda _: api.post("/chat", headers=ana["headers"], json={"message": "hi"}).status_code, range(8)))
    assert sorted(codes) == [200] * 3 + [429] * 5


def test_refused_input_does_not_use_up_the_limit(api, one_a_day) -> None:
    ana = sign_in(api, "ana")
    assert upload(api, ana, "photo.png").status_code == 415
    assert upload(api, ana).status_code == 200


@pytest.mark.parametrize(("path", "body"), [
    ("/goals", {"goal_text": "x" * 1001}),
    ("/ask", {"concept_id": "x", "artifact_type": "quiz", "goal": "x" * 1001}),
    ("/chat", {"message": "x" * 4001}),
    ("/chat", {"message": "hi", "history": [{"role": "user", "content": "x" * 20_001}]}),
    ("/chat", {"message": "hi", "history": [{"role": "user", "content": "x"}] * 21}),
    ("/tts", {"text": "x" * 20_001}),
    ("/tts", {"text": "hi", "voice": "en-US-Studio-O"}),
    ("/preferences", {"preferred_formats": ["x" * 101]}),
])
def test_oversized_input_is_refused(api, path, body) -> None:
    assert api.post(path, headers=sign_in(api, "ana")["headers"], json=body).status_code == 422
