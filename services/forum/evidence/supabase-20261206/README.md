# Evidence • Sandbox Render ↔ Supabase (lưu bền vững) • 06/12/2026

**SANDBOX PRACTICE GO • PRODUCTION NO-GO.** Không chứa secret. Tài khoản thử nghiệm dùng đuôi `@example.org`.

| Hạng mục | Kết quả |
|---|---|
| Service | Render `srv-dblo01nf3r2c73e74jq0` (Free, oregon), nhánh `claude/gallant-carson-8uogxj` |
| Bản trước | `396c1d8`, `ephemeral-sqlite` — instance ngủ sau ~15 phút, mỗi lần thức dậy mất toàn bộ dữ liệu |
| Bản sau | `287ce64`, `storage=configured`, auth + 2 Diễn Đàn + Văn Phòng = **postgresql** (Supabase `cfp-plus-forum-sandbox`, Free) |
| Chi phí mới | Không (Render Free + Supabase Free hiện hữu) |
| Smoke HTTPS trước restart | 26/29 PASS — `smoke-before-restart.json` |
| Restart (redeploy cùng commit, instance mới `dep-dcadangjo6nc73avp0j0`) | Đăng nhập tài khoản tạo trước restart 200 • nhiệm vụ #1 còn đủ 12/12 bước • bài Diễn Đàn còn — `after-restart-persistence.txt` |
| Smoke HTTPS sau restart | **28/30 PASS** — `smoke-after-restart.json` (đăng ký, đăng nhập, giao việc, ACK, Start, thảo luận Diễn Đàn, phản hồi, HSTDN xin → duyệt → đăng, Evidence, Submit, Review độc lập, Closure, bài học → nhiệm vụ kế tiếp, audit) |
| Còn FAIL (có chủ đích) | Worker 24/24 + kill switch: **HOLD** — cần migration `004_worker.sql` (chưa duyệt) và `CFP_WORKER_DB` |
| Giao diện điện thoại | iPhone 13 (Chromium giả lập) 12/12 trang 200, cuộn ngang 0px, lỗi JS 0 — `https-mobile/` |

## Giới hạn đã biết

- **Safari/WebKit thật chưa kiểm** trong phiên này (môi trường chỉ có Chromium). Cần một lượt trên iPhone thật.
- Kiểm thử chạy qua proxy của phiên Claude Code (proxy giải TLS) → bước mobile bỏ qua lỗi chứng chỉ của proxy;
  TLS thật của Render được chứng minh bởi bước `platform` của smoke (chạy với CA của proxy).
- Render Free vẫn ngủ khi không có truy cập (lần gọi đầu ~30–60 s) — nay **không mất dữ liệu** khi ngủ/thức.
- Health check path trên Dashboard vẫn trống — cần đặt `/api/health` thủ công (API hiện có không đổi được).
- Supabase Free không có sao lưu tải về/PITR — dùng `tests/forum/backup_drill.sh`; nơi lưu bản sao lưu (mã hoá) chưa quyết định 🔒.
- Migration 003 (RLS máy trạng thái) chưa áp: phản biện 19–20/11 còn 6 lỗ hổng mở.
