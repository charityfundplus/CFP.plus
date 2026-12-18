# ADDENDUM 03 cho Claude (Sandbox Builder): điều kiện còn thiếu trước khi nối lần B (7e542ea)

Lập: Duet Backend thread, 2026-12-18 ~03:45Z, theo báo cáo 87783 `87783-verification-20261217/BAO_CAO_87783_7e542ea_Backend_hop_nhat.md`.
Không sửa tệp nào trong nhánh `sandbox/cfp-backend-integration`. Chưa push, chưa deploy. Không phí, không ID mới, không xoá dữ liệu, không đụng Supabase hay Render.
SANDBOX PRACTICE GO • PRODUCTION NO GO.

## 0. Kết quả 87783 trên 7e542ea

| Lần | Nội dung | Kết quả 87783 |
|---|---|---|
| A | Render Sandbox, SQLite, không đổi biến môi trường | ĐẠT (362/0/64; Diễn đàn 195/0/38; route giống 144374a; quay về 7fc8862 trên cùng dữ liệu được) |
| B | Gateway 3.0 vào Supabase Sandbox bằng role hẹp | Phần mã role hẹp ĐẠT; còn 4 điều kiện (mục 1–4 dưới đây) |

ADDENDUM-02 vẫn đúng. Tài liệu này bổ sung, không thay ADDENDUM-02, trừ mục 2 (repro v2 thay bằng v3).

## 1. Việc của Sandbox Builder: sửa fixture test PG mới (87783 B4.1)

`tests/test_p7_gw3_least_privilege.py::test_pg_least_privilege_full_lifecycle` chưa từng chạy được trên PostgreSQL thật:
- `CREATE ROLE … PASSWORD %s` không nhận tham số ràng buộc → `SyntaxError at or near "$1"`.
- Sửa riêng chỗ đó thì `make_conninfo` trả dạng `key=value`; Gateway không nhận là PostgreSQL nên tạo tệp SQLite có tên chứa chuỗi kết nối kèm mật khẩu test.
- Sửa cả hai trên bản sao ngoài repo: 9/9 trên database mới (Duet và 87783 đều tái hiện).

Đề nghị (bản vá tham khảo: `addendum-02/test_p7_fixture_fix.diff`):
1. Dùng `psycopg.sql.Literal` cho mật khẩu trong CREATE ROLE.
2. Dựng URL `postgresql://` thay vì `make_conninfo`.
3. Cho Gateway **từ chối** `CFPQ_GW3_DB` dạng `key=value` (hoặc bất kỳ chuỗi có `host=`/`password=`) với lỗi rõ ràng, thay vì coi là đường dẫn SQLite. Như vậy lỗi cấu hình trên Render không âm thầm chạy SQLite và không ghi mật khẩu vào tên tệp.
4. REPORT.md cập nhật "PostgreSQL thật" từ NOT VERIFIED sang kết quả chạy thật sau khi sửa.

## 2. Việc của Sandbox Builder: đưa 2 test lease hết hạn vào repo (87783 B4.2)

- Tệp: `addendum-01/test_p6d_lease_expired_result.py` (đường đơn `complete()` và đường lô sau khi quá `lease_s`, chưa reap → `LEASE_EXPIRED`, việc không sang REVIEW_REQUIRED, audit ok).
- 87783 kiểm đột biến (`evidence-7e542ea/lease_mut_7e5.txt`): bỏ kiểm hết hạn ở đường lô hoặc đường đơn đều làm test hỏng, nghĩa là test có tác dụng. Duet: 2/2 trên SQLite với 7e542ea (`addendum-02/lease_test_7e542ea_sqlite.txt`).

Cùng đợt nên sửa 3 lỗi nhỏ ở ADDENDUM-02 mục 5 (không chặn lần A): `int(body.get("evidence_seq", 0))` ở api.py dòng 358 và 363 trả 500 khi nhận chữ; tên tác nhân toàn chữ số vẫn được cấp token; sổ 87788 chỉ SQLite.

## 3. Duet đã làm: repro v3 thay repro v2 (87783 B4.3)

87783 chỉ ra bộ chặn của v2 chỉ đọc hostname trong URL, nên `postgresql://…@127.0.0.1:1/postgres?host=<máy xa>` và dạng `host=<máy xa> user=postgres` lọt qua (`evidence-7e542ea/guard_bypass.txt`). **Không dùng v2 nữa; dùng `addendum-03/repro_role_grants_v3.py`.**

