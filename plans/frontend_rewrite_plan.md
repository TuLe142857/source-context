# Frontend Rewrite Plan — Theme, i18n, Design System

> Viết lại `frontend/` trên nền Vite + React + TypeScript, thêm theme sáng/tối, đa ngôn ngữ (vi/en), và chuẩn bị chỗ chứa design system để UI thiết kế bằng Claude Design được áp dụng nhất quán về sau.
>
> Tài liệu nghiệp vụ: [`frontend_rewrite_requirements.md`](frontend_rewrite_requirements.md) (màn hình, hành vi) + `backend/openapi/openapi.json` (endpoint). Plan cũ `frontend_dev_plan.md` (mô hình có Branch/hierarchy) đã bị xoá vì không còn khớp backend; xem lịch sử git nếu cần.

---

## 1. Hiện trạng (đã khảo sát)

| Mục | Hiện tại | Ghi chú |
|---|---|---|
| Quy mô | 77 file, ~6.6k dòng TSX/TS | 7 page, 11 component workspace, 14 shadcn primitive |
| Build | Vite 8, React 19, TS 6, ESLint 10 | Giữ |
| Style | Tailwind v4 + shadcn (`radix-nova`), `index.css` tự viết | **Chỉ có dark**: `:root` và `.dark` giống hệt nhau; `.glass-*`, `.gradient-btn` dùng mã hex trực tiếp |
| State | Redux Toolkit chỉ giữ `auth.user` | Trùng với query `['auth','me']` của React Query |
| Data | React Query 5 + axios (`src/api/http.ts`: unwrap envelope, refresh token dùng chung 1 promise, session-expired handler) | Logic tốt, **port gần như nguyên vẹn** |
| Theme | `next-themes` đã cài nhưng không dùng; `<Toaster theme="dark">` cứng | |
| i18n | Không có; ~1000 ký tự tiếng Việt hardcode trong `src/`; lỗi hiển thị thẳng `error.message` của backend | |
| Form | `useState` tự viết, validate thủ công | |
| Font | Cài `@fontsource-variable/geist` nhưng `body` dùng `'Inter'` (không được load) | |
| Test | Không có | |
| Khác | `src/api/http.ts:126` có comment bị dán lỗi (`the accelet sessionExpiredHandler...ss cookie`); `frontend/README.md` vẫn là template Vite; `.agents/rules/02-typescript-coding-rule.md` rỗng | |

---

## 2. Tech stack

### Giữ nguyên
Vite, React 19, TypeScript, Tailwind CSS v4 (`@tailwindcss/vite`), TanStack Query 5 (+ devtools), axios, React Router 7, shadcn/ui + Radix, `class-variance-authority` + `clsx` + `tailwind-merge`, lucide-react, sonner, tw-animate-css.

### Đề xuất thay đổi

