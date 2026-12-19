# Bản vá v0.4.x cho Supervisor Windows Lenovo (nền: commit 9edf680) • 6776 • SANDBOX

Nền: commit Supervisor của Claude Code `9edf680` trên `sandbox/cfp-backend-integration`. Trước khi nhánh được viết lại lịch sử (head mới 4d27571) commit này mang mã `6c9265a`; thư mục `sandbox/windows-supervisor` hai bên giống hệt. Bản vá đặt lên head `4d27571`.

## Bản vá 0014 (19/12/2026, trên 0165e3e, theo 87783 trước khi đăng ký Supervisor chạy nền)
- `register-supervisor.ps1` thêm cờ `-KhongTuChayLai`: không có nhịp gác 5 phút, không RestartCount; chỉ AtStartup (S4U) và AtLogOn. Không có cờ thì giữ nguyên hành vi cũ. Sau khi đăng ký in ra RestartCount và số kích hoạt để đối chiếu.
- Không đổi supervisor.ps1 hay bộ chạy giao việc (vẫn 0.4.2.2). Chỉ chế độ Observe, không Enforce.
- Kiểm bằng giả lập các lệnh Task Scheduler: S4U có 2 kích hoạt, RestartCount 0; Interactive 1 kích hoạt; không cờ thì 3 kích hoạt, RestartCount 999 như cũ.

## v0.4.2.2 (18/12/2026, bản vá 0013 trên bc59c15, theo hai ghi chú m4, m5 của 87783 khi PASS v0.4.2.1)
- **m4, thay `supervisor.json` cũ không được làm mất tệp cũ.** Trước khi đổi tên: đọc SHA256 tệp cũ và bản mới vừa kiểm ĐẠT; bản `supervisor.cu-<giờ>.json` phải chưa tồn tại (không ghi đè). `Move-Item -ErrorAction Stop` trong try/catch; sau khi đổi tên, bản `.cu` phải có và đúng SHA256 tệp cũ; `Copy-Item -ErrorAction Stop`; sau khi chép, `supervisor.json` phải đúng SHA256 bản mới. Lỗi ở bất kỳ bước nào: đưa tệp cũ về chỗ cũ nếu đã chuyển, giữ nguyên tệp cũ, `step3.ok=false`, không chạy Observe. `tong-ket.json` ghi `step3.existing_config.sha256_old`, `sha256_new`, `backup_sha256`, `replace_ok`, `replace_error`, `restore`, `sha256_after`, `old_kept`.
- **m5, bước 6 phải thuộc lần chạy này.** Lấy mã thoát bước 6 (`status_check.step6_exit_code`, `step6_error`) và kiểm `generated_utc7` của `status-lenovo.json` trong state không cũ hơn lúc lần chạy bắt đầu. `generated_utc7` do `export-status.ps1` ghi đến phút (UTC+7), nên so với lúc bắt đầu làm tròn xuống phút. Không đạt: YELLOW kèm lý do, không áp trần lên tệp cũ, không chép `status-lenovo.json/.md` cũ; `status-lenovo.json` công khai là tệp tóm tắt mức trần kèm `status_check`. Mã 0 thêm điều kiện `status_check.fresh`.
- Supervisor không đổi hành vi, chỉ nâng phiên bản lên `0.4.2.2` (bước 5 vẫn nhận `0.4.2(.x)`).
- Ma trận thêm 4 ca, đều EXIT=1 và không GREEN: m4a bản `.cu` đã có sẵn; m4b không đổi tên được tệp cũ; m5a status cũ và bước 6 lỗi; m5b bước 6 lỗi dù giờ trong status không cũ. Riêng phép so `generated_utc7` có thêm bài kiểm đơn vị (cũ hơn một phút, trống, sai định dạng đều ra YELLOW). Ca "bước 6 thoát 0 mà status cũ" không tạo được trong giả lập vì `export-status.ps1` luôn ghi giờ hiện tại khi thoát 0.

