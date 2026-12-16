# Mốc 0 · Baseline indexing ngày 16/12/2026

Mã ứng dụng tại `refactor/backend@26d4162bf23d22edc3591bb8781f97a410d42286`. Dùng các kết quả dưới đây để đối chiếu sau refactor. Các ca tích lũy dữ liệu và lệch tọa độ ghi nhận lỗi hiện tại. Khi sửa lỗi, cập nhật kỳ vọng có chủ đích theo [ma trận đích](../../../plans/backend-engine/indexing.md#ma-trận-kiểm-thử).

## Chạy từ root trên Linux

```sh
uv sync --all-packages --frozen
uv run pytest backend/tests -q
BASELINE_DOCKER=1 uv run pytest backend/tests -qs
BASELINE_DOCKER=1 BASELINE_SCALE=5 uv run pytest backend/tests -m integration -qs
BASELINE_DOCKER=1 BASELINE_SCALE=10 uv run pytest backend/tests -m integration -qs
SOURCE_CONTEXT_GITHUB_APP_ID=1 SOURCE_CONTEXT_GITHUB_APP_NAME=test uv run --env-file .env.example python -m backend.tests.baseline.capture
```

- Test local cần Git. [sample.py](sample.py) tạo hai commit tạm với tác giả và thời gian cố định. SHA `66a5557` có FastAPI import router từ file khác, Express mount router JS trong TS qua hai prefix, TSX gọi fetch hai lần và gọi hàm sau emoji. SHA `d7e7ecd` đổi routes.py thành handlers.py và bỏ GET /api/old.
- [replay.py](replay.py) đọc SCIP thật đã lưu trong [fixtures](fixtures/). Ba JSON ghi đường dẫn, node và cha theo `path:start-end:type:name` (byte, cuối loại trừ), signature, cạnh tham chiếu, API và neo, ứng viên embedding với summary và text. So sánh đã sắp xếp, bỏ UUID và thời gian. Web giống nhau ở hai SHA.
- Test Docker tạo một Neo4j Community mới mỗi lượt, cổng Bolt ngẫu nhiên trên loopback, xóa container và volume tạm trong finally. Tiến trình con dùng cấu hình từ .env.example và thư mục pytest riêng. Gọi trực tiếp execute_repository_indexing_pipeline, thay thế SQL session, checkout từ xa, kiểm tra HEAD, S3 và sandbox. Qdrant chạy trong RAM qua QdrantVectorStore, StaticCodeEnricher và vector cố định [1, 0], cache vector tắt. Ca sạch kiểm tra thêm cạnh, neo đã lưu, summary Neo4j và text của point. Traceback fixture scip failure là lỗi chủ động ở lượt thứ ba.
- Lệnh cuối kiểm tra lại từng document SCIP từ container mới, dùng command builder của ứng dụng với bind mount tạm chỉ đọc và tắt mạng. Registry hiện kiểm tra đủ tag local sandbox/python310 đến python314 và sandbox/node24, đều latest. Hai image thực thi là python310 và node24. Không dùng volume workspace_repo.

## Kết quả trên một kho Neo4j ban đầu rỗng

Mỗi dòng là trạng thái tích lũy sau một lượt. Job 101 chạy lại cùng SHA bằng cách đặt lại PROCESSING. Job 102 dùng SHA đổi tên. Số cạnh REF là REFERENCE_TO. Mỗi API đều có một neo. Có hai RESOLVES_TO sau mỗi lượt.

| Lượt | Job | File | Node UAST | REF | API | Point | Giây | Đỉnh RSS KiB |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Sạch | SUCCESS | 5 | 40 | 1 | 6 | 5 | 4.206 | 235432 |
| Force | SUCCESS | 10 | 80 | 3 | 6 | 10 | 0.755 | 235560 |
| Lỗi SCIP sau khi ghi hai project | FAILED | 15 | 120 | 3 | 6 | 10 | 0.399 | 236072 |
| Đổi tên và xóa route | SUCCESS | 20 | 159 | 4 | 5 | 14 | 0.648 | 236200 |

- Force cùng SHA tăng gấp đôi file, node và point. Sau lỗi SCIP vẫn còn 5 file và 40 node vừa ghi thêm. Lượt cuối bỏ được API cũ nhưng còn ba File routes.py bên cạnh một handlers.py. Số cạnh REF là quan sát của lượt đo, thứ tự chọn definition giữa các bản trùng có thể ảnh hưởng kết quả.
- Hai fetch giống nhau có neo riêng [29,48) và [54,73). FastAPI có /api/users và /api/old, Express có /v1/items và /v2/items. Signature TSX hiện có dạng def load().
- SCIP TSX khai báo UTF-16. Sau 🌏, range [5,29,33] của load cho [135,139) qua LineIndex thay vì [134,138). Cạnh View → load bị thiếu. Test xfail strict ghi nhận sai lệch và báo XPASS khi hành vi đổi.
- Lần chạy scip-python đầu với fixture thiếu pyproject.toml báo version undefined và TypeError trong normalizeNameOrVersion. Thêm project.name và version 1.0.0 giúp cả hai SHA chạy thành công. Có thể tái hiện bằng cách bỏ mục server/pyproject.toml trong FILES khi chạy capture trên bản sao fixture.

## Đo index sạch theo cỡ

Intel i5-12450H, 12 CPU logic, MemTotal 15456212 KiB, CPython 3.13.14. Một pipeline tuần tự, batch 50 mỗi project, heap Neo4j tối đa 512 MiB và page cache 128 MiB. Một lần đo mỗi cỡ với process và DB mới, cache hệ điều hành tự nhiên. Lượt force dùng lại process và DB. Cỡ 5× và 10× nhân bản file vào thư mục con và nhân document SCIP với đường dẫn và symbol riêng. Các route trùng khi nhân bản cho 0 liên kết RESOLVES_TO ở cả hai cỡ lớn.

| Cỡ | File / node / point | Parse + ghi (s) | Đọc SCIP + graph + API (s) | Link (s) | Embed (s) | Tổng (s) | RSS KiB | Cypher / upload / batch |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 1× | 5 / 40 / 5 | 1.580 | 0.854 | 0.153 | 0.047 | 4.206 | 235432 | 135 / 5 / 2 |
| 5× | 25 / 200 / 25 | 3.042 | 0.997 | 0.073 | 0.080 | 6.280 | 237984 | 562 / 25 / 2 |
| 10× | 50 / 400 / 50 | 3.849 | 1.556 | 0.111 | 0.066 | 7.240 | 236904 | 1097 / 50 / 2 |

Thời gian từng bước cộng cả hai project. Tổng gồm khởi tạo schema và điều phối. Bộ đếm đo lời gọi db.cypher_query, upload_fileobj giả và upsert_batch. Log -s in ru_maxrss tích lũy của tiến trình Python sau từng bước, gồm Qdrant local. Kích thước nhỏ và dao động giữa các process chưa đủ để đặt ngân sách RAM.

Sandbox thật ở cỡ 1×, đo riêng lượt đối chiếu thành công. Thời gian gồm khởi động và đọc output. RAM là mẫu memory_stats.usage lớn nhất từ Docker, nghỉ 50 ms giữa lần lấy mẫu, có thể bỏ lỡ đỉnh.

| SCIP | Giây | RAM mẫu (byte) | Protobuf (byte) |
|---|---:|---:|---:|
| scip-python 0.6.8 gốc | 2.125 | 215756800 | 2202 |
| scip-typescript 0.6.2 | 0.905 | 263139328 | 2082 |
| scip-python 0.6.8 đổi tên | 1.571 | 124461056 | 2003 |

## Giới hạn và kiểm tra

Chưa đo Celery worker thật, broker, enqueue force, commit/rollback PostgreSQL, S3 và Qdrant qua mạng, cache nóng/lạnh có kiểm soát, LLM, chất lượng retrieval, MCP end-to-end hay cạnh tranh giữa worker. Chưa đếm cây và vector còn sống theo heap, chưa thử repo lớn vượt một batch mỗi project hoặc sandbox thật ở 5× và 10×. Publish, swap và GC thuộc các mốc sau.

Ruff format và check đạt. Pytest local có 1 pass, 1 skip Docker và 1 xfail UTF-16. Khi bật Docker có 2 pass và 1 xfail. Mypy toàn repo báo 31 lỗi ở 7 file ngoài bộ test. Đối chiếu bằng các lệnh sau.

```sh
uv run ruff format .
uv run ruff check --fix .
uv run mypy .
uv run mypy --exclude '^backend/tests/baseline/' .
uv run pytest
```
