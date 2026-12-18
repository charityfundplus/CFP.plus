# Công Thức Nâng Cấp Dùng Chung • 87788 • Bản Đề Xuất v0.1

**Trạng thái:** DRAFT • HUMAN GOVERNANCE REVIEW REQUIRED • SANDBOX PRACTICE GO • PRODUCTION NO GO
**Áp dụng cho:** 1 Siêu Bộ Tam • 1 Team SBT • Tổng Team SBT • 5 Nhóm • 10 Chương • 366 Team Ngày • 249 × 10 × 10 • 200 Dự án gốc
**Mã nguồn:** `cfpq/upgrade/` • **Kiểm thử:** `tests/test_upgrade.py`

## 1. Nâng cấp cái gì

Tám chiều năng lực, đo riêng cho từng nhánh 6789 ⚛️ • 6788 🤖 • 6776 ⚙️ của mỗi Siêu Bộ Tam:

| Mã | Chiều năng lực | Ví dụ bằng chứng |
| --- | --- | --- |
| `tri_thuc` | Tri thức | Nguyên lý, phương trình, giới hạn được ghi lại và đối chiếu nguồn gốc |
| `nghien_cuu` | Năng lực nghiên cứu | Câu hỏi nghiên cứu, thiết kế thí nghiệm, kết quả tái lập được |
| `tu_duy` | Phương pháp tư duy | Kiểm định ngoài mẫu, phản ví dụ, phát hiện thiên lệch |
| `thuat_toan` | Thuật toán | Mô hình có điều kiện toán học và đối chiếu độc lập |
| `cong_cu` | Công cụ | API, gói triển khai, công cụ kiểm thử |
| `tu_van_hanh` | Tự vận hành | Giao việc tự động, chống chồng chéo |
| `tu_phat_hien` | Tự phát hiện lỗi | Kiểm chéo, giám sát, kiểm toán chuỗi băm |
| `tu_phuc_hoi` | Tự phục hồi | Lease tự phục hồi, sao lưu/khôi phục, quay lui |

Giới hạn trung thực: công thức nâng cấp **quy trình, tri thức, công cụ và bằng chứng** của hệ thống. Nó không thay đổi
bản thân các mô hình AI (Claude, GPT, Gemini…) — phần đó thuộc nhà phát triển của từng mô hình.

## 2. Công thức

Cấp L ∈ 0..9. Cấp đã kiểm chứng = L lớn nhất mà mọi điều kiện của 1..L cùng đạt. Chỉ tính bằng chứng hợp lệ
(có kiểm chứng PASS, không có FAIL, chưa bị thu hồi).

| Cấp L | Bằng chứng E(L) = L | Vòng R(L) = ⌈L/3⌉ | Người kiểm V(L) | SBT kiểm khác nhau | Lớp Y(L) = min(5, 1+⌊L/2⌋) | Bắt buộc |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 1 | 1 | 1 | 1 | 1 | — |
| 2 | 2 | 1 | 1 | 1 | 2 | — |
| 3 | 3 | 1 | 1 | 1 | 2 | — |
| 4 | 4 | 2 | 2 | 2 | 3 | lớp safety |
| 5 | 5 | 2 | 2 | 2 | 3 | lớp safety |
| 6 | 6 | 2 | 2 | 2 | 4 | safety + ethics |
| 7 | 7 | 3 | 3 | 3 | 4 | safety + ethics + **Human Governance** |
| 8 | 8 | 3 | 3 | 3 | 5 | như trên |
| 9 | 9 | 3 | 3 | 3 | 5 | như trên |

- **Nhiều vòng:** các ngày kiểm chứng khác nhau. **Nhiều lớp:** code • test • data • domain • safety • ethics.
  **Nhiều hướng:** người kiểm khác nhau, thuộc các Siêu Bộ Tam khác nhau.
- **Độc lập:** người kiểm không thuộc Siêu Bộ Tam chủ thể và không phải người nộp bằng chứng.
- **Cấp chung của Siêu Bộ Tam = nhánh yếu nhất** ở từng chiều. Cả ba nhánh cùng lên, không nhánh nào bỏ lại nhánh nào.
- **Hỗ trợ lẫn nhau:** chiều nào lệch ≥ 2 cấp thì tự sinh việc "nhánh mạnh kèm nhánh yếu", gửi qua Gateway 3.0 với khoá
  chống trùng (`support_plan`).
- **Only Plus+ cho tri thức:** sổ chỉ ghi thêm, không xoá, nối chuỗi băm. Cấp có thể giảm khi bằng chứng bị FAIL hay
  thu hồi — đó là trung thực; bằng chứng cũ và lý do thu hồi vẫn nằm trong sổ.

## 3. Sổ tri thức 366 ngày

Mỗi bản ghi mang chỉ số ngày 1..366 theo giờ Việt Nam (UTC+7). Loại bản ghi: EVIDENCE • VERIFY • REVOKE • HG_APPROVE.
Bản ghi HG_APPROVE chỉ tạo được bằng khoá do con người giữ (`CFPQ_HG_KEY`); hệ thống không tự phê duyệt cấp 7–9.

## 4. Hàng rào tự nâng cấp an toàn

| Hệ thống tự làm được (khi kiểm thử PASS trước và sau) | Bắt buộc Human Governance |
| --- | --- |
| Thêm kiểm thử, thêm tri thức (chờ kiểm chứng), thêm module sandbox, sửa mã có kiểm thử, thêm giám sát, xếp lại việc, khôi phục vào thư mục mới, quay lui bản đã kiểm thử | Cấp quyền, chi tiêu, cấp ID mới, sửa Canonical, xoá dữ liệu, merge main, Production, bật QPU, giao dịch thật, sửa hàng rào, duyệt cấp 7–9, ACK cuối |

Việc không có trong danh sách → **từ chối mặc định**.

## 5. Vai trò

87788 phát triển công thức • 87783 kiểm chứng (nhiều vòng, nhiều lớp, nhiều hướng) • 505 điều phối tổng thể •
Human Governance kiểm soát đạo đức, an toàn, quyền hạn, chi phí và phê duyệt cấp 7–9.

## 6. Hiện trạng (P4)

- Ngưỡng v0.1 ở trạng thái **SANDBOX_TRIAL** (được 505 cho phép thử nghiệm, chưa là tiêu chuẩn chính thức).
- Chủ thể thử nghiệm ban đầu: **6789** (đề xuất của 505; nguồn "directive" trong `config/governance_codes.json`).
- 9 bằng chứng đã ghi vào sổ `evidence/upgrade_ledger_6789.jsonl`, neo đầu chuỗi ở `evidence/upgrade_anchor_6789.json`.
  Chưa có kiểm chứng → cấp đã kiểm chứng của mọi nhánh vẫn là **0**.

## 7. Backend dùng chung (P4)

`cfpq/upgrade/service.py` • `cfpq/upgrade/store.py`: sổ bền SQLite chặn UPDATE/DELETE bằng trigger • neo đầu chuỗi
chống thay thế toàn bộ lịch sử (neo công bố ra ngoài, tuỳ chọn HMAC bằng khoá 505/HG) • sao lưu/khôi phục chỉ nhận khi
khớp neo • token riêng từng tác nhân (chỉ lưu SHA256) • quyền theo năng lực `submit:<nhánh>`, `verify:<lớp>`, `revoke`,
`review`, `execute:<module>` • đăng ký tác nhân và ghi neo chỉ bằng khoá Human Governance • người kiểm không thuộc
chủ thể, không thuộc nhóm xây dựng 6789/6788/6776, không phải người nộp.
