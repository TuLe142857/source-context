# source-context · Design rules

The rules every screen of the web app follows. Read this before writing or changing UI.

- **This file is the design standard**, together with `src/styles/tokens.css` (the token values) and the living
  style guide at **`/_ds`** (dev only). Whatever tool a design is drawn in, it lands here first: change this file
  (and `tokens.css` for a token), then the components and `/_ds`, in the same change.
- Coding rules: [`AGENTS.md`](AGENTS.md). Screens and workflow: [`README.md`](README.md).

## 1. Principles

- **Minimalist.** Few colours, hairline borders instead of fills, shadows only on floating layers.
- **One font:** JetBrains Mono for the entire UI (`@fontsource-variable/jetbrains-mono`, with the
  `vietnamese` subset). No second family, no Inter/Geist.
- **Theme:** light / dark / system; default **system**. Choice kept in `localStorage` (`sc-theme`), never on the server.
- **Language:** `vi` / `en`; default (first visit, ignoring the browser language), fallback and source language **`en`**.
  The user's choice is kept in `localStorage`, never on the server.
- **Tokens only.** Components use the semantic tokens below (via Tailwind theme names); never a raw hex
  value, never Tailwind palette colours such as `bg-gray-100` or `text-red-600`.
- **Same markup for light and dark.** Dark mode comes from the `.dark` class on `<html>`; no `dark:` overrides
  for colours that a token already covers.

## 2. Colour tokens

Defined once in `src/styles/tokens.css` (`:root` = light, `.dark` = dark), exposed to Tailwind with `@theme inline`.

| Token              | Use for                                                                     | Light     | Dark      |
| ------------------ | --------------------------------------------------------------------------- | --------- | --------- |
| `--bg`             | Page background and code blocks                                             | `#f0f0f0` | `#0b0b0b` |
| `--surface`        | Cards, tables, inputs, header, menus, dialogs                               | `#ffffff` | `#131313` |
| `--surface-header` | Table and card headers                                                      | `#e8e8e8` | `#0b0b0b` |
| `--subtle`         | Hover, selected nav item, skeleton                                          | `#e5e5e5` | `#1c1c1c` |
| `--border`         | Hairlines, outlines, dividers                                               | `#cacaca` | `#2b2b2b` |
| `--fg`             | Text, primary button fill                                                   | `#171717` | `#ededed` |
| `--muted`          | Secondary text, labels, meta, icons                                         | `#555555` | `#a0a0a0` |
| `--accent`         | Link hover, focus ring, running jobs, info                                  | `#2457d6` | `#80a6ff` |
| `--ok`             | Indexed, success                                                            | `#16743b` | `#5cd18a` |
| `--warn`           | Outdated, needs attention, `requires BE API` tag                            | `#955800` | `#e5ae4a` |
| `--err`            | Failed, destructive, field errors                                           | `#c42727` | `#ff7f7f` |
| `--err-subtle`     | Danger zone background: `color-mix(in srgb, var(--err) 7%, var(--surface))` | derived   | derived   |

### Status → colour

| Status                           | Dot                             | Label (en / vi)                |
| -------------------------------- | ------------------------------- | ------------------------------ |
| `INDEXED` / job `SUCCESS`        | `--ok`                          | Indexed / Đã lập chỉ mục       |
| `INDEXING` / job `PROCESSING`    | `--accent` + progress %         | Indexing / Đang lập chỉ mục    |
| `OUTDATED`                       | `--warn`                        | Outdated / Cũ                  |
| `FAILED`                         | `--err` + "View error" link     | Failed / Lỗi                   |
| `UNINDEXED`                      | hollow circle, `--muted` border | Not indexed / Chưa lập chỉ mục |
| Token active / expired / revoked | `--ok` / `--warn` / `--muted`   | Active / Expired / Revoked     |

Status is never shown by colour alone: always a dot **and** a text label.

## 3. Typography

