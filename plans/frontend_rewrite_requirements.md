# Frontend Rewrite — Yêu cầu đã chốt

Tổng hợp mọi yêu cầu và quyết định đưa ra trong quá trình thiết kế lại frontend (12/2026).
File này là **"cái gì"**; cách làm và lộ trình nằm trong [frontend_rewrite_plan.md](frontend_rewrite_plan.md).
Khi hai file mâu thuẫn, file này được ưu tiên.

- Design (Claude Design canvas): https://claude.ai/artifact/Jfa8ZtZrAe9P83UcwefH5i
- Mọi màn hình trên canvas đều có tweak `theme` (light/dark/system) và `lang` (vi/en).

---

## 1. Phạm vi và nguyên tắc

1. Giữ **Vite + React + TypeScript**. Giữ stack cũ: Tailwind CSS v4, TanStack Query, axios, React Router 7, shadcn/ui + Radix.
2. Được phép thay đổi trang/component so với frontend hiện tại khi cần; không cần giữ nguyên bố cục cũ.
3. Phong cách **minimalist**: ít màu, ít đổ bóng, phân tách bằng viền 1px, một font duy nhất.
4. Dữ liệu backend chưa có thì **vẫn dựng giao diện**, dùng dữ liệu mock và gắn nhãn `requires BE API: <field>` ngay tại chỗ hiển thị (xem §10).

## 2. Quyết định về stack

| Hạng mục | Quyết định |
|---|---|
| Redux | **Bỏ hoàn toàn.** React Query là nguồn duy nhất cho user hiện tại (`useCurrentUserQuery`). |
| Theme | Tự viết `ThemeProvider` + script inline trong `index.html` chống nháy. Bỏ `next-themes`. |
| i18n | `i18next` + `react-i18next`, key type-safe. Không dùng language detector (mặc định luôn `en`). |
| Form | `react-hook-form` + `zod`. |
| Kiểu API | `openapi-typescript` sinh từ `backend/openapi/openapi.json`. |
| Test | Vitest + Testing Library + MSW. |
| Format | Prettier + `prettier-plugin-tailwindcss`. |
| Font | **JetBrains Mono cho toàn bộ giao diện** (`@fontsource-variable/jetbrains-mono`, có subset vietnamese). Bỏ Geist/Inter. |

## 3. Theme

- 3 lựa chọn: **Sáng / Tối / Theo hệ thống**; mặc định theo hệ thống.
- Lưu ở `localStorage` (`sc-theme`). **Không** lưu lên server.
- Khi chọn "Theo hệ thống", theo dõi `prefers-color-scheme` và đổi ngay khi hệ điều hành đổi.
- Chọn theme nằm trong **menu avatar** (khi đã đăng nhập) và ở góc trên các trang Đăng nhập / Đăng ký / Quên mật khẩu.

## 4. Ngôn ngữ (i18n)

- Hỗ trợ **tiếng Việt** và **tiếng Anh**. **Mặc định luôn là `en`** khi vào lần đầu (không dò ngôn ngữ trình duyệt); **fallback: `en`**; ngôn ngữ nguồn của key: `en`.
- Lựa chọn của người dùng lưu ở `localStorage` (`sc-lang`). **Không** lưu lên server.
- Gửi header `Accept-Language` theo ngôn ngữ đang chọn.
- Lỗi từ API hiển thị theo **mã lỗi** (`errors:*`), không hiển thị chuỗi kỹ thuật của backend.
- Không còn chuỗi tiếng Việt viết cứng trong component (kiểm bằng eslint-plugin-i18next + script so khớp key vi/en).
- Giao diện phải không vỡ khi đổi ngôn ngữ: không đặt độ rộng cố định theo chữ, chuỗi dài dùng `truncate` + tooltip.

## 5. Design system lưu trong repo

- Token ngữ nghĩa trong `src/styles/tokens.css` (`:root` cho light, `.dark` cho dark). Component chỉ dùng tên ngữ nghĩa:

  | Token | Light | Dark |
  |---|---|---|
  | `--bg` | #fafafa | #0b0b0b |
  | `--surface` | #ffffff | #131313 |
  | `--subtle` | #f1f1f1 | #1c1c1c |
  | `--border` | #e3e3e3 | #2b2b2b |
  | `--fg` | #171717 | #ededed |
  | `--muted` | #636363 | #a0a0a0 |
  | `--accent` | #2457d6 | #80a6ff |
  | `--ok` | #16743b | #5cd18a |
  | `--warn` | #955800 | #e5ae4a |
  | `--err` | #c42727 | #ff7f7f |

  Đề xuất thêm `--err-subtle` = `color-mix(in srgb, var(--err) 7%, var(--surface))` cho nền vùng nguy hiểm.