## v0.4.2.1 (18/12/2026, bản vá 0012 trên 5aaacf2, theo báo cáo 87783 về v0.4.2: điểm d chưa đạt)
87783 xác nhận v0.4.2 đạt (a) dòng Total bắt buộc, (b) by_ns và danh sách trắng tên, (c) `@()` của PowerShell 5.1, nhưng **chưa đạt (d)**: Observe không chạy trong lần này vẫn có thể ra GREEN và mã 0.

**Nguyên nhân gốc (đã tái hiện trên 5aaacf2 bằng giả lập):**
1. `supervisor.ps1 -Once` gặp khóa do Supervisor khác giữ thì thoát `0` mà không ghi heartbeat; nhịp lỗi (TICK_ERROR) cũng thoát `0`.
2. `CHAY-GIAO-VIEC.ps1` bỏ qua mã thoát bước 5, rồi chép `supervisor-heartbeat.json` và `status-lenovo.json` có sẵn trong `state_dir` (dùng chung giữa các commit) làm trạng thái của lần chạy này. Heartbeat GREEN cũ (ví dụ của lần 14:07) vì vậy thành GREEN mới.
3. `Cap-Status` giữ nguyên trạng thái gốc lạ hoặc trống thành mức trần, và mã thoát chỉ nhìn trần `observe_status`, nên Supervisor báo YELLOW mà trần GREEN vẫn thoát 0.

**Sửa:**
1. `supervisor.ps1` 0.4.2.1: `-Once` gặp khóa đang giữ → thoát `3`; `-Once` mà nhịp lỗi → thoát `4`. Chạy nền không `-Once` vẫn thoát 0 khi gặp khóa.
2. Bước 5 chạy Supervisor trong tiến trình PowerShell riêng (cùng tệp powershell đang chạy lệnh), lấy mã thoát. `observe_check.ran` chỉ đúng khi đủ: mã `0`; heartbeat có `t_utc` không sớm hơn lúc lần chạy bắt đầu; `version` khớp `^0\.4\.2(\.[0-9]+)*\z`; `supervisor_pid` là số, khác PID lệnh chính và tiến trình đó đã kết thúc. Thiếu thì thêm lý do YELLOW, không chạy bước 6, không áp trần lên tệp trong `state_dir`, **không chép heartbeat/status cũ**, ghi `status-lenovo.json` công khai như nhánh không có cấu hình (`observe_ran = false`, kèm `observe_check`).
3. `Cap-Status`: trạng thái gốc trống hoặc không đúng `GREEN`/`YELLOW`/`RED` (so phân biệt hoa thường) → `RED`.
4. Mã thoát 0 cần thêm: `observe_check.ran`, heartbeat công khai sau áp trần `-ceq "GREEN"` và `status-lenovo.json` công khai `-ceq "GREEN"`. Tổng kết ghi `observe_check` và `public_status`; màn hình KẾT QUẢ có hai dòng "Observe lần này" và "Trạng thái công khai".
5. Lệnh một dòng mặc định dùng mẫu mới đã kiểm ĐẠT (tương đương `-DungCauHinhMoi` cũ). `supervisor.json` có sẵn khác bản mới thì đổi tên `supervisor.cu-<giờ>.json`, không xóa. `-GiuCauHinhCu` để giữ tệp cũ nếu kiểm lại ĐẠT. `-DungCauHinhMoi` vẫn nhận để lệnh cũ không lỗi.
6. Ghi chú m2: hai tên namespace chỉ khác hoa thường (hoặc trùng hẳn) → "không đọc được", vì `by_ns` không phân biệt hoa thường. Ghi chú m3: `kiem-tep-gop.py` bắt buộc có phần `SHA256SUMS` và báo phần không có dòng trong `SHA256SUMS`.