| # | Thay đổi | Lý do | Mức độ |
|---|---|---|---|
| 1 | **Bỏ Redux Toolkit** (`@reduxjs/toolkit`, `react-redux`, `src/store/`) | Store chỉ chứa `user`, đã có trong cache React Query. Dùng `useCurrentUserQuery()` làm nguồn duy nhất; `session.ts` gọi `queryClient.setQueryData(ME_QUERY_KEY, null)` thay cho `dispatch(logout())`. Theme và ngôn ngữ có provider riêng nên không cần global store. Khi nào thật sự có client state phức tạp thì thêm **Zustand** (nhẹ, có `persist`). | Khuyên làm |
| 2 | **Thêm `react-hook-form` + `zod` + `@hookform/resolvers`** | Form đăng ký OTP, đổi mật khẩu, thêm repository/project... đang validate tay. Schema zod dùng lại được cho type, và message lỗi map sang key i18n. | Khuyên làm |
| 3 | **Thêm `i18next` + `react-i18next`** (không cần `i18next-browser-languagedetector`: ngôn ngữ mặc định luôn là `en`, chỉ đọc lựa chọn đã lưu trong `localStorage`) | Chuẩn phổ biến, hỗ trợ namespace, plural, lazy load, type-safe key. (Phương án nhẹ hơn: Lingui — biên dịch lúc build, nhưng cần thêm macro/Babel và ecosystem nhỏ hơn.) | Bắt buộc |
| 4 | **Bỏ `next-themes`, tự viết `ThemeProvider` (~50 dòng) + script inline trong `index.html`** | Trong SPA, `<script>` mà next-themes chèn qua React không chạy, nên chống nháy (FOUC) không có tác dụng. Script inline đặt class `dark` trước lần paint đầu tiên. | Khuyên làm |
| 5 | **Thêm `openapi-typescript`** (`npm run gen:api` → `src/api/schema.d.ts` từ `backend/openapi/openapi.json`) | Type request/response sinh tự động, không lệch backend. Hàm gọi API vẫn viết tay vì phải đi qua interceptor của `http.ts`. (Orval sinh luôn hook React Query nhưng thay đổi nhiều hơn, chưa cần.) | Khuyên làm |
| 6 | **Thêm Vitest + Testing Library + MSW** | Test interceptor refresh token, ThemeProvider, form, kiểm tra key i18n đủ giữa vi/en. Playwright cho E2E smoke để sau. | Khuyên làm |
| 7 | **Thêm Prettier + `prettier-plugin-tailwindcss`** | Sắp xếp class Tailwind thống nhất, review diff dễ hơn. | Nên làm |
| 8 | **Font: JetBrains Mono cho toàn bộ giao diện** (`@fontsource-variable/jetbrains-mono`, có subset **vietnamese**); bỏ `@fontsource-variable/geist` và khai báo `'Inter'` không được load | `--font-sans` và `--font-mono` cùng trỏ về `'JetBrains Mono Variable'`, fallback `ui-monospace, SFMono-Regular, Menlo, monospace`. Vì font đơn cách (monospace) chiếm chỗ rộng hơn: cỡ chữ body **13px** (theo design), `line-height` 1.6 cho đoạn văn, nút/tab/cột bảng không đặt độ rộng cố định theo text tiếng Anh, chuỗi dài dùng `truncate` + tooltip. Kiểm tra màn tiếng Việt ở 375px và dấu chồng (ặ, ỗ, ữ). | Đã chốt |
| — | *Không đổi:* React Router → TanStack Router | Type-safe route hay nhưng app nhỏ, React Router 7 đủ dùng. | Không cần |

---

## 3. Cấu trúc thư mục mới (feature-based)

```
frontend/
├── CLAUDE.md                   # quy tắc cho AI agent (xem §6)
├── DESIGN.md                   # đặc tả design system (xem §6)
├── index.html                  # + script inline chống nháy theme
├── scripts/
│   ├── check-locales.ts        # so khớp key vi ↔ en
│   └── check-design.ts         # chặn hex / arbitrary color trong .tsx
└── src/
    ├── main.tsx
    ├── app/
    │   ├── providers.tsx       # QueryClient, Theme, I18n (Suspense), Toaster
    │   ├── router.tsx
    │   └── layouts/            # AppLayout, AuthLayout
    ├── styles/
    │   ├── index.css           # chỉ @import các file dưới
    │   ├── tokens.css          # ★ nguồn duy nhất cho màu/typography/spacing/radius/shadow/motion (light + dark)
    │   ├── theme.css           # @theme inline: map token → utility Tailwind
    │   └── base.css            # @layer base, scrollbar, focus ring
    ├── i18n/
    │   ├── index.ts            # init i18next
    │   ├── i18next.d.ts        # type-safe key
    │   └── locales/{vi,en}/{common,auth,workspace,repository,project,tokens,indexing,errors,validation}.json
    ├── theme/
    │   ├── ThemeProvider.tsx
    │   └── ThemeToggle.tsx
    ├── api/                    # http.ts (port), schema.d.ts (sinh tự động), *.api.ts
    ├── components/
    │   ├── ui/                 # shadcn primitives — nơi DUY NHẤT định nghĩa style gốc
    │   └── patterns/           # PageHeader, EmptyState, ConfirmDialog, StatusBadge, DataTable, FormField...
    ├── features/
    │   ├── auth/{api,hooks,components,pages,schemas}
    │   ├── workspaces/...
    │   ├── repositories/...
    │   ├── projects/...
    │   ├── indexing/...
    │   └── tokens/...
    ├── lib/                    # utils, errors, format (theo locale), queryClient, session
    └── dev/
        └── DesignSystemPage.tsx  # style guide sống, chỉ có ở dev (/_ds)
```

