# Design snapshot

Snapshot of the Claude Design canvas **"Source Context UI"**, taken 2026-12-10.

- Live canvas: https://claude.ai/artifact/Jfa8ZtZrAe9P83UcwefH5i (private to its owner; needs Claude to open or edit)
- The design standard is [`../DESIGN.md`](../DESIGN.md) + `src/styles/tokens.css` + the `/_ds` page, not this snapshot.

**Reference only.** Every screen has been built from these files; they are kept for the screens that still show mock
data (for example the connected GitHub App page) and for anyone who wants to see the original intent. They are not
updated when the canvas or the app changes, and when they disagree with `DESIGN.md` or the code, the snapshot is wrong.

Any coding agent can read them as plain text (HTML + CSS). **They do not open in a browser**: they need the canvas
runtime (`support.js`), which is not part of the snapshot.

## How to read a `.dc.html` file

Each artboard is one HTML file. It does not run outside the canvas, but every visual decision is readable in it:

| Part                   | What it holds                                                                                                                                                                    |
| ---------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `<helmet><style>`      | The CSS for that screen: token values (`.sc` = light, `.sc.dark` = dark) and component classes (`.btn`, `.btn-p`, `.btn-d`, `.in`, `.ib`, `.mi`, `.si`, `.badge`, `.be`, `.t` …) |
| Body markup            | Layout, spacing, borders, radii and states, as inline styles                                                                                                                     |
| `{{t.key}}`            | A translated string; the `dict()` method in the script holds both `vi` and `en` text                                                                                             |
| `<sc-if>` / `<sc-for>` | Conditional and repeated blocks (open menus, dialog steps, list rows)                                                                                                            |
| `data-props`           | Canvas "tweaks": the states a screen can show (`theme`, `lang`, `menu`, `sidebar`, `rowMenu`, `step` …)                                                                          |
| `renderVals()`         | Mock data and interaction logic for the prototype only; not an implementation reference                                                                                          |

Mock data (names like `ptit-lab/backend`, dates, counts) is illustrative.
A dashed orange tag **`requires BE API: <field>`** marks data the backend does not return yet.

## Artboards ↔ routes

| File                        | Route / use                        | Notes                                                                          |
| --------------------------- | ---------------------------------- | ------------------------------------------------------------------------------ |
| `Main.dc.html`              | `/workspaces`                      | Avatar menu open by default (tweak `menu`), MCP token hint (tweak `tokenHint`) |
| `Repositories.dc.html`      | `/workspaces/:id/repositories`     | Repository cards with their projects; `⋯` menu per card (tweak `rowMenu`)      |
| `WorkspaceOverview.dc.html` | `/workspaces/:id/overview`         | Details, indexing summary, danger zone                                         |
| `WorkspaceMembers.dc.html`  | `/workspaces/:id/members`          | Add by email, members table                                                    |
| `WorkspaceJobs.dc.html`     | `/workspaces/:id/indexing`         | Indexing job history with pagination                                           |
| `ChangePassword.dc.html`    | `/settings/account`                | Account details (read-only) + change password                                  |
| `Tokens.dc.html`            | `/settings/tokens`                 | Token table, one-time token reveal, MCP setup guide (agent × scope)            |
| `TokensNarrow.dc.html`      | `/settings/tokens` below 1024px    | Settings sidebar collapsed to an icon rail                                     |
| `TokensNarrowOpen.dc.html`  | `/settings/tokens` below 1024px    | Sidebar opened as an overlay                                                   |
| `GitHubApp.dc.html`         | `/settings/github` (connected)     | Connection details, manage/unlink, recent activity                             |
| `GitHubAppSetup.dc.html`    | `/settings/github` (not connected) | Install call to action                                                         |
| `Login.dc.html`             | `/login`                           |                                                                                |
| `Register.dc.html`          | `/register`                        | Two steps: email → OTP + account (tweak `step`)                                |
| `ForgotPassword.dc.html`    | `/forgot-password`                 | Three steps (tweak `step`)                                                     |
| `Dialogs.dc.html`           | —                                  | Every dialog of the app on its backdrop                                        |
| `States.dc.html`            | —                                  | Toasts, GitHub return banners, empty, loading, error, 404, session expired     |
| `Foundations.dc.html`       | `/_ds`                             | Tokens, type, components, patterns, layout rules                               |
| `canvas.json`               | —                                  | Canvas layout (board positions, sticky notes)                                  |
