# LearnPulse: what's left

Work top to bottom. Tick a box only when its "done when" is true.

**Where it stands (20 Dec 2026):** the landing page is live on Vercel. The
`production-ready` branch has a backend that starts, storage in Postgres, checked AI
output, tests and evals. It hasn't been run with a real AI key, pushed or deployed.

**Div writes** marks tasks to write by hand, for learning and for interviews.

---

## Phase 0: Prove it works (about half a day)

- [ ] **Run it locally** with a real Groq key and a database. *Done when:* you can sign in,
      upload a PDF and take a quiz on your laptop.
- [ ] **Run the evals** and read every "check this" line. *Done when:* you have a score table
      and can say who was right, the app or the judge, for each miss.
- [ ] **Add 3 eval cases** from your own course notes. **Div writes.**
- [ ] **Tell your teammates.** The branch removes ChromaDB, the LangGraph state file and the
      unused tools. *Done when:* they've agreed to the change.

## Phase 1: Before sharing the link (2 to 3 days)

- [ ] **Update vulnerable packages.** Backend: `pypdf`, `python-multipart`, `fastapi`/`starlette`,
      and swap `python-jose` for `PyJWT`. Frontend: `next`, `next-auth`, then `npm audit`.
      *Done when:* tests pass, sign-in works, and no critical or high issue is left that
      affects us. Write down any you accept, and why.
      *Left:* sign in with a real Google account. *Accepted:* Next 15 bundles an old `postcss`
      (1 high). It only reads our own CSS while building; the fix needs Next 16.
- [ ] **Fix expired logins.** `useAuth.ts` never replaces a saved token, so people get stuck
      after 7 days. *Done when:* a 401 clears the token and signs in again. **Div writes.**
- [ ] **Limit usage per user.** Daily caps on `/ask`, `/chat`, `/ingest` and `/tts`, counted in
      Postgres. Also set a spending cap in Groq. *Done when:* going over returns a 429 with a
      clear message, and a test proves it. *Left:* the spending cap in Groq.
- [x] **Limit input length.** `max_length` on goals, chat messages and history.
      *Done when:* an oversized request returns 422.
- [ ] **Make it work on a phone.** The sidebar is always 248px wide. Use a bottom bar below
      `md`, then check every page at 375px. *Done when:* nothing scrolls sideways on a real
      phone. **Div writes.**
- [x] **Make the chat claim true.** The landing page says chat is "grounded in your own
      documents", but `/chat` never reads them. Change the wording now; see Phase 4.
- [ ] **Deploy** using `DEPLOYMENT.md`. *Done when:* someone with a different Google account
      can finish the whole flow, and their data is still there after a redeploy.

- [x] **Mastery can't be farmed.** Every correct answer used to add 35, retries added more,
      there was no cap, and the server didn't check the concept was yours. Now the quiz reports
      once at the end (pass is 70%), each kind of practice (view, flashcards, quiz) counts once
      per concept per day, mastery stops at 100, and points are decided by the server.
- [x] **Concepts weren't silently dropped.** The model mistyped long chunk ids, so the
      grounding check threw concepts away. It now sees short labels (c0, c1...), and a dropped
      concept is logged.

**Stop here and share it.** Get 3 to 5 people using it before Phase 2.

## Next: Agentic tutor with LangGraph (first task after launch)

The agent decides *what the student should do*; tools do the work. It can read anything,
but it only writes through validated tools.

| Part of the app | Handled by |
|---|---|
| Upload and concept extraction | Pipeline (same steps every time) |
| Learning path order | Code, from the prerequisite graph |
| Student clicks a mode (quiz, flashcards...) | Pipeline (they already chose) |
| Chat and tutoring | **Agent** |
| "What should I do next?" | **Agent**: picks a concept and a mode from progress |
| After a wrong answer | **Agent**: re-explain, simpler artifact, or revisit a prerequisite |
| Retrieval | Tool: agent decides when, code decides how |
| Saving mastery and graph changes | Code only. The agent can suggest via a tool like `flag_weak_area`, which code validates |

- [ ] **Tools:** `search_notes`, `get_progress`, `get_graph`, and the five artifact generators
      (they keep their output checks). **Done when:** each tool has a test.
- [ ] **LangGraph agent** for chat and "what next", with a step limit and the daily usage limit.
- [ ] **Agent evals** (see below). **Done when:** scores meet the thresholds.
- [ ] **Show sources** in answers, so students can see which notes they came from.

**Agent evals** (separate from the artifact evals, which test the generators directly):

