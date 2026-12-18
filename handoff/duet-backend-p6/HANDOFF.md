# Bàn giao Backend cho phiên Claude Code hợp nhất — nhánh sandbox/forum-sbt-mount-p6

Người lập: Duet Backend thread (cmsg_01Ag41CaTdCj2E2ikgPN1HvPSHCVoEG6wMgcKCQ2zD4vcB), 2026-12-18 ~02:35Z.
Trạng thái: **đã dừng mọi thay đổi tệp Backend trong phạm vi hợp nhất** từ 02:24Z. Không xoá, không hoàn tác.
Không có token, mật khẩu hay chuỗi kết nối nào trong gói này.

## 1. Commit và nhánh (repo charityfundplus/CFP.plus)
| Nhánh | Đầu | Ghi chú |
|---|---|---|
| sandbox/forum-sbt-mount-p6 | **5a220ba** | Mới nhất. f4cdd33 (P6 PG) → e2df3ad (P6b, 87783 ĐẠT) → 5a220ba (P6c gộp lô, **chờ 87783**) |
| sandbox/forum-sbt-mount | 7fc8862 | Nhánh Render đang chạy (<deploy 7fc8862 đang chạy>), 87783 ĐẠT 22/22 + /sbt-view/ 9/9 |
| sandbox/forum-sbt-mount-p5 | 7fc8862 | Trùng nhánh Render |
| sandbox/6789-quant-lab-p0 | c2ab8d3 | Phiên khác "Claude (Sandbox Builder)", P3–P5 (công thức 87788, ledger, chu trình tự vận hành). **Không phải tổ tiên của p6 → chồng phạm vi Backend, cần hợp nhất** |
| (p0 cũ của luồng này) | 6c5793c | Lịch sử |

Gói mã: `sandbox/6789-quant-lab/` (package `cfpq`). Diễn đàn gắn vào: `services/forum/asgi.py` (CFPQ_MOUNT=1 → `/sbt-api` và `/sbt-view/`).

## 2. Cấu trúc API (`cfpq/api.py: create_app(token, gw3_path, sbt_db, repo_root, hg_token, legacy_shared_token)`)
Dịch vụ thật dùng `app_from_env()` với `legacy_shared_token=False`. Không đặt CFPQ_API_TOKEN → 503 fail-closed.
Trên Render tất cả nằm dưới tiền tố `/sbt-api`.

