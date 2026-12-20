# P3 • Kế thừa P2 5176d0a • SANDBOX PRACTICE GO • PRODUCTION NO GO

Nền: nhánh `sandbox/6789-quant-lab-p0` @ 5176d0a (P2, 131/131). Không viết lại Gateway 3.0, không xoá test P2.
Bản này chưa merge, chưa deploy, chưa chạy trên Windows, chưa áp migration 003/004.

| Hạng mục | Nội dung | Tệp |
| --- | --- | --- |
| Backend Siêu Bộ Tam | Lưu bền (SQLite/Postgres): danh mục ID hiện hữu, 1 ID = 1 SBT = 1 Team chủ nhà = 1 Link Mẫu = 1 Website (ràng buộc UNIQUE trong DB), Team trong Team, nhân bản Team theo nhiệm vụ (giữ lịch sử), quyết định 3/3 nhánh → chờ Human Governance, đội hình Tổng Team 111 / 366 / 200 / 249×10×10 (DRY-RUN mặc định), chuỗi kiểm toán SHA256 | `cfpq/sbt/catalog.py`, `store.py`, `routes.py` |
| Xác thực riêng từng tác nhân | Mặc định `read` + `propose`; `offline_access` chỉ khi có lý do; `execute_approved`, `write_noncanonical` chỉ qua cổng Human Governance riêng (`CFPQ_HG_TOKEN` tách khỏi token vận hành); chỉ lưu SHA256 của token; thu hồi không xoá | `cfpq/agent_auth.py`, `cfpq/api.py` |
| Mặc định từ chối token chung | `create_app(...)` mặc định `legacy_shared_token=False`: Gateway 3.0 và Backend SBT từ chối mọi thao tác ghi bằng token chung (503, fail-closed). Có `sbt_db` thì bật xác thực riêng từng tác nhân (token chung chỉ được tạo SBT / cấp token với vai trò operator, còn lại 403). Chế độ tương thích chỉ bật khi truyền rõ `legacy_shared_token=True`, chỉ dùng trong kiểm thử cô lập | `cfpq/api.py`, `cfpq/sbt/routes.py` |
| Sửa lỗ hổng 87783 | Gateway 3.0 từ chối ID không có trong danh mục (đăng ký tác nhân, giao việc); khoá danh tính tác nhân sau đăng ký; người kiểm phải đúng tác nhân giữ token | `cfpq/gw3/core.py`, `cfpq/api.py` |
| Website / Link Mẫu | Trang chỉ đọc `GET /sbt/{ID}/page`, xuất tĩnh `{ID}/index.html` không ghi đè | `cfpq/sbt/page.py` |
| Giao việc • nhận việc • kiểm chứng • báo cáo tự động | `GET /sbt/{ID}/board` (bảng HTML chỉ đọc theo trạng thái Gateway 3.0) và `GET /sbt/{ID}/report` (JSON). Giao/nhận/kiểm chứng đi qua API sẵn có với token riêng; không thêm kho giao việc mới | `cfpq/sbt/board.py`, `cfpq/gw3/core.py` (`list_tasks` chỉ đọc) |
| Dựng thực tế 368 | `scripts/build_sbt_368_sandbox.py`: SBT 368 + Team SBT (3 nhánh, mỗi nhánh 2 hỗ trợ) + nhân bản nhiệm vụ + quyết định 3/3 + Tổng Team 111 (368 + 110 ID hiện hữu có trang, DRY-RUN) + khung 366 / 200 / 249×10×10 + 1 việc giao qua Gateway 3.0. Không cấp execute_approved (cổng HG đóng), token không ghi ra đĩa | `scripts/` |
| Máy SBT Windows | Biến môi trường P3, khoá thêm SQLAlchemy | `deploy/windows/` |

Kiểm thử: 194 test (131 P2 + 63 P3), 0 lỗi, 0 bỏ qua, SQLite và Postgres 16 cục bộ (bản P3c).

Thay đổi test P2 (Human Governance đồng ý 17/12/2026, đúng một dòng): `tests/test_sbt_gw3.py` dòng 279
`create_app("tok")` → `create_app("tok", legacy_shared_token=True)`, để kiểm tra tương thích đường token cũ trong môi trường
cô lập. Mọi khẳng định của test giữ nguyên. Năm tệp test P2 còn lại không đổi.