| Style   | Size / weight / line-height | Use                                |
| ------- | --------------------------- | ---------------------------------- |
| Display | 28 / 600 / 1.25             | `/_ds` title only                  |
| H1      | 22 / 600 / 1.3              | Page title (one per page)          |
| H2      | 16 / 600 / 1.4              | Section title, dialog title        |
| Body    | 13 / 400 / 1.6              | Default text                       |
| Small   | 12 / 400 / 1.6              | Meta, hints, table headers, badges |
| Tag     | 10 / 500                    | `requires BE API` tag only         |

- Monospace text is wide: never give buttons, tabs or columns a fixed width sized for English text;
  long values use `truncate` + a tooltip.
- Check Vietnamese diacritics stack correctly (Ặ Ẫ Ỗ Ữ Ự) and that screens hold at 375px in Vietnamese.

## 4. Space, shape, elevation

- **Spacing scale:** 4 · 8 · 12 · 16 · 24 · 40 · 64 px.
- **Radius:** chip/pill 4 · input and button 6 · table and banner 8 · card and menu 10 · dialog 12 · avatar and switch full.
- **Borders:** 1px `--border` everywhere; dashed only for empty states, hints and the BE API tag.
- **Shadows (floating layers only):** menu `0 12px 32px rgb(0 0 0 / .12)`, dialog `0 20px 48px rgb(0 0 0 / .18)`,
  toast `0 8px 24px rgb(0 0 0 / .10)`. Cards, tables and the header have no shadow.
- **Backdrop** behind dialogs and the mobile sidebar: `rgb(0 0 0 / .28)`.

These values and the layout sizes of §5 are tokens in `tokens.css`, mapped to Tailwind in `theme.css`.
Use the token or its utility; never repeat the value in a component.

| Token                                      | Value                   | Tailwind                                       |
| ------------------------------------------ | ----------------------- | ---------------------------------------------- |
| `--font-family`                            | JetBrains Mono Variable | `font-sans`, `font-mono`                       |
| `--elevation-menu` / `-dialog` / `-toast`  | the shadows above       | `shadow-menu`, `shadow-dialog`, `shadow-toast` |
| `--backdrop`                               | `rgb(0 0 0 / .28)`      | `bg-backdrop`                                  |
| `--header-height`                          | 57px                    | spacing `header` (`h-header`, `top-header` …)  |
| `--content-max-width`                      | 1120px                  | `max-w-content`                                |
| `--sidebar-width` / `--sidebar-rail-width` | 220px / 40px            | `w-sidebar` / `w-rail`                         |

## 5. Layout

| Part           | Rule                                                                                                                                                                                                                                                                                                                  |
| -------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Header         | Full width: logo at the left edge, avatar at the right edge (like the auth pages), padding 24px (16px below 1024px); not boxed in the content column. Sticky `top: 0`, 57px tall (`--header-height`), `z-index: 30`, `--surface` + bottom border. Logo · breadcrumb · avatar. No nav links.                           |
| Breadcrumb     | `source-context / Workspace / <name>` or `source-context / Settings / <page>`; last item is the current page (600 weight), earlier items are links.                                                                                                                                                                   |
| Content        | `max-width: 1120px` (`--content-max-width`), centred (`PageContainer`), on Settings in the space right of the sidebar; padding `40px 24px 64px` (`24px 16px 48px` below 1024px).                                                                                                                                      |
| Workspace tabs | Links, one route per tab, 2px `--fg` underline on the current one, counts in `--muted`.                                                                                                                                                                                                                               |
| Settings       | Sidebar (Account · Tokens · GitHub App) at the left edge of the window, then the content column. Sidebar 220px expanded (`--sidebar-width`) / 40px icon rail (`--sidebar-rail-width`), full-height right divider, sticky at `top: calc(57px + 24px)`, never wraps above the content.                                  |
| Breakpoints    | **1024px:** settings sidebar becomes a rail; expanding it opens an overlay with backdrop. **768px:** tables become two-line lists, card headers wrap, breadcrumb keeps only the last item.                                                                                                                            |
| Tables         | Never let the page scroll sideways. Drop secondary columns as space runs out (e.g. token prefix and last used below 1280px, shown under the name instead); below 768px move the remaining secondary values under the first cell as a second line. Names and ids stay on one line; status labels and results may wrap. |
| z-index        | content 0 · sticky sidebar 1 · overlay backdrop 20 · sidebar overlay 21 · header and menus 30 · dialogs/toasts above (Radix portal).                                                                                                                                                                                  |

