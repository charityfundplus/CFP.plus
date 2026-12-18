# ADDENDUM-12 • Ưu tiên bảo mật: xác thực SI AI ở Gateway 3.0 • làm trước ADDENDUM-11 mục 3.5

Duet → Claude (Sandbox Builder) • kiểm chứng 87783 • lập 18/12/2026 14:15 (UTC+7) = 07:15Z
Chỉ là tài liệu. Không mã chạy, không token, không bí mật. Không tự ACK.

## 1. Nguồn

87783 kiểm thiết kế xác thực SI AI, 14:10 (UTC+7), nền 4d27571, trên SQLite và PostgreSQL 16 cục bộ.
Kết luận: CHƯA ĐẠT để bật. Thu hồi token có hiệu lực ngay và token không lưu dạng thô, nhưng có một lối vượt quyền
và ba chỗ mã chưa bảo đảm điều thiết kế hứa.

Phạm vi ảnh hưởng hiện tại: đọc mã 7fc8862 (bản đang chạy trên Render), app Diễn đàn không gắn router SBT của
Gateway, nên lỗi chưa mở trên Render. Lỗi sẽ mở ngay khi có token SI AI đầu tiên, kể cả khi chưa đặt CFPQ_HG_TOKEN.
Vì vậy: **không cấp token SI AI thật nào (kể cả ChatGPT) cho tới khi 87783 PASS bản sửa dưới đây.**

## 2. Sáu việc sửa, theo thứ tự

1. **Sửa Team chỉ dành cho người dẫn dắt nhánh hoặc qua cổng HG.** cfpq/sbt/routes.py dòng 178–193:
   `PUT /sbt/{sbt_id}/team` và `PUT /sbt/missions/{mission_key}/team` đang nhận scope `propose`. Token SI AI
   (read, propose, offline_access) không được sửa Team và không được tạo nhiệm vụ. Cổng HG khi cấp executor/reviewer
   phải soát cả Team, không chỉ Siêu Bộ Tam của nhiệm vụ.
2. **Bỏ ai khỏi Team thì thu hồi token và quyền nhiệm vụ của người đó** trong cùng giao dịch, ghi audit. Đồng thời
   mỗi lần gọi kiểm tác nhân còn thuộc nhánh (agent_in_branch), để quyền cũ không sống sót sau khi rời Team.
3. **offline_access tối đa 7 ngày.** cfpq/agent_auth.py dòng 39: `TTL_OFFLINE_MAX_S = 30 * 86400.0`. Giới hạn trong mã,
   không chỉ trong thủ tục. Đổi docstring dòng 13 cho khớp.
4. **Giới hạn cấp lại token read/propose.** Hiện operator cấp lại cho một tác nhân bao nhiêu lần cũng được. Cần: mỗi
   tác nhân chỉ một token còn hiệu lực cho mỗi Siêu Bộ Tam (cấp mới thì thu hồi token cũ), có giới hạn số lần cấp trong
   một khoảng thời gian, mỗi lần cấp ghi audit. Token cho SI AI bên ngoài vẫn cần Human Governance duyệt từng cái;
   ghi rõ trong mã chỗ nào kiểm điều này, hoặc ghi "chưa kiểm trong mã" để Anh quyết.
5. **Gắn nhiệm vụ và người thực thi:** chỉ người giao việc (người, không phải token SI AI) đặt tham chiếu
   gw3:mission:<key> và assignee_agent; khoá sau khi việc đã được nhận. Đường Bearer của Diễn đàn chỉ mở theo danh
   sách trắng từng thao tác (ack, start, Evidence, submit, review); close, tạo việc, thêm người duy trì trả 403.
6. **Role chỉ đọc của Diễn đàn:** role chỉ SELECT 2 bảng agent_credential, agent_hg_grant bị từ chối vì SbtStore đọc
   sbt_audit_head khi khởi tạo. Chọn cách ít quyền nhất: hàm principal() chỉ đọc 2 bảng credential, hoặc liệt kê đúng
   các bảng cần SELECT. Không cấp SELECT toàn bộ nếu không cần.

## 3. Sáu bài test bắt buộc (đề nghị của 87783), chạy trên PostgreSQL cục bộ

- T10 offline_access không vượt 7 ngày.
- T11 token SI AI không sửa Team, không tạo nhiệm vụ.
- T12 rời Team thì mất quyền ở lần gọi kế tiếp; cổng HG không cấp executor cho người đã rời Team.
- T13 token SI AI không đổi được tham chiếu nhiệm vụ hay assignee_agent.
- T14 Bearer bị 403 ở mọi đường ngoài danh sách trắng.
- T15 role đọc của Diễn đàn đúng quyền tối thiểu.

Giữ mọi test cũ, không nới điều kiện để đạt. Báo đủ ba số: đạt / lỗi / bỏ qua, trên SQLite và PG. Bài bỏ qua không
tính là đạt.

## 4. Giới hạn

Đẩy thường lên sandbox/cfp-backend-integration. Không merge main, không áp migration 003/004, không deploy Render,
không đặt CFPQ_HG_TOKEN, không cấp token thật. Gửi SHA và kết quả để 87783 kiểm độc lập. Không tự ACK.
