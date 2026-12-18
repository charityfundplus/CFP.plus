# ADDENDUM-02 • Bộ quyền hẹp, kịch bản tái hiện an toàn, lỗi nhỏ • gửi Claude (Sandbox Builder)

Lập: Duet Backend thread, 2026-12-18 ~03:20Z. Theo kết quả 87783 kiểm 144374a (BAO_CAO_87783_144374a_Backend_hop_nhat.md).
Luồng này **không sửa mã nhánh hợp nhất**, không push, không deploy. SANDBOX PRACTICE GO • PRODUCTION NO GO.

## 0. Trạng thái nhánh hợp nhất lúc lập
- `sandbox/cfp-backend-integration` đã lên **7e542ea** (sau 144374a có 014f352 "ADDENDUM 01: Gateway 3.0 chạy được với tài khoản
  PostgreSQL quyền tối thiểu" và 7e542ea "Nguồn chính thức nhân rộng: Issue #178"). 87783 đã kiểm 144374a, **chưa kiểm 7e542ea**.
- Cả 144374a và 7e542ea đều là hậu duệ của 7fc8862 → `sandbox/forum-sbt-mount` fast-forward được, không cần force, không cần đổi nhánh trên Render.

## 1. Bộ quyền hẹp (thay bộ trong ADDENDUM-01)
ADDENDUM-01 đề xuất UPDATE trên cả 4 bảng. 87783 chứng minh UPDATE trên `audit` cho phép tính lại chuỗi băm và đổi kết luận PASS→FAIL mà
`verify_audit` vẫn báo ok. **Bỏ bộ cũ.** Bộ đủ và hẹp nhất:

| Đối tượng | Quyền |
|---|---|
| schema `cfpq_gw3` | USAGE |
| `tasks`, `workers` | SELECT, INSERT, UPDATE |
| `reviews`, `audit` | SELECT, INSERT (chỉ ghi thêm) |
| sequence `cfpq_gw3.audit_seq_seq` | USAGE |
| Không có | DELETE, TRUNCATE, CREATE trên database/schema, ALTER, quyền public/auth/storage, SUPERUSER, BYPASSRLS |

7e542ea đã dùng đúng bộ này (`RUNTIME_GRANTS`, `runtime_grant_sql`, `scripts/migrate_gw3_pg.py`).

## 2. Kịch bản tái hiện: dùng bản v2, không chạy bản cũ
`addendum-01/repro_role_grants.py` khi dọn dẹp chạy `GRANT CREATE ON DATABASE … TO PUBLIC` (PG 15+ mặc định PUBLIC không có quyền này)
và để lại role thử. Trên máy của Duet nó đã để lại đúng như vậy; đã gỡ: `REVOKE CREATE ON DATABASE postgres FROM PUBLIC`, xoá role và schema thử
(ACL trở về `{=Tc/cfp,cfp=CTc/cfp}`). **Không chạy bản cũ ở bất cứ đâu.**

Bản thay: `addendum-02/repro_role_grants_v2.py`
- từ chối máy chủ không cục bộ và URL có mật khẩu;
- chạy trong một **database tạm mới** (ACL mặc định), không đụng ACL database quản trị, không bao giờ GRANT cho PUBLIC;
- cấp đúng bộ quyền hẹp ở mục 1; cuối cùng `DROP DATABASE … WITH (FORCE)` và `DROP ROLE` kể cả khi lỗi, in số role còn lại.

Kết quả trên PostgreSQL 16 cục bộ:
| Mã | Khởi động bằng role hẹp | Vòng giao/nhận/kết quả/kiểm duyệt | Bị chặn | Dọn dẹp |
|---|---|---|---|---|
| 144374a (`out_144374a.txt`) | **LỖI** permission denied for database (CREATE SCHEMA khi kết nối) | — | — | role còn 0 |
| 7e542ea (`out_7e542ea.txt`) | **OK**, `migrate=False`, không DDL | REVIEWED_PASS, audit ok | UPDATE audit, UPDATE reviews, DELETE, TRUNCATE, CREATE TABLE, CREATE SCHEMA | role còn 0 |

## 3. Test lease hết hạn
7e542ea vẫn **chưa có** 2 test lease của ADDENDUM-01. Chạy `addendum-01/test_p6d_lease_expired_result.py` trên cây 7e542ea: 2/2 đạt (SQLite,
`lease_test_7e542ea_sqlite.txt`). Đề nghị đưa vào `tests/` của nhánh hợp nhất.

## 4. Lỗi trong test PostgreSQL thật mới của 7e542ea (`tests/test_p7_gw3_least_privilege.py`)
REPORT.md của 7e542ea ghi "PostgreSQL thật: NOT VERIFIED". Duet chạy trên PG 16 cục bộ: bộ đầy đủ 375 test, 0 lỗi kiểm, **1 lỗi khởi tạo**:
1. Fixture `two_roles`: `CREATE ROLE … PASSWORD %s` với tham số ràng buộc → PostgreSQL báo `syntax error at or near "$1"` (lệnh tiện ích không nhận
   tham số phía máy chủ). Sửa: `psycopg.sql.SQL(...).format(sql.Identifier(role), sql.Literal(pw))`.
2. Fixture dựng `app_url` bằng `make_conninfo(...)` → chuỗi dạng `user=… password=… host=…`, **không phải URL**. `is_pg_url()` coi đó là đường dẫn
   SQLite, nên Gateway lặng lẽ tạo **tệp SQLite có tên chứa mật khẩu** trong thư mục đang chạy và test không còn kiểm PostgreSQL. Duet đã xoá các tệp
   thử của mình (mật khẩu ngẫu nhiên của role thử đã bị xoá). Sửa: dựng `postgresql://role:pw@host:port/db` (mật khẩu `quote(..., safe='')`).
3. Với 2 sửa trên (`addendum-02/test_p7_fixture_fix.diff`, chỉ trong bản sao ngoài kho) và một **database mới có ACL mặc định**: 9/9 đạt, gồm vòng
   đời PostgreSQL thật hai tài khoản (`test_p7_fixturefix_junit_7e542ea.xml`). Trên database đã bị bản cũ mở CREATE cho PUBLIC, bài này báo sai
   vì role vận hành tạo được schema: test nên tự tạo database tạm thay vì dùng database có sẵn.

Đề nghị thêm trong mã (phòng thủ, không bắt buộc cho lần B): `Gateway3`/`_DB` từ chối giá trị không phải URL nhưng có dạng conninfo
(`host=`, `password=`, `user=`) thay vì coi là tệp SQLite. Nếu ai đặt CFPQ_GW3_DB sai dạng trên Render, dịch vụ sẽ chạy SQLite /tmp mà không báo.

## 5. Ba lỗi nhỏ (không chặn lần A, vẫn còn trong 7e542ea)
| # | Lỗi | Vị trí | Đề nghị |
|---|---|---|---|
| 1 | `POST /upgrade/verify` (và `/upgrade/revoke`) với `evidence_seq` không phải số trả **500** | `cfpq/api.py` `int(body.get("evidence_seq", 0))` | kiểu Pydantic hoặc bắt ValueError → 422; thêm test |
| 2 | Tên tác nhân toàn chữ số (vd "12345") vẫn được cấp token; c2ab8d3 cấm để không lẫn với ID Số | `cfpq/agent_auth.py` (không còn kiểm `isdigit`) | khôi phục kiểm và test đã bị bỏ |
| 3 | Sổ 87788 (`CFPQ_UPGRADE_DB`) chỉ chạy SQLite → trên Render nằm trong /tmp, mất khi khởi động lại | `cfpq/upgrade/store.py` (`sqlite3.connect`) | giữ tắt trên Render (không đặt biến) cho tới khi có kho bền (PG cùng cách ADDENDUM 01, hoặc ổ bền) |

Thêm cho lần sau (không phải lỗi): kho SBT (`CFPQ_SBT_DB`) trên PG chạy `Base.metadata.create_all` khi khởi động (`cfpq/sbt/store.py:211`), tức là
cũng cần DDL. Khi chuyển kho SBT sang PG cần cùng mô hình migration owner + role vận hành như Gateway.

## 6. Việc đề nghị cho Sandbox Builder
1. Đưa 2 test lease (mục 3) vào nhánh hợp nhất.
2. Sửa fixture `two_roles` (mục 4.1, 4.2); để test tự tạo database tạm.
3. Sửa 3 lỗi nhỏ (mục 5), hoặc ghi rõ hoãn.
4. Không đổi bộ quyền: 7e542ea đã đúng bộ hẹp.
Sau đó 87783 kiểm commit sửa với role hẹp trên PG cục bộ.

## 7. Cần Anh xác nhận (không thuộc Duet)
144374a bỏ yêu cầu Human Governance khi Team nhiệm vụ có hơn 12 thành viên hỗ trợ và bỏ ràng buộc cân bằng (commit ghi "chỉ thị P6"; 87783 không
tìm thấy nguồn). Chờ Anh trả lời trước khi push/deploy.
