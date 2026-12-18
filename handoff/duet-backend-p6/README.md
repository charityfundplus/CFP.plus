# Bàn giao Backend hợp nhất • Duet → Claude (Sandbox Builder) • kiểm chứng 87783

Nhánh tài liệu riêng, chỉ có tài liệu: không mã chạy, không token, không bí mật.
Theo chỉ thị của Anh Diệm 18/12/2026 04:21Z, mục 11: bàn giao qua kho mã nguồn hiện hữu, không để Anh chuyển tài liệu thủ công.

| Tệp | Nội dung |
|---|---|
| HANDOFF.md | Bàn giao gốc khi đóng băng Backend (02:27Z) |
| ADDENDUM-01 | Role và lease |
| ADDENDUM-02 | Quyền hẹp và lỗi nhỏ |
| ADDENDUM-03 | Điều kiện nối lần B (Gateway lên PostgreSQL) |
| ADDENDUM-04 | Chuỗi key=value lọt sang SQLite; trường backend cho /gw3/status |
| ADDENDUM-05 | Khôi phục HG và cân bằng cho Team nhiệm vụ; huy động tự động trong phạm vi đã duyệt (đề xuất, Anh quyết quy tắc cuối) |
| ADDENDUM-06 | Theo quyết định HG 04:42Z: bỏ trần 12, một phạm vi ủy quyền thử nghiệm (nhật ký, thu hồi), giữ 3:1; thay phần mức nền của ADDENDUM-05. Bản sửa 1: một mốc hết hạn 2026-12-25T04:42:00Z (11:42 ngày 25/12 UTC+7); không có token thì không có đường tự duyệt |
| ADDENDUM-07 | Theo quyết định HG 18/12 12:26 và 12:29 (UTC+7): Claude Code giữ Backend, Duet giữ giao diện, Website, Văn Phòng Siêu Bộ Tam, Diễn đàn 3374; giữ 3:1; đường dẫn chuẩn cfp.plus/691121/; bảo vệ 9 tài liệu riêng tư; ưu tiên chu trình giao việc qua Diễn đàn 3374 |
| ADDENDUM-08 | Checkpoint 87d06ba trước khi viết lại lịch sử riêng nhánh sandbox/cfp-backend-integration (chờ 87783 và Anh duyệt force push); đề nghị tạm dừng đẩy; phần sửa test PostgreSQL của Sandbox Builder |
| ADDENDUM-09 | Kết quả bộ tự kiểm 87783 trên 87d06ba (SQLite 298/0/64, PG 373/1/1, Diễn đàn 157/0/38 và 194/0/1); test least_privilege dòng 178 cần Sandbox Builder sửa |
| ADDENDUM-10 | Đã viết lại lịch sử nhánh tích hợp: 87d06ba → 4d27571 (Anh duyệt 13:22 UTC+7); bảng SHA, chữ ký SSH, lệnh lấy lại nhánh; nhánh mở lại |
| ADDENDUM-11 | Chế độ tự động khi Anh nghỉ (13:48 UTC+7): bảng test ba cấp × 5 tình huống, không tính bài bỏ qua là đạt, 6 việc cho Sandbox Builder (gồm kiểm thử nội bộ kết nối ChatGPT) |
| ADDENDUM-12 | Ưu tiên bảo mật xác thực SI AI (87783, 14:10 UTC+7): 6 việc sửa ở Gateway 3.0 và test T10–T15 trên PG; không cấp token SI AI thật trước khi 87783 PASS |

Ghi chú:
- Mã deploy Render được thay bằng mô tả. Mã dự án Supabase và dịch vụ Render đã có sẵn trong repo.
- Tệp kèm (repro_role_grants_v3.py, mobilization_ref.py, 12 test, kết quả chạy) nằm trong thư mục dự án `handoff-backend-merge-p6/` với SHA256SUMS riêng; không đưa vào repo vì nhánh này chỉ chứa tài liệu.
- Không merge nhánh này vào main hay sandbox/cfp-backend-integration nếu Anh chưa duyệt.
- 7e542ea không được deploy cho tới khi sửa phần Governance (ADDENDUM-05, ADDENDUM-06) và 87783 kiểm lại.
