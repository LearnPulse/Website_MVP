# Decisions

Short notes on what we chose and what it costs us. Newest at the bottom.
Use the `record-decision` skill to add one. Div: rewrite each "Why" in your own words.

## 1. Postgres holds the concept graph
- **Chose:** concepts, links and document text in Postgres tables.
- **Instead of:** a JSON file and ChromaDB inside the container.
- **Why:** Cloud Run wipes the disk on every deploy and doesn't share it between instances.
- **Cost:** we load a user's whole graph to order it.
- **Revisit if:** one user has thousands of concepts.

## 2. No vector search yet
- **Chose:** fetch the exact passages each concept cites.
- **Instead of:** embeddings and similarity search. The old code made embeddings but never searched them.
- **Why:** simpler, cheaper, and the source of each answer is known.
- **Cost:** we can't answer a free-form question across documents.
- **Revisit if:** we ground chat in documents (Phase 4).

## 3. A fixed pipeline, not an agent
- **Chose:** fetch, generate, check, retry once.
- **Instead of:** a LangGraph agent that picks its own tools.
- **Why:** the steps never change, so there's nothing for an agent to decide. It's easier to test and costs fewer AI calls.
- **Cost:** less flexible.
- **Revisit if:** the next step depends on what the model finds.

## 4. Check AI output in code before showing it
- **Chose:** rules in `checks.py`, shared by the app and the evals.
- **Instead of:** trusting the model to follow the format.
- **Why:** a quiz with two correct answers teaches the wrong thing.
- **Cost:** a bad result means a second call, and sometimes an error.
- **Revisit if:** retries become common.

## 5. An LLM judge, with a planted false statement
- **Chose:** a second model scores groundedness, and we plant one false statement in each check.
- **Instead of:** fixed reference answers, or reading everything by hand.
- **Why:** outputs differ per learner, so there's no single right answer. The planted statement shows whether the judge is paying attention.
- **Cost:** money per run, and the judge can still be wrong. We read its misses.
- **Revisit if:** the judge score drops below 90%.

## 6. Vercel for the frontend, Cloud Run for the backend
- **Chose:** two hosts.
- **Instead of:** everything on Google Cloud.
- **Why:** Vercel needs almost no setup for Next.js, and Cloud Run scales to zero when idle.
- **Cost:** two dashboards, CORS to configure, and a slow first request after a quiet spell.
- **Revisit if:** cold starts annoy real users.

## 7. An agent for tutoring, pipelines for everything else
- **Chose:** a LangGraph agent that decides what the student does next (chat, next concept,
  which mode, what to do after a wrong answer), calling deterministic tools.
- **Instead of:** an agent for every request, or no agent at all.
- **Why:** an agent earns its place only where the next step depends on the student. Where
  the steps are fixed, a pipeline is cheaper, faster and testable. Writes stay in code so one
  bad model output can't corrupt a student's progress.
- **Cost:** two patterns to maintain, and agent behavior needs its own evals.
- **Revisit if:** tutoring needs to change data directly, with strong enough validation.

## 8. asyncpg over a direct Neon connection, pooled in the app
- **Chose:** SQLAlchemy with the asyncpg driver, connecting to Neon's direct (non-pooled)
  endpoint. SQLAlchemy keeps a small pool of connections inside each backend instance.
- **Instead of:** Neon's serverless driver, a sync driver like psycopg2, or Neon's pooled
  (PgBouncer) endpoint.
- **Why:**
  - Neon's serverless driver is for JavaScript on edge and serverless functions, which can't
    keep connections open. Our backend is a long-running Python container, so it can hold a
    normal connection pool.
  - FastAPI is async. asyncpg is async-native and fast, so a slow query doesn't block other
    requests. psycopg2 would.
  - Neon's pooler runs PgBouncer in transaction mode, where each query can land on a different
    server connection. asyncpg caches prepared statements per connection, so that breaks with
    "prepared statement does not exist" errors.
  - We don't need the pooler yet: at most 2 Cloud Run instances, each with SQLAlchemy's default
    pool (5, plus up to 10 extra), is far below what Neon's direct endpoint accepts.
- **Cost:** connection count grows with instances. With many instances we'd run out of connections.
- **Revisit if:** we allow many more Cloud Run instances. Then switch to the pooled endpoint and
  turn off asyncpg's statement cache.

## 9. Mastery is decided by the server, once per kind of practice per day

**Problem.** Points came from the browser: each correct answer sent +35, retries sent more, and
nothing capped the total. Answering the same quiz twice made you "master" a concept.

**Decision.** The quiz reports once, at the end (pass mark 70%). The server checks the concept
is yours, gives each kind of practice (view, flashcards, quiz) credit once per concept per UTC
day, and caps mastery at 100. A passed quiz (50) unlocks the next concept; "done" (70) also
needs another kind of practice. The once-a-day record reuses the `daily_usage` table, whose
single upsert means two requests sent together can't both earn points.

**Tradeoff.** The browser still knows the answer key and says whether you passed, so someone
calling the API directly could still claim one pass a day per concept. The real fix is grading
on the server from a saved quiz session (in PLAN.md). Once a day also slows down a keen student
who wants to master a concept in one sitting.

**Interview version.** "Mastery was being farmed because the client decided the points. I moved
the rules to the server: one credit per kind of practice per concept per day, capped at 100,
and only for your own concepts. The next step is server-side grading, so the answer key never
reaches the browser."

## 10. Secrets in Secret Manager, images in Artifact Registry tagged by commit

**Decision.** The database address, Groq key and JWT signing key live in Secret Manager, and
Cloud Run reads them at start-up. Settings that aren't secret (Google client ID, allowed
origin) stay as plain environment variables. The frontend's secrets stay in Vercel, which
encrypts its environment variables. No service-account key file exists in production: Cloud
Run's own identity calls text-to-speech. Each release builds one image, tagged with its git
commit, stored in Artifact Registry, and deployed by that tag.

**Why.** Keys never sit in git, in the image or in a chat; access is granted per secret to
one service account and can be revoked or rotated without a code change. A commit-tagged image
means "what's live" has one exact answer, and rolling back means redeploying an older tag.

**Tradeoff.** More setup than `--source .`, and old images cost storage until a cleanup policy
removes them. Two places hold secrets (Google Cloud and Vercel) instead of one.

**Interview version.** "Secrets are in Secret Manager with per-secret access for the runtime
service account, and there's no key file in production. Every image is tagged with its commit,
so I always know exactly what's running and can roll back in one command."
