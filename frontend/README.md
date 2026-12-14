# source-context · Frontend

Tài liệu bàn giao cho dev mới: frontend làm gì, code chạy ra sao, quy định nào phải theo,
và quy trình từ lúc nhận việc đến lúc lên production.

Frontend không phải trọng tâm của dự án. Mục tiêu chỉ là **UI/UX đẹp, dễ nhìn, gọi đúng API backend**:
ưu tiên đơn giản, đừng thêm thư viện hay tầng trừu tượng nếu không thật cần.

| Cần gì                                            | Đọc file nào                                           |
| ------------------------------------------------- | ------------------------------------------------------ |
| Hiểu frontend, quy trình làm việc                 | File này                                               |
| Luật code đầy đủ (cho cả người và AI agent)       | [`AGENTS.md`](AGENTS.md)                               |
| Luật giao diện: màu, chữ, khoảng cách, component  | [`DESIGN.md`](DESIGN.md), trang `/_ds` khi chạy dev    |
| Các quyết định sản phẩm (hành vi đã chốt)         | Mục _Product decisions_ trong [`AGENTS.md`](AGENTS.md) |
| Bản thiết kế gốc từng màn hình (chỉ để tham khảo) | [`design/README.md`](design/README.md)                 |
| Hợp đồng API                                      | [`openapi.json`](openapi.json) → `src/api/schema.d.ts` |

---

## 1. Ứng dụng làm gì

Người dùng đăng nhập, gom các GitHub repository vào **workspace**, chọn branch để theo dõi, cho backend
lập chỉ mục (index) mã nguồn, rồi tạo **Personal Access Token** để các coding agent (Claude Code, Codex,
Antigravity) truy vấn code qua MCP server.

| Route                                     | Màn hình                                                       | Code                                                                         |
| ----------------------------------------- | -------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| `/login`, `/register`, `/forgot-password` | Đăng nhập, đăng ký (OTP qua email), quên mật khẩu              | `features/auth/pages/`                                                       |
| `/workspaces`                             | Danh sách workspace                                            | `features/workspaces/pages/WorkspaceListPage.tsx`                            |
| `/workspaces/:id/overview`                | Thông tin workspace, tóm tắt index, xoá workspace              | `features/workspaces/WorkspaceOverviewTab.tsx`                               |
| `/workspaces/:id/repositories`            | Repository (= 1 branch được theo dõi) và các project bên trong | `features/workspaces/WorkspaceRepositoriesTab.tsx`, `features/repositories/` |
| `/workspaces/:id/members`                 | Thành viên                                                     | `features/workspaces/WorkspaceMembersTab.tsx`                                |
| `/workspaces/:id/indexing`                | Lịch sử job lập chỉ mục                                        | `features/workspaces/WorkspaceIndexingTab.tsx`, `features/indexing/`         |
| `/settings/account`                       | Thông tin tài khoản, đổi mật khẩu                              | `features/settings/AccountSettingsPage.tsx`                                  |
| `/settings/tokens`                        | Token và hướng dẫn kết nối MCP                                 | `features/settings/TokensSettingsPage.tsx`, `features/tokens/`               |
| `/settings/github`                        | Kết nối GitHub App                                             | `features/settings/GitHubSettingsPage.tsx`, `features/github/`               |
| `/_ds`                                    | Style guide sống (chỉ có ở bản dev)                            | `dev/DesignSystemPage.tsx`                                                   |

Thuật ngữ thống nhất trong code và giao diện: **Workspace**, **Repository** (một branch được theo dõi),
**Project** (thư mục + ngôn ngữ trong repository), **Token / Personal Access Token** (không viết "API token").

**Stack:** Vite · React 19 · TypeScript 6 · Tailwind CSS v4 · shadcn/ui (Radix) · TanStack Query · axios ·
React Router 7 · i18next (vi/en) · react-hook-form + zod · Vitest + Testing Library + MSW · Prettier.

---

## 2. Chạy lần đầu

Cần: **Node 24**, **npm** (không dùng yarn/pnpm), và backend đang chạy ở `http://localhost:8000`.

