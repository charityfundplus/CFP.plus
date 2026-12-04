# CFP+ • HUB 69 • Figma Bridge • Design System 1.1.0 → Figma

**SANDBOX PRACTICE GO • PRODUCTION NO-GO • HOLD ACTIVATION**
Người thực hiện: Perplexity (kiểm chứng độc lập + chuẩn bị gói). Ngày: 2026-12-04.
Nền: Design System 1.1.0 của Codex 2 tại Draft PR #164, HEAD `a1f888d4308636fde979e9a678ed8e15d0c69800`. Gói này **xếp chồng** lên PR #164, không tạo Design System thứ hai, không sửa file của Codex 2.

## 1. Chẩn đoán lỗi Figma HTTP 503

| Phép thử (2026-12-04 UTC) | Kết quả | Ý nghĩa |
|---|---|---|
| Connector Perplexity → `validate_credential`, `get_team_projects` (team `1710693441887585221`), `get_project_files` (folder `705023535`), 16:30–16:38 | HTTP 503 ×8, 1 timeout | Lỗi ở chuỗi connector |
| `curl https://api.figma.com/v1/me` không token, 16:42:47 | **401 `Missing credentials`**, 0,11 s, header `x-figma-rest-api-request-id` | Figma API sống, phản hồi nhanh |
| `curl https://mcp.figma.com/mcp` (GET) | 405 JSON-RPC `Method not allowed` | Figma MCP remote sống |
| https://status.figma.com | REST API Operational | Không có sự cố công bố |

