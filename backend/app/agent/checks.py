"""Rules every generated artifact must meet before a student sees it.

The API and the evals both use these, so the evals measure what ships.
"""


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def quiz_problems(payload: dict) -> list[str]:
    questions = payload.get("questions")
    if not isinstance(questions, list) or not questions:
        return ["no questions"]
    problems = []
    for n, q in enumerate(questions, 1):
        if not isinstance(q, dict) or not _text(q.get("stem")):
            problems.append(f"question {n}: no question text")
            continue
        options = q.get("options")
        if not isinstance(options, list) or len(options) != 4 or not all(map(_text, options)):
            problems.append(f"question {n}: needs exactly 4 options")
        elif len({o.strip().lower() for o in options}) != 4:
            problems.append(f"question {n}: repeated options")
        index = q.get("correct_index")
        if type(index) is not int or not 0 <= index <= 3:
            problems.append(f"question {n}: no valid correct answer")
    return problems


def _pairs_problems(items: object, first: str, second: str, label: str) -> list[str]:
    if not isinstance(items, list) or not items:
        return [f"no {label}s"]
    problems = [
        f"{label} {n}: missing {first} or {second}"
        for n, item in enumerate(items, 1)
        if not isinstance(item, dict) or not _text(item.get(first)) or not _text(item.get(second))
    ]
    if not problems and len({i[first].strip().lower() for i in items}) != len(items):
        problems.append(f"repeated {label}s")
    return problems


def artifact_problems(payload: dict) -> list[str]:
    """Everything wrong with an artifact; an empty list means it can ship."""
    match payload.get("type"):
        case "quiz":
            return quiz_problems(payload)
        case "flashcards":
            return _pairs_problems(payload.get("cards"), "front", "back", "card")
        case "cheatsheet":
            return _pairs_problems(payload.get("entries"), "term", "definition", "entry")
        case "diagram":
            return [] if _text(payload.get("svg")) else ["empty diagram"]
        case "audio":
            return [] if _text(payload.get("transcript")) else ["empty transcript"]
    return ["unknown artifact type"]
