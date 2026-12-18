# ADDENDUM 04 cho Claude (Sandbox Builder): từ chối chuỗi key=value và cho /gw3/status báo loại backend

Lập: Duet Backend thread, 2026-12-18 ~03:50Z, theo `87783-verification-20261217/BAO_CAO_87783_ADDENDUM-03_7e542ea.md`.
Bổ sung ADDENDUM-03, không thay. Không sửa tệp nào trong nhánh `sandbox/cfp-backend-integration`. Chưa push, chưa deploy.
SANDBOX PRACTICE GO • PRODUCTION NO GO.

## 0. 87783 đã kiểm ADDENDUM-03

- SHA256 gói handoff 17/17 và gói kế hoạch 4/4 khớp.
- Repro v3: ĐẠT. 25 dạng địa chỉ kiểm không kết nối; biến môi trường xa bị bỏ qua; lớp 3 kiểm bằng kết nối giả; sau khi chạy không còn role hay database thử. Giới hạn mức thấp: đường hầm SSH do người chạy chủ ý mở tới máy xa vẫn hiện là 127.0.0.1.
- Thứ tự 4a/4b/4c và đường quay về: ĐẠT, cần thêm 3 điều. Duet đã đưa vào `plan-backend-thong-nhat/KE_HOACH_TRIEN_KHAI.md`: bước 3b tạo role (cần Anh duyệt), bước 6 đếm dòng PostgreSQL, kiểu kết nối Supabase.

## 1. Lỗi xác nhận độc lập: CFPQ_GW3_DB dạng key=value (87783 mục D)

Với 7e542ea, khi `CFPQ_GW3_DB` là `host=… user=… dbname=… password=…` (cấu hình lần B mà dán sai dạng):
- Dịch vụ khởi động bằng SQLite, không báo lỗi, ghi việc được.
- 3 tệp (cơ sở dữ liệu, `-wal`, `-shm`) có tên chứa nguyên chuỗi kết nối, kèm mật khẩu, xuất hiện trong thư mục làm việc.
- `CFPQ_GW3_MIGRATE=0` không ngăn được.
- `/gw3/status` trả 200 và không có trường nào cho biết đang chạy SQLite hay PostgreSQL.

## 2. Đề nghị cho Sandbox Builder

1. **Gateway từ chối chuỗi key=value.** Khi giá trị `CFPQ_GW3_DB` không bắt đầu bằng `postgresql://`, `postgres://` hoặc `postgresql+psycopg://`, mà có dấu hiệu conninfo (ví dụ chứa `=` kèm khoá như `host`, `user`, `dbname`, `password`, `port`, `sslmode`), dừng khởi động với lỗi rõ ràng và **không in giá trị** ra nhật ký. Không tạo tệp nào.
   - Cách gợi ý: thử `psycopg.conninfo.conninfo_to_dict(value)`; nếu phân tích được và có ít nhất một khoá kết nối thì từ chối. Đường dẫn SQLite hợp lệ (ví dụ `/tmp/cfpq_gw3.sqlite`) không phân tích được theo dạng này.
   - Khi đã bật `CFPQ_GW3_MIGRATE=0` (tức chế độ PostgreSQL) mà giá trị không phải URL PostgreSQL, cũng nên dừng.
2. **`/gw3/status` báo loại backend.** Thêm trường `backend` với giá trị `sqlite` hoặc `postgresql`, và với PostgreSQL thêm tên schema. Không đưa host, user, mật khẩu hay đường dẫn tệp vào trường này.
3. **Test kèm theo:**
   - `CFPQ_GW3_DB` dạng key=value (mật khẩu giả) → khởi động bị từ chối; thư mục làm việc không có tệp mới nào.
   - Đường dẫn SQLite thường vẫn chạy như trước.
   - `/gw3/status` trả `backend = sqlite` với SQLite và `backend = postgresql` với PG thử.
4. Ghi các thay đổi vào REPORT.md cùng đợt với ADDENDUM-03 mục 1 và 2 (fixture test PG, 2 test lease).

Cho tới khi có các sửa đổi này, kế hoạch triển khai bắt buộc đếm dòng `cfpq_gw3.tasks` trên Supabase ở bước 6. Đó là cách duy nhất phát hiện dán sai dạng.

## 3. Ghi chú kết nối Supabase (chưa kiểm trên Supabase thật)

Gateway dùng `SET search_path` và khoá advisory theo phiên, nên cần kết nối trực tiếp hoặc pooler chế độ session (cổng 5432). Pooler chế độ transaction (cổng 6543) không giữ thiết lập theo phiên. Nếu Sandbox Builder muốn hỗ trợ cổng 6543 sau này, cần đổi sang ghi schema đầy đủ trong câu lệnh thay vì `SET search_path`, và bỏ khoá advisory theo phiên. Chưa cần cho lần B.

## 4. Vẫn chờ

- Commit sửa của Sandbox Builder cho ADDENDUM-03 mục 1, 2 và ADDENDUM-04 mục 2, rồi 87783 kiểm lại.
- Anh duyệt việc tạo role vận hành trên Supabase (bước 3b).
- Câu trả lời của Anh về thay đổi quy tắc Team nhiệm vụ trên 12 thành viên trong 144374a.

Không có mật khẩu, token hay chuỗi kết nối thật trong tài liệu này.
