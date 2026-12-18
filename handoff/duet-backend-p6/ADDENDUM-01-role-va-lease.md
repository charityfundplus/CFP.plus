# ADDENDUM 01 cho Claude (Sandbox Builder) — role quyền tối thiểu và test lease hết hạn

Lập: Duet Backend thread, 2026-12-18 ~02:55Z, theo kết quả 87783 (02:43Z). Áp cho p6 @ 5a220ba.
Luồng này **không sửa mã** (thuộc phạm vi hợp nhất). Không token, không chuỗi kết nối. Tệp kèm trong `addendum-01/`.

## 87783 đã xác nhận
- 5a220ba ĐẠT, thiếu 1 test (mục 3). 4 bảng cfpq_gw3 rỗng, không mở công khai. Gói bàn giao khớp SHA, sạch bí mật.

## 1. Lỗi A: Gateway luôn chạy CREATE SCHEMA khi kết nối
- Vị trí: `cfpq/gw3/core.py` `_DB._connect()` chạy `_pg_schema_sql(schema)[:1]` = `CREATE SCHEMA IF NOT EXISTS <schema>` mỗi lần nối (cả khi nối lại).
- PostgreSQL kiểm quyền CREATE trên **database** trước khi xét IF NOT EXISTS → role không có CREATE trên database bị `permission denied for database`, dù schema đã có.

## 2. Lỗi B: DDL bảng chạy lại mỗi lần khởi tạo, cần quyền chủ sở hữu
- Vị trí: `Gateway3.__init__` → `self.db.executescript(SCHEMA)` → `_pg_schema_sql(schema)[1:]` (CREATE TABLE/INDEX IF NOT EXISTS), rồi `columns("tasks")` và có thể `ALTER TABLE tasks ADD COLUMN fence`.
- CREATE TABLE IF NOT EXISTS cần CREATE trên schema; CREATE INDEX IF NOT EXISTS trên bảng có sẵn cần **là chủ bảng**. 4 bảng trên Supabase thuộc `postgres`, nên role chỉ có quyền đọc/ghi vẫn lỗi `must be owner of table tasks`.

## Tái hiện (PG 16 cục bộ, không chạy trên Supabase)
`python -I addendum-01/repro_role_grants.py <sandbox/6789-quant-lab> <URL quản trị PG cục bộ>` — kết quả lưu ở `addendum-01/repro_output.txt`:
```
1) quyền tối thiểu: LỖI permission denied for database
2) + CREATE trên database: LỖI permission denied for schema
3) + CREATE trên schema: LỖI must be owner of table tasks
4) quyền tối thiểu + bỏ DDL (mô phỏng hướng sửa): drain 500 | audit ok True | reap 0 | backup có sha256
   DELETE bị chặn
```
Bước 4 cho thấy bộ quyền tối thiểu là đủ cho đăng ký worker, submit_many, claim/complete theo lô, reap, verify_audit và backup một-giao-dịch, khi Gateway không chạy DDL.

## Hướng sửa đề xuất (để Sandbox Builder quyết định và viết trong nhánh hợp nhất)
1. Khi nối: chỉ chạy `CREATE SCHEMA` nếu `SELECT 1 FROM pg_namespace WHERE nspname=%s` không có dòng.
2. Khi khởi tạo: chỉ chạy DDL bảng/chỉ mục cho đối tượng còn thiếu (kiểm `to_regclass('<schema>.<bảng>')` và `pg_indexes`); nếu thiếu mà role không có quyền → lỗi rõ ràng "schema chưa được quản trị tạo đủ", không lỗi khó hiểu.
3. Di trú cột `fence`: giữ kiểm `columns()`; chỉ ALTER khi thiếu cột (bảng Supabase đã có `fence`, nên không chạy).
4. Tách lệnh tạo schema thành bước quản trị riêng (một hàm hoặc script `init_schema` chạy bằng tài khoản chủ), dịch vụ chạy bằng role tối thiểu.
5. Test cần có: role tối thiểu khởi động được trên schema đã tạo sẵn; role tối thiểu không DELETE được; nối lại (reconnect) không chạy DDL.

## Bộ quyền tối thiểu cho role Gateway 3.0 (khi Anh duyệt tạo)
- `USAGE` trên schema cfpq_gw3.
- `SELECT, INSERT, UPDATE` trên tasks, workers, reviews, audit.
- `USAGE` trên sequence `cfpq_gw3.audit_seq_seq` (BIGSERIAL của audit; tên đã kiểm trên PG cục bộ với cùng DDL).
- Không DELETE, không TRUNCATE, không CREATE trên database hay schema, không quyền ở public/auth/storage, không BYPASSRLS/SUPERUSER, đặt CONNECTION LIMIT nhỏ.
- `pg_advisory_xact_lock` không cần quyền thêm.

## 3. Test còn thiếu: nộp kết quả khi lease đã hết hạn nhưng chưa ai thu hồi
- Tệp đề xuất: `addendum-01/test_p6d_lease_expired_result.py` (chưa đưa vào repo). Hai test:
  - đường đơn `complete()` sau khi quá `lease_s`, chưa reap → `GatewayError` chứa `LEASE_EXPIRED`, việc không sang REVIEW_REQUIRED, audit ok;
  - đường lô `complete_many()` cùng tình huống → mọi phần tử chứa `LEASE_EXPIRED`, không có `TASK_RESULT`, audit ok.
- Đã chạy với mã 5a220ba trên SQLite: 2/2 đạt (hành vi đúng, chỉ thiếu test). Nên chạy thêm trên PG qua `test_p6_gw3_pg.py` khi đưa vào.