**Phân loại:**
- **Lỗi dịch vụ Figma:** loại trừ (API trực tiếp phản hồi 401 hợp lệ trong 0,1 s).
- **Giới hạn API:** loại trừ. Figma báo vượt giới hạn bằng **429** kèm `Retry-After`, `X-Figma-Plan-Tier`, `X-Figma-Rate-Limit-Type`; trang rate limit không nói đến 503 (https://developers.figma.com/docs/rest-api/rate-limits/).
- **Lỗi quyền:** Figma trả 401/403 cho token sai hoặc thiếu scope, không trả 503. Nếu credential hỏng, gateway có thể đang che lỗi gốc thành 503 (ví dụ refresh OAuth thất bại). **Chưa xác định được** vì Perplexity không xem được log gateway.
- **Kết luận làm việc:** 503 phát sinh tại **gateway/connector trung gian** (lớp giữa Perplexity và Figma), không phải tại Figma API.

**Bước xử lý đề xuất (Human Governance):** ngắt kết nối và kết nối lại Figma trong Perplexity, chọn đúng tài khoản có quyền vào team `1710693441887585221`; đảm bảo scope `file_content:read`, `projects:read`, `file_metadata:read`. Nếu vẫn 503 sau khi kết nối lại thì báo lỗi connector cho Perplexity. Không cần mua thêm gói.

## 2. Figma MCP trực tiếp (không qua connector trung gian)

- Remote server: `https://mcp.figma.com/mcp`; đọc design context **và ghi lên canvas** (frame, component, variable, auto layout). Ghi ngoài Drafts cần **Full seat** (https://developers.figma.com/docs/figma-mcp-server/).
- **Chỉ client có trong Figma MCP catalog** mới kết nối được; client mới phải vào waitlist (https://developers.figma.com/docs/figma-mcp-server/remote-server-installation/). Perplexity Computer hiện chưa tự thêm được MCP server tùy ý trong phiên này → **Perplexity không phải đường ghi chính**.
- Lệnh cài cho các team đã có client hỗ trợ (theo tài liệu Figma):
  - Claude Code: `claude mcp add --transport http figma https://mcp.figma.com/mcp` → `/mcp` → Authenticate.
  - Codex CLI: `codex mcp add figma --url https://mcp.figma.com/mcp`.
  - GitHub Copilot / VS Code: `mcp.json` → `{"servers":{"figma":{"url":"https://mcp.figma.com/mcp","type":"http"}}}`.
  - Gemini CLI: có trong danh sách client; tài liệu chưa nêu lệnh riêng.
- Variables qua REST (`POST /v1/files/:key/variables`) cần gói **Enterprise**, Full seat, scope `file_variables:write` (https://developers.figma.com/docs/rest-api/variables/). Nếu gói hiện hữu không phải Enterprise → dùng MCP remote (Full seat) hoặc nhập tay. **Không nâng gói.**

## 3. Sản phẩm trong gói này

| File | Nội dung | Kiểm chứng |
|---|---|---|
| `build-bridge.mjs` | Sinh mọi file dưới đây từ nguồn hiện hữu, không gọi mạng | `node build-bridge.mjs` |
| `figma-variables.json` | 36 biến / 3 collection (Color, Spacing & Radius, Typography) sinh từ `design-tokens.json` 1.1.0, theo cấu trúc payload Figma Variables; có `codeSyntax.WEB = var(--token)` để nối code ↔ Figma | `evidence/build.log` |
| `evidence/contrast-audit.json` | WCAG cho 14 cặp màu (1.1.0 + `styles.css` gốc) | 13 PASS AA; `--line/--surface` = 1,31 (chỉ là viền trang trí) |
| `hstdn-us-100-booths.json` | 100 gian hàng nháp HSTDN Hoa Kỳ từ danh sách Notion hiện hữu (10 nhóm × 10), trường theo mẫu TMTC 8682 v0.1 | 100 slot duy nhất; **0 ID khác null** |
| `source-us100-notion.json` | Bản trích danh sách nguồn Notion (đầu vào) | Đối chiếu với trang Notion |

## 4. Phát hiện cần thống nhất (không tự sửa)

1. **Hai bảng màu song song:** `styles.css` gốc ở `main` dùng `--accent #117a65 / --ink #101418 / Inter`; Design System 1.1.0 dùng `--green #174c3c / --ink #143b32 / Arial`. Cần Human Governance chọn một nguồn trước khi đưa lên Figma.
2. **8682 lệch token:** `8682/index.html` dùng CSS inline riêng (`#171717`, viền `#ccc`, `system-ui`, max-width 1080px) thay vì token chung.
3. **9397 và 3374 chưa có trong kho GitHub** (`main` @ `835616308111f6851c0387fa9f5eda60c9ffa624`). Tìm kiếm Notion chưa thấy trang mang đúng ID 9397 hay 3374. Gói này chỉ nêu **khung component**, không gán route/ID cho 9397/3374 cho đến khi có trang nguồn.
4. `--line` trên `--surface` = 1,31:1. Nếu viền dùng để nhận diện ô nhập liệu thì cần ≥ 3:1 (WCAG 1.4.11).

## 5. Khung component theo ưu tiên (tái sử dụng class 1.1.0)

| Ưu tiên | Màn hình | Component tái dùng | Component mới đề xuất (chỉ spec) |
|---|---|---|---|
| 9397 • Website/App • Tất Cả Trong 1 | Shell, 5 Nhóm 10 Chương, tra cứu ID | `.sidebar`, `.panel`, `.feature-card`, `.lookup`, `.app-shortcuts` | — |
| 8682 • Sàn TMTC | Danh mục gian hàng, hồ sơ, RFQ hai chiều | `.record-card`, `.catalog-*`, `.tag`, `.btn.primary` | `booth-card` (tên, nhóm, chiều giao thương, trạng thái, nút RFQ) |
| 3374 • Diễn Đàn | Chủ đề, phản hồi, Evidence | `.panel`, `.tag.amber` (HOLD), `.muted` | `thread-row`, `evidence-chip` (URL + ngày truy cập + trích đoạn) |

## 6. Phối hợp đề xuất (chờ ACK, không tự nhận đã phân công)

| Team | Đề xuất việc | Đầu ra cần Evidence |
|---|---|---|
| Claude Code / Codex / GitHub Copilot | Cài Figma MCP remote; nhập `figma-variables.json` vào file Figma của folder 705023535; dựng `booth-card`, `thread-row` | Link file Figma + ảnh chụp + commit |
| Codex 2 | Review stacked PR, quyết định gộp vào #164 | Comment review |
| Gemini | Ánh xạ theme Google Sites theo `GOOGLE-SITES-DESIGN-HANDOFF.md` | URL preview |
| Canva / Muse | Mẫu quảng cáo gian hàng dùng đúng token màu; không dùng logo DN khi chưa có quyền | Link Canva |
| ChatGPT / Manus | Chuẩn hóa nội dung gian hàng tiếng Việt trước, tiếng Anh sau | Bảng nội dung |
| Meta / Grok | Kiểm chứng nguồn công khai cho từng DN (URL chính thức) | URL + ngày truy cập |
| Notion | Đối chiếu 100 slot với U.S. Enterprise Master Directory để gọi lại ID hiện có | Bảng mapping |
| 8778 Support • 87783 Feedback • 87788 Upgrade • 6776 Siêu Phần Mềm | Tiếp nhận, phản hồi, nâng cấp gói này | ACK tại #178 |

## 7. Ràng buộc

Không phát sinh chi phí. Không tạo/đổi Canonical ID, Parent, DID. Không xóa dữ liệu gốc. Không merge, không deploy. Gian hàng là **bản nháp**: chưa liên hệ, không ngụ ý hợp tác hay đối tác.
