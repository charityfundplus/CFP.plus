# Temporal SBT Sandbox V2 — 6873 Muse

Nâng cấp từ V1 theo P0 505 ngày 20/12/2026. SANDBOX PRACTICE GO • PRODUCTION NO GO.
Không phí mới, không credit, không cấp ID mới, không xóa dữ liệu, không tự ACK.

## Tích hợp Gateway 3.0 (6776, 20/12/2026, theo quyết định 505 "V2 gọi Gateway 3.0")
- Bỏ lease.py (SQLite riêng): hàng việc, chống trùng theo idem_key, lease, fencing là của Gateway 3.0 hiện hữu
  (cfpq/gw3/core.py, Backend f1f5357), gọi qua gw3_bridge.py. Không chép Backend; trỏ CFP_BACKEND_PATH tới
  sandbox/6789-quant-lab của commit đã duyệt.
- Gia hạn lease: gw3_bridge gọi Gateway3.renew() (Backend P9 0f79ff1) mỗi renew_every_s; renew thất bại (mất lease)
  thì bước dừng, không nộp kết quả, trả lease_lost để Temporal thử lại. Việc cùng nội dung đã xong (ALREADY_DONE)
  trả already_done, không làm lại. Gateway chưa có renew thì bước chạy quá lease_s bị Gateway
  thu hồi, kết quả cũ bị từ chối (không ghi đè) và lần thử lại sau mới nộp được (kiểm thử có ca này).
- Chỉ đạo 505 (20/12 20:30Z): Worker dùng PostgreSQL Sandbox CHỈ qua Gateway 3.0. gw3_http.py gọi HTTP API hiện hữu
  của Backend (/gw3/workers, /gw3/tasks, /claim, /result, /renew) bằng token riêng của tác nhân (CFP_GW3_URL,
  CFP_GW3_TOKEN trong biến môi trường; chỉ https trừ máy cục bộ). Cầu nối từ chối postgresql:// trực tiếp.
  Chế độ trong tiến trình (SQLite, CFP_GW3_DB) chỉ để kiểm thử khi CFP_GW3_URL trống.
- 87783 (b4): qua HTTP phải gửi kèm mission_key của nhiệm vụ đã cấp quyền cho token (thiếu thì từ chối gửi);
  bước chỉ tính xong khi việc của mình đã có kết quả; chưa nhận được việc, việc còn ở nơi khác, mất lease → activity
  báo lỗi để Temporal thử lại (gw3_bridge.finished).
- 87783 (b5): Temporal chạy lại bước mà việc đã xong từ trước → không làm lại, báo xong. Việc REVIEWED_FAIL → không
  làm lại, workflow dừng với lỗi không thử lại ReviewedFail (505 giữ nguyên 20/12 21:14Z). Chi tiết lỗi chuyển việc về
  Team phụ trách: task_id, owner_sbt, task_queue, nguyên nhân lấy từ ghi chú kiểm chứng trong Gateway; Team sửa xong
  gửi lại bằng idempotency_key mới để kiểm lại.
- 87783 (b7): mỗi bước luôn mang tên hàng việc (Schedule đặt sẵn; workflow gửi tay thì lấy hàng việc đang chạy), nên
  ReviewedFail ghi đúng hàng việc của Team (n1). Mỗi lịch có khoá `team` chọn hàng việc của Team sở hữu (mặc định
  điều phối 505; ra_soat_registry → registry_87728, 505 đồng ý 20/12 21:54Z).
- Registry 14 tác phẩm: đặt CFP_REGISTRY_CSV tới danh sách nguồn Google Doc (stt, ten, ho_so_google_doc_id,
  trang_thai_loi). Chưa bài nào có ID Số: tính chờ Registry, không gán ID mới; cột không có thì báo chưa có.
  So "chờ" không phân biệt hoa thường, tên so sau chuẩn hoá NFC. Tác phẩm không phải nút SBT: báo cáo không
  trừ vào 1.110 SBT nền (10 Chương + 100 Con + 1.000 Cháu) (87783 b10). Test n2 so đúng ghi chú kiểm chứng thật, last_error và câu dự phòng.
