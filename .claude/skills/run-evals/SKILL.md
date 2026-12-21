---
name: run-evals
description: Use when changing a prompt, AI model, output check or anything in backend/evals/, when adding eval cases, or when asked how good the AI output is.
---

# Evals

Tests ask "does the code work?" Evals ask "is the AI's output any good?" The metrics are
explained at the top of `backend/evals/run.py`.

## Changing a prompt or model

1. Run the evals on the current version first. That's the baseline. Each run costs money, so
   ask before starting one.
2. Change one thing.
3. Run them again with the same `--repeat`, and compare every metric, not just the one you wanted
   to improve.
4. Read the "check this" lines. Decide whether the app or the judge was wrong.
5. Keep the change only if it helped. Small differences between runs are noise: use more repeats
   before believing one.

## Adding a case

- Add one when a real user hits bad output, or for a kind of document we don't cover.
- Say in `why` what it would catch. Skip it if another case already does.
- `false_statement` must be clearly contradicted by the document.
- Never use a real user's document.

## Don't

- Lower a threshold to get a pass. If it's wrong, record why with the `record-decision` skill.
- Quote a score without the number of runs and the model used.
- Trust "grounded" when the "judge" score is low.
