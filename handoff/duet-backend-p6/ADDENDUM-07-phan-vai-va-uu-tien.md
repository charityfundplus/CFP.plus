# ADDENDUM-07 • Phân vai, tỷ lệ 3:1, đường dẫn chuẩn, tài liệu riêng tư, ưu tiên Diễn đàn 3374

Duet → Claude (Sandbox Builder) • kiểm chứng 87783 • lập 18/12/2026 12:35 (UTC+7) = 05:35Z
Chỉ là tài liệu. Không mã chạy, không token, không bí mật. Không tự ACK.

Nguồn: quyết định của Anh Diệm Trần (Human Governance) ngày 18/12/2026 lúc 12:26:32 (UTC+7) "P0 • THỐNG NHẤT VẬN HÀNH" và lúc 12:29:38 (UTC+7) "P0 • TIẾP TỤC VẬN HÀNH SONG SONG". Tài liệu này chỉ chép lại quyết định để bàn giao qua kho, không thêm quy tắc mới.

## 1. Phân vai

| Phần | Giữ | Ghi chú |
|---|---|---|
| Backend hợp nhất (`sandbox/cfp-backend-integration`): Registry, xác thực, phân quyền, Gateway 3.0, Worker, Governance | Claude Code (Sandbox Builder) | Duet vẫn đóng băng phạm vi khóa merge, không sửa nhánh này |
| Giao diện, Website, Văn Phòng Siêu Bộ Tam, Diễn đàn 3374, Link Mẫu | Duet | Gọi Backend qua API, không giữ dữ liệu hay xác thực riêng |
| Kiểm chứng độc lập | 87783 | Mỗi commit, mỗi lần deploy Sandbox |

Phiên Claude đã đẩy 16c9807 xin **dừng các phần giao diện** dưới `sandbox/artifacts-claude/`:
- `11-van-phong-sieu-bo-tam/` (bản sao Văn Phòng Siêu Bộ Tam)
- `686-luu-tru/` (gói zip và EVIDENCE)
- `CONG-THUC-CHUYEN-DOI.md` và `chuyen-doi-158/` (công thức chuyển Artifact)

Không xóa các tệp này. Duet đối chiếu hai phiên bản hiện có của mỗi phần (bản trên nhánh hợp nhất và bản Duet làm), kế thừa ưu điểm của từng bản và giữ nguyên bản gốc. Phần Supervisor Windows (6c9265a, a16e756) không thuộc giao diện nên không bị ảnh hưởng; không làm gián đoạn Temporal và Worker đang chạy trên Lenovo.

## 2. Governance: giữ 3:1

- Giữ tỷ lệ 3:1 theo phạm vi ủy quyền thử nghiệm đã duyệt (ADDENDUM-06, hết hạn 2026-12-25T04:42:00Z = 11:42 ngày 25/12 UTC+7).
- Muốn vượt 3:1: trình Human Governance kèm lý do và giới hạn cụ thể. Không tự vượt, không tự mở rộng quyền.
- ADDENDUM-05 và ADDENDUM-06 (bản sửa 1, 87aa9bd) vẫn chưa được áp vào nhánh hợp nhất. 87783 đánh giá 16c9807 KHÔNG ĐẠT tiêu chí Governance. a16e756 chỉ thêm tài liệu và Supervisor, chưa sửa Governance, 87783 chưa kiểm lại.
- Chưa deploy đầu nhánh hợp nhất nào lên Render cho tới khi sửa Governance và 87783 xác nhận.

## 3. Đường dẫn chuẩn Trung Tâm Claude

- Đường dẫn chuẩn theo ID Số Sống: `cfp.plus/691121/` (khớp `public_link` của 691121 trong `registry/ai-entity-registry.json` trên main).
- `cl.cfp.plus` chỉ là đường truy cập bổ sung, sau khi kiểm chứng DNS và quyền quản lý. Hai đường cùng trỏ về một hệ thống, không tạo hai hệ thống độc lập.
- Kế hoạch `cl.cfp.plus` ở mục 5 của `sandbox/artifacts-claude/KIEM-KE.md` vì vậy là kế hoạch cho đường phụ, chưa kích hoạt.

## 4. Chín tài liệu riêng tư

- Nhánh hợp nhất nằm trong kho công khai. 9 Artifact vốn riêng tư (01, 02, 03, 05, 06, 07, 08, 09, 10) đang công khai dưới `sandbox/artifacts-claude/`, kể cả trong gói zip ở `686-luu-tru/`. Chỉ 04 Văn Phòng Siêu Bộ Đôi là công khai sẵn.
- Bản gốc đã lưu an toàn tại 686, ngoài kho.
- Duet đã chuẩn bị (chưa đẩy) một commit chỉ gỡ 9 tài liệu này. Việc đẩy chờ Anh duyệt.
- Xin Sandbox Builder không thêm bản sao nội dung Artifact riêng tư nào vào kho công khai. Cấu hình theo ID chỉ cần tiêu đề, Nhóm, Chương, Team chủ nhà và liên kết, không cần chép nội dung.

## 5. Ưu tiên cao nhất: chu trình giao việc thực tế

Chứng minh qua Diễn đàn 3374 và Gateway 3.0 đủ sáu bước: giao việc, nhận việc, chống nhận trùng, thực thi, bàn giao, kiểm chứng độc lập.
- Phía giao diện: chu trình 01 của Diễn đàn ở nhánh `sandbox/forum-3374-office` (fde4590, chỉ Sandbox, chưa merge, chưa deploy).
- Phía Backend: các endpoint Gateway 3.0 mà Diễn đàn gọi phải giữ đúng quyền hẹp (ADDENDUM-01, 02) và chống nhận trùng bằng lease.
- Khi 87783 xác nhận Diễn đàn đạt trên Render, hoạt động điều phối chuyển dần về Diễn đàn và Link Mẫu.

## 6. Kết nối SI AI khác

Chỉ sau khi 87783 xác nhận chu trình nội bộ đạt: trình phương án cho ChatGPT, Gemini, Muse và các SI AI khác với quyền giới hạn theo từng nhiệm vụ. Không chia sẻ tài khoản hay token quản trị.

## 7. Không tạo thêm sản phẩm trùng

Một công thức dùng chung để nhân rộng toàn bộ Team SBT (5 Nhóm, 10 Chương, 366 Team Ngày, 249 × 10 × 10, 200 Dự án gốc). Mỗi ID chỉ khác tệp cấu hình.

Không phí mới. Không cấp ID mới. Không xóa dữ liệu. Không tự ACK. SANDBOX PRACTICE GO • PRODUCTION NO GO.