**Giả lập:** ma trận 34 ca (28 ca cũ, thêm `cfg-cu-sai-giu`, `ns-trung-hoa-thuong` và 4 ca điểm d). Ba ca 87783 yêu cầu: heartbeat GREEN cũ + khóa đang giữ (thoát 3), Supervisor lỗi trước khi ghi heartbeat (thoát 4), Supervisor báo YELLOW khi trần GREEN; cả ba ra mã 1 và không GREEN. Cùng các ca đó trên 5aaacf2 ra GREEN và mã 0. Thêm ca heartbeat cũ + khóa giữ trong chế độ PowerShell 5.1.

Vẫn không: dừng Temporal/Worker, Enforce, khởi động lại Windows, nới cổng kiểm, xóa tệp.

## v0.4.2 (18/12/2026, theo Evidence thật trên Lenovo lúc 14:07 UTC+7, luật chung số Workflow bản 3 của 87783 và observe_status 87788 r8.1/r8.4)
Lần chạy gói bb2cddf trên Lenovo: 14/14 SHA khớp, Temporal PID 13168 và Worker PID 43948 không bị đụng, đối chiếu DB PASS, sao lưu + khôi phục toàn vẹn 48/48 bảng, Temporal thử ở 7299 chạy được. Tổng thể FAIL (cổng giữ đúng) vì hai lỗi, cộng một chỗ không nhất quán:

**Nguyên nhân gốc (đã tái hiện bằng giả lập PowerShell 5.1):**
1. Bước 3 in "mẫu khớp  tiến trình gốc" với số trống. Trong Windows PowerShell 5.1, hàm trả `@(...)` một phần tử bị trải thành đối tượng đơn, và một `CimInstance` đơn không có `.Count`, nên số đếm là `$null` và phép so `-eq 1` sai. Đã tái hiện y hệt màn hình Lenovo với e4309d3 và bb2cddf.
2. Observe vẫn GREEN vì heartbeat chỉ nhìn tiến trình còn sống, không nhìn kết quả bước 3 hay sao lưu; và bước 5–6 vẫn chạy với cấu hình chưa kiểm.
3. Số Workflow: Temporal CLI 1.x với `-o json` in JSON nhiều dòng (có thụt lề), bộ lọc cũ chỉ giữ dòng có `{` nên phần còn lại hỏng; khi 0 Workflow CLI in `{}` (không có trường `count`); số int64 có thể là chuỗi. Cả hai trường hợp đều thành "không đọc được".

