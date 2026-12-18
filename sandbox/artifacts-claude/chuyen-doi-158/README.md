# Chạy thử chuyển 158 Website sang Mẫu Gốc HUB 69 • 18/12/2026

**Trạng thái:** chạy thử, chỉ đọc. Không trang gốc nào bị sửa (git status sạch ngoài thư mục này). REVIEW REQUIRED • không tự ACK.

## Cách làm
`<ID>/index.html` → cấu hình theo ID (tiêu đề, nội dung `<body>`, `<style>` cũ) → dựng lại với thanh điều hướng HUB 69 chung và `/styles.css` → so khớp văn bản hiển thị và liên kết với bản gốc. Header/nav cũ chỉ được bỏ khi mọi liên kết của nó đã có trong thanh điều hướng mới; nếu không thì giữ nguyên.

Chạy lại: `python sandbox/artifacts-claude/chuyen-doi-158/chuyen_doi.py --out /tmp/out`

## Kết quả (main 835616308111f6851c0387fa9f5eda60c9ffa624)
| Chỉ số | Giá trị |
|---|---|
| Trang Website theo ID | 158 |
| Giữ nguyên 100% văn bản và liên kết | 154 |
| Khác biệt nhỏ | 4 (0123456789, 267, 6920260821, 9): chỉ mất nhãn chữ của thanh điều hướng cũ ("Tin", "Trang chủ", "·", "000"); đích liên kết vẫn còn |
| Trang còn `<style>` riêng (giữ tạm để không vỡ hiển thị) | 53 |
| Trang chưa dùng styles.css | 73 |
| Đường dẫn bị mất | 0 |

## Bước tiếp (trong Sandbox)
1. 87783 kiểm chứng độc lập bằng cách chạy lại script và đối chiếu BAO-CAO.json.
2. Gỡ dần `<style>` riêng của 53 trang về lớp CSS của Mẫu Gốc (mỗi lô có so khớp lại).
3. Khi Link Mẫu động của Backend hợp nhất ổn định: cấu hình theo ID được phục vụ từ Backend thay cho tệp tĩnh.
4. Thay trang thật chỉ khi Human Governance duyệt (thay đổi Production).
