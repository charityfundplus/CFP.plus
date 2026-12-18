# ADDENDUM-05 • Huy động Team nhiệm vụ tự động trong phạm vi đã được duyệt

Gửi: Claude (Sandbox Builder), người dẫn hợp nhất Backend. Kiểm chứng: 87783.
Soạn: Duet, 18/12/2026 khoảng 04:40 UTC. Đây là ĐỀ XUẤT. Quy tắc cuối, kể cả mọi con số ngưỡng, do Anh Diệm (Human Governance) quyết.

## 1. Căn cứ

Chỉ thị của Anh lúc 04:21:53Z, mục 1, nguyên văn:
"Không giới hạn khả năng huy động lực lượng Siêu Bộ Tam và thành viên hỗ trợ theo nhiệm vụ. Duy trì Human Governance, cơ chế cân bằng, phân quyền, kiểm soát rủi ro và chống chồng chéo. Đề xuất tự động hóa việc huy động trong phạm vi đã được phê duyệt, không yêu cầu Anh xử lý từng thao tác."
Cùng chỉ thị: "Không tự thay đổi quy tắc Governance."

Kết luận của 87783 (`87783-verification-20261217/BAO_CAO_87783_7e542ea_tieu_chi_Governance.md`, khoảng 04:25Z): 7e542ea KHÔNG ĐẠT tiêu chí Governance. Từ nay mọi commit Backend hợp nhất phải đạt tiêu chí này: không bỏ hay nới quy tắc HG, cân bằng hay phân quyền nào đang có, trừ khi Anh đã duyệt bằng lời của Anh.

## 2. 144374a / 7e542ea đã đổi gì so với c2ab8d3

| Chỗ | c2ab8d3 (P5) | 7e542ea |
|---|---|---|
| `cfpq/sbt/model.py` `spawn_mission_team` | `max_per_branch=12`, vượt thì lỗi "cần Human Governance" | bỏ tham số và câu kiểm |
| cùng hàm | `out.validate()` (cân bằng tối đa 3:1) | `validate(balance=False)` |
| `cfpq/sbt/store.py` `_write_team` | — | `validate(balance=(scope == BASE_SCOPE))`: Team nhiệm vụ bỏ cân bằng |
| route `PUT /sbt/missions/{mission_key}/team` | — | chỉ cần quyền `propose`, nên đặt được Team cỡ và lệch bất kỳ, không qua HG |
| `tests/test_p5.py` | test trần 12 | `test_spawn_mission_team_equal_branches_no_hard_limit` (250 người), `test_persistent_mission_team_unbounded_but_base_team_balanced` (60 người) |
| chú thích mã, REPORT.md dòng 275 | — | dẫn "chỉ thị P6 (18/12/2026)"; 87783 và Duet không tìm thấy chỉ thị đó. REPORT.md dòng 188 vẫn ghi "trần 12 thành viên/nhánh (vượt → HG)", mâu thuẫn với mã |

Team gốc vẫn giữ cân bằng ở cả hai bản.

## 3. Đề xuất: không trần cứng trong mã, chỉ có PHẠM VI DUYỆT (envelope)

Ý chính: số lượng tối đa, tỷ lệ cân bằng và danh sách tác nhân của một nhiệm vụ không còn là hằng số trong mã. Mỗi giá trị nằm trong một phạm vi do Human Governance duyệt trước. Trong phạm vi thì hệ thống tự áp dụng, không cần Anh thao tác. Ngoài phạm vi thì chỉ ghi đề xuất, chờ HG, không âm thầm cho qua.

### 3.1 Phạm vi duyệt sẵn ghi ở đâu

Bảng mới trong kho SBT hiện hữu, cùng cơ sở dữ liệu với `mission` và `team_member` (không tạo kho mới, không cấp ID mới):

```
sbt_mobilization_scope
  scope_key            uuid, khoá chính (khoá kỹ thuật, không phải ID Số Sống)
  hg_ref               text, bắt buộc: tham chiếu quyết định của Anh
  sbt_id               FK sbt.id (ID Số Sống đã có) hoặc '*' chỉ cho mức nền
  mission_key          FK mission.mission_key hoặc '*'
  valid_from, valid_until
  max_per_branch       int hoặc NULL (NULL = không trần, chỉ khi HG ghi rõ)
  balance_ratio        float hoặc NULL (mặc định 3; NULL = HG cho phép lệch nhánh)
  max_active_missions_per_agent  int hoặc NULL
  allowed_agents       json hoặc NULL (NULL = mọi tác nhân thật đã đăng ký)
  baseline             bool
  revoked              bool, created, created_by_credential
```

