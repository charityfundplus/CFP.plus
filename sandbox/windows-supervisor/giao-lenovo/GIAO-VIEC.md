# Giao việc • Supervisor v0.4 trên Windows Lenovo (6776 • SANDBOX)

Dành cho người hoặc Claude Code / Codex đang ngồi ở máy Lenovo của anh Diệm.
87783 đã kiểm chứng độc lập Supervisor v0.4 (báo cáo `BAO_CAO_87783_supervisor_v0.4.md`, SHA 28/28).
Lần chạy này chỉ để lấy Evidence. 87783 sẽ đọc Evidence trước khi có bất kỳ bước nào tiếp theo.

## 1. Lệnh duy nhất cần chạy

Mở **Windows PowerShell** (không cần quyền quản trị) rồi dán một dòng. Thay `<COMMIT>` bằng SHA 40 ký tự trong tin giao việc (commit chứa chính tệp này). Thay `<SHA256_TAI_VA_CHAY>` bằng SHA256 của `TAI-VA-CHAY.ps1` trong tin giao việc. Tệp này không ghi được SHA đó, vì SHA của `TAI-VA-CHAY.ps1` phụ thuộc vào tệp này.

```powershell
$c='<COMMIT>'; $h='<SHA256_TAI_VA_CHAY>'; $f="$env:TEMP\tai-va-chay-$c.ps1"; (New-Object Net.WebClient).DownloadFile("https://raw.githubusercontent.com/charityfundplus/cfp.plus/$c/sandbox/windows-supervisor/giao-lenovo/TAI-VA-CHAY.ps1",$f); if ((Get-FileHash $f -Algorithm SHA256).Hash.ToLower() -ne $h) { 'DUNG: TAI-VA-CHAY.ps1 sai SHA256' } else { powershell -NoProfile -ExecutionPolicy Bypass -File $f -Commit $c -ExpectSelfSha256 $h }
```

