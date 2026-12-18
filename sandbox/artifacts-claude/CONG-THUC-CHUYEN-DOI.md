# Công thức chuyển Artifact → Website • App • Siêu Phần Mềm • Module (Mẫu Gốc HUB 69) • v0.1 Sandbox

Trạng thái: đề xuất dùng thử trong Sandbox, không phải chuẩn chính thức. 87788 chuẩn hóa; 87783 kiểm chứng; Human Governance quyết.

## Nguyên tắc
1 ID Số Sống = 1 Link Mẫu = 1 Siêu Bộ Tam = 1 Team chủ nhà = 1 Website. Chỉ dùng ID đã có; không cấp mới.

## Sáu bước
1. **Bảo tồn:** xuất nguyên bản + SHA256 → `686-luu-tru/`. Không sửa bản gốc.
2. **Tách cấu hình theo ID:** `{id, title, nhom, chuong, team_chu_nha, link_con[1..10], nguon_du_lieu, trang_thai}`. ID và Parent do 87728 đối chiếu Registry.
3. **Giao diện:** luôn dùng `/styles.css` + header/nav HUB 69. CSS riêng chỉ giữ tạm trong giai đoạn chuyển tiếp, gỡ theo lô có so khớp.
4. **Dữ liệu và quyền:** chỉ lấy từ Backend hợp nhất (`sandbox/cfp-backend-integration`): Registry, xác thực, Gateway 3.0, Link Mẫu động `/_internal/linkmau/{cid}/`. Artifact không giữ dữ liệu, không tự xác thực.
5. **Bốn đầu ra từ một cấu hình:** Website = route `/<ID>/`; App = cùng trang ở dạng cài được; Siêu Phần Mềm = endpoint của Backend cho ID; Module = khối giao diện dùng lại.
6. **Kiểm và nâng cấp:** so khớp văn bản/liên kết (công cụ `chuyen-doi-158/`), 87783 kiểm hoạt động thực tế, 87788 ghi phiên bản nâng cấp, 686 lưu Evidence.

## Đã áp dụng thử
| Bản | Nguồn | Kết quả |
|---|---|---|
| Trung Tâm Claude (cl.cfp.plus) | artifact 816bad99 | dùng styles.css HUB 69 |
| Văn Phòng Siêu Bộ Tam | bản sao của Văn Phòng Siêu Bộ Đôi (b5e0082b, giữ nguyên) | `11-van-phong-sieu-bo-tam/`, artifact 4398b384 |
| 158 Website trên main | `chuyen-doi-158/` | 154/158 giữ nguyên 100%, 0 đường dẫn mất |
