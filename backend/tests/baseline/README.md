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
- Lệnh cuối kiểm tra lại từng document SCIP từ container mới, dùng command builder của ứng dụng với bind mount tạm chỉ đọc và tắt mạng. Từ mốc 2 chỉ cần hai image thực thi `sandbox/python310:latest` và `sandbox/node24:latest`. Không dùng volume workspace_repo.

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

## Mốc 3 · Đọc lại file đã lưu

Chạy các lệnh đầu tài liệu cho 1×, 5×, 10× và đối chiếu sandbox. Lệnh dưới đây tạo checkout tạm gồm 100 file nguồn tổng cộng khoảng 50 MB. Mỗi file có thêm một dòng comment gồm dấu mở comment, 500.000 ký tự ASCII và xuống dòng. Các symbol và tọa độ cũ giữ nguyên.

```sh
BASELINE_DOCKER=1 BASELINE_SCALE=20 BASELINE_PADDING=500000 uv run pytest backend/tests -m integration -qs
```

### Đo lại trên cùng máy

Mỗi ô có hai số lần lượt cho `b4df93e` và mốc 3. Mỗi cỡ chạy một lần trên bản sao riêng với process và Neo4j mới, một pipeline tuần tự, cấu hình Qdrant và cache như mốc 0. Ở mốc 2, để tạo ca cuối, thêm comment cuối mỗi file Python, JS, TS, TSX trong `FILES` của bản sao [sample.py](sample.py) rồi chạy với `BASELINE_SCALE=20`. S3 mốc 2 bỏ qua nội dung upload, mốc 3 lưu và đọc lại bằng khóa SHA-256 trong thư mục tạm trên đĩa.

| Cỡ | File / node / point | Peak RSS (KiB) | Tổng (s) | Cypher | S3 ghi / đọc ở mốc 3 | Lô vector |
|---|---|---:|---:|---:|---:|---:|
| 1× | 5 / 40 / 5 | 235276 → 236152 | 4,030 → 4,505 | 135 → 94 | 5 / 12 | 2 |
| 5× | 25 / 200 / 25 | 235260 → 235468 | 5,369 → 5,815 | 562 → 370 | 25 / 61 | 2 |
| 10× | 50 / 400 / 50 | 236160 → 235824 | 8,218 → 7,419 | 1097 → 715 | 50 / 121 | 2 |
| 20× có comment | 100 / 800 / 100 | 317288 → 242180 | 13,033 → 10,560 | 2167 → 1406 | 100 / 241 | 3 |

| Cỡ | Parse + ghi (s) | SCIP + graph + API (s) | Link (s) | Embed (s) |
|---|---:|---:|---:|---:|
| 1× | 1,486 → 1,714 | 0,809 → 0,978 | 0,152 → 0,169 | 0,042 → 0,113 |
| 5× | 2,667 → 2,658 | 1,020 → 1,229 | 0,068 → 0,077 | 0,079 → 0,228 |
| 10× | 4,888 → 3,903 | 1,520 → 1,509 | 0,087 → 0,091 | 0,073 → 0,261 |
| 20× có comment | 8,442 → 6,165 | 2,437 → 2,110 | 0,092 → 0,109 | 0,062 → 0,502 |

RSS của ba cỡ nhỏ lệch dưới 1 MiB. Khi thêm comment, đỉnh giảm 75.108 KiB (23,7%). Chạy lại bằng lệnh 20× trên ngay trong worktree cho 238.280 KiB, 11,866 giây và cùng số lần đọc, ghi. Cả hai phiên bản ở cỡ 20× đều có 20 REF, 120 API, 120 neo và 0 liên kết do các route trùng khi nhân bản.

Đây là ca tăng dung lượng source trong khi số symbol giữ nguyên. Độ trễ S3 thật, nhiều worker đồng thời, repo có nhiều symbol và chất lượng embedding thật vẫn chưa đo. SCIP vẫn cần protobuf và bảng symbol của một project trong lúc chuyển đổi. Số liệu RAM là đỉnh tích lũy của process replay, gồm cả Qdrant local.

Sandbox chạy riêng ở 1×. Các document khớp cả ba protobuf. Python gốc, TypeScript và Python sau đổi tên lần lượt mất 2,104 / 0,928 / 1,722 giây. Mẫu RAM cao nhất tương ứng là 228597760 / 273039360 / 123564032 byte.

### Đối chiếu hành vi