Nếu máy đã có bản sao kho ở đúng commit đó, chạy thẳng:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\sandbox\windows-supervisor\giao-lenovo\CHAY-GIAO-VIEC.ps1 -Commit <COMMIT>
```

`TAI-VA-CHAY.ps1` tải đúng 14 tệp của gói ở commit đã ghim. Nó kiểm SHA256 từng tệp, và dừng mà không chạy gì nếu có tệp lệch. Sau đó nó gọi `CHAY-GIAO-VIEC.ps1`.

Mã thoát `0` nghĩa là: đối chiếu DB PASS, sao lưu + khôi phục PASS, và Temporal/Worker không bị đụng. Mọi trường hợp khác là `1`. Mã `2` là có tệp tải về lệch SHA256, mã `3` là chính `TAI-VA-CHAY.ps1` lệch SHA256; cả hai trường hợp đều không chạy bước nào. Mã `0` còn đòi Evidence sao lưu có giờ không sớm hơn lúc lần chạy bắt đầu.

## 2. Lệnh đó làm gì, theo thứ tự

| Bước | Việc | Ghi chú |
|---|---|---|
| 1 | `kiem-db-dang-chay.ps1`: đối chiếu Temporal đang chạy với tệp DB | Chỉ đọc. Cần đúng 1 tiến trình gốc `temporal … server start-dev`. Đọc `--db-filename`, và tệp đó phải là `C:\Users\ai69\AppData\Local\CFP-HUB69\Temporal\temporal.db`. Ghi `live_temporal_pid`, `live_temporal_cmd`, `live_temporal_exe`, `db_same_file` |
| 2 | `diagnose.ps1` | Chỉ đọc: tiến trình, Task Scheduler, nhật ký sự kiện quanh lỗi 0xC000013A |
| 3 | `discover-config.ps1` → `supervisor.json` | Tạo cấu hình từ PID đang chạy. Không ghi đè: nếu đã có tệp, ghi `.draft.json` |
| 4 | `backup-temporal-db.ps1` | **Chỉ chạy khi bước 1 PASS.** Sao lưu trực tuyến bằng SQLite Online Backup, kiểm toàn vẹn, khôi phục thử ra tệp riêng, rồi chạy thử một Temporal tạm trên bản khôi phục ở `127.0.0.1:7299`. So số Workflow từng namespace với bản đang chạy. Không có tùy chọn bỏ qua bước chạy thử |
| 5 | `supervisor.ps1 -Mode Observe -Once` | Một nhịp quan sát, ghi heartbeat theo chuẩn 87788 r6. Không khởi động, không dừng gì |
| 6 | `export-status.ps1` | Ghi trạng thái cho Diễn đàn 3374 và Link Mẫu 505 thành tệp. Không gửi đi đâu |
| 7 | Kiểm lại PID Temporal và Worker | Phải vẫn sống: `live_untouched = true` |
| 8 | Gom Evidence, quét lộ thông tin, SHA256SUMS, nén zip | Tệp nào có email, chuỗi giống token hoặc trường đăng nhập thì bị chuyển sang `rieng` và ghi tên trong `moved_to_private` |

## 3. Những điều lệnh này KHÔNG làm, và người chạy cũng không được làm

- Không dừng Worker (PID 43948) hay Temporal (PID 13168). Không khởi động lại Windows.
- Không dùng `-NoServeTest` (gói giao không có tùy chọn này).
- Không đăng ký Task Scheduler, không chuyển sang Enforce, không tắt tác vụ cũ `Run.ps1`.
- Không xóa dữ liệu, không phí mới, không cấp ID mới, không thêm quyền.
- Không sửa script để cho qua. Nếu có bước FAIL hoặc PARTIAL, gửi nguyên Evidence cho 87783.
- Không tự ACK: người chạy không tự tuyên bố đạt. 87783 kiểm chứng, 686 lưu Evidence.

## 4. Ba lưu ý của 87783 (bắt buộc)

1. **Lần đầu chạy trên Windows PowerShell 5.1: ghi lại mọi thứ.** Gói tự ghi transcript (`rieng\transcript.txt`), nhật ký từng bước (`rieng\<tên bước>.log`), phiên bản PowerShell (`tong-ket.json` → `ps_version`, `ps_edition`). Đừng xóa hay rút gọn nhật ký.
2. **Nếu `temporal.exe` in cảnh báo khiến lệnh đếm bị tính là lỗi**, xem `count_errors` (trong Evidence và trong `tong-ket.json` → `backup.count_errors`) rồi gửi 87783. **Không tự nới cổng kiểm.** Lý do đã biết: trong PowerShell 5.1, khi `$ErrorActionPreference = "Stop"`, một dòng chữ in ra stderr của chương trình ngoài qua `2>&1` bị coi là lỗi. Trường hợp này cho kết quả PARTIAL hoặc FAIL, tức là phía an toàn, không cho PASS giả. Việc sửa sẽ đi qua bản vá riêng và 87783 kiểm lại.
3. **Temporal đang chạy phải dùng đúng tệp `temporal.db` được sao lưu.** Bước 1 kiểm việc này. Evidence ghi `live_temporal_cmd` và đường dẫn DB (`precheck.json`, và Evidence sao lưu). Nếu bước 1 không PASS thì không sao lưu, và Evidence ghi rõ lý do.

## 5. Kết quả nằm ở đâu, và gửi gì cho 87783

```
C:\Users\ai69\AppData\Local\CFP-HUB69\giao-lenovo-evidence\<giờ UTC+7>\
    cong-khai\      ← gửi 87783 thư mục này (đã quét lộ thông tin)
        precheck.json, tong-ket.json, LAST_RESTORE_TEST.json, <Evidence sao lưu>.json,
        serve.err.tail200.txt, supervisor-heartbeat.json, status-lenovo.json/.md, SHA256SUMS
    rieng\          ← CHỈ giữ trên máy (transcript, nhật ký, supervisor.json có dòng lệnh Worker)
    evidence-lenovo-<giờ>.txt   ← MỘT tệp văn bản gộp mọi tệp của cong-khai (SHA256SUMS đứng đầu, mỗi phần có SHA256)
    evidence-lenovo-<giờ>.zip   ← nén của cong-khai