Quy tắc phụ thuộc: `features/*` được import `components/*`, `lib`, `api`, `i18n`, `theme`; **không** import lẫn nhau, trừ qua `index.ts` công khai của feature.

---

## 4. Theme sáng/tối

**Lựa chọn của user:** `light` | `dark` | `system` (mặc định `system`). Lưu ở `localStorage['sc-theme']`.

1. **`index.html`** — script inline chạy trước bundle:
   ```html
   <script>
     (function () {
       try {
         var p = localStorage.getItem('sc-theme') || 'system';
         var dark = p === 'dark' || (p === 'system' && matchMedia('(prefers-color-scheme: dark)').matches);
         var r = document.documentElement;
         r.classList.toggle('dark', dark);
         r.style.colorScheme = dark ? 'dark' : 'light';
       } catch (e) {}
     })();
   </script>
   ```
2. **`ThemeProvider`** — context `{ preference, resolvedTheme, setPreference }`; khi `preference === 'system'` thì lắng nghe `matchMedia(...).addEventListener('change')`; mọi thao tác `localStorage` bọc `try/catch`. Đồng bộ giữa các tab qua sự kiện `storage`.
3. **CSS** — `@custom-variant dark (&:where(.dark, .dark *));`. `tokens.css` khai báo `:root { ... }` (light) và `.dark { ... }` (dark) cho **cùng một bộ tên semantic token**. Component chỉ dùng `bg-background`, `text-muted-foreground`, `border-border`... và gần như không cần viết `dark:`.
4. Sonner `<Toaster theme={resolvedTheme} />`; `<meta name="theme-color">` cập nhật theo theme.
5. **`ThemeToggle`** (Sáng / Tối / Theo hệ thống) đặt trong user menu và ở góc trang auth.
6. Không lưu preference lên server (đã chốt): theme và ngôn ngữ chỉ lưu trên trình duyệt.

---

## 5. Đa ngôn ngữ (vi / en)

1. **Khởi tạo** — `supportedLngs: ['vi','en']`, `fallbackLng: 'en'` (đã chốt), locale nguồn để sinh type là `en`, `lng` = `localStorage['sc-lang']` nếu hợp lệ, ngược lại **luôn là `en`** (không dò `navigator`; đã chốt). Namespace `common` load sẵn; các namespace khác lazy load bằng `i18next-resources-to-backend` + `import()` để Vite tách chunk.
2. **Type-safe key** — `i18next.d.ts` khai báo `CustomTypeOptions.resources = typeof en` → gõ sai key là lỗi TypeScript.
3. **Quy ước key** — `namespace:area.element`, ví dụ `workspace:list.emptyTitle`, `auth:login.submit`. Không ghép chuỗi; dùng interpolation `{{count}}` và plural (`_one`/`_other`).
4. **Lỗi API** — `getErrorMessage(err)` tra `errors:${err.code}` (theo `ErrorCode` của backend); nếu thiếu key mới dùng `err.message`. Bỏ chuỗi tiếng Việt cứng trong `http.ts` (`'Phiên đăng nhập đã hết hạn...'`), thay bằng `ErrorCode.SESSION_EXPIRED` để UI tự dịch.
5. **Validation** — schema zod dùng message là key (`'validation:password.min'`); component `FormMessage` gọi `t()`.
6. **Ngày giờ / số** — `lib/format.ts` nhận locale: `Intl.DateTimeFormat`, `Intl.RelativeTimeFormat`, `Intl.NumberFormat` theo `i18n.resolvedLanguage`.
7. **Đồng bộ** — khi đổi ngôn ngữ thì cập nhật `<html lang>`, axios gửi header `Accept-Language` (backend có thể dịch sau này), lưu `localStorage['sc-lang']`.
8. **Chọn ngôn ngữ và theme** nằm trong menu avatar (đã đăng nhập) và ở góc trên các trang xác thực; không đặt trên header.
9. **Chặn hardcode** — ESLint `eslint-plugin-i18next` (`no-literal-string`, mode `jsx-only`); `scripts/check-locales.ts` chạy trong `npm run lint` để báo key thiếu/thừa giữa vi và en.

