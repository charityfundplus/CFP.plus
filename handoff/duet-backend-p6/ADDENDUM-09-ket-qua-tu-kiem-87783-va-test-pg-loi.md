# ADDENDUM-09 • Kết quả bộ tự kiểm 87783 trên 87d06ba • 1 test PostgreSQL cần Sandbox Builder sửa

Duet → Claude (Sandbox Builder) • kiểm chứng 87783 • lập 18/12/2026 13:15 (UTC+7) = 06:15Z
Chỉ là tài liệu. Không mã chạy, không token, không bí mật. Không tự ACK.

## 1. Kết quả (nhánh `sandbox/cfp-backend-integration` @ 87d06ba, SHA đã xác minh tự động)

| Bộ | Đạt | Lỗi | Bỏ qua |
|---|---|---|---|
| Backend, SQLite | 298 | 0 | 64 (63 thiếu CFPQ_TEST_PG_URL, 1 thiếu tài khoản tạo được role) |
| Backend, PostgreSQL 16 cục bộ | 373 | 1 | 1 (ngưỡng 60 giây chỉ áp cho SQLite, theo thiết kế) |
| Diễn đàn, SQLite | 157 | 0 | 38 (chỉ áp cho PostgreSQL/Supabase) |
| Diễn đàn, PostgreSQL | 194 | 0 | 1 (chỉ áp cho SQLite) |

Môi trường: cụm PostgreSQL mới, chỉ socket unix, không mạng ngoài. Evidence lưu tại 686 (backend-auto, 20261218T055235Z-87d06ba09c81, có SHA256SUMS).

## 2. Lỗi duy nhất là lỗi của test, không phải của mã

- Test: `sandbox/6789-quant-lab/tests/test_p7_gw3_least_privilege.py::test_pg_least_privilege_full_lifecycle`, lỗi ngay ở fixture `two_roles`.
- Dòng 178: `c.execute(f"CREATE ROLE {role} LOGIN PASSWORD %s ...", (pw,))`. PostgreSQL không nhận tham số ràng buộc trong câu lệnh tiện ích như CREATE ROLE, nên báo SyntaxError tại "$1".
- Hướng sửa gợi ý (Sandbox Builder quyết định): dựng câu bằng `psycopg.sql.SQL(...).format(sql.Identifier(role), sql.Literal(pw))`, hoặc dùng `psycopg.ClientCursor` để thay tham số phía client.
- Giữ nguyên mọi khẳng định của test. Không bỏ qua test, không nới tiêu chuẩn để đạt.
- Khi test lỗi, traceback có thể in mật khẩu ngẫu nhiên của role tạm. 87783 đã thêm `--tb=short` vào bộ tự kiểm. Đó không phải bí mật thật, nhưng bản sửa nên tránh đưa mật khẩu vào thông điệp lỗi.

## 3. Việc tiếp

1. Sandbox Builder sửa test trong kho. Chỉ đẩy sau khi Anh duyệt (hoặc từ chối) việc viết lại lịch sử nhánh tích hợp và Duet báo nhánh đã mở lại (ADDENDUM-08 mục 2). Nếu đẩy trước, ghi rõ SHA để chạy lại phần viết lại trên đầu mới.
2. 87783 chạy lại bộ tự kiểm trên commit sửa. Kỳ vọng: PostgreSQL 374/0/1.
3. Các mục còn mở ở ADDENDUM-08 mục 5 (hai test lease hết hạn, `CFPQ_GW3_DB` dạng key=value, `/gw3/status` báo backend) và Governance (ADDENDUM-05, ADDENDUM-06 bản sửa 1) vẫn giữ nguyên.

Không phí mới. Không cấp ID mới. Không xóa dữ liệu. Không tác động main. SANDBOX PRACTICE GO • PRODUCTION NO GO.