**Sửa:**
1. `nhan-dien-tien-trinh.ps1` (mới, `cfp-process-rule/1`): một luật nhận diện chung cho bước 1, bước 3, sao lưu và Supervisor. Hàm trả bảng băm chứa mảng (không trải được), gói `@()` khi đếm. Chuỗi khớp Temporal neo `temporal(.exe) … server start-dev`; cặp cha/con của venv Python tính là một gốc.
2. `discover-config.ps1 -CheckOut`: tự kiểm bằng luật chung, ghi `cfp-discover-selfcheck/1` (từng mục: tên, đạt, số gốc, PID gốc, PID mong đợi); không đạt thì thoát 1. `CHAY-GIAO-VIEC.ps1`: bước 3 ĐẠT chỉ khi tự kiểm đạt và mã thoát 0; `supervisor.json` có sẵn được kiểm lại bằng cùng luật; tệp cũ sai chỉ được thay khi chạy `-DungCauHinhMoi` (đổi tên, không xóa). Bước 5–6 chỉ chạy khi có cấu hình đã kiểm ĐẠT trong lần chạy này.
3. `backup-temporal-db.ps1` 0.4.2 theo `LUAT_CHUNG_SO_WORKFLOW_87783` bản 3: toàn bộ stdout (bỏ BOM, khoảng trắng) phải đúng một đối tượng JSON, `count` là số nguyên ≥ 0 (cho phép dạng chuỗi). `{}` chỉ tính 0 khi `workflow list --limit 1 -o json` thoát 0 và stdout đúng là mảng rỗng; stdout rỗng, dòng rác, `[` lẻ, mảng có phần tử đều là "không đọc được". Lệnh chữ bắt buộc: thoát 0, đúng một dòng `Total: N`, N khớp (đã đối chiếu mã nguồn temporalio/cli v1.0.0, v1.1.0, v1.3.0 và main: dòng này là `Total: %v`). Tên namespace chỉ nhận `^[A-Za-z0-9][A-Za-z0-9._-]*\z` (so phân biệt hoa thường bằng `-cmatch`; `\z` để tên có xuống dòng cuối không lọt); tên khác là "không đọc được". Chỉ bỏ đúng `temporal-system` (`-ceq`); `Temporal-System`, `TEMPORAL-SYSTEM`… là "không đọc được", không bỏ, không tính. Danh sách namespace: chỉ rơi về `-o json` khi `-o jsonl` thoát khác 0 (CLI cũ); jsonl thoát 0 mà có dòng không phải đối tượng JSON là "không đọc được". Mọi phép so số dùng `[0-9]` thay `\d` (chặn chữ số không phải ASCII). Lỗi không bao giờ tính là 0. Evidence ghi `count_detail` từng namespace (trạng thái JSON, lệnh list, lệnh chữ) và `zero_confirmed`.
4. Bước 6b `observe_status` (87788 r8.1): GREEN chỉ khi Temporal và Worker đều nhận diện ĐẠT, cấu hình kiểm ĐẠT trong lần chạy này, số Workflow hợp lệ ở cả 7233 và 7299 (tên hợp lệ theo bản 3, `by_ns` không rỗng sau khi bỏ đúng `temporal-system`, số nguyên ≥ 0, tổng bằng tổng các phần) và sao lưu PASS. Sao lưu FAIL → RED. Còn lại tối đa YELLOW kèm lý do. Trần áp lên `status-lenovo.json/.md` và heartbeat công khai. 0 Workflow hợp lệ nhưng ghi rõ "0 Workflow".
5. `cong-khai/chan-doan-temporal-cli.json`: phiên bản CLI, từng lệnh, mã thoát, stdout/stderr đã che. `buoc-3-tu-kiem.json`: kết quả từng mục bước 3.
6. Bộ lọc công khai che chuỗi trong tệp thay vì chuyển cả tệp sang `rieng`. Tệp gộp `.txt` không cắt khoảng trắng cuối, mỗi phần ghi số byte và SHA256; `giao-lenovo/kiem-tep-gop.py` tách và đối chiếu.
7. Mã thoát 0 chỉ khi: đối chiếu DB PASS, bước 3 ĐẠT, sao lưu PASS, Evidence thuộc lần chạy này, Temporal/Worker không bị đụng, `observe_status` tối đa GREEN.

**Giả lập (pwsh 7 trên Linux, chế độ mô phỏng `.Count` của PowerShell 5.1, Temporal CLI giả):** kết quả ma trận ở thư mục giao trong project files (`ma-tran-v0.4.2.txt`, so với bản cũ ở `ma-tran-ban-cu.txt`). Bản cũ e4309d3/bb2cddf tái hiện đúng màn hình Lenovo (bước 3 số trống, Observe GREEN, không đọc được số ở cả hai cổng).

Vẫn không: dừng Temporal/Worker, Enforce, khởi động lại Windows, nới cổng kiểm.