## 6. Components

Build on shadcn/ui + Radix; restyle them with the tokens. Every component below is shown on `/_ds`.

| Component         | Rules                                                                                                                                                                                                                                                                                                                                                                            |
| ----------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Button            | Height 40 (default) or 32 (`sm`), radius 6, weight 500. Variants: **secondary** (`--surface` + border, default), **primary** (`--fg` fill, `--bg` text), **danger** (`--err` fill, `--surface` text; only for the final destructive action), **ghost**, **text-danger** (`--err` text, e.g. _Revoke_ in a table). Disabled: 45% opacity, `not-allowed`. Icon 14–16px, gap 6–8px. |
| Icon button       | 28–32px square, `--muted` icon, `--subtle` on hover, **always** `aria-label` (+ `title`).                                                                                                                                                                                                                                                                                        |
| Input             | Height 40, radius 6, `--surface`, border `--border`; focus: border `--fg` + 3px `--subtle` ring. Label above (500), hint below (12, `--muted`), error below (12, `--err`) and border `--err`.                                                                                                                                                                                    |
| Select            | Native-looking dropdown (Radix Select) with a chevron on the right. Use a select, not radios or checkboxes, for single choices in forms (e.g. the MCP scope picker).                                                                                                                                                                                                             |
| Segmented control | Group of 2–3 toggle buttons (`aria-pressed`), 28px high, selected = `--subtle`. Only for the theme (3 icons) and language (VI / EN) pickers in the avatar menu and on the auth pages.                                                                                                                                                                                            |
| Number with unit  | Input with the unit (`days` / `ngày`) fixed inside on the right.                                                                                                                                                                                                                                                                                                                 |
| Switch            | 34×20, on = `--fg` track, off = `--subtle` track + border. Used for _Auto-index_.                                                                                                                                                                                                                                                                                                |
| Badge             | Height 22, radius 11, border, dot + label; status only.                                                                                                                                                                                                                                                                                                                          |
| Pill              | Radius 4, border, 12px; branch names, roles, "default".                                                                                                                                                                                                                                                                                                                          |
| Table             | `--surface`, 1px border, radius 8; header row `--surface-header`, 12px `--muted`; cells 14×16 padding; row hover `--subtle`. Action column right-aligned with a visually hidden header.                                                                                                                                                                                          |
| Repository card   | Radius 10. Header on `--surface-header`: repo name + URL, then branch · commit · status badge · meta; right side: _Auto_ switch, index button, `⋯` menu. Thin 2px progress bar under the header while indexing. Body: one row per project (folder icon · path · language · own status · edit/delete), then _+ Add project_.                                                      |
| Menu              | `--surface`, radius 10, menu shadow, 6px padding; items 8×10 padding, radius 6, icon `--muted`; separator full width; destructive item last in `--err`.                                                                                                                                                                                                                          |
| Avatar menu       | Name + email · Account · Tokens · GitHub App (with status dot) · Theme (3 icons) · Language (VI/EN) · Sign out (`--err`).                                                                                                                                                                                                                                                        |
| Dialog            | Max width 460, radius 12, 24px padding, title H2 + optional subtitle, ✕ top-right, footer right-aligned (_Cancel_ then the action). Destructive dialogs: `role="alertdialog"`, focus _Cancel_ first; deleting a workspace requires typing its name.                                                                                                                              |
| Toast             | Bottom-right, max 3, width 360, 3px left border in the status colour. Success/info auto-hide after 4s (`role="status"`); errors stay (`role="alert"`).                                                                                                                                                                                                                           |
| Banner            | Full-width bordered box in the status colour with icon, text, optional actions and ✕.                                                                                                                                                                                                                                                                                            |
| Empty state       | Dashed border, 44px round icon on `--subtle`, one title, one sentence, at most one action.                                                                                                                                                                                                                                                                                       |
| Skeleton          | `--subtle` bars matching the final layout; shown only after 300ms; never for background refetches.                                                                                                                                                                                                                                                                               |
| Danger zone       | `--err` border on `--err-subtle`; owner only; solid danger button.                                                                                                                                                                                                                                                                                                               |
| Token reveal      | Shown once after creation: token in a code box + _Copy_, warning that it will not be shown again.                                                                                                                                                                                                                                                                                |
| Code block        | `--bg` background, border, radius 8, copy button; commands use `uvx source-context-mcp …`.                                                                                                                                                                                                                                                                                       |
| BE API tag        | `requires BE API: <field>` — 10px, `--warn` text, 1px dashed `--warn` border, radius 4. Place it right next to any value the backend does not return yet, which shows `—` meanwhile (never made-up data); remove it when the API ships. In a table header it may wrap over two lines (`<BeApiTag wrap>`) so the column can stay narrow.                                          |

