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

## P3 • Backend Siêu Bộ Tam và xác thực riêng từng tác nhân (NOT VERIFIED trên Windows)

Bật backend bằng biến môi trường người dùng (không ghi vào tệp trong gói, không đưa vào Evidence):

| Biến | Giá trị | Ghi chú |
| --- | --- | --- |
| `CFPQ_API_TOKEN` | token vận hành | Chỉ đọc, tạo Siêu Bộ Tam, đặt Team gốc, cấp token tác nhân |
| `CFPQ_SBT_DB` | `sqlite:///%LOCALAPPDATA%/CFP/6789-quant-lab/sbt.db` | Bật backend; tự bật xác thực riêng từng tác nhân |
| `CFPQ_REPO_ROOT` | `C:\CFP\CFP.plus` | Danh mục ID hiện hữu; thiếu thì chỉ nhận ID Human Governance đã nêu tên |
| `CFPQ_HG_TOKEN` | token Human Governance | Tách riêng; chỉ người giữ mới cấp được `execute_approved` / `write_noncanonical`. Bỏ trống = cổng đóng |

Worker chạy theo giờ dùng token tác nhân có `offline_access` (cấp qua `POST /auth/agents` kèm lý do, tối đa 30 ngày) và
quyền `execute_approved` (cấp qua `POST /auth/hg-grants` kèm mã quyết định Human Governance). Token chỉ hiện một lần;
máy chủ chỉ lưu SHA256. Thu hồi: `POST /auth/agents/{id}/revoke` (giữ lịch sử, không xoá).
Trang Website / Link Mẫu bản Sandbox: `GET /sbt/{ID}/page` (chỉ đọc).
Bảng giao việc • nhận việc • kiểm chứng: `GET /sbt/{ID}/board`; báo cáo tự động: `GET /sbt/{ID}/report` (chỉ đọc).
Mặc định dịch vụ từ chối token chung cho mọi thao tác ghi (fail-closed); không bật `legacy_shared_token` trên máy thật.
Quyền `execute_approved` cấp theo vai trò (`executor`/`reviewer`), đúng một `mission_key`, có thời hạn (tối đa 7 ngày);
thu hồi `POST /auth/hg-grants/{grant_id}/revoke`. Gói bàn giao chỉ đọc: `GET /sbt/{ID}/handoff`.
Xuất Website và Link Mẫu tĩnh cho mọi ID có sẵn: `python scripts\export_link_mau_sandbox.py <thư mục mới>` (không cần Google Cloud).
Dựng mẫu 368 cục bộ: `python scripts\build_sbt_368_sandbox.py <thư mục mới>` (đặt `PYTHONPATH=.`).

## P4 • Công cụ điều phối và tự giám sát 505 (NOT VERIFIED trên Windows)

Bảng điều phối trực quan `/ops/` và bộ giám sát tiến trình `scripts\cfp_supervisor.py`, không cần n8n hay dịch vụ bên ngoài.
Tự khôi phục chỉ khi `CFPQ_SANDBOX=1`; thay đổi quan trọng chỉ thành đề xuất chờ Human Governance. Hướng dẫn: `..\ORCHESTRATOR_505.md`.
