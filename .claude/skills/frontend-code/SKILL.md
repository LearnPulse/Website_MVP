---
name: frontend-code
description: Use when writing, changing or reviewing anything in frontend/, including Next.js pages, React components, hooks, styling, colors, theme and mobile layout.
---

# Frontend code

## Where things go

| Folder | Holds |
|---|---|
| `app/` | Pages: load data, arrange components. Little else |
| `components/ui/` | Basic pieces: button, card, input |
| `components/<feature>/` | Pieces of one feature |
| `hooks/` | State and data loading shared by components |
| `lib/api-client.ts` | The only place that calls the backend |
| `lib/types.ts` | Types that match the backend's responses |

## Rules

- **Function components and hooks, not classes.** Reuse by composing small components.
- **Server components by default.** Add `"use client"` only for state, effects or browser APIs.
- **No `fetch` or token handling in components.** Go through `api-client.ts`.
- **No `any`.** Fix the type instead.
- **The backend owns the rules.** Show the state it returns; don't recalculate mastery here.
- **Every screen that loads data has four states:** loading, empty, error and ready.
- **Split a component** when it does two jobs, not because it reached a line count.

## Design

- **Colors, fonts, sizes, radius and shadows come from `tailwind.config.ts`.** Use names such as
  `bg-surface` and `text-dim`. Never put a hex code or `bg-[#...]` in a component. Need a new
  color? Add a name there first. Third-party logos are the exception.
- **Use `components/ui/` first.** Extend a piece there before making a similar one.
- **Phone first.** Write the small layout, then add `md:` and `lg:`. Check at 375px.
- **Accessible:** real buttons and labels, visible focus, 44px touch targets, and meaning that
  never depends on color alone.

## Before finishing

Run `npx tsc --noEmit` and `npm run build`, and look at the page at 375px and 1280px wide.
