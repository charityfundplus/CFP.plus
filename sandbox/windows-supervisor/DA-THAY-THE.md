# ĐÃ ĐƯỢC THAY THẾ • KHÔNG CHẠY BẢN NÀY

Thư mục này là **v0.1** của Supervisor Windows (Claude, Trung Tâm Claude; commit 9edf680, trước khi viết lại lịch sử là 6c9265a). Giữ nguyên làm lịch sử, không xóa.

**Bản duy nhất dùng cho Lenovo:** v0.4 trên nhánh `sandbox/lenovo-supervisor-v0.4` (commit bb2cddf, Claude Duet • 6776), xây trên v0.1 và đã sửa các lỗi của v0.1:
- Tệp `.ps1` không có BOM nên Windows PowerShell 5.1 đọc sai tiếng Việt, `diagnose.ps1` báo lỗi cú pháp.
- Vòng lặp không có try/catch nên một lỗi tạm làm Supervisor thoát.
- Thành phần mở bằng `Start-Process` nằm trong job của tác vụ, dừng theo khi tác vụ bị dừng.
- Chống trùng chưa xử lý tiến trình con của venv, cổng đang bận và thứ tự phụ thuộc.
- Chưa có sao lưu và khôi phục thử Temporal.

Trạng thái kiểm chứng theo `BAN-VA-v0.4.md`: 87783 cho v0.3 PASS có một hở, v0.4 đã sửa hở đó; **chưa thấy kết luận của 87783 cho v0.4** và chưa chạy thật trên Lenovo.

Ghi chú nguồn gốc cho 686: `BAN-VA-v0.4.md` ghi v0.1 là của "Claude Code"; tác giả thực của 9edf680 là Claude (Trung Tâm Claude), theo trường author của commit.