**Cách 1: cả stack bằng Docker** (backend, DB, frontend…), xem [`../DEVELOPMENT.md`](../DEVELOPMENT.md).
Frontend chạy ở http://localhost:5173, `VITE_API_BASE_URL` đã được `docker-compose.dev.yml` đặt sẵn.

**Cách 2: backend bằng Docker, frontend chạy tay** (nhanh hơn khi chỉ sửa frontend):

```bash
cd frontend
cp .env.example .env.local   # VITE_API_BASE_URL=http://localhost:8000/api/v1
npm install
npm run dev                  # http://localhost:5173
```

Nếu container `frontend` của Docker đang chạy thì nó đã chiếm cổng 5173: dừng nó trước, hoặc cứ dùng nó.

**Tạo tài khoản dev:** vào `/register`, nhập một email bất kỳ (ví dụ `dev@example.com`), lấy mã OTP trong
MailHog ở http://localhost:8025.

### Biến môi trường

Frontend chỉ có **một** biến: `VITE_API_BASE_URL`, là URL tuyệt đối của API, có cả `/api/v1`.
Biến này được gắn cứng vào bundle **lúc build**: đổi giá trị thì phải build lại.

| Môi trường          | Đặt ở đâu                                                        |
| ------------------- | ---------------------------------------------------------------- |
| Dev chạy tay        | `frontend/.env.local` (git-ignore, copy từ `.env.example`)       |
| Dev bằng Docker     | `docker-compose.dev.yml` (đọc từ `.env.dev` ở root nếu có)       |
| Test (Vitest)       | `vitest.config.ts` tự đặt, không cần làm gì                      |
| Production (Vercel) | Vercel → Project → Settings → Environment Variables (Production) |

URL của MCP server hiển thị ở trang Token được suy ra từ biến này (`/api/v1` → `/mcp/v1`).

Đăng nhập dùng **cookie HttpOnly**, nên backend phải cho phép origin của frontend trong CORS kèm credentials.
Ở production, frontend và API nên cùng một site (ví dụ `app.<domain>` và `api.<domain>`) để cookie
`SameSite=lax` được gửi đi.

---

## 3. Lệnh hay dùng

Chạy trong `frontend/`:

| Lệnh                                      | Việc                                                                           |
| ----------------------------------------- | ------------------------------------------------------------------------------ |
| `npm run dev`                             | Dev server, hot reload                                                         |
| `npm run lint`                            | ESLint (gồm cả luật cấm chữ cứng trong JSX) + `check-locales` + `check-design` |
| `npm run build`                           | Type-check toàn bộ (`tsc -b`) rồi build ra `dist/`                             |
| `npm test` / `npm run test:watch`         | Vitest: unit, màn hình, accessibility (axe), API giả bằng MSW                  |
| `npm run format` / `npm run format:check` | Prettier, tự sắp xếp class Tailwind                                            |
| `npm run gen:api`                         | Sinh lại `src/api/schema.d.ts` từ `openapi.json`                               |
| `npm run preview`                         | Chạy thử bản build trong `dist/`                                               |

**Trước khi commit:** `npm run lint && npm run build && npm test` phải pass. Repo chưa có CI chạy các lệnh
này cho frontend, nên đây là trách nhiệm của người commit.

---

## 4. Kiến trúc

### Thư mục

```
src/
├── main.tsx        điểm vào: gắn xử lý hết phiên, ngôn ngữ cho API, render router
├── app/            providers, bảng route (routes.tsx), layout (app, auth, settings), trang lỗi
├── api/            http.ts (axios), <resource>.api.ts, types/<resource>.ts, schema.d.ts (sinh tự động)
├── components/
│   ├── ui/         primitive (shadcn, đã đổi style theo token): button, dialog, select, table…
│   └── patterns/   khối dùng chung: PageHeader, FormField, TabNav, EmptyState, ConfirmDeleteDialog…
├── features/<f>/   auth, workspaces, repositories, indexing, tokens, github, settings
├── i18n/           cấu hình i18next, locales/{en,vi}/<namespace>.json
├── theme/          ThemeProvider (sáng / tối / theo hệ thống), nút chuyển theme
├── styles/         tokens.css (token thiết kế), theme.css (map sang Tailwind), base.css
├── mocks/beApi.ts  nơi DUY NHẤT chứa dữ liệu giả cho phần backend chưa trả về
├── lib/            định dạng ngày/số, lỗi, toast (notify), phiên đăng nhập, hook nhỏ
├── dev/            trang /_ds
└── test/           MSW server, helper render, stub cho jsdom
```