- Các snapshot JSON gốc giữ nguyên. Mốc 3 đọc bảng SCIP một lần mỗi project. Ca sạch có 1 REF, 6 API, 6 neo và 2 liên kết. Sau force, lỗi giữa chừng và đổi tên, tổng REF là 2, 2, 3. Mỗi lượt thành công chỉ ghép caller và definition trong các UID file vừa ghi. Test kiểm tra cả UID hai đầu cạnh gọi nội bộ. File, node và point cũ vẫn tích lũy như mốc 0.
- Test offline theo dõi UAST bằng weak reference, cấm gọi lại parser, di chuyển checkout trước khi dò API và tạo embedding. Các ca bổ sung kiểm tra NestJS, hai prefix FastAPI, giới hạn cache hai file, checksum, phân lô theo byte và số node, giải phóng vector, summary từng lô và lỗi ghi thiếu. Test Docker ghi thêm một file 516 node sau khi lấy số đo 1× để kiểm tra thứ tự và cha con qua ranh giới lô 500 node.
- Bỏ qua file vượt `scanner_max_file_size_bytes` (mặc định 1.000.000 byte) và symlink ra ngoài checkout. File rỗng vẫn có node File. Khi Tree-sitter báo lỗi cú pháp, ghi cảnh báo và lưu phần parse được. Embedding dùng tối đa 50 mục và ngưỡng 2 MiB cho các trường văn bản UTF-8 mỗi lô. Một mục vượt ngưỡng được gửi riêng để giữ nguyên nội dung.
- Ca UTF-16 sau emoji vẫn xfail. Chưa thay đổi bước ghép API, publish hoặc dọn dữ liệu cũ.

## Mốc 5 · Cô lập graph theo root

Chạy từ root với Docker. Lệnh đầu dùng Qdrant trong RAM. Lệnh thứ hai thêm container Qdrant độc lập để kiểm tra payload index kiểu integer trên server.

```sh
BASELINE_DOCKER=1 uv run pytest -qs --tb=short
BASELINE_DOCKER=1 BASELINE_QDRANT=1 uv run pytest -qs --tb=short
```

Fixture tạo container tạm với cổng ngẫu nhiên trên loopback, không gắn volume của stack. Dùng SCIP đã ghi, embedding cố định, session SQL giả và S3 trên đĩa tạm. [roots.py](roots.py) kiểm tra graph và point âm trước khi mô phỏng chuyển graph sang ACTIVE. Thời gian gồm kiểm tra và mô phỏng trong process replay. Các số đếm cộng dồn mọi trạng thái trước khi chèn dữ liệu sai quyền để test MCP.

| Lượt với Neo4j và Qdrant server | File | UAST | REF | API và neo | Point | Giây | Đỉnh RSS KiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| Sạch | 5 | 40 | 1 | 6 | 5 | 5,5639 | 252980 |
| Force cùng SHA và job | 10 | 80 | 2 | 12 | 10 | 0,6545 | 269712 |
| Lỗi SCIP | 15 | 120 | 2 | 12 | 10 | 0,2948 | 269968 |
| Đổi tên và xóa route | 20 | 159 | 3 | 17 | 14 | 0,6375 | 270352 |

- Force cùng job 101 giữ UID file, API và vector của graph cũ khi dựng graph mới. Lỗi SCIP chỉ đánh dấu hai root đang dựng là FAILED. Khi đổi SHA, route đã xóa vẫn nằm trong graph cũ và biến mất khỏi kết quả ACTIVE.
- Kiểm tra truy cập trực tiếp file và node, giới hạn project, trạng thái thiếu hoặc sai, cạnh gọi khác graph, point âm xếp hạng cao, point dương sai chủ sở hữu, tìm kiếm vector và hai đường dự phòng symbol/file. Tập quyền rỗng bỏ qua embedding. Dữ liệu bị từ chối không tạo lượt đọc S3.
- Hai lỗi chủ động trong log là `fixture scip failure` và `has not been published`. Ca cuối chạy lại pipeline không mô phỏng kích hoạt và xác nhận job thất bại, graph đang đọc giữ nguyên. Mốc 5 chưa có publish thật. Cần mốc 6 trước khi chạy worker với dữ liệu sử dụng thực tế.
- Chưa đo khóa ghi, swap nhiều project, thời gian lệch giữa hai kho, khôi phục khi worker bị ngắt hoặc GC. Lỗi UTF-16 sau emoji giữ nguyên xfail.

## Mốc 6 · Publish toàn repo

Từ mốc này, test Docker chạy cả PostgreSQL 17 và Neo4j Community tạm, không dùng session SQL giả và không mô phỏng swap. Thêm `BASELINE_QDRANT=1` để chạy Qdrant server tạm. Cả ba dùng cổng loopback ngẫu nhiên, không gắn volume của stack. Checkout Git được tạo cục bộ. SCIP dùng protobuf đã lưu, embedding dùng vector hai chiều cố định, cache tắt và S3 dùng file trong thư mục pytest.