## v0.4 (18/12/2026, theo nhận xét của 87783 về v0.3 và đề xuất r6 của 87788)
87783 cho v0.3 PASS nhưng còn một hở: phần đếm Workflow không so bản khôi phục với Temporal đang chạy, nên khi không đọc được số đang chạy, bản khôi phục đếm 0 vẫn PASS. Đã sửa:
1. `backup-temporal-db.ps1` (0.4.0, Evidence `cfp-temporal-backup-restore/3`):
   - Bước 0b đếm Workflow của Temporal đang chạy **trước** khi sao lưu (chỉ đọc, `temporal workflow count`). Không đọc được → `PARTIAL`, cổng đóng.
   - Đếm trên bản khôi phục. Không đọc được → `FAIL`. Một namespace thiếu, hoặc số khôi phục nhỏ hơn số đang chạy ở bất kỳ namespace nào → `FAIL`.
   - Đếm không đọc được không bao giờ bị coi là 0: lệnh lỗi, JSON thiếu trường `count`, `count` không phải số, không có namespace đều tính là "không đọc được". (PowerShell tự cho mọi đối tượng thuộc tính `.Count = 1`; đã đọc trường `count` tường minh để tránh.)
   - PID Temporal đang chạy luôn được tìm, kể cả khi truyền `-TemporalExe`. Không tìm thấy → `PARTIAL`, vì không chứng minh được Temporal đang chạy không bị ảnh hưởng.
   - `verdict` nay đúng một trong `PASS`, `PARTIAL`, `FAIL`; lời giải thích ở `verdict_note`. Thêm `t_utc` (ISO, Z). `serve_test` thêm `live_readable`, `restored_readable`, `restored_ge_live`, `workflows_live`/`workflows_restored` (tổng, số nguyên), số theo namespace trước và sau, `count_errors`. SHA256 viết chữ thường.
   - `gate_open` chỉ true khi `verdict` là `PASS` và mọi điều trên đạt.
2. `test-recovery.ps1 -Scenario Reboot -Phase Before`: đòi thêm `live_readable`, `restored_readable`, `restored_ge_live`, hai tổng khác null và tổng khôi phục ≥ tổng đang chạy; `verdict` phải đúng chữ `PASS`.
3. `supervisor.ps1` 0.4.0: heartbeat theo lược đồ chung `cfp-selfops-heartbeat/1` của 87788 (r6): `schema`, `t_utc`, `level`, `id_so`, `parent_id_so`, `mode`, `paused`, `interval_sec`, `gateway_write=false`, `self_ack=false`, `components`, `status` (GREEN/YELLOW/RED), `escalations`. Bảng mức trạng thái và việc phải báo người vận hành giống `cfp_selfops.py`. Thứ tự quyết định giống `cfp_selfops.decide` (thêm `restart_limit_hold` trước khi khởi động). Lỗi khởi động ghi `start_failed`; trùng tiến trình ghi `warning=duplicate_no_stop`. Supervisor vẫn không bao giờ dừng tiến trình đang chạy.
4. `supervisor.example.json` thêm `level`, `id_so`, `parent_id_so` (điền ID Số đã có của máy, không cấp ID mới). `export-status.ps1` ghi mức trạng thái, ID Số và dòng "Cần người vận hành".

Đã thử giả lập (pwsh 7 trên Linux, Temporal CLI giả trả số theo địa chỉ):
- Bằng nhau 5/5 → PASS, cổng mở. Khôi phục 6 > đang chạy 5 → PASS. 0/0 → PASS.
- Không đọc được số đang chạy, hoặc JSON đang chạy thiếu `count` → PARTIAL, cổng đóng.
- Khôi phục 5 < đang chạy 7 → FAIL. Không đọc được bản khôi phục, hoặc JSON thiếu `count` → FAIL. `-NoServeTest` → PARTIAL.
- Reboot Before nhận Evidence PASS; từ chối Evidence `-NoServeTest`, Evidence sửa tay thành khôi phục ít hơn, thiếu số đang chạy, hoặc `verdict` "PASS • ghi chú" (SHA256 đã tính lại cho khớp, chỉ nội dung bị từ chối).
- `cfp_selfops.verify_restore_gate` của 87788 mở cổng cho Evidence PASS và đóng cho Evidence `-NoServeTest`. Lệch một chỗ: 0/0 bị lõi Python từ chối vì `(0 or -1) >= 0` sai; đề xuất 87788 sửa thành so khi cả hai khác `None`.
- Đối chiếu nhịp tim `supervisor.ps1 -Once` với `cfp_selfops.tick` trên cùng quan sát, 7 tình huống (cả hai chạy, Worker trùng, Worker thiếu, cổng bận mà không nhận ra, tạm dừng STOP, heartbeat cũ, cả hai thiếu): 7/7 giống về hành động, cảnh báo, mức trạng thái và việc phải báo. Heartbeat qua được `public_evidence_problems`.