Một thư mục feature thường có: `useXxx.ts` (hook TanStack Query + query key), `schemas.ts` (zod cho form),
`components/` (component chỉ feature đó dùng), và các component route (`pages/XxxPage.tsx` hoặc
`XxxTab.tsx` / `XxxLayout.tsx` đặt ngay trong thư mục feature).

### Dữ liệu đi như thế nào

```
Component ──> hook trong feature ──> hàm *Api ──> http (axios) ──> Backend /api/v1
(useWorkspacesQuery)     (listWorkspacesApi)   (src/api/http.ts)
```

- **Component** chỉ gọi hook, không bao giờ gọi `http` hay axios trực tiếp.
- **Hook** (`features/<f>/useXxx.ts`) bọc `useQuery` / `useMutation`. Query key khai báo ở đầu file;
  mutation thành công thì `invalidateQueries` các key bị ảnh hưởng để danh sách tự tải lại.
- **Hàm `*Api`** (`api/<resource>.api.ts`) là hàm mỏng: một endpoint, gọi `http`, trả `res.data`.
- **Kiểu dữ liệu** lấy từ `api/types/<resource>.ts`, là alias của schema sinh từ OpenAPI. Không tự viết tay.

### `src/api/http.ts` làm sẵn những gì

- Gửi cookie (`withCredentials`) và header `Accept-Language` theo ngôn ngữ đang chọn.
- **Bóc envelope** `{ success, data, message }` của backend: code gọi API nhận thẳng `data`.
  Endpoint có phân trang trả `{ items, meta }` (kiểu `Paginated<T>`).
- **Chuẩn hoá mọi lỗi** thành `ApiError` có `code` (mã lỗi backend, xem `ErrorCode` trong `api/types/common.ts`),
  `status`, và `fieldErrors` khi backend trả lỗi validation 422.
- **Tự làm mới phiên:** gặp 401 do access token hết hạn thì gọi `/auth/refresh` một lần (các request song song
  dùng chung một lần refresh) rồi gửi lại request. Refresh thất bại thì xoá phiên và chuyển về `/login`,
  nhớ trang đang đứng để quay lại sau khi đăng nhập.

### Đăng nhập và người dùng hiện tại

- Token nằm trong cookie HttpOnly do backend đặt; frontend không đọc hay lưu token.
- `ProtectedRoute` gọi `/auth/me`; chưa đăng nhập thì chuyển về `/login`. Bên trong vùng đã đăng nhập,
  lấy user bằng `useCurrentUser()`.
- Không có Redux. Dữ liệu từ server nằm trong TanStack Query; state cục bộ dùng `useState`.

### Lỗi và thông báo

- Không bao giờ hiển thị câu chữ lỗi của backend. Lỗi hiển thị theo **mã**: `errors:<CODE>` trong
  `i18n/locales/*/errors.json`.
- Trong component dùng `useErrorMessage()`; ngoài render (toast) dùng `getErrorMessage()`.
- Toast qua `notify.success / info / error` (`lib/notify.tsx`). **Lỗi của form hiển thị ngay dưới ô nhập**, không dùng toast.

### Giao diện, theme, ngôn ngữ

- Màu chỉ lấy từ **token ngữ nghĩa** (`bg-surface`, `text-muted`, `border-border`, `text-err`…) định nghĩa trong
  `styles/tokens.css`, có sẵn cho cả sáng và tối. `check-design` sẽ báo lỗi nếu dùng mã hex hay màu palette của Tailwind.
- Font JetBrains Mono cho toàn bộ giao diện, chữ thường 13px.
- Theme: sáng / tối / theo hệ thống (mặc định), lưu ở `localStorage` (`sc-theme`).
- Ngôn ngữ: `en` (mặc định, cũng là ngôn ngữ dự phòng) và `vi`, lưu ở `localStorage` (`sc-lang`).
  Namespace `common`, `errors`, `validation` được nạp sẵn; các namespace khác nạp khi cần.

