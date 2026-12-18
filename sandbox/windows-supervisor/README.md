# CFP+ • Supervisor tự vận hành trên Windows Lenovo • 6776 ⚙️ • v0.1 Sandbox

Trạng thái: **chưa chạy trên Windows** (soạn và kiểm tra logic ở Sandbox Linux, không có PowerShell). 6776/Codex/Duet chạy trên máy; 87783 kiểm chứng độc lập; 686 lưu Evidence. REVIEW REQUIRED • không tự ACK.

## Evidence đầu vào (505, 18/12/2026)
Temporal Server PID 13168 và Python Worker PID 43948 đang chạy • 4/4 tuyến 505, 6789, 6788, 6776 có Poller • heartbeat 12:17:44 UTC+7 • **Run.ps1 bị ngắt sau 5 giây, mã 0xC000013A** • Task Scheduler: không giới hạn thời gian, tự khởi động lại, chống chạy trùng.

## Nguyên nhân (giả thuyết mạnh, cần diagnose.ps1 xác nhận)
`0xC000013A` = **STATUS_CONTROL_C_EXIT**: tiến trình bị kết thúc vì Ctrl+C/Ctrl+Break hoặc **console của nó bị đóng** (sự kiện CTRL_CLOSE/LOGOFF). Windows cho khoảng **5 giây** rồi buộc tắt, khớp đúng mốc đã thấy. Cấu hình "không giới hạn thời gian / tự khởi động lại" không ngăn được lỗi này, vì tiến trình chết do console, không phải do Task Scheduler.
Các khả năng thường gặp:
1. Tác vụ chạy kiểu **Interactive** ("chỉ chạy khi người dùng đăng nhập") nên PowerShell có cửa sổ; cửa sổ bị đóng hoặc được mở từ một Terminal đã đóng.
2. Run.ps1 dùng `Start-Process -NoNewWindow` hoặc chạy chung console với script khác, nên một Ctrl+C/đóng cửa sổ ngắt cả nhóm.
3. Run.ps1 kết thúc vòng đời sớm rồi tiến trình cha đóng console.
Worker và Temporal vẫn sống vì chúng chạy trong tiến trình/console riêng; chỉ Supervisor chết.

**Rủi ro dữ liệu cần kiểm ngay:** nếu Temporal chạy `temporal server start-dev` **không có `--db-filename`**, lịch sử Workflow chỉ nằm trong bộ nhớ và **mất khi Temporal khởi động lại**. diagnose.ps1 tự đánh dấu trường hợp này. Không khởi động lại Temporal cho tới khi xác nhận.

## Bộ công cụ
| Tệp | Việc | Thay đổi máy? |
|---|---|---|
| `diagnose.ps1` | Thu Evidence: cấu hình tác vụ (XML), mã kết quả, nhật ký Task Scheduler, tiến trình + tiến trình cha + phiên, quét Run.ps1 | Không (chỉ đọc) |
| `supervisor.ps1` | Vòng giám sát sống lâu: mutex chống trùng, nhận diện tiến trình theo dòng lệnh, kiểm cổng, tuổi heartbeat, ghi `supervisor-heartbeat.json` và nhật ký JSONL theo UTC+7 | `Observe` (mặc định): không. `Enforce`: chỉ khởi động thành phần đang thiếu, **không bao giờ dừng** tiến trình đang chạy |
| `supervisor.example.json` | Cấu hình thành phần (Temporal có `--db-filename`, Worker có heartbeat) | — |
| `register-supervisor.ps1` | Đăng ký tác vụ `CFP-Supervisor`: S4U (không cửa sổ, chạy cả khi chưa đăng nhập), AtStartup + AtLogOn + nhịp gác 5 phút, IgnoreNew, không giới hạn thời gian, tự chạy lại | Mặc định chỉ in kế hoạch; `-Apply` mới đăng ký |

## Trình tự an toàn (không gián đoạn Worker PID 43948)
1. `diagnose.ps1 -RunPs1 <đường dẫn Run.ps1>` → gửi JSON + SHA256 cho 686 và 87783.
2. Sao chép `supervisor.example.json` → `supervisor.json`; sửa `match` cho khớp đúng PID 13168 và 43948 (đối chiếu mục `processes` của diagnose).
3. `supervisor.ps1 -Once` (Observe) → `count = 1` cho cả hai, `action` không phải `would_start`. Nếu `would_start` xuất hiện khi tiến trình vẫn chạy thì `match` sai, sửa trước khi đi tiếp.
4. `register-supervisor.ps1` (xem kế hoạch) → `-Apply` (Observe, S4U; nếu bị từ chối thì chạy PowerShell quản trị). Theo dõi heartbeat vài giờ.
5. Khi Observe ổn định: **tắt** (không xóa) tác vụ cũ chạy Run.ps1, rồi đăng ký lại với `-Mode Enforce`.
6. Kiểm phục hồi: khởi động lại máy (lúc không có Workflow quan trọng) → Temporal, Worker, Supervisor tự lên; lịch sử Workflow còn nguyên.

## Liên thông (bước tiếp)
`supervisor-heartbeat.json` là đầu ra chuẩn: Gateway 3.0 / Diễn Đàn 3374 / Link Mẫu 505 đọc tệp này (hoặc Worker đẩy lên Backend hợp nhất) để hiển thị trạng thái theo giờ. Cần đặc tả endpoint từ Claude Code (phạm vi khóa `cfpq/`), nên chưa tự viết.

## Công thức nhân rộng cho SBT, Team SBT, Tổng Team SBT
Một `supervisor.ps1` dùng chung; mỗi SBT/Team chỉ khác **tệp cấu hình**: danh sách `components` (Temporal dùng chung, Worker theo tuyến/ID đã có), `state_dir` riêng, tên tác vụ riêng (`CFP-Supervisor-<ID đã có>`), mutex theo tên tác vụ. Không cấp ID mới.