| Route | Xác thực |
|---|---|
| GET /health | công khai |
| GET /models, GET /gateway/contract, POST /gateway/execute, POST /models/{name}/run, POST /work-order | token operator chung (`auth`) |
| POST /gw3/tasks | `propose` |
| POST /gw3/workers, /gw3/workers/{id}/run-once, /gw3/workers/{id}/claim, /gw3/tasks/{id}/result, /gw3/tasks/{id}/review | `execute_approved` |
| POST /gw3/reap | `execute_approved` (operator được) |
| GET /gw3/tasks/{id}, GET /gw3/status | `read` (operator được) |
| POST /auth/agents, /auth/agents/{id}/revoke | token operator |
| POST /auth/hg-grants, /auth/hg-grants/{id}/revoke | header X-HG-Token; **503 khi chưa đặt CFPQ_HG_TOKEN (hiện chưa đặt)** |
| /sbt/* (`cfpq/sbt/routes.py`, `build_router`) | `actor(scope)`: token `cfpa_` riêng từng tác nhân, nhánh lấy từ token, tác nhân chỉ thao tác SBT của mình; token operator chỉ `read`/bảo trì |

Route /sbt: catalog, tạo SBT, invariants, audit/verify, {sbt_id}, page, team, missions, decisions + votes, formations, office (10 ô) + review, gw3 workers/tasks theo SBT, report, handoff, board.
Thiếu CFPQ_SBT_DB → ghi gw3 trả 503.

## 3. Registry
- Danh mục ID có sẵn (`cfpq/sbt/existing_ids.py`): thư mục số ở gốc kho có index.html; khoá `registry/ai-entity-registry.json` (36 dòng, 27 khoá, sha256 a63c5e0b8af157b0938014d51da94ea924b9721acd0a11a9107f5deea3c6f507); tên tệp `registry/<ID>.md` (thư mục registry/ có 81 tệp trên p6).
- Registry gốc 1,558: `research/quantum-vault/evidence/6789-registry-coverage.json` @ 28eeb03, sha256 mong đợi 413ca14a59624155ad43e6772351358efae5d6e1da9ab78fdcf519c1c04c8380 (`cfpq/sbt/scaling.py`, chỉ lập kế hoạch, không ghi, không cấp ID).
- Kết luận đã có: Registry 1,558 không có trục 249 và không có vai trò 200 Dự án gốc → cần nguồn từ Anh.
- 368 • Dot: chỉ trong Registry Sandbox (`cfpq/sbt/catalog.py`), không vào Registry gốc. Bổ sung sandbox 26/27 ID; 2273 chưa có nguồn.

## 4. Xác thực (`cfpq/agent_auth.py`)
- SCOPES = read, propose, offline_access, execute_approved, write_noncanonical. Mặc định = read, propose.
- Operator chỉ cấp được read/propose (+ offline_access có lý do). execute_approved/write_noncanonical chỉ qua cổng HG riêng (hiện đóng).
- Token thường 1 giờ, có offline_access tối đa 30 ngày. Thu hồi = đánh dấu revoked, không xoá.
- Token chung cũ bị từ chối cho thao tác ghi (default-deny).

## 5. PostgreSQL (Supabase Sandbox gmnsmggqvbwlgluvscfh)
- Schema riêng **cfpq_gw3**, 4 bảng **tasks, workers, reviews, audit** + chỉ mục, tạo đúng DDL của `_pg_schema_sql` sau khi 87783 đạt P6b.
- Trạng thái lúc bàn giao: **rỗng, không quyền USAGE/SELECT cho anon và authenticated**; cột khớp mã (có `fence`). Không đụng public và schema khác. 003/004 chưa áp. **Không có DB role riêng** (đã duyệt nguyên tắc, chờ thống nhất với Claude Code).
- Render vẫn dùng SQLite /tmp (tạm, không phải dữ liệu chính thức). Chuỗi kết nối Render là bước của Anh.
- Rollback về 7fc8862: bỏ `postgresql://` khỏi CFPQ_GW3_DB trước.
- Thử nghiệm: PG16 cục bộ; độ trễ Supabase thật **chưa đo**.

## 6. Gateway 3.0 (`cfpq/gw3/core.py`, `worker.py`)
- SQLite mặc định; PG tuỳ chọn (`Gateway3(..., pg_schema="cfpq_gw3")`), khoá advisory theo schema, SAVEPOINT khi retry/block, kết nối lại.
- Fencing: lease có fence; kết quả với fence cũ hoặc của worker khác bị từ chối và ghi audit; giới hạn số dòng từ chối mỗi task.
- Audit: chuỗi sha256(prev+body); đầu chuỗi giống nhau trên SQLite và PG.
- Sao lưu PG → SQLite trong một giao dịch REPEATABLE READ READ ONLY + sha256. `_redact` chỉ giữ host:port/dbname.
- Đường gộp lô P6c: `submit_many` (≤5000), `claim_many`/`complete_many` (≤16), `run_batch`/`drain_batch`. 24,900 việc: PG cục bộ 23,2 s; ngưỡng 60 s giữ nguyên. Đường đơn trên PG ~84 s (3 commit/việc), test đường đơn bỏ qua trên PG có ghi lý do, không hạ chuẩn.
- Kiểm thử 5a220ba: PG 318/0 lỗi/1 skip; SQLite 305/0/63; forum 195/0/38.

## 7. Link Mẫu 368
- Bản tĩnh, chỉ đọc: `sandbox/6789-quant-lab/linkmau-368/` (index.html, 368/{index,board,office}.html, manifest/office/report/handoff JSON, SHA256SUMS), phục vụ tại `/sbt-view/` khi CFPQ_MOUNT=1, header `X-Robots-Tag: noindex, nofollow` (`services/forum/asgi.py`).
- 10 Link Con giữ nguyên; Link Con 7 dành cho Evidence 87783.
- Chuyển sang dữ liệu động: **tạm dừng** vì đụng Backend.

## 8. Nhánh codex/* đã thấy (chỉ đọc)
codex/148-notion-bridge, 154-worker (f784445, 2026-12-12), cfp-website-security-only-20261121, forum-password-recovery, hub69-nvidia-readiness, hub69-results-sandbox (4a30835), hub69-windows-sandbox-20261121, issue-148-provider-notion, issue156-openapi-readonly (383ffcf), office-mobile-integration, office-sandbox-overlay-20261121 (7b6d8a4), openai-hstdn-v1-20261017, pr236-security-only-20261121, product-social-20261103, si-office-manifest-e994ea8, si-office-p0-draft-20261013, unified-archive-index-p0-20261113, website-numeric-skeleton-20261102; codex1/issue154-commerce-read, codex1/p0-forum-foundation-audit-20261026.
PR mở liên quan: #195 (claude/gallant-carson, 123 tệp services/forum, HOLD), #203 (hub69-working-office), #262 (codex/154-worker), #241, #253, #258–#261, #263.

## 9. HUB 69 (chỉ đọc, chưa nối gì)
Trên p6: HUB69.md (309 dòng, "Canonical Gateway duy nhất", P0 Baseline LOCKED), 69/index.html (14 dòng), website/69.md (74 dòng). Nhánh claude/cfp-hub-69-automation-ep0rqz @ 25c9944. Nối Văn phòng với HUB 69 = liên kết tới /69/, không xây mới.

## 10. Việc dang dở
1. 87783 kiểm 5a220ba (gộp lô) và 4 bảng cfpq_gw3.
2. Đo độ trễ Supabase thật cho 24,900 việc.
3. DB role riêng cho Gateway 3.0 (sau khi thống nhất schema/quyền).
4. Hợp nhất với sandbox/6789-quant-lab-p0 (c2ab8d3).
5. Link Mẫu 368 dữ liệu động; ma trận tác nhân 6789/6788/6776 (cần Anh duyệt).
6. Khung nhân rộng 5 Nhóm / 10 Chương / 366 Team Ngày / 249×10×10 / 200 Dự án gốc (thiếu nguồn 249 và 200).
7. 3 mô hình gốc: deploy sau khi hợp nhất và kiểm chứng.
8. Liên kết HUB 69.

## Lệnh kiểm
```
cd sandbox/6789-quant-lab && python -m pytest -p no:cacheprovider tests
CFPQ_TEST_PG_URL=postgresql+psycopg://<user>@<host>:<port>/<db> python -m pytest -p no:cacheprovider tests
```
