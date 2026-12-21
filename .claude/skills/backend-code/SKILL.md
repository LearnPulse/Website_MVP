---
name: backend-code
description: Use when writing, changing or reviewing Python in backend/, including API routes, database models, migrations, AI generation and their tests.
---

# Backend code

## Where things go

| Folder | Holds | Must not contain |
|---|---|---|
| `app/api/` | Read the request, call one function, return the response | Business rules, SQL beyond a simple lookup |
| `app/agent/` | Prompts, generation, output checks | Database or HTTP code |
| `app/services/` | Talking to outside systems (Groq, Google) | Business rules |
| `app/models/` | Tables | Logic |
| `app/core/config.py` | Every setting | Real secrets |

## Rules

- **Classes when something has data and behavior together**, like `Learner`. Otherwise write a
  plain function. Don't add a class with one method, a base class with one child, or an
  interface with one implementation.
- **One home for each rule.** Before writing a constant or helper, search for it. Product rules
  such as mastery cutoffs live in one module and get imported.
- **Wait for the third copy** before building an abstraction. Two similar lines are fine.
- **No magic values.** Settings that differ between environments go in `config.py`. Fixed product
  rules become named constants next to the code that owns them.
- **Type every function signature.** Use Pydantic for anything arriving from outside.
- **Don't hide failures.** Catch specific errors, and only where you can do something about them.
- **Never block the event loop.** Run AI calls and PDF parsing in `asyncio.to_thread`.
- **Schema changes need an Alembic migration** that also works in reverse.

## Tests

Test behavior through the API with a real Postgres, and fake only Groq and Google sign-in.
Every bug fix gets a test that failed before the fix.

## Before finishing

Run `pytest -q`. If a route or input changed, use the `security-check` skill. If a prompt,
model or check changed, use the `run-evals` skill.
