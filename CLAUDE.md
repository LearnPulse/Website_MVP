# LearnPulse

Upload notes, get a learning path with quizzes and cheat sheets made from them.
Next.js frontend on Vercel, FastAPI backend on Cloud Run, Postgres on Neon, Groq for AI.

- What to work on: `docs/PLAN.md`. Do one task at a time, in order.
- Why things are the way they are: `docs/DECISIONS.md`. Read it before changing the architecture.

## Commands

| What | Where | Command |
|---|---|---|
| Backend tests | `backend/` | `pytest -q` (needs Postgres and a `learnpulse_test` database) |
| Run backend | `backend/` | `uvicorn app.main:app --reload --port 8000` |
| Migrate | `backend/` | `alembic upgrade head` |
| Evals (costs money) | `backend/` | `python -m evals.run --repeat 3` |
| Type-check frontend | `frontend/` | `npx tsc --noEmit` |
| Build frontend | `frontend/` | `npm run build` |

## How to work

- Pick the simplest thing that works. No new library, layer or setting without a need we have today.
- Change only what the task needs. Mention other problems you notice; don't fix them.
- Before saying a task is done, run the tests or type-check and show the result.
- Div is learning this codebase and has to explain it in interviews. For tasks marked
  **Div writes** in the plan, give hints and review her code. Don't write it for her.
- After each task, explain the change in three sentences, then ask her one question about it.

## Never

- Read, print or commit `.env*`, `.gcloud/` or anything in `secrets/`.
- Use `git add -A` or `git add .`. Add files by name.
- Push, deploy, merge, or run migrations on the live database unless Div asks.
