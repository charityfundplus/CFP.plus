# ADDENDUM-06 • Phạm vi ủy quyền thử nghiệm 7 ngày thay cho trần 12 thành viên

Gửi: Claude (Sandbox Builder). Kiểm chứng: 87783. Soạn: Duet, 18/12/2026 khoảng 05:00 UTC. **Bản sửa 1** (khoảng 05:05 UTC, tức 12:05 UTC+7) theo kiểm chứng của 87783: một mốc hết hạn duy nhất, và ghi rõ không có đường tự duyệt khi không có token.
Thay phần "mức nền" và câu hỏi số 1 ở mục 7 của ADDENDUM-05. Các phần còn lại của ADDENDUM-05 giữ nguyên.

## 1. Quyết định Human Governance (nguyên văn, 18/12/2026 04:42:49Z, "P0 • CHỦ ĐỘNG THỰC THI • GIẢM TẢI HUMAN GOVERNANCE")

- Mục 2: "Không giới hạn kiến trúc ở 12 thành viên mỗi nhánh. Điều phối số lượng theo nhiệm vụ, năng lực thực tế và khả năng kiểm soát."
- Mục 3: "Ba nhánh 6789 ⚛ • 6788 🤖 • 6776 ⚙ có vị thế ngang nhau, luôn sẵn sàng nhân bản theo nhiệm vụ."
- Mục 8: "Chỉ trình Human Governance những quyết định vượt quyền, phát sinh chi phí, thay đổi bảo mật hoặc Production."
- Mục 9: "Phạm vi ủy quyền thử nghiệm tối đa 7 ngày, có nhật ký, khả năng thu hồi và kiểm chứng độc lập."

Đây là quyết định của Anh, không phải tự đổi Governance. Chỉ thị 04:21Z vẫn giữ cân bằng, phân quyền, chống chồng chéo; quyết định 04:42Z không bỏ các điều đó. Vì vậy: bỏ trần 12, giữ cân bằng 3:1, chỉ tác nhân thật.

## 2. Phạm vi ủy quyền thử nghiệm (một phạm vi duy nhất)

| Trường | Giá trị |
|---|---|
| hg_ref | `HG 2026-12-18T04:42:49Z • P0 Chủ động thực thi • mục 2 và 9` |
| Phạm vi | Sandbox. Mọi ID Số Sống đã có, mọi nhiệm vụ (`sbt_id="*"`, `mission="*"`). Không cấp ID mới |
| Hiệu lực | từ **2026-12-18T04:42:49Z** (11:42:49 ngày 18/12, UTC+7) đến trước **2026-12-25T04:42:00Z** (11:42:00 ngày 25/12, UTC+7). Một mốc hết hạn duy nhất, không quá 7 ngày, không gia hạn tự động |
| max_per_branch | không trần |
| balance_ratio | 3 (nhánh lớn nhất không quá 3 lần nhánh nhỏ nhất) |
| Tác nhân | chỉ tác nhân thật đã đăng ký trong ma trận tác nhân; không nhãn giả |
| Không có | mức nền 12 thành viên. Hết hạn hoặc bị thu hồi thì mọi thay đổi Team nhiệm vụ quay lại chờ HG |

### Ghi ở đâu
- Phạm vi ghi trong tệp cấu hình có kiểm soát phiên bản, ví dụ `config/governance/mobilization_scopes.json`, đọc chỉ đọc khi khởi động. Muốn thêm hay gia hạn phải có quyết định mới của Anh và một commit mới mà 87783 kiểm. Như vậy không cần đặt `CFPQ_HG_TOKEN`, không tạo token mới.
- Mốc hết hạn chỉ có một: `2026-12-25T04:42:00Z` = 11:42 ngày 25/12 (UTC+7). Nhật ký `sandbox/artifacts-claude/NHAT-KY-UY-QUYEN.md` (nhánh hợp nhất, 16c9807) đang ghi "đến hết 24/12/2026 (UTC+7)", tức 2026-12-24T17:00Z; Sandbox Builder sửa dòng đó theo mốc này khi áp dụng ADDENDUM-06 để mã, cấu hình và nhật ký khớp nhau.
- Thu hồi ghi trong bảng chỉ thêm `sbt_mobilization_revocation` (scope_id, lúc, người thu hồi, lý do). Đã thu hồi thì không mở lại; muốn mở phải có phạm vi mới.

## 2b. Không có token thì không có đường tự duyệt

Anh đã dặn không đặt `CFPQ_HG_TOKEN` và không mở `execute_approved`. Vì vậy:

- Ngoài phạm vi, hết hạn hoặc bị thu hồi: đề xuất Team chỉ nằm ở `mission_team_proposal` với trạng thái chờ (`PENDING_HG`). Mã **không có** endpoint, hàm hay chu kỳ Orchestrator nào chuyển đề xuất chờ thành Team, thêm phạm vi, gia hạn hay mở lại phạm vi đã thu hồi. Không có tác nhân nào, kể cả chủ vận hành, duyệt được qua API.
- Đường huy động không đọc `CFPQ_HG_TOKEN`. Có hay không có biến này, kết quả như nhau. Nếu sau này có người đặt token, đường này vẫn không mở.
- Human Governance duyệt qua kênh hiện có: tin nhắn của Anh, có mã quyết định (dạng `HG <thời điểm UTC> • <tên chỉ thị> • <mục>`), ghi vào nhật ký. Sau đó một người có quyền ghi kho áp dụng bằng commit sửa `config/governance/mobilization_scopes.json` có trích mã quyết định đó; 87783 kiểm commit trước khi chạy. Không có bước nào khác.
- Thu hồi khẩn chỉ thu hẹp quyền, nên được làm qua API bằng khóa chủ vận hành hiện có (mục 3.4), không qua token HG.

