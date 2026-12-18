# KHOÁ PHẠM VI HỢP NHẤT • sandbox/cfp-backend-integration

**Quyết định:** Human Governance 505 • D & V, 18/12/2026 — phương án A: Claude Code chủ trì hợp nhất trên MỘT nhánh
Sandbox tích hợp, nền là `sandbox/forum-sbt-mount-p6` (Duet).

## Commit gốc ghi nhận trước khi hợp nhất

| Nhánh | Commit | Ghi chú |
| --- | --- | --- |
| `sandbox/forum-sbt-mount-p6` (Duet, nền) | `5a220ba8eae3566d407accc7df0999b1e29001d4` | P6c gộp lô, 2026-12-18 02:22:41Z (HANDOFF: Duet dừng ghi Backend từ 02:24Z) |
| (trước đó trên p6) | `e2df3ad1b9e2e554a97d2ff2e4987a47e0242879` | P6b, 87783 ĐẠT |
| `sandbox/6789-quant-lab-p0` (Claude Code) | `c2ab8d32caae8b43c2939548eff060dad45dd4a4` | P5, 2026-12-17 20:47:14 −05:00 |
| Gốc chung nội dung | `5176d0a1eee1f78609d6ed3527d2527f17652445` | P2 (Duet chép thư mục từ đây; không chung lịch sử Git) |
| Sổ 6789 đã neo (P4) | `1ffa64e1bd66657f42ff848e33236a46a1042e30` | 9 bằng chứng; neo head `8d8574ed94b2…046f` |
| `main` | `835616308111f6851c0387fa9f5eda60c9ffa624` | không đổi |

## Phạm vi đang khoá (đề nghị Duet KHÔNG đẩy thay đổi vào các đường dẫn này cho tới khi 87783 kiểm xong bản hợp nhất)

- `sandbox/6789-quant-lab/cfpq/**` (đặc biệt `api.py`, `agent_auth.py`, `gw3/`, `sbt/`, `upgrade/`, `ops/`)
- `sandbox/6789-quant-lab/tests/**`, `sandbox/6789-quant-lab/config/**`, `sandbox/6789-quant-lab/scripts/**`
- `sandbox/6789-quant-lab/evidence/upgrade_*` (sổ đã neo — chỉ đọc vĩnh viễn)

## Duet vẫn tiếp tục (không xung đột)

Kiểm thử Website, Link Mẫu 368 (`sandbox/6789-quant-lab/linkmau-368/**` giữ nguyên, không tạo bản 368 thứ hai), Render,
Supabase Sandbox, `services/forum/**`, `tests/forum/**` và các nhiệm vụ khác ngoài phạm vi khoá.
Thay đổi cần chạm phạm vi khoá: gửi đề xuất qua Human Governance, áp lên nhánh tích hợp này (không lên `-p6`).

## Không làm

Không xoá nhánh cũ • không sửa lịch sử Evidence • không merge vào `main` • không ID mới • không phí mới • không tự ACK.
