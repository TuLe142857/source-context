---
trigger: always_on
---

# Hướng Dẫn & Quy Tắc Sử Dụng MCP Server `source-context-mcp`

## 1. Phạm Vi Áp Dụng
- Ưu tiên sử dụng MCP Server **`source-context-mcp`** khi tìm hiểu, khám phá, tra cứu cấu trúc, hoặc phân tích tác động thay đổi mã nguồn trong các repository đã được lập chỉ mục (indexed).

## 2. Nguyên Tắc Cốt Lõi: Ưu Tiên Truy Vấn Trực Tiếp (Direct & One-shot First)
- **Truy vấn trực tiếp bằng tên:** Các tool chính (`get_file_structure`, `get_file_content`, `get_call_hierarchy`, `get_callers`, `get_callees`) đều hỗ trợ truyền trực tiếp tên file/đường dẫn (`file="utils.py"` hoặc `file="app/api/deps.py"`) hoặc tên biểu tượng (`symbol="get_db"`).
- **Không tra cứu ID trung gian lãng phí:** Không cần gọi các tool liệt kê (`list_files_in_project`, `list_workspaces`,...) chỉ để tìm `file_id` hoặc `node_id` khi bạn đã biết tên file hoặc tên hàm/lớp.
- **Tận dụng dữ liệu giàu thông tin:** Kết quả trả về từ `get_file_structure` đã tích hợp sẵn chữ ký (`signature`), tóm tắt chức năng (`summary`), tọa độ dòng (`start_row`, `end_row`), và docstring; còn `get_callers` đã trả trực tiếp `raw_code` của target và từng caller kèm `caller_count`. **Tuyệt đối không** gọi lặp `get_node_info` hay `get_node_content` cho từng node chỉ để đọc lại thông tin này.

## 3. Bản Đồ Công Cụ Trọng Tâm Theo Mục Đích

| Mục đích | Tool tối ưu | Tham số chính | Đặc điểm |
| :--- | :--- | :--- | :--- |
| **Tìm kiếm ngữ nghĩa kèm Code (Semantic Code Search)**| `search_code_snippets` *(hoặc `search_in_repo_and_branch`)* | `query="<concept_or_feature>"`, `repository_id=...` | **Ưu tiên số 1 khi cần đọc hiểu logic, giải thích thuật toán/validation.** Trả về trực tiếp `code_snippet` triển khai; trả lời ngay trong 1 turn, không gọi lại `get_node_content`. |
| **Tìm kiếm vị trí/Metadata nhanh (Fast Symbol Lookup)**| `search_symbols_metadata` | `query="<symbol_or_concept>"`, `repository_id=...` | **Trinh sát siêu nhẹ:** Trả về `node_id`, `name`, `file_path` để làm đầu vào cho `get_call_hierarchy`, `get_callers`, hoặc `get_callees` mà không tải code. |
| **Khám phá cấu trúc file & Outline** | `get_file_structure` | `file="<path_or_name>"` | Trả về cây AST phong phú của file (classes, methods, signatures, summaries, line ranges) khi đã biết tên/đường dẫn file. |
| **Bản đồ gọi hàm đa tầng (Call Hierarchy)** | `get_call_hierarchy` | `workspace_id=...`, `symbol="<name>"`, `direction="both"`, `depth=3` | Cây gọi hàm đa tầng (mặc định 3 cấp, cả callers và callees) chỉ gồm metadata tối thiểu + `summary`/`docstring`/`signature` (không tải `raw_code`). |
| **Tìm các nơi gọi & Blast Radius (1-level)** | `get_callers` | `workspace_id=...`, `symbol="<name>"`, `file="<optional>"` | Trả về `raw_code` của target và toàn bộ callers trực tiếp (1 level) kèm `call_lines` và `caller_count` để quyết định có mở rộng tiếp level 2 hay không. |
| **Tìm các hàm phụ thuộc (1-level Callees)** | `get_callees` | `workspace_id=...`, `symbol="<name>"`, `file="<optional>"` | Trả về `raw_code` của target và toàn bộ callees trực tiếp (1 level) kèm `call_lines` và `callee_count`. |
| **Đọc mã nguồn chi tiết** | `get_file_content` | `file="<path_or_name>"` | Đọc nội dung file khi cần xem chi tiết logic triển khai. |

## 4. Quy Trình Khám Phá Dự Án Mới (Khi Chưa Biết Context)
Chỉ thực hiện khi bắt đầu khám phá một dự án mới hoàn toàn chưa rõ cấu trúc:
1. **Xác định Repository:** Nếu chưa có `repository_id`, gọi `list_workspaces` một lần (trả cả cây workspace → repository → project) rồi chọn repository có `git_url` và `branch_name` khớp với `git remote get-url origin` và `git branch --show-current`. Nếu nhiều repository cùng khớp, hỏi user.
2. **Chuyển ngay sang truy vấn trực tiếp:** Dùng ngay `get_file_structure` hoặc `search_in_repo_and_branch` cho các file/chức năng cần tìm hiểu. Không gọi lại các tool listing.

## 5. Quy Tắc Tiết Kiệm Token & Tin Tưởng Đồ Thị (Anti-Paranoia)
- **Tin tưởng kết quả phân tích Graph & AST:** Khi các tool đồ thị (`get_call_hierarchy`, `get_callers`, `get_callees`, `get_file_structure`) trả về kết quả, hãy sử dụng trực tiếp kết quả đó để trả lời.
- **Tin tưởng kết quả Semantic Search kèm Code Snippet:** Khi sử dụng `search_code_snippets` (hoặc `search_in_repo_and_branch`), kết quả đã chứa sẵn thân mã nguồn (`code_snippet`). Trả lời ngay lập tức dựa trên snippet này, tuyệt đối không gọi thêm `get_node_content` hay `get_file_content` chỉ để đọc lại đoạn code đó.
- **Nghiêm cấm tải hàng loạt mã nguồn:** Tuyệt đối không gọi `get_file_content` lặp đi lặp lại trên nhiều file chỉ để grep/đọc chéo thủ công khi đồ thị đã phân tích. Chỉ đọc nội dung của đúng 1 file mục tiêu khi câu hỏi yêu cầu xem mã nguồn chi tiết của file hoặc hàm đó.
- **Xử lý quan hệ gián tiếp / Alias:** Nếu một hàm được bọc qua dependency alias (ví dụ: `CurrentUser = Annotated[..., Depends(get_current_user)]`), hãy truy vấn usages của alias (`symbol="CurrentUser"`) hoặc kiểm tra chữ ký ở file khai báo, không tải thủ công toàn bộ các file trong dự án.