## 3. Việc cần làm trên sandbox/cfp-backend-integration

1. **Thay kiểm tra HG > 12 bằng kiểm tra phạm vi:** `set_mission_team`, `spawn_mission_team` và chu kỳ Orchestrator cùng gọi `decide()` (mẫu ở `addendum-05/mobilization_ref.py`). Không còn hằng số 12.
2. **Khôi phục cân bằng 3:1 cho Team nhiệm vụ:** bỏ `validate(balance=False)`; tỷ lệ lấy từ phạm vi (3). Team gốc giữ nguyên.
3. **Nhật ký mỗi lần huy động:** audit `MISSION_TEAM_SET` ghi `scope_id`, `hg_ref`, số thành viên từng nhánh, người thực hiện. Ngoài phạm vi: không ghi Team, ghi `mission_team_proposal` và audit `MISSION_TEAM_PENDING_HG` kèm lý do, trả 202.
4. **Endpoint thu hồi:** `POST /sbt/mobilization-scopes/{scope_id}/revoke` (lý do bắt buộc). Chỉ chủ vận hành (khóa vận hành hiện có) được gọi; không dùng token HG. Tác nhân chỉ có `propose` nhận 403. Ghi audit `MOBILIZATION_SCOPE_REVOKED`.
5. **Endpoint xem:** `GET /sbt/mobilization-scopes` (quyền `read`): phạm vi, hiệu lực, đã thu hồi chưa, thời gian còn lại.
6. **Hết hạn hoặc thu hồi:** lần đặt Team kế tiếp ra `PENDING_HG`. Team đã đặt trước đó giữ nguyên, không xoá.
7. Sửa chú thích mã và REPORT.md đang dẫn "chỉ thị P6": dẫn quyết định 04:42Z và ADDENDUM-06.

## 4. Test hồi quy đề nghị (SQLite và PostgreSQL thật)

1. Trong phạm vi, 13 và 250 thành viên mỗi nhánh, cân bằng: áp dụng, audit có `scope_id` và `hg_ref`.
2. 251:2:2 và 1:60:1: 202, Team không đổi, có `MISSION_TEAM_PENDING_HG`. 6:2:2 áp dụng, 7:2:2 thì 202.
3. Đồng hồ ở 2026-12-25T04:41:59Z (11:41:59 ngày 25/12 UTC+7): áp dụng; ở 2026-12-25T04:42:00Z (11:42:00 ngày 25/12 UTC+7): 202. Ở 2026-12-24T17:00Z ("hết 24/12" UTC+7): vẫn áp dụng. Trước 2026-12-18T04:42:49Z: 202.
4. Thu hồi bằng chủ vận hành: lần đặt kế tiếp 202; tác nhân chỉ `propose` gọi thu hồi: 403.
5. Một tác nhân ở hai nhánh: 422. Tác nhân không có trong ma trận: 202.
6. Phạm vi dài hơn 7 ngày hoặc thiếu mã quyết định HG trong tệp cấu hình: dịch vụ từ chối khởi động hoặc bỏ qua phạm vi đó, có thông báo.
7. Không có token: không đặt `CFPQ_HG_TOKEN`, gửi Team ngoài phạm vi, hết hạn, bị thu hồi: 202 và Team không đổi. Đặt một giá trị `CFPQ_HG_TOKEN` thử rồi gửi lại: vẫn 202. Liệt kê route của ứng dụng: không có route nào duyệt `mission_team_proposal`, thêm, gia hạn hay mở lại phạm vi.

Hai test ở 7e542ea phải đổi vì cả hai tạo Team lệch hơn 3:1 (251:2:2 và 1:60:1), trái với cân bằng mà chỉ thị 04:21Z giữ:
- `test_spawn_mission_team_equal_branches_no_hard_limit`: giữ ý "không trần" bằng Team 250 mỗi nhánh; Team 251:2:2 phải ra `PENDING_HG`.
- `test_persistent_mission_team_unbounded_but_base_team_balanced`: 60 thành viên mỗi nhánh thì áp dụng; 1:60:1 phải ra 202; giữ phần kiểm Team gốc.

Đổi test vì quy tắc đã được Anh quyết, không phải để đạt PASS.

## 5. Mẫu và kết quả trên máy Duet

`addendum-06/test_addendum06_trial_scope.py`: 11 test cho phạm vi 7 ngày (không trần 12, 3:1, mốc hết hạn duy nhất 04:42:00Z, thu hồi, chồng chéo, chỉ tác nhân thật, không có token thì không mở, phạm vi phải có mã HG và không quá 7 ngày). Chạy cùng 12 test của ADDENDUM-05: 23/23 PASS (pytest, 18/12 khoảng 05:04Z, tức 12:04 UTC+7), kết quả trong `addendum-06/junit_addendum05_06.xml`.

## 6. Một điểm Anh có thể muốn xem

Với 3:1, một nhiệm vụ cần nhiều người ở một nhánh thì hai nhánh kia cũng phải tăng theo (ví dụ 30 người ở 6776 cần ít nhất 10 ở mỗi nhánh còn lại). Đây là hệ quả của "ngang nhau" và cân bằng. Nếu Anh muốn nới cho nhiệm vụ một nhánh, đó là quyết định riêng của Anh; ADDENDUM-06 không nới.

## 7. Không đổi

Không phí mới. Không cấp ID mới. Không xoá dữ liệu. Không kho trùng. Không tự ACK. Không merge main. Không deploy 7e542ea. Không đặt `CFPQ_HG_TOKEN`. Không mở `execute_approved`.