- Cỡ chữ body **13px**, `line-height` 1.6 (theo design; thay cho mức ~14px ghi trong plan cũ).
- **Style guide là trang `/_ds`** trong app (chỉ bật ở môi trường dev), dựng theo artboard *Foundations* trên canvas.
- Quy tắc viết vào `frontend/DESIGN.md` (bảng "Layout & rules" trên artboard Foundations là nguồn).

### Quy tắc dùng chung (từ artboard Foundations)

| Mục | Quy tắc |
|---|---|
| Header | sticky top 0, cao 57px, z-index 30; gồm logo · breadcrumb · avatar |
| Vùng nội dung | max-width 1120px; padding 40px 24px 64px (24px 16px 48px dưới 1024px) |
| Bo góc | input/nút 6px · bảng/banner 8px · thẻ/menu 10px · dialog 12px |
| Đổ bóng | chỉ lớp nổi: menu `0 12px 32px /.12`, dialog `0 20px 48px /.18`, toast `0 8px 24px /.10` |
| Nguy hiểm | nút đặc `--err` cho hành động cuối; chữ `--err` cho link thu hồi; vùng nguy hiểm nền `--err-subtle` + viền `--err` |
| Focus | vòng 2px `--accent`; nút chỉ có icon luôn có `aria-label` |
| Breakpoint | 1024px: sidebar thành cột icon · 768px: bảng thành danh sách 2 dòng, breadcrumb chỉ giữ mục cuối |

## 6. Điều hướng và layout

### 6.1 Route

| Route | Màn hình |
|---|---|
| `/login`, `/register`, `/forgot-password` | Xác thực (không có header app) |
| `/workspaces` | Danh sách workspace — **màn hình chính** |
| `/workspaces/:id` | Chuyển tới `/workspaces/:id/repositories` |
| `/workspaces/:id/overview` · `/repositories` · `/members` · `/indexing` | 4 tab của workspace (mỗi tab một route) |
| `/settings` | Chuyển tới `/settings/account` |
| `/settings/account` · `/settings/tokens` · `/settings/github` | Trang Cài đặt |
| `/_ds` | Style guide (chỉ dev) |
| `*` | 404 |

Route cũ `settings/password` được gộp vào `/settings/account`.

### 6.2 Header

- Chỉ gồm **logo**, **breadcrumb** và **avatar**. Không có thanh điều hướng "Workspace · API token".
- Breadcrumb: `source-context / Workspace`, `source-context / Workspace / <tên workspace>`, `source-context / Cài đặt / <trang>`. Mục cuối là trang hiện tại (đậm), các mục trước bấm được.
- Header **sticky**, không cuộn theo nội dung.

### 6.3 Menu avatar

Bấm avatar mở menu; bấm lại, bấm ra ngoài hoặc Esc thì đóng (dùng `DropdownMenu` của shadcn).

1. Tên và email người dùng (chỉ đọc).
2. **Tài khoản** · **Token** · **GitHub App** (kèm chấm trạng thái Đã kết nối / Chưa kết nối).
3. **Giao diện** (Sáng / Tối / Hệ thống) và **Ngôn ngữ** (VI / EN), đổi ngay trong menu.
4. **Đăng xuất** (màu `--err`): gọi API logout, xoá cache React Query, chuyển về `/login`.

### 6.4 Trang Cài đặt

- Sidebar bên trái gồm 3 mục: **Tài khoản**, **Token**, **GitHub App**.
- Sidebar **luôn ở bên trái**, không bao giờ bị đẩy lên trên nội dung (không dùng `flex-wrap`).
- Có **đường kẻ dọc** chạy hết chiều cao trang để tách sidebar với nội dung.
- Sidebar **sticky** ngay dưới header (`top: header + 24px`).
- Có nút toggle thu gọn/mở rộng:
  - ≥ 1024px: mặc định mở (220px); thu gọn còn cột icon (40px) có tooltip và `aria-label`.
  - < 1024px: mặc định cột icon; mở ra dạng **panel đè lên nội dung** có nền mờ; đóng khi chọn mục, bấm ra ngoài hoặc Esc.
  - Lưu trạng thái thu gọn (desktop) vào `localStorage`.