Test mới chặn vượt quyền (`tests/test_p3_default_deny.py`, mã lỗi so khớp chính xác): token chung bị từ chối khi không bật
tương thích; tác nhân chỉ `read` không đề xuất được; tác nhân `propose` không chạy việc, không lập đội hình chính thức; tác
nhân không tự cấp quyền HG, không tự cấp token; không thao tác hộ SBT, nhánh hay tác nhân khác; không cấp token cho người
không thuộc nhánh.

ID 368: danh mục ghi nguồn PR #261 (bac74d2, chưa merge), `AGENTS.md` và `docs/CFP-SBT-CONTENT.md`: "368 • Dot: điều phối
chung", "Team chủ nhà: 368 • Dot". Registry gốc trên main chưa có mục và chưa có trang `/368/`. Dùng 368 trong Sandbox theo
đồng ý của Human Governance; trước khi nhân rộng chính thức cần bổ sung 368 vào Registry.

5 Nhóm (theo trang `/0123456789/`): V • 0 • 135 • 246 • 789. Nhóm V là Public Gateway (trang chủ), không xếp ID theo chữ số
đầu; các đội hình đếm phủ 4 nhóm số và 10 Chương.
Cập nhật 20/12/2026: theo Human Governance 22:24Z mục 2, 5 Nhóm là D & V • 000 • 135 • 246 • 789 (D & V → `/0/`, 000 → `/000/`);
bảng 368 và `report_368.json` đã đổi theo, dòng trên là ghi chép P3 cũ.

Giới hạn còn lại: Chuỗi kiểm toán chưa có điểm neo ngoài. Chương theo chữ số đầu của P2 lệch với 3680 thuộc Chương 0
(PR #261), backend giữ trường `chapter` riêng chờ Human Governance chốt. Nhận việc thực tế cần Human Governance cấp
`execute_approved` cho từng tác nhân thực thi và người kiểm.

## P3b • Quyết định Human Governance 17/12 22:30Z

- `execute_approved` theo ma trận: mỗi lần cấp phải có vai trò (`executor` hoặc `reviewer`), đúng một `mission_key` đã có,
  thời hạn mặc định 24 giờ, tối đa 7 ngày, không vượt hạn token. Người thực hiện thuộc đúng Siêu Bộ Tam của nhiệm vụ và
  chỉ nhận việc gắn nhiệm vụ đó; người kiểm thuộc Siêu Bộ Tam khác, chỉ kiểm việc của nhiệm vụ đó, không chạy việc.
  Một tác nhân không giữ hai vai trò trên cùng nhiệm vụ. Thu hồi: `POST /auth/hg-grants/{grant_id}/revoke` (X-HG-Token).
  Quyền HG chỉ tính từ bản cấp còn hạn, chưa thu hồi; không còn ghi vào phạm vi gốc của token.
- Bàn giao: `GET /sbt/{ID}/handoff` (chỉ đọc) liệt kê việc đã kiểm chứng độc lập, SHA256 kết quả, người kiểm,
  `handoff_sha256` = SHA256 JSON chuẩn của các trường sbt_id, host_team, link_mau, items, audit_ok, audit_head.
  `acknowledged` luôn là false: 87783 đối chiếu, Human Governance quyết định.
- Kiểm thử trọn vòng: giao (nhiệm vụ) → nhận và thực thi (executor) → chặn tự kiểm, chặn kiểm ngoài nhiệm vụ →
  kiểm chứng độc lập (reviewer, SBT khác) → bàn giao có SHA256 → báo cáo tự động và bảng.
- Không đổi dòng test P2 nào thêm; các test P3 cũ được siết theo quy tắc mới, không nới điều kiện nào.
- Chưa cấp quyền thật, chưa có Production. Ma trận theo tác nhân thực tế là đề xuất chờ anh duyệt.

## P3c • Chỉ thị 22:54Z (Website không phụ thuộc Google Cloud)

- `scripts/export_link_mau_sandbox.py`: xuất trang Website và Link Mẫu tĩnh cho mọi ID đã có trang trong kho, cộng 368,
  qua `/sbt/{ID}/page` sẵn có. Chỉ HTML tĩnh, noindex, không form, không token; đặt được lên hạ tầng miễn phí sẵn có
  sau khi được duyệt. Không triển khai, không đổi DNS, không cấp ID mới.