Còn phải kiểm trên Lenovo: cờ dòng lệnh thật của `temporal workflow count` / `operator namespace list` (bản giả lập theo tài liệu CLI).

---

## v0.3 (18/12/2026, theo nhận xét của 87783 về v0.2: "đạt có điều kiện")
Lỗi mức trung bình 87783 nêu: chạy `backup-temporal-db.ps1 -NoServeTest` vẫn ra `PASS` và mở cổng thử khởi động lại, dù chưa hề mở Temporal trên bản khôi phục. Đã sửa:
1. `backup-temporal-db.ps1`: bước chạy thử Temporal tạm trên bản khôi phục là **bắt buộc** cho cổng. Kết quả có 3 mức: `PASS` (mọi kiểm đạt **và** đã chạy thử đủ 4 kiểm: mở được cổng, đủ namespace, đọc được lịch sử Workflow, đã dừng đúng tiến trình tạm), `PARTIAL … KHÔNG mở cổng khởi động lại` (phần sao lưu đạt nhưng chưa chạy thử, ví dụ `-NoServeTest`), `FAIL`. `-NoServeTest` chỉ còn để chẩn đoán.
2. Evidence (`schema cfp-temporal-backup-restore/2`) có mục `serve_test`: `required`, `ran`, `ok`, `skipped_reason`, `port`, `pid`, `db_file`, `out_log`, `err_log`, `listening`, `workflows_restored`, `workflows_live`, `temp_stopped`, `live_unaffected`; cùng `gate_open`. `LAST_RESTORE_TEST.json` thêm `serve_test_ok`, `gate_open`.
3. `test-recovery.ps1 -Scenario Reboot -Phase Before`: không tin riêng `LAST_RESTORE_TEST.json`. Đọc lại Evidence gốc, kiểm SHA256 còn khớp, `verdict` PASS, `gate_open` và `serve_test.ok` đều true, trong 24 giờ. Thiếu một điều là dừng.
4. `export-status.ps1`: dòng sao lưu ghi rõ cổng khởi động lại mở hay đóng.
5. `supervisor.ps1` không đổi ở v0.3 (vẫn 0.2.0).

Đã thử giả lập trên pwsh 7 (Linux, Temporal giả): `-NoServeTest` ra PARTIAL, `gate_open=false`, Reboot Before từ chối; chạy đủ ra PASS, `gate_open=true`, Reboot Before nhận; Temporal tạm không mở được cổng ra FAIL; tệp LAST sửa tay thành PASS cho Evidence không chạy thử vẫn bị từ chối. Cờ dòng lệnh thật của `temporal server start-dev` chưa kiểm được trên Windows: đây là việc của bước 2 trên Lenovo.

**Với người ở máy:** chạy `backup-temporal-db.ps1` thật, **không** `-NoServeTest`. Gửi tệp Evidence JSON (đường dẫn in ở cuối) và dòng SHA256 cho 87783. Chỉ bàn đến thử khởi động lại sau khi 87783 xác nhận Evidence đó. Nếu bước chạy thử báo CHƯA ĐẠT (ví dụ cờ dòng lệnh của temporal.exe khác), gửi Evidence cùng `serve.err.log` cho 87783 và Claude Code để sửa; cổng giữ đóng.

---

## Ghi chú v0.2 (giữ nguyên để đối chiếu)

Soạn bởi Claude (Duet), bổ sung cho bộ của Claude Code tại `9edf680` (trước đây `6c9265a`), không thay thế. Chưa chạy trên Windows: logic đã chạy thử trên pwsh 7 (Linux, giả lập WMI). 87783 kiểm chứng độc lập, 686 lưu Evidence. Không tự ACK.

