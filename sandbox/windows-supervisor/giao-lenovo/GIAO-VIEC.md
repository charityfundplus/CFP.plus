# Giao việc • Supervisor v0.4.2.2 trên Windows Lenovo (6776 • SANDBOX)

Dành cho người hoặc Claude Code / Codex đang ngồi ở máy Lenovo của anh Diệm.
87783 đã kiểm chứng độc lập Supervisor v0.4 (báo cáo `BAO_CAO_87783_supervisor_v0.4.md`, SHA 28/28) và v0.4.1. v0.4.2 sửa hai lỗi lần chạy thật trên Lenovo (18/12 14:07 UTC+7) chỉ ra: bước 3 nhận diện tiến trình báo CHƯA ĐẠT trong khi Observe báo GREEN, và không đọc được số Workflow ở cổng 7233/7299. Chi tiết ở `BAN-VA-v0.4.md`, mục v0.4.2. v0.4.2.1 (bản vá 0012) sửa điểm (d) 87783 nêu với v0.4.2: Observe không chạy trong lần này (khóa đang bị giữ, nhịp lỗi) vẫn có thể ra GREEN và mã 0 nhờ heartbeat cũ. Chi tiết ở mục v0.4.2.1. v0.4.2.2 (bản vá 0013) làm theo hai ghi chú m4, m5 của 87783 khi PASS v0.4.2.1: thay `supervisor.json` cũ có kiểm SHA256 và giữ nguyên tệp cũ nếu lỗi; bước 6 phải thoát 0 và `status-lenovo.json` phải được ghi trong lần này. Chi tiết ở mục v0.4.2.2.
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

`TAI-VA-CHAY.ps1` tải đúng 15 tệp của gói ở commit đã ghim (thêm `nhan-dien-tien-trinh.ps1` là luật nhận diện chung). Nó kiểm SHA256 từng tệp, và dừng mà không chạy gì nếu có tệp lệch. Sau đó nó gọi `CHAY-GIAO-VIEC.ps1`.

Lệnh này mặc định dùng **mẫu nhận diện mới** vừa kiểm ĐẠT (trước đây phải thêm `-DungCauHinhMoi`, nay không cần). Nếu thư mục gói đã có `supervisor.json` khác bản mới, tệp cũ được đổi tên thành `supervisor.cu-<giờ>.json` và giữ lại làm bản sao lưu, **không xóa**. Lệnh không đụng Temporal hay Worker. Ai muốn giữ tệp cũ thì thêm `-GiuCauHinhCu`: tệp cũ chỉ được dùng nếu kiểm lại ĐẠT, sai thì không chạy Observe.

Mã thoát `0` nghĩa là cả chín điều kiện cùng đạt: đối chiếu DB PASS, bước 3 tự kiểm nhận diện ĐẠT, sao lưu + khôi phục PASS, Evidence sao lưu thuộc lần chạy này, Temporal/Worker không bị đụng, trần `observe_status` là GREEN, Observe **đã chạy trọn trong lần này** (`observe_check.ran`), bước 6 thoát 0 và `status-lenovo.json` ghi trong lần này (`status_check.fresh`, từ v0.4.2.2), và trạng thái công khai sau áp trần (heartbeat và `status-lenovo.json`) đúng là GREEN. Mọi trường hợp khác là `1`. Mã `2` là có tệp tải về lệch SHA256, mã `3` là chính `TAI-VA-CHAY.ps1` lệch SHA256; cả hai trường hợp đều không chạy bước nào. Mã `0` còn đòi Evidence sao lưu có giờ không sớm hơn lúc lần chạy bắt đầu.

## 2. Lệnh đó làm gì, theo thứ tự