---

## 5. Quy định bắt buộc (tóm tắt)

Bản đầy đủ ở [`AGENTS.md`](AGENTS.md). Code review sẽ dựa vào đó.

1. **Không chữ cứng trong giao diện.** Mọi chuỗi đi qua `t()`, có key ở cả `en` và `vi`.
   ESLint và `check-locales` sẽ chặn nếu thiếu.
2. **Chỉ dùng token thiết kế**, không mã màu, không thêm shadow, không cỡ chữ tuỳ ý. Dựng màn hình từ
   `components/ui` + `components/patterns`; component route chỉ lo bố cục.
3. **Không tự bịa trường API.** Kiểu lấy từ `schema.d.ts`; không sửa tay file này.
4. **Form** dùng react-hook-form + zod; thông báo validation là key i18n.
5. **Server state chỉ ở TanStack Query**, không chép dữ liệu query sang `useState`.
6. **TypeScript strict**, không `any`, không `@ts-ignore`, không `enum` (dùng union string).
7. **Accessibility:** nút chỉ có icon phải có `aria-label`; trạng thái = chấm màu + chữ; dialog dùng Radix.
8. **Backend chưa có dữ liệu** thì làm theo mục 7.5 bên dưới, không giấu đi.
9. Một file một component được export, tên file trùng tên component; hook đặt tên `useXxx.ts`.
10. Import trong `src/` dùng alias `@/`; import kiểu dùng `import type`.

---

## 6. Quy trình làm việc

1. **Tạo nhánh** từ `develop`, đặt tên `<type>/<mô-tả-ngắn>`, ví dụ `feat/workspace-rename`, `fix/login-banner`.
2. **Code**, chạy `npm run dev` song song với backend thật. Dựng giao diện theo [`DESIGN.md`](DESIGN.md) và trang `/_ds`.
   Muốn đổi thiết kế thì sửa `DESIGN.md` (và `tokens.css`) trước, rồi mới sửa component và `/_ds`.