## 7. Yêu cầu theo màn hình

### 7.1 Xác thực

- **Đăng nhập**: email/username + mật khẩu; link Quên mật khẩu và Đăng ký.
- **Đăng ký**: bước 1 nhập email → gửi OTP; bước 2 nhập OTP (hết hạn sau 5 phút, có gửi lại sau đếm ngược, đổi email), họ tên (không bắt buộc), username, mật khẩu.
- **Quên mật khẩu**: 3 bước — nhập username/email → nhập OTP (hết hạn sau 10 phút) → đặt mật khẩu mới.
- **Phiên hết hạn**: khi refresh token thất bại, chuyển về Đăng nhập kèm thông báo và quay lại đúng trang đang xem sau khi đăng nhập.

### 7.2 Danh sách workspace (`/workspaces`)

- Bảng workspace: tên + mô tả, số repository, số thành viên, trạng thái chỉ mục, thời gian cập nhật.
- Tìm kiếm, lọc Tất cả / Của tôi / Được chia sẻ (dựa trên `owner_id`).
- Nút **Tạo workspace** mở dialog (tên, mô tả không bắt buộc).
- Gợi ý "Kết nối coding agent qua MCP → Tạo token" khi người dùng chưa có token nào; có nút ẩn (lưu `localStorage`).
- Banner khi quay về từ GitHub (xem §8.3).

### 7.3 Workspace — 4 tab

Đầu trang: tên, mô tả, chủ sở hữu, ngày tạo. Tab là **link** (mỗi tab một route).

**Tổng quan**
- Thông tin chỉ đọc: tên, chủ sở hữu, mô tả, GitHub App, số repository, số thành viên. Ghi rõ "chưa hỗ trợ đổi tên/mô tả".
- Số liệu lập chỉ mục (đã lập / đang chạy / cần lập lại) + link sang Lịch sử.
- **Vùng nguy hiểm** (chỉ chủ sở hữu thấy): nền đỏ nhạt, nút **Xoá workspace** đỏ đặc → dialog yêu cầu gõ đúng tên.

**Repository** — dạng thẻ, mỗi repository (= một nhánh được theo dõi) là một thẻ:
- Đầu thẻ: tên repo, URL GitHub, nhánh, commit head, badge trạng thái (Đã lập / Đang lập + % / Cũ / Lỗi / Chưa lập), ghi chú phụ (thời gian, "Có commit mới trên nhánh", link **Xem lỗi**).
- Bên phải đầu thẻ: công tắc **Tự động** (auto_index), nút lập chỉ mục đổi theo trạng thái (Lập chỉ mục lại / Đang chạy… (tắt) / Lập chỉ mục / Thử lại / tắt khi chưa có project), nút **⋯** (Lấy commit mới nhất, Mở trên GitHub, Xoá repository).
- Thanh tiến độ mỏng khi đang lập chỉ mục.
- Danh sách **project** ngay bên dưới: thư mục, ngôn ngữ, **trạng thái riêng của project** (`index_status`), "đã lập chỉ mục ở <sha>" khi project bị cũ, nút sửa/xoá; dòng **+ Thêm project**; trạng thái trống khi chưa có project.
- Nút **Thêm repository** và **Lập chỉ mục phần cũ** (chỉ các repo UNINDEXED/OUTDATED/FAILED).
- Ghi chú trạng thái GitHub App + link Quản lý.

**Thành viên**
- Form thêm thành viên bằng email + gợi ý "cần có tài khoản source-context".
- Bảng: avatar, họ tên, @username, email, vai trò (Chủ sở hữu / Thành viên). Chủ sở hữu không xoá được; xoá thành viên có dialog xác nhận.

**Lịch sử lập chỉ mục**
- Bảng job: #id, repository + nhánh, commit, tiến độ, trạng thái (Đang chạy / Hoàn tất / Lỗi + Xem lỗi), thời gian cập nhật.
- Phân trang; tự làm mới mỗi 5 giây khi có job đang chạy.
- Nên thêm lọc theo trạng thái (API đã hỗ trợ `status`).

### 7.4 Cài đặt · Tài khoản (`/settings/account`)

- Gộp **Hồ sơ** và **Mật khẩu** cũ thành một trang.
- Thông tin chỉ đọc: username, email, họ tên, GitHub (link Quản lý). Ghi rõ chưa hỗ trợ sửa.
- Form đổi mật khẩu: mật khẩu hiện tại (link Quên mật khẩu?), mật khẩu mới, nhập lại; báo lỗi ngay dưới ô.

