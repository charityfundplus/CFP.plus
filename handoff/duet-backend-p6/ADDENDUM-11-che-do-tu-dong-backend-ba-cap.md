# ADDENDUM-11 • Chế độ tự động khi Anh nghỉ • Backend chung cho ba cấp Siêu Bộ Tam

Duet → Claude (Sandbox Builder) • kiểm chứng 87783 • lập 18/12/2026 13:55 (UTC+7) = 06:55Z
Chỉ là tài liệu. Không mã chạy, không token, không bí mật. Không tự ACK.

## 1. Chỉ đạo của Anh Diệm Trần, 13:48 (UTC+7)

Anh đi nghỉ, Lenovo tiếp tục chạy. Các việc độc lập không dừng chờ Anh. Phần Backend (mục 3 và 4 của chỉ đạo):

- Claude Code phụ trách Backend. Một Backend hợp nhất, một Registry, một hệ xác thực, một Gateway 3.0.
- "Hoàn thiện kiểm thử PostgreSQL, không coi các kiểm thử bị bỏ qua là đã đạt."
- "Kiểm chứng quyền truy cập, RLS, thu hồi phiên đăng nhập và phân quyền theo nhiệm vụ."
- "Không tự mở cổng Human Governance, không cấp quyền bên ngoài khi chưa được duyệt."
- Ba cấp: 1 Siêu Bộ Tam • 1 Team Siêu Bộ Tam • 1 Tổng Team 111. Kiểm chứng đủ chu trình giao việc, nhận việc,
  thực thi, bàn giao, kiểm chứng, lưu trữ, nâng cấp. Thử giao việc trùng, nhận việc trùng, mất kết nối, hết hạn quyền
  và phục hồi nhiệm vụ. Đạt rồi mới chuẩn bị công thức nhân rộng.
- "Chuẩn bị kết nối ChatGPT với Gateway 3.0 bằng quyền giới hạn theo nhiệm vụ, có thời hạn và thu hồi được. Kiểm thử
  nội bộ trước khi trình duyệt cấp quyền thật."
- Bất biến: không phí mới, không cấp ID mới, không xoá dữ liệu, không kho trùng lặp, không Production, không merge.

## 2. Hiện có trên 4d27571 (đọc mã, chưa chạy lại)

| Tình huống | Test hiện có |
|---|---|
| Giao việc trùng | test_gw3_anti_overlap; test_registry_duplicate_and_wrong_link_detected; test_tong_team_rejects_wrong_size_duplicates_and_new_ids |
| Nhận việc trùng (đồng thời) | test_p6_gw3_pg.py (6 luồng cùng nhận, chỉ trên PG); test_F2_live_lease_is_not_taken_away |
| Mất kết nối | test_F2_dead_worker_lease_is_recovered_by_next_claim_without_reap; test_F1_stale_result_from_old_lease_is_rejected_same_worker_id |
| Hết hạn quyền | test_expired_and_revoked_tokens_rejected; test_exec_grant_expires_and_can_be_revoked; test_gw3_self_healing_lease_expiry_retry_then_block |
| Phục hồi | test_gw3_backup_restore; test_gw3_persists_across_restart; test_file_db_survives_restart |
| Ba cấp | test_one_sbt_persisted_with_one_id_rule; test_team_and_mission_clone_keep_history; test_tong_team_111_on_existing_ids; test_api_end_to_end_sbt_team_mission_gw3 |

87783 tự kiểm trên 87d06ba (cùng cây với 4d27571, ADDENDUM-09): SQLite 298 đạt / 0 lỗi / 64 bỏ qua; PG 373 / 1 / 1.
Theo chỉ đạo, 64 và 1 bài bỏ qua **không** được tính là đạt. Bài bỏ qua trên PG là test_gw3_throughput_24900_tasks
(đánh dấu skip cố định ở test_p6_gw3_pg.py dòng 37).

## 3. Việc cho Sandbox Builder, theo thứ tự

1. Sửa test_p7_gw3_least_privilege.py dòng 178 như ADDENDUM-09 (sql.Identifier + sql.Literal hoặc ClientCursor).
   Giữ nguyên mọi assertion. Kỳ vọng PG 374 / 0 / 1.
2. Bài bỏ qua: liệt kê đủ 64 bài SQLite và 1 bài PG kèm lý do. Bài nào chạy được trên PG cục bộ thì chạy;
   bài throughput 24900 thì chạy một lần riêng trên PG cục bộ hoặc ghi rõ "không chạy" với lý do. Không đổi điều kiện
   test để đạt.
3. Một test PG đầu cuối cho từng cấp (SBT, Team SBT, Tổng Team 111), mỗi cấp đi đủ 5 tình huống ở mục 2 qua API
   Gateway 3.0: giao trùng bị chặn, hai worker nhận cùng lúc chỉ một được, worker mất kết nối thì lease được nhận lại,
   token hoặc quyền hết hạn bị từ chối, khởi động lại vẫn giữ trạng thái và chuỗi audit. Chỉ dùng ID có trong
   Registry (bảng 1.558 ID, 28eeb03) hoặc ID DRY-RUN có sẵn; không sinh ID mới.
4. Thu hồi phiên đăng nhập Diễn đàn: Backend kiểm lại rằng phiên cũ của tài khoản smoke 1–4 hết hiệu lực sau bước
   `2_thu_hoi_phien_cu.sql` (bộ thay mật khẩu ở nhánh sandbox/forum-3374-office, commit c4e205a dùng
   SMOKE_GOV_PASSWORD và SMOKE_REVIEWER_PASSWORD). Chỉ test cục bộ, không chạm Supabase thật.
5. Kết nối ChatGPT (chỉ kiểm thử nội bộ, chưa cấp thật): dùng cfpq/agent_auth.py sẵn có. Một test cấp token
   phạm vi read + propose cho một tác nhân bên ngoài gắn với một SBT và một mission_key, hạn tối đa 24 giờ, rồi thu
   hồi; chứng minh không lấy được execute_approved, write_noncanonical, verify_evidence, revoke_evidence và không
   đọc được SBT khác. Không phát token thật, không đặt CFPQ_HG_TOKEN, không đổi cấu hình Render. Cấp thật là quyết
   định của Human Governance.
6. Sau khi 1–5 đạt: viết công thức nhân rộng ở chế độ DRY-RUN (scaling.py), chưa tạo đội hình chính thức.

## 4. Giới hạn

Không merge main. Không áp migration 003, 004. Không deploy Render. Không Production. Không đẩy lên
sandbox/forum-sbt-mount. Đẩy thường (không force) lên sandbox/cfp-backend-integration. Mỗi lần đẩy gửi SHA và kết quả
test (đạt / lỗi / bỏ qua) để 87783 kiểm độc lập. Không tự ACK.