```

Cách đưa Evidence tới chỗ 87783 đọc trực tiếp, theo thứ tự ưu tiên:

1. Nếu phiên ở Lenovo có quyền đẩy lên `charityfundplus/CFP.plus`: chép **chỉ thư mục `cong-khai`** vào `evidence/lenovo-supervisor/<giờ UTC+7>/` trên nhánh sandbox `sandbox/lenovo-supervisor-evidence` (tạo mới nếu chưa có, không đụng nhánh khác), commit, đẩy. Sau đó báo SHA commit và SHA256 tệp zip. Không bao giờ đẩy `rieng`.
2. Nếu không có quyền đẩy: anh Diệm đính kèm **tệp văn bản gộp** `evidence-lenovo-<giờ>.txt` vào chat Claude Duet (ứng dụng có thể không nhận .zip), kèm dòng SHA256 của tệp đó. Nếu chat không nhận tệp .txt lớn, đính kèm từng tệp trong `cong-khai`, bắt đầu bằng `tong-ket.json` và `SHA256SUMS`. 87783 tách từng phần và đối chiếu với `SHA256SUMS`.

Dòng PowerShell này in đường dẫn và SHA256 của tệp gộp mới nhất, rồi mở Explorer ở thư mục `cong-khai` mới nhất, chọn sẵn `tong-ket.json`:

```powershell
$d=Get-ChildItem "$env:LOCALAPPDATA\CFP-HUB69\giao-lenovo-evidence" -Directory | Sort-Object Name | Select-Object -Last 1; $t=Get-ChildItem $d.FullName -Filter "evidence-lenovo-*.txt" | Select-Object -First 1; $t.FullName; (Get-FileHash $t.FullName -Algorithm SHA256).Hash.ToLower(); explorer.exe /select,"$(Join-Path $d.FullName 'cong-khai\tong-ket.json')"
```

Tin báo kèm (mẫu):

```
Lenovo • Supervisor v0.4 • lần chạy <giờ UTC+7>
Gói commit: <COMMIT>   Mã thoát: <0/1/2/3>
Đối chiếu DB: <PASS/FAIL>   Sao lưu + khôi phục: <PASS/PARTIAL/FAIL>   Workflow khôi phục/đang chạy: <x>/<y>
Temporal/Worker: <vẫn chạy / CẦN XEM>   PowerShell: <ps_version>
Evidence: <đường dẫn nhánh hoặc "tệp gộp chờ anh đính kèm">   SHA256 tệp gộp: <...>
Nhờ 87783 kiểm chứng. Chưa khởi động lại Windows.
```

## 6. Lộ trình sau khi 87783 xác nhận Evidence (không làm trong lần chạy này)

Mỗi bước dưới đây là một lần giao việc riêng, có Evidence riêng và 87783 kiểm chứng.

1. **Chạy độc lập với cửa sổ PowerShell, Chrome và đăng nhập tay:** `register-supervisor.ps1 -Logon S4U -Mode Observe` (in kế hoạch trước, `-Apply` để đăng ký). Có ba trình kích hoạt: khi máy khởi động, khi đăng nhập, và nhịp gác 5 phút. Đăng ký S4U cần quyền quản trị, nên đây là bước của anh Diệm hoặc phiên được anh cho quyền. Tác vụ cũ `Run.ps1` giữ nguyên cho tới khi Observe ổn định.
2. **Observe một thời gian:** heartbeat GREEN liên tục, không có hành động đỏ (`would_start`, `start_failed`, `restart_limit_hold`, `port_busy_no_start`).
3. **Chống khởi động trùng:** Supervisor đếm tiến trình gốc (cặp cha/con của venv tính là một). Khi thấy trùng, nó chỉ cảnh báo `duplicate_no_stop` và chuyển lên người vận hành, không tự dừng tiến trình nào. Bước 1 của gói này cũng dừng sao lưu nếu thấy hơn một Temporal.
4. **Tự phục hồi trong phạm vi an toàn (Enforce):** chỉ khởi động lại thứ đã chết. Có giới hạn số lần mỗi giờ, có backoff, có tệp `STOP` trong thư mục trạng thái để tạm dừng. Không bao giờ dừng tiến trình đang sống. Chuyển sang Enforce cần anh Diệm quyết.
5. **Kiểm thử phục hồi** bằng `test-recovery.ps1 -Scenario Canary | NetworkLoss | SupervisorCrash`: Canary dùng tiến trình thử, không phải Worker thật.
6. **Khởi động lại Windows** chỉ sau khi Evidence sao lưu + khôi phục PASS được 87783 xác nhận (`test-recovery.ps1 -Scenario Reboot` có cổng kiểm bắt buộc `verdict = PASS`), và có anh Diệm đồng ý.

## 7. Việc chỉ anh Diệm làm được

- Cho phiên ở Lenovo quyền đẩy nhánh sandbox Evidence (nếu muốn Evidence lên GitHub ngay), hoặc đính kèm zip khi về.
- Đăng ký tác vụ S4U (quyền quản trị) sau khi 87783 xác nhận.
- Quyết định chuyển Enforce và thời điểm thử khởi động lại Windows.

SANDBOX PRACTICE GO • PRODUCTION NO GO.