| Bước | Việc | Ghi chú |
|---|---|---|
| 1 | `kiem-db-dang-chay.ps1`: đối chiếu Temporal đang chạy với tệp DB | Chỉ đọc. Cần đúng 1 tiến trình gốc `temporal … server start-dev`. Đọc `--db-filename`, và tệp đó phải là `C:\Users\ai69\AppData\Local\CFP-HUB69\Temporal\temporal.db`. Ghi `live_temporal_pid`, `live_temporal_cmd`, `live_temporal_exe`, `db_same_file` |
| 2 | `diagnose.ps1` | Chỉ đọc: tiến trình, Task Scheduler, nhật ký sự kiện quanh lỗi 0xC000013A |
| 3 | `discover-config.ps1` → `supervisor.json` | Tạo cấu hình từ PID đang chạy, rồi tự kiểm bằng **đúng luật nhận diện mà bước 1 và Supervisor dùng** (`nhan-dien-tien-trinh.ps1`): mỗi chuỗi khớp phải ra đúng 1 tiến trình gốc và đúng PID đang chạy. Kết quả từng mục ghi ở `buoc-3-tu-kiem.json`. Không đạt thì thoát khác 0. Không ghi đè: nếu đã có `supervisor.json`, ghi `.draft.json` và kiểm lại tệp cũ bằng cùng luật; từ v0.4.2.1 mặc định dùng bản mới đã kiểm; tệp cũ khác bản mới thì đổi tên thành `supervisor.cu-<giờ>.json` (không xóa). Từ v0.4.2.2: đọc SHA256 tệp cũ và bản mới trước; bản `.cu` phải chưa có; sau khi đổi tên, bản `.cu` phải đúng SHA256 tệp cũ; sau khi chép, `supervisor.json` phải đúng SHA256 bản mới. Lỗi ở bước nào thì đưa tệp cũ về chỗ cũ (nếu đã chuyển), giữ nguyên tệp cũ, bước 3 CHƯA ĐẠT, không chạy Observe. SHA256 tệp cũ, bản mới và bản `.cu` ghi ở `tong-ket.json` (`step3.existing_config`). Với `-GiuCauHinhCu`: tệp cũ kiểm lại ĐẠT thì dùng, sai thì bước 3 CHƯA ĐẠT. Mỗi commit tải về thư mục riêng, nên chỉ chạy lại cùng commit mới gặp tệp cũ |
| 4 | `backup-temporal-db.ps1` | **Chỉ chạy khi bước 1 PASS.** Sao lưu trực tuyến bằng SQLite Online Backup, kiểm toàn vẹn, khôi phục thử ra tệp riêng, rồi chạy thử một Temporal tạm trên bản khôi phục ở `127.0.0.1:7299`. So số Workflow từng namespace với bản đang chạy theo luật chung của 87783 (bản 3): toàn bộ stdout phải là đúng một đối tượng JSON; `{}` chỉ tính là 0 khi `workflow list --limit 1` trả mảng rỗng; dòng `Total: N` của lệnh chữ phải khớp; tên namespace chỉ gồm chữ ASCII, số, `.`, `_`, `-`; chỉ bỏ đúng `temporal-system` chữ thường, dạng khác hoa thường là không đọc được. Lỗi không bao giờ tính là 0. Không có tùy chọn bỏ qua bước chạy thử |
| 5 | `supervisor.ps1 -Mode Observe -Once` | Chỉ chạy khi có cấu hình đã kiểm ĐẠT trong lần chạy này. Chạy trong **tiến trình PowerShell riêng**. Một nhịp quan sát, ghi heartbeat theo chuẩn 87788 r6. Không khởi động, không dừng gì. Supervisor khác đang giữ khóa thì thoát `3`; nhịp lỗi thì thoát `4`. Observe chỉ tính là đã chạy (`observe_check.ran`) khi đủ: mã thoát `0`, heartbeat ghi không sớm hơn lúc lần chạy bắt đầu, phiên bản trong heartbeat là `0.4.2` hoặc `0.4.2.x`, và PID ghi heartbeat là tiến trình con đã kết thúc. Thiếu điều kiện nào thì trạng thái tối đa YELLOW kèm lý do, **không chép heartbeat hay status cũ** vào Evidence công khai, không chạy bước 6 |
| 6 | `export-status.ps1` | Ghi trạng thái cho Diễn đàn 3374 và Link Mẫu 505 thành tệp. Không gửi đi đâu. Bước 6b áp trần `observe_status` theo 87788 r8.1: GREEN chỉ khi bước 3 ĐẠT, số Workflow hợp lệ ở cả hai cổng và sao lưu PASS; sao lưu FAIL thì RED; còn lại tối đa YELLOW kèm lý do. 0 Workflow là hợp lệ nhưng ghi rõ "0 Workflow". Chỉ chạy khi Observe đã chạy trọn ở bước 5. Từ v0.4.2.2: lấy mã thoát bước 6 và kiểm `generated_utc7` của `status-lenovo.json` không cũ hơn lúc lần chạy bắt đầu (so theo phút, vì tệp chỉ ghi đến phút); không đạt thì YELLOW kèm lý do (`status_check`), không chép status cũ, `status-lenovo.json` công khai là tệp tóm tắt mức trần. Trạng thái gốc trống hoặc không đúng GREEN/YELLOW/RED (phân biệt hoa thường) thành RED |
| 7 | Kiểm lại PID Temporal và Worker | Phải vẫn sống: `live_untouched = true` |
| 8 | Gom Evidence, che thông tin, SHA256SUMS, nén zip, tệp gộp | Email, chuỗi giống token và trường đăng nhập được che ngay trong tệp công khai (`masked` trong tong-ket); chỉ tệp không che được mới chuyển sang `rieng` (`moved_to_private`). Tệp gộp `.txt` giữ nguyên từng phần, đối chiếu được với SHA256 của phần đó (`kiem-tep-gop.py`) |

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
        precheck.json, tong-ket.json, buoc-3-tu-kiem.json, chan-doan-temporal-cli.json,
        LAST_RESTORE_TEST.json, <Evidence sao lưu>.json, serve.err.tail200.txt,
        supervisor-heartbeat.json, status-lenovo.json/.md, SHA256SUMS
        (chan-doan-temporal-cli.json: phiên bản CLI, từng lệnh, mã thoát, stdout/stderr đã che)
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
Lenovo • Supervisor v0.4.2.2 • lần chạy <giờ UTC+7>
Gói commit: <COMMIT>   Mã thoát: <0/1/2/3>
Đối chiếu DB: <PASS/FAIL>   Bước 3: <ĐẠT/CHƯA ĐẠT>   Observe lần này: <ĐÃ CHẠY / KHÔNG tính + lý do>   Bước 6: <mới / KHÔNG tính + lý do>   Observe tối đa: <GREEN/YELLOW/RED>   Sao lưu + khôi phục: <PASS/PARTIAL/FAIL>   Workflow khôi phục/đang chạy: <x>/<y>
Temporal/Worker: <vẫn chạy / CẦN XEM>   PowerShell: <ps_version>
Evidence: <đường dẫn nhánh hoặc "tệp gộp chờ anh đính kèm">   SHA256 tệp gộp: <...>
Nhờ 87783 kiểm chứng. Chưa khởi động lại Windows.
```

## 6. Lộ trình sau khi 87783 xác nhận Evidence (không làm trong lần chạy này)

Mỗi bước dưới đây là một lần giao việc riêng, có Evidence riêng và 87783 kiểm chứng.

1. **Chạy độc lập với cửa sổ PowerShell, Chrome và đăng nhập tay:** `register-supervisor.ps1 -Logon S4U -Mode Observe` (in kế hoạch trước, `-Apply` để đăng ký). Có ba trình kích hoạt: khi máy khởi động, khi đăng nhập, và nhịp gác 5 phút. Đăng ký S4U cần quyền quản trị, nên đây là bước của anh Diệm hoặc phiên được anh cho quyền. Tác vụ cũ `Run.ps1` giữ nguyên cho tới khi Observe ổn định. Trước nghiệm thu (87783, bản vá 0014): đăng ký với `-KhongTuChayLai` để bỏ nhịp gác 5 phút và RestartCount, Task Scheduler không tự chạy lại Supervisor; chỉ chạy khi máy khởi động (S4U) và khi đăng nhập.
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