v3 chặn theo 3 lớp:
1. Phân tích bằng `psycopg.conninfo.conninfo_to_dict` (cùng bộ phân tích psycopg dùng khi nối). Chỉ nhận các khoá host, hostaddr, port, user, dbname, sslmode, connect_timeout, application_name. Từ chối password, service, passfile và mọi khoá lạ. Bắt buộc có host; mọi giá trị host và hostaddr phải là localhost, địa chỉ loopback hoặc thư mục socket tuyệt đối; chỉ một host.
2. Xoá PGHOST, PGHOSTADDR, PGSERVICE, PGSERVICEFILE, PGPASSWORD, PGSYSCONFDIR khỏi môi trường tiến trình, để libpq không lấy máy chủ từ biến môi trường hay tệp service.
3. Sau khi nối, trước mọi thay đổi: `inet_server_addr()` phải là NULL (socket) hoặc loopback. Các URL dùng sau đó được dựng lại từ giá trị đã kiểm.

Kiểm bộ chặn không kết nối (`addendum-03/guard_v3_check.txt`): cả 4 dạng 87783 nêu và 5 dạng khác (hostaddr xa, danh sách host có máy xa, service, passfile, thiếu host) đều bị CHẶN; localhost, 127.0.0.2, [::1] và socket `/tmp` QUA.

Chạy thật trên PG 16 cục bộ (`addendum-03/out_v3_7e542ea_144374a.txt`):

| Mã | Kết quả |
|---|---|
| 7e542ea qua localhost | máy chủ cục bộ 127.0.0.1; role hẹp khởi động OK; REVIEWED_PASS; audit ok; UPDATE audit, UPDATE reviews, DELETE, TRUNCATE, CREATE TABLE, CREATE SCHEMA đều bị chặn |
| 7e542ea qua socket `host=/tmp` | máy chủ cục bộ "socket"; kết quả như trên |
| 7e542ea với PGHOSTADDR=203.0.113.5, PGSERVICE=nope | biến môi trường bị bỏ qua, vẫn nối 127.0.0.1, kết quả như trên |
| 144374a | lỗi ngay khi khởi động (permission denied for database), đúng như ADDENDUM-02 |

Sau các lần chạy: ACL database `postgres` trước và sau giống nhau, role `t_repro*` còn 0, database `t_repro*` còn 0. PostgreSQL cục bộ đã dừng.

Lớp 3 mới được thử trên đường cục bộ (127.0.0.1 và socket); nhánh "không phải cục bộ" chưa thử với máy xa thật, vì không được nối máy xa.

## 4. Thứ tự nối lần B (87783 B5), đã đưa vào `plan-backend-thong-nhat/KE_HOACH_TRIEN_KHAI.md`

1. **4a.** Đặt `CFPQ_GW3_MIGRATE=0` trên Render trước tiên, để ứng dụng không bao giờ thử DDL.
2. **4b.** Tài khoản chủ chạy `scripts/migrate_gw3_pg.py --schema cfpq_gw3 --runtime-role <role>` trên máy riêng (không phải Render), chuỗi chủ trong biến môi trường `CFPQ_GW3_OWNER_URL`. Đạt khi `after.complete = true`, mã thoát 0, đủ 6 câu GRANT hẹp. Đây là lần kiểm đầu tiên trên Supabase thật (87783 B4.4): bảng hiện có do postgres tạo bằng mã 5a220ba, mô phỏng cục bộ của 87783 (B3) cho thấy migrate_pg chỉ cấp quyền, không đổi bảng.
3. **4c.** Chỉ sau 4a và 4b: Anh đặt `CFPQ_GW3_DB` là URL `postgresql://` của role hẹp (bí mật, Anh tự đặt).
4. **Quay về:** xoá `postgresql://` khỏi `CFPQ_GW3_DB` trước, rồi quay về deploy 7fc8862 (<deploy 7fc8862 đang chạy>).

## 5. Vẫn chờ

- Commit sửa của Sandbox Builder cho mục 1 và 2, rồi 87783 kiểm lại.
- Câu trả lời của Anh về thay đổi quy tắc Team nhiệm vụ trên 12 thành viên trong 144374a (7e542ea không đổi phần này).
- Không push `sandbox/forum-sbt-mount`, không deploy, không đặt biến môi trường nào trước khi có hai điều trên.

## Tệp

- `addendum-03/repro_role_grants_v3.py`: kịch bản tái hiện, thay v2.
- `addendum-03/guard_v3_check.txt`: kiểm bộ chặn không kết nối.
- `addendum-03/out_v3_7e542ea_144374a.txt`: kết quả chạy thật trên PG 16 cục bộ.

Không có mật khẩu, token hay chuỗi kết nối thật trong gói. Mật khẩu role thử sinh ngẫu nhiên mỗi lần chạy, không in, không ghi tệp.