- **Tool choice:** a notes question searches the notes; "what next" checks progress.
- **Grounding:** answers cite chunks that really support them (reuse the LLM judge).
- **Off-topic:** a question the notes don't cover gets "not in your notes", not a guess.
- **Safety:** instructions hidden in a document don't make it call tools or change data.
- **Efficiency:** number of steps and AI calls per answer, so cost stays predictable.
- **Ownership:** tools never return another user's data, even if the model asks for it.

## Next: Study sessions (right after the agent)

Today each mode is generated fresh and forgotten when you leave it.

- [ ] **Save each generated artifact** (quiz, flashcards...) as a session row: concept,
      mode, content, answers so far, and finished or not. *Done when:* leaving a quiz halfway
      and coming back picks up on the same question.
- [ ] **No repeats.** A new quiz on a concept avoids questions already asked (pass earlier stems
      to the prompt, and check in code that none repeat). Retrying shows the same quiz as review
      and earns nothing new.
- [ ] **Back and next buttons** in quizzes and flashcards, so you can review answered
      questions. Answers already given stay locked.
- [ ] **Grade on the server.** The browser gets questions without the answer key, sends each
      choice, and the server marks it and awards mastery from the saved session. Today the
      browser knows the answers and says "passed", so anyone could claim points with one request.
- [ ] **Merge duplicate concepts** when a goal has two uploads covering the same idea (same
      name after lowercasing and trimming). Decide what happens to progress already made on
      both copies: keep the higher score.

## Later: More to practice with (after study sessions)

- [ ] **Levels.** Easy, medium, hard for each mode. Hard asks you to apply an idea, not recall
      it (e.g. "which structure fits this problem?"). Start at the level that matches mastery.
- [ ] **"Give me new ones."** Generate a fresh set for a concept, avoiding questions already
      asked (needs the saved sessions above).
- [ ] **Wildcard.** One question that mixes the current concept with one you've finished,
      chosen from the graph (e.g. heaps + arrays). Mixing topics is how real interviews work.
- [ ] **Beyond your notes (opt in).** Questions from the web on the same concept, clearly
      labelled "not from your notes". Tradeoff: everything else is checked against your own
      documents, and web content can't be. Needs a source link on each question, an LLM judge
      check that the answer is right, and the injection test from the evals, since web pages
      can carry hidden instructions. The agent decides when to search; code decides what's shown.

## Phase 2: Know when it breaks (1 to 2 days)

- [ ] **Error page:** add `app/error.tsx`. **Div writes.**
- [ ] **Real health check:** keep `/health` for "the app is up", and add `/ready`, which also
      checks the database.
- [ ] **Stop leaking details:** `auth_routes.py` returns the raw sign-in error.
- [ ] **Error tracking and an uptime alert.** No names, emails or document text in logs.
- [ ] **Security scans on pull requests:** `pip-audit`, `npm audit` and a secret scan.
- [ ] **Pin Python packages** to exact versions.
- [ ] **Practice recovery once:** roll back Cloud Run and restore a Neon backup.

## Phase 3: Clean up what's repeated (1 to 2 days)

- [ ] **One set of colors.** They're defined in both `tailwind.config.ts` and `globals.css`, and
      `graph/page.tsx` hardcodes 15 more. *Done when:* changing the primary color is a
      one-line edit. **Div writes.**
- [ ] **One set of mastery rules.** The 50 and 70 cutoffs and the point values are repeated
      across `routes.py`, the graph page and the quiz. *Done when:* the backend owns them and
      the frontend shows what it's told.
- [ ] **One list of session and detail options.** Copied across three screens today.
- [ ] **One way to call the API.** `chat/page.tsx` has its own `fetch` and token handling.
- [ ] **Split `routes.py`** (about 550 lines) into documents, progress, goals and chat.
- [ ] **Let people delete** a document and their account, and add a short privacy note.

## Phase 4: Faster, if people are using it

Measure first: log how long each AI request takes.

- [ ] **Save generated artifacts** in Postgres, so reopening one is instant.
- [ ] **Ground chat in the user's documents**, then add eval cases for it.
- [ ] **Stream chat replies.**
- [ ] **Show the landing page without waiting** for the login check.
- [ ] **Try a smaller model** for simple artifacts. Switch only if the eval scores hold up.
- [ ] **Move the token to an `httpOnly` cookie** and add a Content Security Policy.

## Not now

| Idea | Why not | What would change that |
|---|---|---|
| Row Level Security | Only our backend talks to the database, and it checks ownership | The browser queries the database directly |
| Vector search | Each concept already links to its source text | Chat has to search across many documents |
| Kubernetes, queues, microservices | One service handles this easily | Uploads regularly time out |
| Payments, admin roles | Nobody has asked | Someone wants to pay |
