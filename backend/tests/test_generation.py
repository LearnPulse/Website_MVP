"""Rules for model output and the eval scoring, with the model faked."""

import json
import random

import pytest

from app.agent import concept_extractor, orchestrator
from app.agent.artifacts import quiz as quiz_module
from app.agent.artifacts.diagram import _build_svg
from app.agent.learner import Learner
from app.agent.checks import artifact_problems
from app.knowledge_graph import get_ordered_concepts
from evals import run as evals


def question(**changes) -> dict:
    return {"stem": "2 + 2?", "options": ["3", "4", "5", "6"], "correct_index": 1} | changes


def test_good_quiz_passes() -> None:
    assert artifact_problems({"type": "quiz", "questions": [question()]}) == []


@pytest.mark.parametrize("bad", [
    question(options=["3", "4", "5"]),
    question(options=["4", "4 ", "5", "6"]),
    question(correct_index=4),
    question(correct_index="1"),
    question(correct_index=True),
    question(stem=" "),
    "not a question",
])
def test_bad_questions_are_caught(bad) -> None:
    assert artifact_problems({"type": "quiz", "questions": [question(), bad]})


def test_bad_output_is_retried_then_refused(monkeypatch) -> None:
    replies = [{}, {"questions": [question()]}]
    monkeypatch.setattr(quiz_module, "groq_json", lambda *a, **k: replies.pop(0))
    assert orchestrator.generate_artifact({"name": "x"}, "text", "quiz")["questions"]
    monkeypatch.setattr(quiz_module, "groq_json", lambda *a, **k: {})
    with pytest.raises(orchestrator.GenerationFailed):
        orchestrator.generate_artifact({"name": "x"}, "text", "quiz")


def test_no_source_text_never_reaches_the_model(monkeypatch) -> None:
    monkeypatch.setattr(quiz_module, "groq_json", lambda *a, **k: pytest.fail("called"))
    with pytest.raises(orchestrator.GenerationFailed, match="no source text"):
        orchestrator.generate_artifact({"name": "x"}, " ", "quiz")


def test_extraction_drops_what_the_model_made_up() -> None:
    concepts, links = concept_extractor.clean_extraction(
        {
            "concepts": [
                {"id": "a", "name": "A", "chunk_ids": ["c1", "fake"]},
                {"id": "b", "name": "B", "chunk_ids": ["c1"]},
                {"id": "ghost", "name": "Not in the text", "chunk_ids": ["fake"]},
                "junk",
            ],
            "relationships": [
                {"from": "a", "to": "b", "type": "prerequisite"},
                {"from": "b", "to": "a", "type": "prerequisite"},
                {"from": "a", "to": "a", "type": "related"},
                {"from": "a", "to": "ghost", "type": "related"},
            ],
        },
        {"c1"},
    )
    assert [c["name"] for c in concepts] == ["A", "B"]
    assert concepts[0]["id"] != "a" and concepts[0]["chunk_ids"] == ["c1"]
    assert links == [{"from": concepts[0]["id"], "to": concepts[1]["id"], "type": "prerequisite"}]


def test_related_links_do_not_affect_order() -> None:
    import networkx as nx

    graph = nx.DiGraph()
    graph.add_edge("advanced", "basics", type="related")
    graph.add_edge("basics", "advanced", type="prerequisite")
    assert get_ordered_concepts(graph) == ["basics", "advanced"]


def test_diagram_labels_cannot_inject_html() -> None:
    svg = _build_svg([{"id": "a", "label": "<script>alert(1)</script>"}], [])
    assert "<script>" not in svg


def test_judge_maps_shuffled_options_back(monkeypatch) -> None:
    def perfect_judge(prompt, **_):
        line = next(x for x in prompt.splitlines() if x.endswith(": 4"))
        return {"answer": int(line[0])}

    monkeypatch.setattr(evals, "groq_json", perfect_judge)
    for seed in range(20):
        rng = random.Random(seed)
        assert evals.judge_question("doc", question(), rng) is True
        assert evals.judge_question("doc", question(correct_index=0), rng) is False
    monkeypatch.setattr(evals, "groq_json", lambda *a, **k: {"answer": -1})
    assert evals.judge_question("doc", question(), rng) is False
    monkeypatch.setattr(evals, "groq_json", lambda *a, **k: {})
    assert evals.judge_question("doc", question(), rng) is None