## Điểm phát hiện khi đối chiếu 9edf680 (trước đây 6c9265a)
1. **diagnose.ps1 không chạy được trên Windows PowerShell 5.1.** Tệp không có BOM nên 5.1 đọc theo mã ANSI; byte 0x94 trong chữ "Ô" (dòng 51, `KHÔNG`) thành dấu ngoặc kép cong và đóng chuỗi sớm, báo 4 lỗi cú pháp. Sửa: thêm BOM cho mọi `.ps1` (chỉ 3 byte, nội dung giữ nguyên).
2. **Lỗi tạm thời làm Supervisor chết.** `$ErrorActionPreference = "Stop"` mà vòng lặp không có try/catch: một lần WMI chậm hay tệp heartbeat đang bị đọc là Supervisor thoát, chờ Task Scheduler hồi sinh. Sửa: try/catch mỗi vòng, ghi `TICK_ERROR`.
3. **Thành phần do Supervisor mở nằm trong job của tác vụ.** `Start-Process` từ tác vụ Task Scheduler: khi tác vụ bị dừng (End task, đăng ký lại), Temporal/Worker do nó mở bị dừng theo. Sửa: mở bằng `Win32_Process.Create` (ngoài job), lỗi thì quay về `Start-Process`.
4. **Chống trùng.** python trong venv sinh 2 tiến trình cùng dòng lệnh nên báo "TRÙNG" giả; Enforce có thể mở Temporal thứ hai khi `match` sai mà cổng 7233 vẫn có người nghe; Worker có thể được mở khi Temporal chưa lên. Sửa: chỉ đếm tiến trình gốc, `port_busy_no_start`, `depends_on`, `start_grace_sec`.
5. **Dữ liệu.** Chưa có sao lưu và kiểm khôi phục. Thêm `backup-temporal-db.ps1` (cổng bắt buộc trước khi khởi động lại Windows) và sao lưu `data_files` trước khi mở lại Temporal đã chết.

Evidence anh xác nhận 18/12: Temporal PID 13168 có `--db-filename`, DB `C:\Users\ai69\AppData\Local\CFP-HUB69\Temporal\temporal.db` tồn tại, chỉ nghe nội bộ. Rủi ro "lịch sử chỉ trong bộ nhớ" vì thế đã loại.

## Tệp thêm
| Tệp | Việc | Thay đổi máy? |
|---|---|---|
| `backup-temporal-db.ps1` + `cfp_sqlite_backup.py` | Sao lưu trực tuyến (mở bản gốc chỉ đọc, SQLite Online Backup API), khôi phục thử vào `backups\restore-test\<giờ>`, chạy Temporal tạm trên bản khôi phục ở `127.0.0.1:7299` để đếm Workflow | Chỉ thêm tệp sao lưu; Temporal tạm do script mở rồi dừng đúng nó |
| `discover-config.ps1` | Tạo `supervisor.json` từ PID 13168 và 43948, tự kiểm mỗi `match` khớp đúng 1 tiến trình gốc | Chỉ ghi tệp cấu hình (không ghi đè, có thì ghi `.draft.json`) |
| `test-recovery.ps1` | 4 tình huống: Canary (Worker ngừng, mô phỏng), NetworkLoss, SupervisorCrash, Reboot Before/After; WorkerStop thật chỉ khi Human Governance duyệt | Xem từng tình huống |
| `export-status.ps1` | `status-lenovo.md` để dán Diễn đàn 3374 / Link Mẫu 505, `status-lenovo.json` cho Gateway 3.0 khi có endpoint được duyệt | Chỉ ghi 2 tệp trạng thái |

## Trình tự và ai làm (không gián đoạn Worker PID 43948)
Codex hoặc Claude Code trên Lenovo chạy trong PowerShell thường, thư mục `sandbox\windows-supervisor`:

| # | Lệnh | Ai | Đạt khi |
|---|---|---|---|
| 1 | `diagnose.ps1 -RunPs1 <đường dẫn Run.ps1>` | Codex/Claude Code | Có JSON + SHA256 gửi 686, 87783 |
| 2 | `backup-temporal-db.ps1` (không `-NoServeTest`) | Codex/Claude Code | `PASS` và `Cổng thử khởi động lại: MỞ`; gửi Evidence JSON + SHA256 cho 87783. Chạy thử CHƯA ĐẠT thì gửi Evidence + `serve.err.log`, cổng giữ đóng |
| 3 | `discover-config.ps1 -TemporalPid 13168 -WorkerPid 43948` | Codex/Claude Code | Hai dòng `[ĐẠT]`; sửa `workdir` nếu có LƯU Ý |
| 4 | `supervisor.ps1 -Once` (Observe) | Codex/Claude Code | `count = 1` cả hai, không có `would_start` |
| 5 | `test-recovery.ps1 -Scenario Canary` | Codex/Claude Code | `PASS` |
| 6 | `register-supervisor.ps1 -Apply` (Observe, S4U, AtStartup) | **Anh**: PowerShell "Run as administrator" (quyền quản trị) | In ra 3 kích hoạt, lặp 5 phút vô hạn |
| 7 | Theo dõi vài giờ, `export-status.ps1` dán lên Diễn đàn 3374 | Codex/Claude Code | Supervisor ĐANG CHẠY, heartbeat < 5 phút |
| 8 | Tắt (không xoá) tác vụ Run.ps1 cũ, rồi `register-supervisor.ps1 -Mode Enforce -Apply` | **Anh**: quyết định chuyển Enforce + quyền quản trị | Heartbeat ghi `mode: Enforce` |
| 9 | `test-recovery.ps1 -Scenario SupervisorCrash -Apply` | Codex/Claude Code | Supervisor lên lại ≤ 7 phút, PID Temporal/Worker giữ nguyên |
| 10 | `test-recovery.ps1 -Scenario NetworkLoss`, tắt Wi-Fi 1-2 phút rồi bật | Codex chạy lệnh, **anh** tắt/bật mạng | Không mở lại gì, Gateway trả 200 lại |
| 11 | 87783 đã xác nhận Evidence sao lưu; `backup-temporal-db.ps1` lại nếu đã quá 24 giờ (gửi Evidence mới cho 87783); `test-recovery.ps1 -Scenario Reboot -Phase Before` | Codex/Claude Code | Before từ chối nếu chưa có PASS có chạy thử Temporal (`gate_open`) trong 24 giờ hoặc Evidence không khớp SHA256 |
| 12 | Khởi động lại Windows, chờ 5 phút rồi mới đăng nhập; `-Phase After` | **Anh** khởi động lại; Codex chạy After | Supervisor chạy trước lúc đăng nhập, Temporal/Worker sống, DB và số Workflow không giảm |
| 13 | `test-recovery.ps1 -Scenario WorkerStop -Apply -AllowWorkerInterruption` | Chỉ khi **anh** duyệt | Worker lên lại, Temporal giữ nguyên |

Tạm dừng khẩn: tạo tệp `STOP` trong `state_dir` (Supervisor chỉ quan sát, không mở gì). Quay lại tác vụ cũ: `Disable-ScheduledTask CFP-Supervisor`, `Enable-ScheduledTask <tác vụ Run.ps1>`; bản XML tác vụ trước khi ghi đè nằm ở `task-backups\`.

## Liên thông
Supervisor không ghi lên Gateway (`gateway_write: false`), không dùng token, không đặt `CFPQ_HG_TOKEN`, không gọi `execute_approved`. Đẩy `status-lenovo.json` lên Gateway 3.0 cần endpoint do Claude Code đặc tả (phạm vi `cfpq/`) và Human Governance duyệt quyền ghi.

## Nhân rộng cho SBT, Team SBT, Tổng Team SBT
Giữ công thức của README 9edf680: một bộ script, mỗi máy một `supervisor.json`. Thêm: `discover-config.ps1` để tạo cấu hình từ tiến trình đang chạy, `backup-temporal-db.ps1` làm cổng bắt buộc trước mọi thử khởi động lại, `test-recovery.ps1` làm bộ nghiệm thu chung, `export-status.ps1` làm định dạng báo cáo chung. Tên tác vụ và `instance_name` theo ID đã có, không cấp ID mới.