```sh
uv run pytest -q
BASELINE_DOCKER=1 uv run pytest -m integration -qs
BASELINE_DOCKER=1 BASELINE_QDRANT=1 BASELINE_MOVE_POINTS=10000 uv run pytest -qs --tb=short
BASELINE_DOCKER=1 BASELINE_QDRANT=1 BASELINE_SCALE=20 BASELINE_PADDING=500000 uv run pytest -m integration -qs
```

### Số đo

Mỗi cỡ chạy một lần, một pipeline tuần tự, ba container mới. Cột cửa sổ đo từ đầu lượt chuyển vector cũ đến khi Neo4j đã commit, gồm cả kiểm tra khóa và số point. Đây là khoảng có thể thiếu kết quả tìm kiếm, không phải phép đo thời gian mất dịch vụ. Tổng thời gian pipeline có cả kiểm tra fixture. RSS là đỉnh tích lũy của process replay tại cuối từng lượt.

| Lượt | Point cũ / mới | Chuyển cũ (ms) | Chuyển mới (ms) | Cửa sổ (ms) | Tổng (s) | Đỉnh RSS KiB |
|---|---:|---:|---:|---:|---:|---:|
| 5 file, lần đầu | 0 / 5 | — | 27,9 | 41,9 | 6,658 | 257160 |
| Force cùng SHA, job 101 | 5 / 5 | 31,0 | 27,9 | 76,4 | 0,820 | 275276 |
| Lỗi SCIP ở project thứ hai | — | — | — | — | 0,399 | 275532 |
| Đổi tên và xóa route, job 102 | 5 / 4 | 27,0 | 24,4 | 64,0 | 0,866 | 276044 |
| 100 file, khoảng 50 MB, lần đầu | 0 / 100 | — | 31,3 | 42,2 | 12,544 | 260492 |
| 100 file, force | 100 / 100 | 32,7 | 30,9 | 75,1 | 5,524 | 262356 |

Đo riêng hai nhóm 10.000 point tổng hợp trong collection khác trên Qdrant server. Lượt chuyển ID dương sang âm mất 98,4 ms và lượt chuyển ID âm sang dương mất 95,8 ms. Mỗi lượt gồm kiểm tra số lượng và chờ xác nhận, chưa gồm dựng hoặc swap graph.

### Kiểm tra hồi quy

- [replay.py](replay.py) và [roots.py](roots.py) so sánh file, API, node, cạnh, neo và embedding. Sau force, graph cũ còn nguyên đến lúc publish. Lỗi SCIP xảy ra sau khi project đầu đã ghi 3 vector. Hai root mới chuyển FAILED, cả 5 point đang phục vụ và hai root ACTIVE vẫn còn. Sau lần đổi SHA, tổng cộng 20 file, 159 node, 4 REF, 19 API và 17 point ở mọi trạng thái. Còn 4 point đang phục vụ.
- [publication.py](publication.py) thử khóa trùng repo, giao lại message, lỗi broker, đổi SHA hoặc cấu hình khi dựng, qua hai lượt chuyển payload, lỗi ở root cuối của transaction, hoàn tất SQL sau swap, project rỗng, thay đổi project và các đường xóa. Các traceback do chủ động gây lỗi được kiểm tra qua trạng thái của cả ba kho.
- Chưa chạy broker và worker Celery thật, GitHub từ xa, S3 hoặc embedder thật trong lượt đo này. Dùng ngoại lệ tại ranh giới các bước, chưa thử kill process, mất mạng giữa một lệnh ghi hoặc hỏng ổ đĩa. UTF-16 sau emoji vẫn xfail. Chưa triển khai GC.

### Đối soát sau gián đoạn

Job chỉ được nhận khi PROCESSING và tiến độ 0. Khi tiến độ khác 0, worker nhận lại message sẽ bỏ qua. Xác nhận worker đã ngừng ghi trước khi xử lý. Nếu đang dựng, đối chiếu log `Build` với UID âm và trạng thái BUILDING của từng root. Không dùng riêng job hoặc SHA làm định danh lần chạy.

Tiến độ 95 được commit trước khi bắt đầu publish. Nếu bị ngắt, job có thể vẫn PROCESSING ở 95 để chặn lần ghi kế tiếp. Tập hợp phần JSON sau `publish_plan` của **cùng lần chạy** vào `publish.jsonl`, một dòng cho mỗi project. Dùng môi trường backend trỏ đúng ba kho và chạy từ root.

```sh
uv run python -m app.indexing.reconcile publish.jsonl
```

Mặc định công cụ chỉ đọc, báo trạng thái root, số point và phân nhóm theo UID root thật của node. Khi còn PUBLISHING, không chạy lại lệnh chuyển toàn bộ ID dương sang âm. Cần kiểm tra từng nhóm, khôi phục hoặc hoàn tất chuyển đổi có kiểm soát trước khi tiếp tục. Nếu thiếu log do ngắt trước khi cấp đủ UID, kiểm kê trực tiếp theo log Build, trạng thái và thời gian.