---

## 6. Lưu design style trong repo (để các lần phát triển sau dùng chung)

Nguyên tắc: **repo là nguồn sự thật**. Claude Design dùng để khám phá và thiết kế; kết quả được "chốt" vào repo dưới 4 lớp, mỗi lớp có một chủ:

| Lớp | File | Ai đọc | Nội dung |
|---|---|---|---|
| 1. Token | `src/styles/tokens.css` (+ `theme.css`) | Trình duyệt, Tailwind | Giá trị thật: màu, font, cỡ chữ, spacing, radius, shadow, motion — đủ cho light và dark |
| 2. Primitive | `src/components/ui/*` | Code | shadcn đã restyle theo design; variant khai báo bằng `cva` |
| 3. Pattern | `src/components/patterns/*` | Code | Khối dùng lại cho mọi màn: header trang, empty state, bảng, badge trạng thái indexing... |
| 4. Đặc tả | `frontend/DESIGN.md` | Người + AI | Lý do và quy tắc: khi nào dùng gì, những điều nên/không nên làm |

### 6.1 Token — hai tầng
```css
/* tokens.css */
:root {
  /* primitive: chỉ tokens.css được dùng */
  --gray-50: oklch(...); ... --brand-500: oklch(...);

  /* semantic: component chỉ dùng tầng này */
  --background: var(--gray-50);
  --surface: ...;  --surface-raised: ...;
  --foreground: ...;  --muted-foreground: ...;
  --primary: var(--brand-500);  --primary-foreground: ...;
  --border: ...;  --ring: ...;
  --success: ...; --warning: ...; --danger: ...; --info: ...;
  /* domain */
  --status-indexing: ...; --status-indexed: ...; --status-failed: ...;
  /* type, space, shape, motion */
  --font-sans: ...; --text-sm: ...; --radius: ...; --shadow-md: ...; --ease-standard: ...;
}
.dark { /* chỉ gán lại semantic, không đổi tên */ }
```
Muốn đổi giao diện thì chỉ sửa token, không sửa component. Dùng `oklch` để dải màu light/dark đều nhau.

### 6.2 `DESIGN.md` — khung đề xuất
1. Tinh thần thiết kế (3–5 câu: công cụ dev, nhiều dữ liệu, đọc nhanh...)
2. Bảng màu theo **vai trò** (tên token → dùng khi nào), có ảnh chụp light/dark
3. Typography scale, quy tắc tiếng Việt (line-height ≥ 1.5 cho body, không viết hoa toàn bộ câu tiếng Việt dài)
4. Spacing, layout grid, breakpoint, mật độ (bảng/list)
5. Hình khối: radius, border, elevation, motion (thời lượng, easing, `prefers-reduced-motion`)
6. Component: liệt kê primitive + pattern, mỗi cái có *dùng khi / không dùng khi*
7. Trạng thái: loading (skeleton), empty, error, disabled, "Sắp có" (template)
8. Nội dung: giọng văn vi/en, cách viết nút, độ dài chuỗi (tiếng Việt thường dài hơn tiếng Anh 20–30%)
9. Accessibility: tương phản ≥ 4.5:1 ở **cả hai** theme, focus ring, hỗ trợ bàn phím
10. Do / Don't có ví dụ code
11. Changelog design (ngày, thay đổi, link artifact Claude Design)

