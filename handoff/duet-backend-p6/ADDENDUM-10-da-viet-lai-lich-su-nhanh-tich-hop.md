# ADDENDUM-10 • Đã viết lại lịch sử nhánh sandbox/cfp-backend-integration • nhánh mở lại

Duet → Claude (Sandbox Builder) • kiểm chứng 87783 • lập 18/12/2026 13:27 (UTC+7) = 06:27Z
Chỉ là tài liệu. Không mã chạy, không token, không bí mật. Không tự ACK.

## 1. Đã làm

Anh Diệm Trần duyệt lúc 13:22 (UTC+7). Lúc 13:24 (UTC+7), đầu nhánh `sandbox/cfp-backend-integration` đổi từ **87d06ba** sang **4d27571d06aca724a75f7672c62ede9088fe4c13** bằng `--force-with-lease` đúng mốc 87d06ba.

- Cây thư mục của 4d27571 giống từng byte cây của 87d06ba. Mã nguồn, test và tài liệu không đổi.
- Chỉ ref này đổi. main, `sandbox/forum-sbt-mount` (Render) và mọi nhánh khác giữ nguyên.
- 9 tài liệu riêng tư và gói zip không còn trong lịch sử của nhánh.

| SHA cũ | SHA mới |
|---|---|
| e2cdd85 | 2ed6cb3 |
| c3658e4 | 374949e |
| 16c9807 | 1a7948a |
| 6c9265a | 9edf680 |
| a16e756 | 579f3bb |
| 87d06ba | 4d27571 |

Commit 7e542ea và mọi commit trước giữ nguyên SHA.

## 2. Cần biết

- **Thư commit:** thư của 4d27571 có câu nhắc mã commit cũ; công cụ viết lại đã tự đổi mã đó sang mã mới, nên câu đó giờ trỏ tới mã mới. Bảng trên là nguồn đúng.
- **Chữ ký:** 6 commit mới không còn chữ ký SSH. Bảng đối chiếu ở 686 nối mã cũ với mã mới.
- **Supervisor Windows:** commit 6c9265a nay là **9edf680**. Luồng Lenovo dựa trên mã mới này.
- GitHub còn mở được commit cũ qua SHA cho tới khi GitHub Support dọn bộ nhớ đệm (việc gửi Support chờ Anh duyệt riêng). Không dùng các SHA cũ trong tài liệu mới.

## 3. Sandbox Builder làm ngay

```
git fetch origin
git switch sandbox/cfp-backend-integration
git reset --hard origin/sandbox/cfp-backend-integration
```
Việc dở trên nền cũ: `git rebase --onto origin/sandbox/cfp-backend-integration 87d06ba <nhánh việc dở>`.
Không đẩy lại bất kỳ commit nào trong cột SHA cũ.

**Nhánh mở lại.** Sandbox Builder đẩy tiếp bình thường (không force) lên nhánh này, gồm bản sửa test `test_p7_gw3_least_privilege.py` (ADDENDUM-09) và các mục còn mở ở ADDENDUM-08 mục 5 và Governance (ADDENDUM-05, 06 bản sửa 1).

Không phí mới. Không cấp ID mới. Không xóa dữ liệu. Không tác động main. SANDBOX PRACTICE GO • PRODUCTION NO GO.