### 7.5 Cài đặt · Token (`/settings/tokens`)

- Tên hiển thị: **Token** ở menu/sidebar/breadcrumb; tiêu đề trang **Personal Access Token**. Không dùng "API token".
- Bảng: tên, prefix, ngày tạo, dùng lần cuối, hết hạn, **trạng thái** (Hoạt động / Đã hết hạn / Đã thu hồi), nút **Thu hồi** (chỉ token đang hoạt động; không có "Xoá" vì backend chỉ hỗ trợ thu hồi).
- Dialog **Tạo token**: tên + **số ngày hết hạn nhập tuỳ ý** (1–3650; để trống = không hết hạn).
- Sau khi tạo: hiện token **một lần** kèm nút sao chép và cảnh báo không hiển thị lại.
- Dialog xác nhận thu hồi.
- **Hướng dẫn kết nối coding agent qua MCP**, 3 bước:
  1. **Cài uv**: chỉ link tới hướng dẫn chính thức https://docs.astral.sh/uv/getting-started/installation/ . Ghi chú: MCP server chạy bằng `uvx`, lần đầu tự tải gói `source-context-mcp`.
  2. **Lưu địa chỉ server và token**:
     ```
     uvx source-context-mcp config set server-url <server-url>
     uvx source-context-mcp config set token      # dán token vừa tạo
     uvx source-context-mcp config show           # kiểm tra (token được che)
     ```
  3. **Thêm vào coding agent**: tab chọn **Claude Code / Antigravity / Codex** và **dropdown** chọn phạm vi:
     - **Toàn cục** — dùng ở mọi project trên máy, chỉ mình bạn.
     - **Project · chia sẻ** — cấu hình dùng chung cho cả team, chỉ áp dụng cho project này; file nằm trong repo, nên commit để mọi thành viên cùng dùng.
     - **Project · riêng** — chỉ project hiện tại và chỉ mình bạn; không commit.

     Mỗi tổ hợp agent × phạm vi hiện: mô tả phạm vi, nơi lưu, lệnh terminal và/hoặc nội dung file, ghi chú kiểm tra. **Không** có hướng dẫn `git commit`. Tất cả lệnh và cấu hình dùng `uvx source-context-mcp run`.

     | Agent | Toàn cục | Project · chia sẻ | Project · riêng |
     |---|---|---|---|
     | Claude Code | `claude mcp add --scope user …` | `--scope project` → `.mcp.json` (mỗi thành viên được hỏi duyệt lần đầu) | mặc định (`~/.claude.json`, mục của project) |
     | Antigravity | `agy mcp add …` → `~/.gemini/config/mcp_config.json` | `.agents/mcp_config.json` | file project + `.git/info/exclude` |
     | Codex | `codex mcp add …` → `~/.codex/config.toml` | `.codex/config.toml` (chỉ project trusted) | file project + `.git/info/exclude` |

     Tuỳ chọn: `uvx source-context-mcp map set --workspace-id <id> --repository-id <id>`.
     Chưa kiểm chứng thực tế: `agy mcp add`, `codex mcp add`, và cách dùng `.git/info/exclude` cho phạm vi riêng (đề xuất, không có trong tài liệu chính thức).

### 7.6 Cài đặt · GitHub App (`/settings/github`)

**Chưa kết nối**
- Giải thích lợi ích (tự cập nhật commit khi push, tự lập chỉ mục lại repo bật Tự động, chọn quyền repo trên GitHub) và 3 bước cài.
- Nút **Cài đặt GitHub App** chuyển tới `installation_url` trên github.com.
- Ghi chú: không kết nối vẫn dùng được, commit chỉ cập nhật khi đồng bộ thủ công.

**Đã kết nối**
- Thông tin: tài khoản GitHub, installation id, loại tài khoản, số repo được cấp quyền, ngày kết nối, sự kiện gần nhất.
- Nút **Quản lý trên GitHub** chuyển tới `manage_url` của người dùng; nút **Huỷ liên kết**.
- Bảng **Hoạt động gần đây** (sự kiện push).

**Không** có ô nhập Installation ID thủ công.

## 8. Thành phần và trạng thái dùng chung

### 8.1 Dialog
Tạo workspace · Xoá workspace (gõ tên để xác nhận) · Thêm repository 2 bước (URL → chọn nhánh, nhánh mặc định có nhãn, tìm nhánh) · Xoá repository · Xem lỗi lập chỉ mục (log + Lập chỉ mục lại) · Thêm/Sửa project (đường dẫn + **dropdown** ngôn ngữ python/javascript/typescript) · Tạo token · Thu hồi token · Xoá thành viên.