3. **Viết hoặc sửa test** cho hành vi mới (xem mục 7.6).
4. **Kiểm tra:** `npm run format && npm run lint && npm run build && npm test`.
5. **Commit** theo [Conventional Commits](https://www.conventionalcommits.org/), scope là `frontend`:
   `feat(frontend): add workspace rename dialog`, `fix(frontend): hide index button on empty workspace`.
   Mỗi commit một việc trọn vẹn và pass hết các bước kiểm tra.
6. **Mở PR vào `develop`.** Trong mô tả: làm gì, ảnh chụp màn hình (sáng và tối) nếu có đổi giao diện,
   và trường backend nào còn thiếu (nếu có).
7. **Lên production:** `develop` được merge vào `master` qua PR. Mỗi lần `master` có thay đổi trong `frontend/`,
   workflow [`deploy-fe.yml`](../.github/workflows/deploy-fe.yml) tự build và deploy lên Vercel.
   Có thể chạy tay bằng `workflow_dispatch` trên GitHub Actions.

---

## 7. Hướng dẫn cho các việc thường gặp

### 7.1. Backend đổi API: đồng bộ kiểu

`frontend/openapi.json` là hợp đồng API, được commit vào repo. `make openapi` tải nó bằng `curl` từ backend đang chạy
(mặc định `http://localhost:8000/openapi.json`; backend chạy chỗ khác thì thêm `OPENAPI_URL=…`):

```bash
# 1. Ở thư mục gốc repo: chạy backend (stack dev tự reload khi code đổi), rồi tải spec về frontend/openapi.json
make dev-up
make openapi
# 2. Trong frontend/: sinh lại src/api/schema.d.ts
npm run gen:api
# 3. Sửa chỗ báo lỗi kiểu
npm run build
```

Commit `openapi.json` và `src/api/schema.d.ts` cùng nhau, kèm phần code sửa theo. Không sửa tay hai file này.
Nếu backend đổi tên một schema, sửa alias trong `src/api/types/<resource>.ts`. Xem diff của `openapi.json` là cách
nhanh nhất để biết backend đã đổi những gì.

Người đổi API ở backend nên chạy luôn hai bước 1–2 trong cùng PR (quy định ở [`../AGENTS.md`](../AGENTS.md)).

### 7.2. Gọi một endpoint mới

1. Thêm alias kiểu vào `src/api/types/<resource>.ts`: `export type FooResponse = Schemas['FooResponse'];`
2. Thêm hàm vào `src/api/<resource>.api.ts`:
   ```ts
   export function getFooApi(id: number): Promise<FooResponse> {
     return http.get<FooResponse>(`/foos/${id}`).then((res) => res.data);
   }
   ```
3. Thêm hook vào `src/features/<f>/useXxx.ts` với query key riêng; mutation thì `invalidateQueries` các key liên quan.
4. Component gọi hook, xử lý đủ 4 trạng thái: đang tải (`PageSkeleton` / `Skeleton`), lỗi (`LoadError`),
   rỗng (`EmptyState`), có dữ liệu.

### 7.3. Thêm một màn hình hoặc tab

1. Tạo component route trong `src/features/<f>/` (ví dụ `XxxPage.tsx`), dựng từ `PageHeader`, `PageContainer`
   và các pattern có sẵn.
2. Khai báo route trong `src/app/routes.tsx`. Route cần đăng nhập đặt bên dưới `ProtectedRoute`; thêm `handle: crumb(...)`
   nếu muốn hiện trên breadcrumb.
3. Thêm chuỗi vào namespace phù hợp trong `i18n/locales/en` và `vi`.
4. Thêm màn hình vào `src/app/a11y.test.tsx` để được kiểm tra accessibility.

### 7.4. Thêm form

Schema zod trong `features/<f>/schemas.ts`, thông báo lỗi là key trong namespace `validation`
(ví dụ `.min(1, 'required')`). Dùng `useForm({ resolver: zodResolver(schema) })` và `FormField` để hiện lỗi dưới ô nhập.
Lỗi từ API (`ApiError`) hiện bằng `FormError` hoặc dưới ô tương ứng, không dùng toast. Xem mẫu ở
`features/tokens/components/CreateTokenDialog.tsx`.

### 7.5. Backend chưa trả dữ liệu cần hiển thị

Vẫn dựng giao diện, nhưng phải để người xem thấy rõ đó là dữ liệu giả:

1. Viết hàm sinh dữ liệu giả trong `src/mocks/beApi.ts` (chỉ ở đây, không ở chỗ khác).
2. Đặt `<BeApiTag field="tên_trường" />` ngay cạnh giá trị đó (hiện thành nhãn `requires BE API: tên_trường`).
3. Ghi vào bảng _Backend còn thiếu_ ở mục 9 bên dưới và báo cho người làm backend.
4. Khi backend có trường đó: chạy lại mục 7.1, xoá hàm mock và `BeApiTag`.

### 7.6. Viết test

Test đặt cạnh code (`Xxx.test.tsx`). Backend được giả lập bằng MSW, không cần backend thật:

```ts
import { screen } from '@testing-library/react';
import { http as mswHttp, HttpResponse } from 'msw';
import { mockSignedInBackend, renderApp } from '@/test/renderApp';
import { API_URL, server } from '@/test/server';

mockSignedInBackend(); // /auth/me trả về một user đã đăng nhập
server.use(
  mswHttp.get(`${API_URL}/user/tokens`, () =>
    HttpResponse.json({ success: true, data: [], message: null })
  )
);
renderApp('/settings/tokens');
expect(await screen.findByText('No tokens yet')).toBeInTheDocument();
```

Tìm phần tử theo role hoặc label (`getByRole`, `getByLabelText`), giống cách người dùng nhìn, không theo class
hay cấu trúc DOM. Ví dụ đầy đủ: `features/settings/settings.test.tsx`.

### 7.7. Backend thêm mã lỗi mới

Thêm mã vào `ErrorCode` trong `src/api/types/common.ts` (khớp với `backend/app/core/error_code.py`) và thêm câu
thông báo vào `errors.json` của cả `en` và `vi`. Test `lib/errors.test.ts` sẽ báo nếu mã nào thiếu câu thông báo.

### 7.8. Thêm component giao diện

Dùng lại `components/ui` và `components/patterns` trước. Nếu thật sự cần primitive mới từ shadcn
(`npx shadcn@latest add <tên>`), sửa lại cho chỉ dùng token, rồi thêm nó vào trang `/_ds` và [`DESIGN.md`](DESIGN.md).

---

## 8. Lỗi hay gặp

| Hiện tượng                                              | Nguyên nhân / cách xử lý                                                                                                                                                             |
| ------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Trang trắng, console báo `VITE_API_BASE_URL is not set` | Chưa có `frontend/.env.local`: `cp .env.example .env.local`, rồi chạy lại `npm run dev`                                                                                              |
| Đăng nhập xong vẫn bị đẩy về `/login`, hoặc lỗi CORS    | Backend không nhận origin của frontend, hoặc cookie không được gửi (khác site, `SameSite`). Kiểm tra `SOURCE_CONTEXT_FRONTEND_URL` và các biến `SOURCE_CONTEXT_COOKIE_*` của backend |
| Báo lỗi mạng (`NETWORK_ERROR`) ở mọi request            | Backend chưa chạy, hoặc `VITE_API_BASE_URL` sai cổng                                                                                                                                 |
| `npm run lint` báo `check-locales`                      | Một key có ở `en` mà thiếu ở `vi` (hoặc ngược lại)                                                                                                                                   |
| `npm run lint` báo `check-design`                       | Có mã màu, màu palette Tailwind hoặc cỡ chữ tuỳ ý trong component: thay bằng token                                                                                                   |
| ESLint báo `i18next/no-literal-string`                  | Có chữ viết thẳng trong JSX: chuyển vào file locale và dùng `t()`                                                                                                                    |
| Sau `gen:api`, kiểu bị sai hoặc thiếu route             | `openapi.json` chưa được tải lại sau khi backend đổi: chạy backend, `make openapi` ở thư mục gốc rồi `npm run gen:api`                                                               |

---

## 9. Hiện trạng

- Đã xong toàn bộ màn hình, có theme sáng/tối, tiếng Việt/Anh, test màn hình và accessibility.
- Các hành vi đã chốt nằm ở mục _Product decisions_ trong [`AGENTS.md`](AGENTS.md).

### Backend còn thiếu

Những giá trị dưới đây đang hiển thị bằng dữ liệu giả trong `src/mocks/beApi.ts`, kèm nhãn `requires BE API`
(hoặc chỉ được kiểm tra ở frontend). Khi backend bổ sung thì làm theo mục 7.5 bước 4 và xoá dòng tương ứng ở đây.

| Màn hình                | Còn thiếu                                                                                         | Hiện trạng API                                                                                           |
| ----------------------- | ------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| Danh sách workspace     | `repo_count`, `member_count`, tóm tắt chỉ mục, `updated_at`                                       | `WorkspaceResponse` chỉ có `id`, `workspace_name`, `description`, `owner_id`                             |
| Đầu trang workspace     | `created_at`                                                                                      | Bảng `workspaces` chưa có cột thời gian, cần migration                                                   |
| Tab Overview            | Đổi tên / sửa mô tả workspace                                                                     | Chưa có `PATCH /workspaces/{id}`; giao diện ghi "chưa hỗ trợ"                                            |
| Bảng token              | `created_at`                                                                                      | `PATResponse` không có; bảng PAT chưa có cột thời gian                                                   |
| GitHub App (đã kết nối) | Loại tài khoản, số repo được cấp quyền, ngày kết nối, sự kiện gần nhất, danh sách sự kiện webhook | `GET /webhooks/status` chỉ trả `is_connected`, `github_username`, `github_installation_id`, `manage_url` |
| Đăng ký, đổi mật khẩu   | Mật khẩu tối thiểu 8 ký tự                                                                        | Chỉ frontend kiểm tra                                                                                    |
| Tạo token               | Hạn dùng 1–3650 ngày                                                                              | Chỉ frontend kiểm tra                                                                                    |

Vấn đề bảo mật đã ghi nhận ở backend: `POST /webhooks/link` không kiểm tra quyền sở hữu installation.
