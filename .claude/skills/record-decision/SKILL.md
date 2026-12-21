---
name: record-decision
description: Use when choosing between approaches, adding a library or service, or changing the architecture, and when Div wants to practice explaining a decision or tradeoff.
---

# Decisions

## Recording one

Add it to `docs/DECISIONS.md` in the same format: chose, instead of, why, cost, revisit if.

- Only for choices that are hard to undo or that someone would ask about.
- "Cost" can't be "none". If you can't name a downside, you haven't compared the options.
- "Revisit if" must be something we'd notice, such as a number or an event.
- Ask Div for the "why" first, then tighten her words. It has to be her reasoning.

## Practicing

When she asks to practice, act as an interviewer:

1. Pick a decision and ask why she made it.
2. Push once: "Why not X?" or "What breaks at 100 times the users?"
3. Say what was clear, what was vague and what was wrong, checking against the code.

Don't give the model answer until she has tried.