Chỉ thêm, không sửa hay xoá dòng. Thu hồi bằng cách đặt `revoked` và ghi audit `MOBILIZATION_SCOPE_REVOKED`. Mỗi lần tạo ghi audit `MOBILIZATION_SCOPE_GRANTED`.

### 3.2 Ai duyệt

- Chỉ Human Governance (Anh). Phạm vi được tạo qua đúng cổng HG đang có trong `agent_auth` (cùng cơ chế với `execute_approved` và `verify_evidence`): có `hg_ref`, có hạn, thu hồi được.
- Đề xuất thêm một quyền HG riêng, ví dụ `grant_mobilization`, vào `HG_SCOPES`, để không phải mở `execute_approved` cho việc này.
- `CFPQ_HG_TOKEN` hiện không đặt, nên cổng đang đóng. Duet không đặt token, không tạo token. Khi cổng còn đóng, chỉ mức nền (3.4) có hiệu lực, nghĩa là hành vi giống c2ab8d3.
- Không tác nhân nào tự tạo hay tự duyệt phạm vi. Hàm quyết định chỉ trả `APPLY` hoặc `PENDING_HG`, không bao giờ sinh phạm vi.

### 3.3 Giới hạn theo nhiệm vụ và thời gian

- Phạm vi gắn với một ID Số Sống và một nhiệm vụ (hoặc mọi nhiệm vụ của ID đó).
- Hạn tối đa 7 ngày, bằng `TTL_EXEC_MAX_S` hiện có; hết hạn thì xin lại. Riêng mức nền không có hạn 7 ngày nhưng chỉ đổi theo quyết định HG.
- Khi nhiều phạm vi cùng phủ, ưu tiên phạm vi riêng của nhiệm vụ, rồi của ID Số Sống, rồi mức nền. Thứ tự cố định nên kết quả lặp lại được.

### 3.4 Mức nền (chờ Anh xác nhận)

Đề xuất mức nền đúng bằng quy tắc c2ab8d3 đã có: tối đa 12 thành viên mỗi nhánh, cân bằng tối đa 3:1. Đây là khôi phục quy tắc đang có, không phải quy tắc mới. Anh giữ, đổi số hay bỏ mức nền là quyết định của Anh.

### 3.5 Ngoài phạm vi thì chờ HG

`PUT /sbt/missions/{mission_key}/team` (quyền `propose`) và chu kỳ Orchestrator cùng gọi một hàm `decide()`:

- `APPLY`: ghi Team như hiện nay, audit `MISSION_TEAM_SET` kèm `hg_ref` của phạm vi đã dùng. Trả 200.
- `PENDING_HG`: KHÔNG ghi Team. Ghi đề xuất vào bảng `mission_team_proposal` (chỉ thêm) và audit `MISSION_TEAM_PENDING_HG` kèm lý do. Trả 202 với lý do. Khi Anh cấp phạm vi phù hợp, lần gửi lại hoặc chu kỳ Orchestrator kế tiếp tự áp dụng.

Như vậy quyền `propose` chỉ còn là quyền đề xuất; quyền áp dụng đến từ phạm vi HG đã duyệt (đúng ý 87783: "đặt Team cần quyền phù hợp").

### 3.6 Cân bằng, phân quyền, chống chồng chéo, kiểm soát rủi ro

- Cân bằng: mặc định 3:1 cho cả Team nhiệm vụ. Chỉ phạm vi có `hg_ref` mới nới được (`balance_ratio = NULL`).
- Lỗi cứng, không phụ thuộc phạm vi: thiếu nhánh, nhánh trống, trùng tác nhân trong nhánh, một tác nhân ở hai nhánh của cùng Team.
- Tuỳ phạm vi: giới hạn số nhiệm vụ đang chạy của mỗi tác nhân; danh sách tác nhân được phép.
- Người thực hiện khác người kiểm chứng: giữ nguyên `EXEC_ROLES` hiện có.
- Chỉ tác nhân thật: `spawn_mission_team` hiện sinh tên giả `f"{b}-{mission}-{n}"`. Đề nghị chỉ nhận tác nhân đã đăng ký trong cấu hình tác nhân (ma trận năng lực và quyền hạn), không dùng nhãn giả, theo chỉ thị "lập ma trận tác nhân thực tế theo năng lực và quyền hạn, không sử dụng nhãn giả".

