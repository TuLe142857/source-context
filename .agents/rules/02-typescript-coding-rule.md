---
trigger: always_on
glob:
description: TypeScript and React coding rules for the frontend/ directory.
---

The TypeScript, React, styling, i18n and testing rules for `frontend/` live in one file:
[`frontend/AGENTS.md`](../../frontend/AGENTS.md). Read it in full before changing anything in `frontend/`,
and change the rules there, not here, so every agent follows the same copy.

The short version:

- npm only. Before finishing: `npm run lint && npm run build && npm test` from `frontend/`.
- Only the semantic design tokens (`frontend/DESIGN.md`); no raw colours. Every user-facing string goes through `t()`, in both `vi` and `en`.
- API types come from the generated `src/api/schema.d.ts`; never hand-write or invent backend fields.