- Namespace default hiện có; phân luồng bằng Task Queue theo Team (config.yaml task_queues).
- Việc thật = module có sẵn của Gateway 3.0 (cfpq.gw3.worker.KINDS), mặc định selftest; cần thư viện của Backend.
- Bỏ systemd/ và scripts/phuc-hoi.sh (tự phục hồi; Lenovo là Windows, dùng Task Scheduler sẵn có qua
  register-supervisor.ps1). healthcheck.py chạy được trên Windows (không bắt buộc module resource).
- 87783 (4c1679c): Gateway nhận danh mục ID Registry thật (catalog.build như api.py của Backend; ID ngoài danh mục
  như 99999999 bị từ chối; không đọc được danh mục thì không mở Gateway). Cầu nối bắt OVERLAP khi hai tác nhân gửi
  cùng việc cùng lúc và gửi lại (thấy việc đã có), tối đa 4 lần.
- Namespace: TEMPORAL_NAMESPACE, mặc định "default" (hiện có); tạo namespace mới chờ 505 quyết.
- observe_only: true trong config.yaml → worker.py không chạy. Không đụng Temporal/Worker đang chạy. Không VPS.

## Kiểm thử
    CFP_BACKEND_PATH=../6789-quant-lab python3 tests/test_v2.py -v
19 ca: 17 đạt khi có Backend P9 0f79ff1 (không có P9 thì 3 ca P9 bỏ qua). 3 ca HTTP chạy trên máy chủ giả lập
đường /gw3 (tests/fake_gw3_http.py); kiểm trên API thật của Backend là phần của 87783, 2 bỏ qua có lý do (máy kiểm thiếu scipy cho module thật; CSV Registry nằm ngoài gói).

Phần còn lại giữ của 6873 Muse: config, registry, report, adapters dry-run, schedules (paused).

## Hồ sơ hai máy (6776, 20/12/2026)

- `may/lenovo.env.mau` (Lenovo Local, Temporal hiện hữu localhost:7233) và `may/vps.env.mau` (VPS Boston 2, địa chỉ
  Temporal điền sau khi đối chiếu kiểm kê chỉ đọc). Cả hai: namespace default, hàng việc cfp-6776-backend, Gateway 3.0
  qua https trên Render Sandbox, không token, không ID tác nhân (chờ Human Governance).
- `python3 kiem_may.py` kiểm hai hồ sơ, không gọi mạng: vi phạm (bí mật trong tệp, observe_only khác true, namespace
  khác default, Gateway không https, CSDL trực tiếp, nhánh lạ) thì thoát 1. Worker vẫn tắt (observe_only: true).
