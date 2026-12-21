# LearnPulse

An AI-powered adaptive learning app that turns your own documents into a personalised learning path. Upload a PDF or text file, and LearnPulse extracts the concepts, builds a knowledge graph, tracks your mastery, and generates learning artifacts — cheatsheets, flashcards, quizzes, diagrams, and audio transcripts — tailored to where you are in the material.

---

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 15 (App Router), TypeScript, Tailwind CSS |
| Auth | NextAuth.js + Google OAuth → backend JWT |
| Backend | FastAPI, Python 3.11, asyncpg, SQLAlchemy 2 async |
| LLM | Groq (`openai/gpt-oss-120b` by default) |
| Knowledge graph | Postgres, walked with NetworkX |
| Database | PostgreSQL (Neon serverless in production) |
| Deployment | Vercel (frontend) + Google Cloud Run (backend) |

---

## Repository layout

```
Website_MVP/
├── backend/
│   ├── app/
│   │   ├── agent/            # concept extraction, artifact generation, output checks
│   │   ├── api/              # routes and sign-in
│   │   ├── models/           # database tables
│   │   ├── rag/ingest.py     # read and chunk uploads
│   │   └── knowledge_graph.py
│   ├── alembic/versions/     # database migrations
│   ├── evals/                # quality scores against the real model
│   └── tests/
├── frontend/
│   ├── app/
│   │   ├── page.tsx                  # sign-in / JWT check
│   │   ├── onboarding/page.tsx       # goal → preferences → upload → processing
│   │   └── learn/page.tsx            # learning path track
│   ├── components/
│   │   ├── learning-path/            # ConceptCard, GoalHeader, ArtifactButton
│   │   ├── artifacts/                # Cheatsheet, Flashcards, Quiz, Diagram, Audio
│   │   └── onboarding/               # GoalInput, PreferenceSelector, UploadZone, …
│   ├── hooks/
│   │   ├── useAuth.ts                # Google OAuth → backend JWT exchange
│   │   ├── useProgress.ts            # GET /progress/:id
│   │   └── useArtifact.ts            # POST /ask with Map-based cache
│   └── lib/
│       ├── api-client.ts             # typed fetch wrapper with auth headers
│       └── types.ts                  # shared TypeScript types
├── DEPLOYMENT.md                     # step-by-step Vercel + Cloud Run + Neon guide
└── ARCHITECTURE_PLAN.MD
```

---

## Local development

### Prerequisites

- Python 3.11+
- Node 20+
- PostgreSQL 14+ running locally (or a Neon connection string)

macOS (Homebrew):
```bash
brew install python@3.11 node postgresql@16
brew services start postgresql@16
```

### 1. Database

```bash
psql postgres
```
```sql
CREATE USER postgres WITH PASSWORD 'postgres';
ALTER USER postgres CREATEDB;
CREATE DATABASE learnpulse OWNER postgres;
\q
```

### 2. Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env — at minimum set GROQ_API_KEY and GOOGLE_CLIENT_ID
```

Run migrations:
```bash
export PYTHONPATH=.
alembic upgrade head
```

Start the server:
```bash
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend

```bash
cd frontend
npm install
cp .env.example .env.local
# Edit .env.local — set GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, NEXTAUTH_SECRET
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

### 4. First run

1. Sign in with Google.
2. Enter a learning goal (e.g. *"Learn dynamic programming for interviews"*).
3. Set your preferences (format + session length).
4. Upload a PDF or text document.
5. LearnPulse extracts concepts and builds your learning path.
6. Click any concept card → choose an artifact format → start learning.

---

## How it works

**On upload:** read the file, split it into 800-character chunks, and have the
model extract concepts and how they relate. The app drops anything that doesn't
cite a real chunk, breaks prerequisite loops, and saves the result to Postgres.

**On request:** fetch the chunks a concept cites, generate the artifact from
them, and check it (`app/agent/checks.py`). A bad one is retried once, then
refused rather than shown.

**Evals:** `python -m evals.run` scores groundedness and answer keys with an LLM
judge, plus concept recall, validity, fit to the session length and resistance to
hidden instructions. Each groundedness check includes a planted false statement,
so the judge is tested too. See `backend/evals/run.py`.

### Mastery model

| Action | Score delta |
|---|---|
| View an artifact | +8 |
| Complete flashcards | +15 |
| Quiz pass | +35 |
| Quiz fail | +8 |

- Concept **unlocks** (becomes active) when all prerequisites reach ≥ 50
- Concept marked **done** at mastery ≥ 70

---

## Deployment

See [DEPLOYMENT.md](DEPLOYMENT.md).

---

## Environment variables

See [`backend/.env.example`](backend/.env.example) and [`frontend/.env.example`](frontend/.env.example) for the full list with inline comments.

Key variables:

| Variable | Where | Purpose |
|---|---|---|
| `GROQ_API_KEY` | backend | All generation |
| `GOOGLE_CLIENT_ID` | backend + frontend | OAuth client ID |
| `GOOGLE_CLIENT_SECRET` | frontend | OAuth (next-auth only) |
| `DATABASE_URL` | backend | asyncpg connection string |
| `DATABASE_SSL` | backend | Set `true` for Neon |
| `JWT_SECRET_KEY` | backend | Sign backend JWTs |
| `NEXTAUTH_SECRET` | frontend | Sign next-auth session tokens |
| `NEXT_PUBLIC_API_URL` | frontend | Backend base URL |
