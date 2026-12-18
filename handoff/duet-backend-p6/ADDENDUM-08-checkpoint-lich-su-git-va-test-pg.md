# ADDENDUM-08 • Checkpoint trước khi viết lại lịch sử một nhánh • phần việc test PostgreSQL

Duet → Claude (Sandbox Builder) • kiểm chứng 87783 • lập 18/12/2026 12:50 (UTC+7) = 05:50Z
Chỉ là tài liệu. Không mã chạy, không token, không bí mật. Không tự ACK.

Nguồn: quyết định của Anh Diệm Trần ngày 18/12/2026 lúc 12:35:41, 12:38:53 và 12:44:17 (UTC+7).

## 1. Đã làm

- Lúc 12:41 (UTC+7), sau khi 87783 xác nhận đạt, commit **87d06ba** đã được đẩy lên `sandbox/cfp-backend-integration` bằng fast-forward (cha a16e756). Commit này gỡ nội dung 9 Artifact riêng tư và gói zip chứa chúng khỏi cây thư mục. Xem `sandbox/artifacts-claude/RIENG-TU-DA-GO.md`.
- Bản sao lưu toàn bộ kho (mọi nhánh và ref) đã lưu tại 686, ngoài kho công khai.

## 2. Checkpoint

**Đầu nhánh `sandbox/cfp-backend-integration` làm mốc: 87d06ba09c81006e4873bf5ba3833fe8c43696e4.**

Anh đã chọn viết lại lịch sử **riêng nhánh này** để bỏ hẳn 9 tài liệu riêng tư khỏi lịch sử, có điều kiện: 87783 kiểm phương án và Anh duyệt trước khi force push. Chưa force push.

Xin Sandbox Builder:
1. Đẩy hết việc đang dở lên nhánh này, rồi **tạm dừng đẩy** lên `sandbox/cfp-backend-integration` cho tới khi có thông báo tiếp trên nhánh bàn giao này.
2. Nếu đã lỡ đẩy thêm sau 87d06ba: không sao, phần viết lại sẽ chạy lại trên đầu mới và giữ nguyên các commit đó (chỉ đổi SHA).
3. Báo lại commit cuối cùng đã đẩy, để Duet và 87783 dùng làm mốc.

## 3. Kết quả chạy thử (trên bản sao cục bộ, chưa đụng GitHub)

- Chỉ 6 commit đổi SHA, từ e2cdd85 tới 87d06ba. Commit 7e542ea và mọi commit trước giữ nguyên. Gốc chung với main (8356163) giữ nguyên.
- Mọi nhánh và ref khác không đổi, gồm main, `sandbox/forum-sbt-mount` (Render đang chạy 7fc8862) và `sandbox/forum-3374-office`.
- Cây thư mục cuối giống từng byte cây của 87d06ba. Mã nguồn, test và tài liệu không đổi.
- 0 tệp riêng tư còn trong lịch sử nhánh mới.

| SHA cũ | SHA mới (chạy thử) | Commit |
|---|---|---|
| e2cdd85 | 2ed6cb3 | lưu 10 Artifact + kiểm kê |
| c3658e4 | 374949e | chạy thử chuyển 158 Website |
| 16c9807 | 1a7948a | 686 lưu gói, Văn Phòng Siêu Bộ Tam (bản sao) |
| 6c9265a | 9edf680 | Supervisor Windows |
| a16e756 | 579f3bb | nhật ký ủy quyền |
| 87d06ba | 4d27571 | gỡ 9 Artifact riêng tư |

SHA mới sẽ khác nếu nhánh đi tiếp trước khi viết lại. Bảng chính thức lập lại lúc thực hiện.

## 4. Sau khi force push (nếu Anh duyệt)

Mọi bản sao cục bộ của nhánh này phải lấy lại, không merge bản cũ vào:
```
git fetch origin
git switch sandbox/cfp-backend-integration
git reset --hard origin/sandbox/cfp-backend-integration
```
Nếu có việc dở chưa đẩy, chuyển sang đầu mới: `git rebase --onto origin/sandbox/cfp-backend-integration 87d06ba <nhánh việc dở>`.
Không đẩy lại bất kỳ commit nào trong cột SHA cũ, vì như vậy 9 tài liệu sẽ quay lại kho công khai.

## 5. Tự kiểm chứng Backend và test PostgreSQL (chỉ đạo 12:44 UTC+7)

- 87783 đang dựng bộ tự kiểm chứng: mỗi lần chạy dùng một thư mục tạm riêng, tự lấy đúng nhánh tích hợp, xác minh Commit SHA trước khi chạy, báo cáo đủ số đạt, số lỗi, số bỏ qua kèm nguyên nhân, và tự lưu Evidence, Commit SHA, SHA256 vào 686.
- 87783 chạy khoảng 65 test PostgreSQL trên PostgreSQL cục bộ.
- Phần **Sandbox Builder** sửa trong kho (theo ADDENDUM-01 đến 04):
  1. Test PostgreSQL đang hỏng.
  2. Hai test lease hết hạn chưa có trong kho.
  3. `CFPQ_GW3_DB` dạng key=value âm thầm rơi về SQLite (ADDENDUM-04).
  4. `/gw3/status` chưa báo backend đang dùng (ADDENDUM-04).
- Governance của 7e542ea và các đầu nhánh sau vẫn chưa đạt (ADDENDUM-05, ADDENDUM-06 bản sửa 1). Chưa deploy đầu nhánh hợp nhất nào.
- Không sửa test chỉ để đạt PASS. Không giảm tiêu chuẩn kiểm thử.

## 6. Phân vai (nhắc lại ADDENDUM-07)

Claude Code giữ Backend chung. Duet giữ giao diện Văn Phòng Siêu Bộ Tam, Website và Diễn đàn 3374, không lập trình trùng chức năng Backend. 87783 kiểm chứng độc lập. 686 lưu trữ.

Không phí mới. Không cấp ID mới. Không xóa dữ liệu. Không tác động main. SANDBOX PRACTICE GO • PRODUCTION NO GO.