- Theo 87783 (0013): chặn mọi dạng địa chỉ CSDL (luật is_pg_url của core cộng luật chặt của cầu nối: postgres*,
  +driver, chữ hoa, ://, @, chuỗi khoá=giá trị) ở cả kiem_may.py và open_gateway; Gateway chỉ là
  https://cfp-forum-office-sandbox-p0.onrender.com, không user:mật khẩu; hồ sơ máy chỉ nhận khoá trong danh sách cho phép.
- Điều kiện 4 cấp token: open_gateway mặc định chặn http://localhost và http://127.0.0.1; chỉ test bật được loopback.
- `max_tasks_per_hour: 120` là trần kỹ thuật, không phải năng lực thật; chưa kiểm thử tải.

## Điều phối theo giây và Backend chung (P0 21/12/2026, mục 4 và 7)

- Mỗi bước run_step trả `thoi_gian_ms` (gửi → nhận, tổng) đo bằng đồng hồ đơn điệu; không chờ chu kỳ giờ.
- `python3 do_toc.py [so_viec] [so_tac_nhan] [evidence.json]`: đo độ trễ điều phối của cầu nối (Gateway trong tiến trình,
  việc rỗng). Đây là độ trễ phần điều phối, không phải năng lực Render/PostgreSQL hay của SBT.
- `python3 dong_bo_backend.py <commit> [đường dẫn Backend]`: so từng tệp Backend trên máy (Lenovo hoặc VPS) với SHA256SUMS
  của commit đang chạy trên Render; báo khớp, lệch, thiếu. Chỉ đọc; mạng chỉ tới raw.githubusercontent.com của kho.

## Bộ giám sát bằng code trên Lenovo (P0 tinh gọn 21/12/2026)

- `python giam_sat.py --mot-lan --commit 165ebb7` chạy một lượt; bỏ `--mot-lan` để chạy liên tục (mặc định 10 giây).
- Kiểm: heartbeat Supervisor (Observe, GREEN, mới), API Render Sandbox (/api/health, /505/, mili giây), phiên bản Backend so
  với commit Render (lấy từ trường build của /api/health; tối đa mỗi giờ một lần tải SHA256SUMS từ raw.githubusercontent.com), cổng Temporal trên máy, tài nguyên (đĩa, RAM). Hàng đợi Gateway chưa đọc vì cần token.
- Sự cố (đạt → lỗi, lỗi → đạt) ghi ngay vào `su-co.jsonl` kèm giây; mỗi giờ một tệp `tong-hop-<ngày>-<giờ>.json`.
- Không SI AI, không sửa, không tự phục hồi; một phép kiểm hỏng chỉ ghi lỗi của mục đó, không dừng bộ giám sát.

## Bộ cài tự khởi động Lenovo và nghiệm thu một luồng (ưu tiên số 1, 21/12/2026)

- `windows/cai-dat-lenovo.ps1`: mặc định chỉ in kế hoạch; `-Apply` mới đăng ký. Dùng lại tác vụ CFP đã có (không ghi đè,
  không gỡ, không trùng). Đăng ký `CFP-HUB69-GiamSat` (khi đăng nhập, Observe, không tự chạy lại) và `CFP-HUB69-Worker` ở
  trạng thái TẮT. Temporal và Gateway chỉ được kiểm và báo, không cài thêm. Không ghi đè lenovo-giam-sat.json đã có
  (ghi lenovo-giam-sat.moi.json cạnh đó). Evidence công khai không ghi tên máy, tên người dùng hay thư mục cá nhân. Ghi Evidence vào
  `%LOCALAPPDATA%\CFP-HUB69\giao-lenovo-evidence\<thời gian>\cong-khai\cai-dat-6776.json`.
  Kiểm bằng `pwsh -File windows/test-cai-dat.ps1` (giả lập Task Scheduler, không đăng ký thật).
- `worker_pool.py`: một nhóm Worker chung, kích thước theo RAM còn trống (giữ 4 GB, 1,5 GB mỗi Worker, tối đa 4); dưới
  mức giữ lại thì tạm ngưng. Chỉ dùng khi Human Governance cấp quyền.
- `checkpoint.py`: nhật ký chỉ ghi thêm, đọc theo byte và giải mã từng dòng (dòng cắt giữa ký tự có dấu chỉ hỏng riêng nó),
  sống qua mất điện và khởi động lại; Observe chỉ báo bước sẽ tiếp tục, chạy lại
  chỉ khi được phép (Gateway khử trùng, không làm hai lần).
- `giam_sat.py` có thêm CPU (cùng RAM, ổ đĩa).
- `python nghiem_thu_mot_luong.py [evidence.json]`: nghiệm thu khô một luồng Work Order → kiểm quyền → giao → thực thi giả
  lập → kiểm chứng độc lập → phản hồi, có ca từ chối, ca kiểm trượt chuyển về Team và ca khởi động lại; không token, không
  mạng, không Worker thật.

## Gói cài Lenovo một lệnh, nhận việc theo quyền, báo cáo bằng phần mềm (chỉ đạo 21/12/2026 01:32Z)

- `windows/CAI-DAT-MOT-LENH.ps1`: kiểm điều kiện → in kế hoạch → hỏi xác nhận MỘT lần (gõ CO) → cài (giám sát bật,
  Worker TẮT) → giám sát một lượt → nghiệm thu khô một luồng → báo cáo → gom Evidence (che tên máy, người dùng) vào một
  thư mục. Kiểm bằng `pwsh -File windows/test-mot-lenh.ps1` (giả lập, an toàn trên máy đã cài).
- `nhan_viec.py`: tác nhân ở chế độ đẩy của bộ giao việc Lô 7: nhịp tim kèm tài nguyên, kiểm quyền và năng lực tại máy,
  xác nhận hoặc từ chối kèm lý do (bộ giao việc chuyển ngay sang Team dự phòng, không trùng), thực thi, checkpoint.
- `bao_cao.py`: báo cáo ngắn theo giờ hoặc ngày từ dữ liệu giám sát, không SI AI.
- `chay_luong_that.py`: luồng nghiệm thu thật, mặc định từ chối; cần đủ ba khoá (observe_only: false do anh sửa, token HG
  cấp, `--duyet <mã>`). Tác nhân không tự kiểm, không tự ACK.
- `may/PHUONG-AN-VPS.md`: VPS Boston 2 chỉ đọc tới khi duyệt; sau duyệt dùng chung mã và bộ giao việc làm tuyến dự phòng.

### Bản 2 (87783, 0018)
- Bộ cài kiểm SHA256 mọi tệp của gói theo `SHA256SUMS` trước khi làm gì; `-SumsSha256` ghim băm của chính `SHA256SUMS`
  (lệnh một dòng truyền vào). Sai hoặc thiếu tệp thì dừng, mã 4, không đổi gì. Băm tính sau khi đổi CRLF về LF.
- Không truyền `-SupervisorDir` thì đọc thư mục từ tác vụ `CFP-Supervisor` đã có (chỉ đọc, không đổi nhánh Supervisor).
- `--duyet` từ chối mã rỗng hoặc bắt đầu bằng `-` (ví dụ `--duyet --giay 5`).
- Máy không báo RAM thì `nhan_viec.py` tự đo tại máy; đo không được thì từ chối việc kèm lý do.
- Che thư mục cá nhân trong Evidence cả ở dạng JSON (`\\`) và dạng `/`.

### Bản 3 (Lenovo 21/12/2026 03:04Z: ParserError trên Windows PowerShell 5.1)
- Mọi tệp `windows/*.ps1` lưu UTF-8 CÓ BOM (PS 5.1 đọc tệp không BOM theo ANSI, tiếng Việt thành dấu ngoặc kép cong và
  làm hỏng cú pháp). `windows/kiem-cu-phap-ps51.ps1` kiểm cú pháp mọi tệp theo đúng cách PS 5.1 đọc; có test.
- `.gitattributes` (`* -text`): checkout không đổi kết thúc dòng, SHA256 khớp ở mọi máy.
- Đọc tệp luôn theo UTF-8, ghi tệp UTF-8 không BOM; Python chạy với `PYTHONIOENCODING=utf-8`, `PYTHONUTF8=1`, PowerShell
  nhận đầu ra theo UTF-8; dòng stderr của Python không làm dừng bộ cài (PS 5.1 với `ErrorActionPreference = Stop`).
- Nghiệm thu khô và đo tốc độ: thư mục tạm bỏ qua lỗi dọn (Windows giữ khóa tệp SQLite tới khi tiến trình thoát, bước dọn
  ném lỗi và làm hỏng kết quả nghiệm thu).

## Chống trùng Lenovo và VPS, phục hồi, thí điểm Team (chỉ đạo 21/12/2026 01:40Z)
- `doi_chieu_bon_loi.py`: đối chiếu bốn lỗi chặn của gói Temporal V2 gốc bằng phép thử chạy được: (1) bước dài hơn lease
  vẫn giữ việc nhờ gia hạn; máy treo thì việc chuyển máy khác và kết quả muộn bị fencing token từ chối; (2) Lenovo và
  VPS gọi CÙNG Gateway 3.0 qua HTTP (không mở CSDL ra ngoài), 40 việc gửi trùng hai lần, mỗi việc chạy đúng một lần;
  (3) Activity dùng module thật của Gateway 3.0; (4) Schedule có retry.
- `nhan_viec.py` thêm `doi_soat()`: khởi động lại sau sự cố, việc checkpoint ghi đã nhận mà chưa xong thì hỏi Gateway
  (chỉ đọc); máy khác đã làm xong thì ghi nhận, không chạy lại.
- `thi_diem_team.py`: thí điểm khô Team SBT 6776 trọn vòng nhận việc → xử lý → kiểm chứng (87783 chạy lại cùng seed, so
  output_sha256) → bàn giao → báo cáo; bốn ca: trọn vòng, chuyển tuyến khi thiếu RAM, máy tắt giữa chừng, kiểm trượt.
- `windows/GO-CAI-DAT.ps1`: đưa máy về như trước khi cài, chỉ đụng tác vụ và tệp mà bản ghi cài đặt nói do bộ cài tạo
  (mặc định in kế hoạch; `-Apply` tắt; `-Apply -GoHan` gỡ hẳn; tệp cấu hình được cất thành `.bak`, không xóa).
- Bộ cài một lệnh chạy thêm đối chiếu bốn lỗi và thí điểm khô, ghi bản ghi cài đặt cho phương án gỡ.
- Ghi chú cho Backend: bộ giao việc Lô 7 (`Dispatcher.tick`) không gọi `reap_expired()`; việc của máy tắt sau khi
  xác nhận nằm ở LEASED tới khi bộ giám sát hay bộ điều phối của Backend thu hồi.
- Bản dựng lại trên 9426fb8 (0019 bản 2): `GO-CAI-DAT.ps1`, `test-go-cai-dat.ps1` lưu UTF-8 có BOM; bản ghi cài đặt và
  Evidence gỡ cài ghi UTF-8 không BOM, đọc theo UTF-8. Gói có 8 tệp .ps1.

## Phần còn thiếu sau khi cài 9426fb8 (Lenovo 21/12/2026 04:02Z)
- Nghiệm thu khô KHÔNG ĐẠT trên Lenovo vì Python thiếu thư viện: `config.py` cần PyYAML (Python của Backend 6789 không
  có), Gateway 3.0 cần numpy (Python hệ thống có thể không có). Sửa: `config.py` tự đọc `config.yaml` khi không có
  PyYAML (kết quả giống hệt PyYAML, có test); bộ cài chạy nghiệm thu khô bằng Python của bản Backend 6789 đang dùng
  (`-PythonBackend`, mặc định tự tìm), lưu đầu ra từng bước vào `*.log` trong Evidence.
- `windows/CHAY-PHAN-THIEU.ps1`: chạy phần còn thiếu, KHÔNG cài lại, không sửa tác vụ: nghiệm thu khô, bốn lỗi, thí điểm
  Team; Render thử 3 lần, mỗi lần chờ 90 giây (gói free ngủ); Backend Local theo cấu hình đã nghiệm thu (tác vụ
  CFP6789-Health và CFP6789-Backup, không có máy chủ API thường trực, cổng 8000 đóng là bình thường); Temporal;
  Supervisor (in kế hoạch chạy nền S4U của register-supervisor.ps1, không -Apply); Worker tắt; token chỉ báo có hay không.
- Theo Evidence thật (Lenovo 21/12/2026 04:00Z): không có tác vụ tên CFP-Supervisor (bước đăng ký a95fa9e chưa chạy),
  nên bộ cài lấy thư mục heartbeat mặc định trong kho và giám sát báo FileNotFoundError. `CHAY-PHAN-THIEU.ps1` tìm
  Supervisor trên mọi thư mục của Task Scheduler (theo tên và theo lệnh chạy), liệt kê mọi tác vụ CFP, tìm tệp
  heartbeat trong %LOCALAPPDATA%\CFP-HUB69, rồi chạy giám sát một lượt với đường dẫn tìm được và với mã nguồn Backend
  6789 đang cài để so phiên bản với Render. Không đăng ký, không sửa cấu hình giám sát đã cài.
- `giam_sat.py`: chờ Render 30 giây; hết giờ thì thử lại một lần chờ 90 giây (gói free ngủ), ghi `phai_danh_thuc`;
  heartbeat lỗi thì ghi tệp đã tìm và thư mục có hay không.

## Sửa sau Evidence Lenovo 21/12/2026 04:25Z (0021, trên Lô 12)
- Lenovo không có bản Backend 6789 cài sẵn. `CHAY-PHAN-THIEU.ps1` không đi tìm Python Backend nữa: chạy nghiệm thu khô,
  bốn lỗi, thí điểm Team bằng Python có sẵn, Backend là mã `sandbox/6789-quant-lab` của worktree (Lô 12 không cần numpy,
  `config.py` không cần PyYAML). Thí điểm ghi activity giả lập khi máy thiếu thư viện mô hình.
- Supervisor chỉ là tác vụ chạy `supervisor.ps1`. Tác vụ chạy `Run.ps1` (CFP505 Temporal Pilot) là pilot Temporal cũ, báo
  riêng ở `temporal_pilot`, không coi là Supervisor (bản trước nhận nhầm).
- Giám sát một lượt so phiên bản với Render bằng Backend của worktree khi máy không có bản cài (`backend_src_nguon`).

## Thí điểm Worker một nhiệm vụ (0022, HG 21/12/2026 05:16Z mục 5)
- `chay_luong_that.py`: trần cứng 120 giây và 20 lượt (`--giay`, `--toi-da`); `--giao N --nhiem-vu <mission_key>` đưa N việc
  selftest vào đúng nhiệm vụ (token có quyền propose), nội dung mỗi lần chạy khác nhau nên không đụng ALREADY_DONE; đủ lượt
  hoặc hết giờ thì thoát. Mã tác nhân lấy từ `CFP_WORKER_ID` (phải trùng tên tác nhân trong token).
- `config.py`: `CFP_V2_CONFIG` trỏ tệp cấu hình riêng của lần thí điểm; `config.yaml` trong kho giữ `observe_only: true`.
- Ba khóa giữ nguyên: observe_only false (chỉ trong tệp thí điểm), token tác nhân chỉ ở biến môi trường, `--duyet <mã HG>`.

## Vận hành nền: giây, chống trùng, cảnh báo (0023, P0 21/12/2026 05:32Z)
- `giam_sat.py`: `CFP_HB_MAX_GIAY` (heartbeat Supervisor tính bằng giây); `CFP_BACKEND_LOCAL_URL` (Backend Local, chỉ 127.0.0.1);
  `CFP_KIEM_TRUNG=1` đếm tiến trình (Supervisor đúng 1, Worker và Backend Local tối đa 1) để chống chạy trùng; mỗi chu kỳ ghi
  `canh-bao.json` (các mục đang lỗi + bước phục hồi ĐỀ XUẤT, `tu_phuc_hoi: false`). Không tự phục hồi trước nghiệm thu.
- `windows/chay-giam-sat.ps1`: đặt mọi khóa `CFP_*`/`TEMPORAL_*` có trong `lenovo-giam-sat.json`.