### Where the components live

| Layer              | Path                                 | Contents                                                                                                                                                                                                                                                                     |
| ------------------ | ------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Primitives         | `src/components/ui/`                 | button, icon-button, input, textarea, label, select, switch, badge, pill, status-dot, dialog, alert-dialog, dropdown-menu (incl. segment items), tabs, table, card, separator, skeleton, sonner                                                                              |
| Patterns           | `src/components/patterns/`           | PageContainer, PageHeader, TabNav, SidebarLink, SegmentedControl, FormField, FormError, InputWithUnit, Banner, EmptyState, LoadError, NotFoundState, DangerZone, ConfirmDeleteDialog, CodeBlock, StatusLabel, ProgressBar, BeApiTag, Delayed, PageSkeleton, Logo, GitHubIcon |
| Feature components | `src/features/<feature>/components/` | Screen-specific blocks built from the two layers above (RepositoryCard, AddRepositoryDialog, McpGuide …)                                                                                                                                                                     |

Toasts go through `notify` (`src/lib/notify.tsx`): success/info hide after 4s with `role="status"`, errors stay with `role="alert"` and a close button.
Every pattern above is shown on `/_ds` in both themes.

## 7. Copy and i18n

- No hard-coded user-facing strings in components; every string is an i18n key with both `vi` and `en`.
- API errors are shown by **error code** (`errors:<code>`), never the raw backend message.
- Product terms: **Workspace**, **Repository** (one tracked branch), **Project** (folder + language inside a repository),
  **Token** (menu, sidebar, breadcrumb) / **Personal Access Token** (page title). Do not write "API token".
- Sentence case for buttons and titles; destructive buttons name the action (_Delete repository_, _Revoke token_).

## 8. Accessibility

- Focus ring: 2px `--accent`, 2px offset, on every interactive element (`:focus-visible`).
- Icon-only controls have `aria-label`; status uses dot **and** text.
- Dialogs trap focus, close on Esc, return focus to the trigger. Menus close on Esc and outside click.
- Body text contrast ≥ 4.5:1 in both themes (the tokens above satisfy this); do not lighten `--muted`.

## 9. Don't

- Don't use raw colours, Tailwind palette colours or new tokens without adding them here and to `/_ds`.
- Don't add shadows to cards, tables or the header.
- Don't put theme or language toggles in the header (they live in the avatar menu; auth pages keep them top-right).
- Don't use checkboxes or radio pills for single choices from a known list — use a select.
- Don't hide missing backend data silently — use the BE API tag.

`npm run lint` enforces part of this: `scripts/check-design.ts` rejects raw colours, palette colours and arbitrary
font sizes in components; `scripts/check-locales.ts` requires the same keys in `vi` and `en`; ESLint
(`eslint-plugin-i18next`) rejects literal JSX text outside tests and `/_ds`.
