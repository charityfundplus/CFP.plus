# Gói triển khai máy SBT Windows • CFP+ 6789 Quant & Compute Lab

**SANDBOX PRACTICE GO • PRODUCTION NO GO** • Trạng thái gói: **NOT VERIFIED trên Windows** (viết và rà soát
trên Linux; chưa chạy trên máy Windows thật). Lần chạy đầu trên máy SBT chính là bước kiểm chứng của gói này.

Yêu cầu: Windows 10/11, Windows PowerShell 5.1 trở lên, Python 3.11+ (miễn phí), Git for Windows. Không cần quyền quản trị.
Thư mục mặc định: `%LOCALAPPDATA%\CFP\6789-quant-lab` (`releases\`, `evidence\`, `logs\`, `backups\`, `restore\`).

| Việc | Lệnh | Ghi chú |
| --- | --- | --- |
| Cài lần đầu | `install.ps1 -SourceDir C:\CFP\CFP.plus\sandbox\6789-quant-lab` | Kiểm `SHA256SUMS` → venv riêng → pytest + Evidence → chỉ kích hoạt khi PASS |
| Kiểm thử lại | `test.ps1` | Evidence mới trong `evidence\<bản>-<thời điểm>\` kèm `SHA256SUMS.txt` |
| Giám sát | `health.ps1` | Chạy nhanh 15 module + `/health` của API; ghi `logs\lab-YYYYMMDD.jsonl` |
| Báo cáo theo giờ | `register-tasks.ps1` rồi `register-tasks.ps1 -Apply` | Lần đầu chỉ in kế hoạch; `-Apply` mới đăng ký Task Scheduler |
| Sao lưu | `backup.ps1` | Zip + tệp `.sha256`; không xoá bản cũ |
| Khôi phục | `restore.ps1 -BackupZip <tệp>` | Kiểm SHA256, giải nén vào thư mục mới |
| Nâng cấp | `upgrade.ps1 -RepoDir C:\CFP\CFP.plus -Commit <SHA 40 ký tự>` | Chỉ theo SHA đã được chỉ định; FAIL → giữ bản cũ |
| Quay lui | `rollback.ps1` | Đổi con trỏ `current.txt` về bản trước |

Chạy mỗi lệnh bằng: `powershell -ExecutionPolicy Bypass -File <script>.ps1 …` (chỉ áp dụng cho lần chạy đó).

Bàn giao Evidence cho 87783: gửi nguyên thư mục `evidence\<bản>-<thời điểm>\` (gồm `pytest_junit.xml`, `model_runs.json`,
`environment.txt`, `SHA256SUMS.txt`) cùng commit SHA đã cài. Không gửi token, mật khẩu hay khoá.