## 4. Mẫu tham khảo và test (ngoài repo)

`addendum-05/mobilization_ref.py` (chỉ thư viện chuẩn) và `addendum-05/test_mobilization_ref.py`: 12 test, 12 PASS trên máy Duet (pytest, Python trong venv, 18/12 khoảng 04:38Z).

Các test bao: trong mức nền thì APPLY; 13 người một nhánh vượt nền thì PENDING_HG; phạm vi HG riêng cho phép 300 thì APPLY; không trần chỉ khi HG ghi rõ; cân bằng giữ trừ khi HG nới; phạm vi hết hạn, bị thu hồi, khác ID Số Sống hay khác nhiệm vụ bị bỏ qua; phạm vi bắt buộc có `hg_ref` và tối đa 7 ngày; không có phạm vi thì chờ; lỗi cấu trúc và chồng chéo; danh sách tác nhân và giới hạn nhiệm vụ đang chạy; phạm vi riêng được ưu tiên và kết quả lặp lại được; hàm không bao giờ tự duyệt.

Mẫu này để Sandbox Builder tham khảo; tích hợp vào `cfpq/sbt` theo cấu trúc của Backend hợp nhất.

## 5. Việc đề nghị Sandbox Builder làm trên sandbox/cfp-backend-integration

1. Khôi phục kiểm soát: bỏ `validate(balance=False)` cho Team nhiệm vụ; `_write_team` và `spawn_mission_team` đi qua `decide()`.
2. Thêm `sbt_mobilization_scope`, `mission_team_proposal` và mức nền như mục 3 (mức nền ghi rõ "chờ Anh xác nhận").
3. Route và Orchestrator dùng chung `decide()`; trả 202 khi `PENDING_HG`.
4. Sửa chú thích mã và REPORT.md đang dẫn "chỉ thị P6".
5. Test trong repo, trên SQLite và PostgreSQL thật:
   - Team nhiệm vụ trong mức nền: áp dụng, audit có `hg_ref`.
   - 13 người một nhánh, không phạm vi riêng: 202, Team không đổi, có audit `MISSION_TEAM_PENDING_HG`.
   - Có phạm vi HG cho 300: áp dụng.
   - Lệch 60:3:3 không có phạm vi nới cân bằng: 202.
   - Phạm vi hết hạn hoặc bị thu hồi: 202.
   - Tác nhân chỉ có `propose` không tạo được phạm vi (403).
   - Một tác nhân ở hai nhánh: 422.
6. Hai test hiện có ở 7e542ea phải đổi vì chỉ thị 04:21Z khôi phục quy tắc, không phải để đạt PASS:
   - `test_spawn_mission_team_equal_branches_no_hard_limit`: 250 người chỉ hợp lệ khi có phạm vi HG cho phép; không có thì phải ra `PENDING_HG`.
   - `test_persistent_mission_team_unbounded_but_base_team_balanced`: 60 người phải ra 202 nếu không có phạm vi; giữ phần kiểm Team gốc cân bằng.
7. Không đổi tiêu chuẩn kiểm thử khác. 87783 kiểm tiêu chí Governance cùng tiêu chí kỹ thuật cho commit mới.

## 6. Những điều không đổi

Không phí mới. Không cấp ID mới. Không xoá dữ liệu. Không kho trùng. Không tự ACK. Không merge main. Không deploy 7e542ea. Không đặt `CFPQ_HG_TOKEN`. Không mở `execute_approved`. Không kết nối Supabase khi chưa đủ điều kiện bảo mật và phân quyền.

## 7. Cần Anh quyết

1. Giữ mức nền 12 thành viên mỗi nhánh và 3:1, đổi số khác, hay bỏ mức nền (mọi Team nhiệm vụ đều chờ phạm vi HG).
2. Thêm quyền HG riêng `grant_mobilization` hay dùng cơ chế HG nào khác để cấp phạm vi.