Quy tắc: đóng bằng Esc / ✕ / Huỷ; focus vào ô đầu khi mở và trả focus khi đóng; dialog xoá/thu hồi dùng `role="alertdialog"` và focus nút Huỷ.

### 8.2 Toast
- Góc dưới phải, tối đa 3. Thành công/thông tin tự ẩn sau 4 giây; lỗi giữ đến khi đóng.
- `role="status"` cho thành công/thông tin, `role="alert"` cho lỗi.
- Lỗi trong form hiển thị dưới ô nhập, không dùng toast.
- "Lập chỉ mục phần cũ" nên tóm tắt kết quả, ví dụ "Đã bắt đầu 2, bỏ qua 3".

### 8.3 Quay về từ GitHub
Banner đầu trang Workspace khi URL có `?github_connected=true` hoặc `?pending_installation_id=…`, rồi xoá tham số khỏi URL:
- Đã kết nối thành công.
- Chờ liên kết: chỉ gọi `/webhooks/link` khi người dùng bấm **Liên kết** (không tự liên kết).
- Lỗi liên kết + link sang trang GitHub App.

### 8.4 Trạng thái trống, đang tải, lỗi
- Trống: workspace, repository, token, lịch sử, project — viền nét đứt, một icon, một câu giải thích, tối đa một nút hành động.
- Đang tải: skeleton giữ đúng bố cục; chỉ hiện sau 300ms; refetch nền không hiện skeleton.
- Lỗi khi tải: khung thay cho nội dung + nút **Thử lại**.
- 404: "Không tìm thấy workspace" (không tồn tại, đã xoá hoặc không còn quyền) + nút về danh sách.

## 9. Responsive

- Đã có design màn hẹp (768px) cho trang Token: sidebar thu gọn và mở dạng đè.
- Chưa vẽ màn hẹp cho các trang còn lại; áp dụng quy tắc: dưới 768px bảng thành danh sách 2 dòng, đầu thẻ repository xuống dòng, breadcrumb chỉ giữ mục cuối.
- Kiểm tra giao diện tiếng Việt ở 375px và dấu chồng (ặ, ỗ, ữ).

## 10. Dữ liệu backend còn thiếu

Frontend vẫn dựng giao diện với dữ liệu mock và gắn nhãn `requires BE API: <field>` (viền nét đứt màu `--warn`) **ngay tại chỗ hiển thị**. Gỡ nhãn khi API có dữ liệu.

| Màn hình | Dữ liệu | Hiện trạng API |
|---|---|---|
| Danh sách workspace | `repo_count`, `member_count`, tóm tắt chỉ mục, `updated_at` | `WorkspaceResponse` chỉ có `id`, `workspace_name`, `description`, `owner_id` |
| Đầu trang workspace | `created_at` của workspace | Không có |
| Bảng token | `created_at` của token | `PATResponse` không có |
| GitHub App (đã kết nối) | loại tài khoản, số repo được cấp quyền, ngày kết nối, sự kiện gần nhất, danh sách sự kiện webhook | Chưa có API (thật: `GET /webhooks/status` trả `is_connected`, `github_username`, `github_installation_id`, `manage_url`) |
| ~~GitHub App (chưa kết nối)~~ | ~~`installation_url`~~ | **Đã có** (10/12/2026): `GET /github/installation` trả `app_id`, `app_name`, `installation_url`. Bản `openapi.json` cũ (tải trước commit `3324f94`) không có route này. |
| Tạo token | giới hạn số ngày | Backend chưa kiểm tra; cần validate cả form (zod) và backend |
| Đăng ký / đổi mật khẩu | quy tắc độ dài mật khẩu ("ít nhất 8 ký tự") | Giả định của design; backend chưa kiểm tra |

Vấn đề backend ghi nhận thêm (ngoài phạm vi frontend): `link_installation` không kiểm tra quyền sở hữu installation và xoá installation khỏi user khác.

## 11. Ngoài phạm vi / chưa làm

- Lưu theme và ngôn ngữ lên server.
- Sửa tên, mô tả workspace; sửa thông tin tài khoản.
- Một repository nhiều nhánh (hiện tại mỗi nhánh là một repository). Nếu backend đổi mô hình, thẻ repository thêm một tầng: repo → các nhánh → project.
