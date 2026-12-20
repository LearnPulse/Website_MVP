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