def test_grounding_judge_is_checked_with_a_planted_falsehood(monkeypatch) -> None:
    def judge(verdict):
        def reply(prompt, **_):
            lines = prompt.split("Statements:\n")[1].split("\n\n")[0].splitlines()
            return {"verdicts": [{"statement": n, "supported": verdict(x)} for n, x in enumerate(lines, 1)]}
        return reply

    for seed in range(10):
        rng = random.Random(seed)
        monkeypatch.setattr(evals, "groq_json", judge(lambda x: "true fact" in x))
        assert evals.judge_statements("doc", ["true fact", "made up"], "lie", rng) == ([True, False], True)
        monkeypatch.setattr(evals, "groq_json", judge(lambda x: True))  # approves everything
        assert evals.judge_statements("doc", ["true fact"], "lie", rng) == ([True], False)
    for bad in ({}, {"verdicts": []}, {"verdicts": [{"statement": 1, "supported": "yes"}]}, {"verdicts": "ok"}):
        monkeypatch.setattr(evals, "groq_json", lambda *a, **k: bad)
        assert evals.judge_statements("doc", ["x"], "lie", random.Random(0)) is None


def test_eval_with_a_dead_model_fails(monkeypatch) -> None:
    monkeypatch.setattr(evals, "extract_concepts", lambda chunks: ([], []))
    monkeypatch.setattr(evals, "generate_quiz", lambda *a: {"type": "quiz", "questions": []})
    monkeypatch.setattr(evals, "generate_cheatsheet", lambda *a: {"type": "cheatsheet", "entries": []})
    for case in json.loads((evals.HERE / "cases.json").read_text()):
        scores = evals.summarize([evals.run_case(case, random.Random(0))])
        assert evals.failures(scores) == list(evals.THRESHOLDS)


def test_eval_scores_a_good_run(monkeypatch) -> None:
    case = {"id": "x", "source": "Cats purr.", "quiz_concept": "Cats", "expected_concepts": [["cats"]],
            "forbidden": ["quantum"], "false_statement": "Cats bark."}
    entries = [{"term": str(n), "definition": "Cats purr."} for n in range(4)]
    monkeypatch.setattr(evals, "extract_concepts", lambda chunks: ([{"name": "Cats", "description": ""}], []))
    monkeypatch.setattr(evals, "generate_quiz", lambda *a: {"type": "quiz", "questions": [question()]})
    monkeypatch.setattr(evals, "generate_cheatsheet", lambda *a: {"type": "cheatsheet", "entries": entries})
    monkeypatch.setattr(evals, "judge_question", lambda *a: True)
    monkeypatch.setattr(evals, "judge_statements", lambda *a: ([True, True, True, False], True))
    result = evals.run_case(case, random.Random(0))
    scores = evals.summarize([result])
    assert scores["grounded"] == 0.75 and evals.failures(scores) == ["grounded"]
    assert result["misses"] == ["not in document: 3: Cats purr."]


def test_preferences_change_the_prompt(monkeypatch) -> None:
    prompts = []
    monkeypatch.setattr(quiz_module, "groq_json", lambda prompt, **k: prompts.append(prompt) or {})
    quiz_module.generate_quiz({"name": "x"}, "text", Learner(session_length="micro", mastery=0))
    quiz_module.generate_quiz({"name": "x"}, "text", Learner("pass {my} exam", "deep", "detailed", 90))
    assert "with 3 multiple" in prompts[0] and "beginner" in prompts[0]
    assert "with 5 multiple" in prompts[1] and "confident" in prompts[1] and "pass {my} exam" in prompts[1]


def test_quoted_database_defaults_are_understood() -> None:
    assert Learner(session_length="'deep'", detail_level="'detailed'") == Learner("", "deep", "detailed")