Chỉ khi Neo4j đã swap đủ repo và Qdrant khớp, có thể hoàn tất phần SQL còn thiếu bằng lệnh bên dưới. Lệnh lấy khóa, kiểm tra tập project, đúng lần chạy, SHA, graph và point trước khi ghi. Sau đó áp dụng quy tắc auto-index khi HEAD đổi.

```sh
uv run python -m app.indexing.reconcile publish.jsonl --finish-sql
```

Không có transaction chung giữa ba kho. Khi sửa hoặc xóa project, repo, workspace, nếu bị ngắt giữa retire và commit SQL, đối chiếu log retire và các ID đã ghi nhận trước cascade với trạng thái SQL trước khi thử lại. Công cụ hoàn tất SQL ở trên chỉ áp dụng cho job index.

## Mốc 7 · Thu gom Neo4j và Qdrant

Beat gửi `collect_garbage_task` lúc **00:00 UTC hằng ngày** (07:00 Việt Nam). `crontab(hour=0, minute=0)` chốt cả giờ và phút. Nếu bỏ `minute`, lịch sẽ khớp mỗi phút trong giờ 00. Message hết hạn nhận sau một giờ. Worker hiện có xóa ngay khi chạy task, không có dry-run hay thời gian giữ tối thiểu.

GC chọn từng UID âm của root `FAILED` hoặc `RETIRED` với `failed_at` hoặc `retired_at` hợp lệ. Nếu có bất kỳ job `PROCESSING` ở 95%, GC hoãn **tất cả** root `RETIRED` để giữ dữ liệu cho đối soát mốc 6. Vẫn xử lý `FAILED`. PostgreSQL chỉ được đọc. GC không đụng đến S3 và thư mục checkout.

GC lấy khóa Redis không chờ, gia hạn trước khi ghi và dừng khi mất khóa. Sau khi kiểm tra quyền sở hữu, GC xóa point theo UID âm và xác nhận còn 0 point trước khi xóa UAST, API, file theo lô 500 rồi xóa root. Lỗi ở một root được ghi vào log kèm pha và số lượng đã xác nhận. Task báo lỗi sau khi thử các root độc lập. Lượt chạy sau tiếp tục từ dữ liệu còn lại.

### Tái hiện từ root

```sh
uv run pytest backend/tests/baseline -q -k gc_schedule
BASELINE_DOCKER=1 uv run pytest backend/tests/baseline -qs -k garbage_collection
BASELINE_DOCKER=1 BASELINE_QDRANT=1 uv run pytest -qs --tb=short
```

[Fixture GC](garbage_collection.py) dùng container riêng cho Neo4j Community, PostgreSQL 17, Qdrant và Redis 8.6, với cổng loopback ngẫu nhiên. Các traceback do chủ động gây lỗi được kiểm tra bằng truy vấn lại từng kho. Lượt chạy toàn bộ ngày 16/12/2026 mất 59,93 giây, 21 test đạt và 1 xfail UTF-16 đã biết.

| Ca kiểm tra | Kết quả quan sát |
|---|---|
| Beat, Redis và worker Celery | Với đồng hồ giả lập, Beat gửi task lúc 00:00, không gửi lúc 00:01. Worker chạy trong 0,160 giây, xóa 1 point, 507 node, 2 API (một API thiếu neo), 1 file và 1 root. |
| Cùng SHA, job và khóa source | Graph, API và vector ACTIVE giữ nguyên. Bỏ qua UID không âm, trạng thái khác, root thiếu timestamp. Khi job 95% còn tồn tại, chỉ dọn FAILED. Sau SQL cascade, dọn được RETIRED. |
| Gián đoạn sau mỗi pha | Chạy lại hai lần sau mỗi lỗi. Hết dữ liệu thuộc root cũ, kể cả khi file đã xóa. Collection chưa tạo cũng dọn được graph rỗng. |
| Qdrant lỗi hoặc xác nhận sai | Khi lệnh lỗi, chỉ được nhận hoặc báo hoàn tất nhưng còn point, giữ nguyên graph. |
| Khóa và quyền sở hữu | Lượt trùng bỏ qua. Mất khóa sau 500/501 node thì còn 1 node cho lượt sau và khóa của chủ mới vẫn còn. File hoặc API chung hai root và timestamp đổi sau khi chọn đều chặn xóa root liên quan, kể cả point. |

Chưa chạy daemon Beat qua nửa đêm thực, kill tiến trình giữa một lệnh ghi hoặc đo trên kho production. Khi cần rollback, tạm dừng Beat và chờ lượt GC đang chạy kết thúc trước khi sửa dữ liệu.