### 6.3 Để AI agent tuân thủ
- **`frontend/CLAUDE.md`** (Claude Code tự đọc khi làm việc trong `frontend/`) — ngắn gọn, mang tính mệnh lệnh:
  - Đọc `DESIGN.md` trước khi làm UI.
  - Chỉ dùng semantic token / utility Tailwind sinh từ token; không viết hex, `rgb()`, `bg-[#...]`, `text-[13px]`.
  - Ưu tiên `components/patterns` → `components/ui`; cần primitive mới thì thêm qua `npx shadcn add` rồi restyle bằng token.
  - Mọi chuỗi hiển thị phải dùng `t()`, thêm key vào **cả** `vi` và `en`.
  - Mỗi màn mới phải kiểm tra: light + dark, vi + en, màn hình hẹp 375px.
- Điền `.agents/rules/02-typescript-coding-rule.md` (đang rỗng) trỏ về cùng nội dung, để agent khác cũng theo.

### 6.4 Cưỡng chế bằng công cụ
- `scripts/check-design.ts`: báo lỗi khi `.tsx` chứa mã hex, `rgb(`, hoặc arbitrary value màu/cỡ chữ (`-[#`, `text-[`).
- ESLint `eslint-plugin-better-tailwindcss` (hỗ trợ Tailwind v4): chặn class không tồn tại và class bị cấm.
- **Style guide sống** `/_ds` (chỉ build ở dev): hiển thị toàn bộ token, primitive, pattern, có nút chuyển theme/ngôn ngữ. Đây là nơi so với bản thiết kế. (Có thể thay bằng Storybook sau nếu cần tài liệu tách riêng.)

### 6.5 Quy trình với Claude Design
> Lưu ý: Claude Design bản standalone (claude.ai/design) đóng ngày **14/12/2026** và chuyển vào Claude (artifact loại Design + Design System). Nên tạo design system mới trong Claude, đừng bắt đầu trên bản standalone.

1. **Gieo nền** — sau Phase 1, tạo design system trong Claude từ `DESIGN.md` bản nháp + codebase (để Claude Design biết các component đang có: Dialog, Tabs, Table, Badge...).
2. **Thiết kế** — thiết kế từng màn chính (auth, danh sách workspace, chi tiết workspace và các tab, tokens) **ở cả light và dark**, với text thật bằng tiếng Việt (bản dài hơn) và tiếng Anh.
3. **Bàn giao vào repo** — chép giá trị token cuối cùng vào `tokens.css`, cập nhật `DESIGN.md` (thêm link artifact vào changelog), lưu vài ảnh tham chiếu vào `frontend/design/screens/` (PNG nhỏ, chỉ các màn chốt).
4. **Áp dụng** — Claude Code restyle `components/ui` → `components/patterns` → kiểm tra `/_ds` → mới chạm đến page.
5. **Về sau** — mọi thay đổi style bắt đầu bằng PR sửa `tokens.css` / `DESIGN.md`; design system bên Claude cập nhật theo repo, không làm ngược lại.

---

## 7. Lộ trình (phases)

Design đã xong (xem `frontend/DESIGN.md` và `frontend/design/`), nên token, `ui/` và `patterns/` được dựng **theo design ngay từ Phase 1**, không qua bước shadcn mặc định.

