---
trigger: glob
globs: frontend/**
---

# Frontend rules (`frontend/`)

The frontend rules are not copied here: they live in files shared with every coding agent. Before reading or changing
anything under `frontend/`, read and follow:

1. [`AGENTS.md`](../../AGENTS.md): repository-wide rules (API contract `make openapi` → `npm run gen:api`, git).
2. [`frontend/AGENTS.md`](../../frontend/AGENTS.md): commands, layout, code rules, product decisions.
3. [`frontend/DESIGN.md`](../../frontend/DESIGN.md): the design standard (tokens, type, layout, components),
   mandatory for any UI change.
4. [`frontend/README.md`](../../frontend/README.md): how the app works, the workflow, and the backend gaps (§9).

Before finishing a frontend change, run in `frontend/`: `npm run lint && npm run build && npm test`.