| Phase | Nội dung | Xong khi |
|---|---|---|
| **0. Chuẩn bị** | ~~Chốt các quyết định ở §8~~ (đã chốt hết); sửa comment lỗi ở `http.ts:126`; thêm Prettier, Vitest; script `gen:api` | `npm run lint && npm run build && npm test` chạy được |
| **1. Nền móng** | Cấu trúc thư mục §3; `app/providers.tsx`; tách `styles/` (`tokens.css` theo bảng token trong `DESIGN.md`); ThemeProvider + script inline; i18n init + 2 locale `common`; bỏ Redux và next-themes; restyle `components/ui` theo design; trang `/_ds` theo artboard Foundations | Chuyển theme/ngôn ngữ không nháy, giữ lựa chọn sau khi reload; `system` đổi theo OS ngay |
| **2. Lõi dữ liệu** | Port `http.ts`, `session.ts`, `queryClient.ts` (bỏ dispatch Redux); type từ `openapi-typescript`; `getErrorMessage` theo `errors:*`; `Accept-Language`; test interceptor (refresh 1 lần, nhiều request đồng thời, hết phiên) bằng MSW | Test interceptor pass |
| **3. App shell** | AppLayout (header sticky: logo · breadcrumb · menu avatar), AuthLayout, SettingsLayout (sidebar thu gọn được), route theo requirements §6.1, ProtectedRoute, 404, ErrorBoundary theo route, toast | Điều hướng đầy đủ ở cả 4 tổ hợp theme × ngôn ngữ |
| **4. Port tính năng** | Lần lượt: auth (login, register OTP, forgot/reset) → workspaces (list, 4 tab) → repositories/projects (dạng thẻ) → indexing → settings (tài khoản, token + hướng dẫn MCP, GitHub App). Mỗi màn đối chiếu artboard tương ứng trong `frontend/design/canvas/`; dữ liệu backend thiếu thì gắn nhãn `requires BE API`. Mỗi form dùng RHF + zod, mỗi chuỗi có key vi/en. Đối chiếu lại `openapi.json` sau đợt flatten | Đạt mức chức năng như bản cũ; `check-locales` và `check-design` sạch |
| **5. Rà soát design** | So từng page với artboard ở cả 4 tổ hợp theme × ngôn ngữ và ở 1024px / 768px / 375px; cập nhật `DESIGN.md` nếu có quy tắc mới | Page không còn style riêng ngoài layout; `/_ds` khớp artboard Foundations |
| **6. Hoàn thiện** | E2E smoke (Playwright, tuỳ chọn); kiểm tra a11y (tương phản cả 2 theme); viết lại `frontend/README.md`; xoá code cũ | PR merge vào `master` |

Cách làm: viết lại ngay tại `frontend/` trên nhánh riêng (ví dụ `refactor/frontend-rewrite`), mỗi phase một PR nhỏ để app luôn chạy được.

---

## 8. Quyết định

1. **Ngôn ngữ**: mặc định **luôn là `en`** (không theo trình duyệt), fallback **`en`**; người dùng đổi thì lưu `localStorage`. ✅
2. **Bỏ Redux**: có — rủi ro thấp, xem §8.1. ✅
3. **Style guide**: trang `/_ds` trong app trước, Storybook để sau nếu cần. ✅
4. **Lưu theme/ngôn ngữ lên server**: **không**. ✅
5. **Font**: **JetBrains Mono cho toàn bộ giao diện** (có tiếng Việt). Báo cho Claude Design ràng buộc này khi tạo design system. ✅

### 8.1 Bỏ Redux — rủi ro và cách xử lý

Redux hiện chỉ dùng ở 6 file: `main.tsx`, `lib/session.ts`, `hooks/useAuth.ts`, và 3 component đọc `user` qua `useSession()` (`Navbar`, `OverviewPanel`, `RepositoriesPanel`).

| Rủi ro | Cách xử lý |
|---|---|
| `useSession()` trả `user` đồng bộ; đổi sang `useQuery` thì kiểu trở thành `User \| undefined`, component phải xử lý trường hợp chưa có | `ProtectedRoute` chỉ render khi đã có user, rồi đưa xuống qua hook `useCurrentUser()` (đọc cache, ném lỗi nếu gọi ngoài vùng đã đăng nhập) → component luôn nhận `User` |
| Component khác gọi query `me` với option khác có thể kích hoạt refetch ngoài ý muốn | Chỉ một hook `useCurrentUserQuery` có `queryFn`; nơi khác chỉ đọc cache |
| Khi hết phiên: xoá cache trong lúc trang bảo vệ còn mount → query chạy lại → lại 401 | Giữ thứ tự như code cũ: điều hướng tới `/login` trước, xoá cache sau |
| Mất Redux DevTools | React Query Devtools xem được cache `['auth','me']` |
| Sau này cần state phía client dùng chung (wizard nhiều bước, workspace đang chọn...) | Thêm Zustand lúc đó; URL search params cho state nên chia sẻ được qua link |

---

## 9. Trạng thái và bước tiếp theo (cập nhật 10/12/2026)

**Đã xong** (nhánh `frontend`, mỗi phase một commit, chưa push)
- Phase 0 – công cụ: Prettier, Vitest + Testing Library + MSW, `gen:api` (openapi-typescript).
- Phase 1 – nền móng: tokens/theme/base CSS, JetBrains Mono, ThemeProvider + script chống nháy, i18n vi/en, bỏ Redux và next-themes, restyle `components/ui`, trang `/_ds`.
- Phase 2 – lõi dữ liệu: kiểu API lấy từ `schema.d.ts`, lỗi hiển thị theo mã (`errors:*`), `Accept-Language`, test interceptor refresh token.
- Phase 3 – khung ứng dụng: route theo requirements §6.1, header + breadcrumb + menu avatar, layout Auth/Settings (sidebar thu gọn, overlay < 1024px), 404, error boundary.
- Phase 4 – port toàn bộ màn hình theo design (auth, workspace, repository/project, lịch sử lập chỉ mục, cài đặt tài khoản/token/GitHub App); dữ liệu backend thiếu lấy từ `src/mocks/beApi.ts` kèm nhãn `requires BE API`; xoá code cũ; `npm run lint` chạy thêm `check-locales`, `check-design` và eslint-plugin-i18next.
- Phase 5 – rà soát design ở 1440/1024/768/375px × 2 theme × 2 ngôn ngữ: không còn cuộn ngang, bảng rút cột theo bề rộng; `/_ds` có đủ pattern; cập nhật `DESIGN.md`.
- Phase 6 – hoàn thiện: test tương phản token (≥ 4.5:1 cả hai theme), test axe cho mọi màn hình, README mới, favicon, React Query Devtools (chỉ dev), bỏ file thừa.

**Còn lại**
- Merge nhánh vào `master` (cần push và mở PR).
- E2E smoke bằng Playwright (tuỳ chọn, chưa làm).
- ~~Mục Commands trong `frontend/CLAUDE.md` chưa cập nhật các lệnh mới~~ — xong (14/12/2026): luật của frontend gom vào `frontend/AGENTS.md` dùng chung cho mọi agent; `frontend/CLAUDE.md` và `.agents/rules/02-typescript-coding-rule.md` chỉ trỏ tới đó.

**Câu hỏi còn mở với backend** (chi tiết: requirements §10)
- `WorkspaceResponse` thiếu số repository, số thành viên, tóm tắt chỉ mục, `created_at`, `updated_at`.
- `PATResponse` thiếu `created_at`.
- GitHub App: thiếu các trường thông tin kết nối (loại tài khoản, số repo, ngày kết nối, sự kiện gần nhất) và danh sách sự kiện webhook; `link_installation` chưa kiểm tra quyền sở hữu. (`GET /github/installation` đã có: nút Cài đặt dùng `installation_url` thật.)
- `backend/openapi/openapi.json` bị git-ignore và chỉ là bản tải về máy: phải tải lại từ backend đang chạy trước khi `npm run gen:api` (bản cũ ngày 09/12 thiếu route trên và còn trường `auto_index`/`index_now` đã bị bỏ khỏi `RepositoryCreateRequest`).
- Chưa có quy tắc độ dài mật khẩu (frontend đang yêu cầu ≥ 8) và giới hạn 1–3650 ngày cho token ở backend.

**Chưa kiểm chứng**
- Lệnh `agy mcp add` và `codex mcp add`, và cách dùng `.git/info/exclude` cho phạm vi "Project · riêng" trong hướng dẫn MCP (trang Token). Cần chạy thử trước khi phát hành.
- Chưa chạy với backend thật: kiểm tra trên trình duyệt dùng API giả lập.
