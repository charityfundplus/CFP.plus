# CFP+ Backend dùng chung (bản hợp nhất) • 6789 ⚛️ • 6788 🤖 • 6776 ⚙️

> **Hợp nhất 18/12/2026 (phương án A):** một Backend, một Registry, một hệ xác thực (`cfpq/agent_auth.py`), một Gateway 3.0.
> Nền Duet `5a220ba` + Claude Code P5 `c2ab8d3`. Chi tiết, bảng đối chiếu bảo mật và kiểm thử hồi quy: `REPORT.md` (mục HỢP NHẤT),
> `P3_REPORT.md` (Duet), khoá phạm vi: `INTEGRATION_LOCK.md`. Chạy dịch vụ: `CFPQ_API_TOKEN`, `CFPQ_SBT_DB`, `CFPQ_GW3_DB`,
> `CFPQ_HG_TOKEN`, `CFPQ_UPGRADE_DB` (sổ 87788).

## Phần gốc • Quantitative Research Lab (P0)

**SANDBOX PRACTICE GO • PRODUCTION NO GO • HUMAN GOVERNANCE REVIEW REQUIRED**

Phối hợp: 6789 ⚛️ Siêu Lượng Tử • 6788 🤖 Siêu Trí Tuệ • 6776 ⚙️ Siêu Phần Mềm. Báo cáo về 87783.
Mọi kết quả chạy trên **dữ liệu mô phỏng**. Không kết nối sàn, không gửi lệnh, không giao dịch tiền thật
(`cfpq.core.LIVE_TRADING_ENABLED = False`, có kiểm thử khoá cứng). Không gọi API trả phí, không truy cập mạng.

## 10 module tài chính (P0)

| Module | Mô hình | Điều kiện toán học được kiểm | Kiểm chứng độc lập |
| --- | --- | --- | --- |
| `mc_es` | Monte Carlo VaR / ES (chuẩn, Student-t) | α∈(0.5,1), Σ nửa xác định dương, ν>2 | ES khớp công thức đóng (±4 SE); Kupiec POF |
| `garch` | GARCH(1,1) | ω>0, α,β≥0, α+β<1 | Khớp thư viện `arch`; khôi phục tham số thật |
| `hmm` | HMM Gauss, Baum–Welch, Viterbi | hàng ma trận chuyển = 1, σ>0, EM không giảm | Viterbi > 85% đúng; lọc tiến ngoài mẫu |
| `hawkes` | Hawkes nhân mũ (Ogata, MLE) | μ>0, β>0, α/β<1 | Đổi thang thời gian KS; trường hợp Poisson |
| `bayes` | Hồi quy Bayes NIG + Beta-Binomial | V0 xác định dương, a0,b0>0 | Tuần tự ≡ một lần; tiên nghiệm mờ ≈ OLS; phủ 90% ngoài mẫu |
| `kalman` | Kalman + RTS (beta biến thiên) | Q,R,P0 nửa xác định dương, S>0 | Q=0 ≡ OLS; RTS ≡ hậu nghiệm Gauss đồng thời (1e-10) |
| `kyle` | Kyle (1985) một kỳ | Σ0>0, σu>0 | λ, lợi nhuận nội gián, Σ1=Σ0/2, β là phản ứng tốt nhất |
| `ofi` | Order Flow Imbalance (CKS 2014) | dữ liệu L1 hợp lệ | β ∝ 1/độ sâu; R² ngoài mẫu > 0 (HAC) |
| `avellaneda_stoikov` | Tạo lập thị trường A–S | γ,σ,k,A>0, A·dt≤1 | Rủi ro tồn kho thấp hơn chiến lược đối xứng cùng spread |
| `almgren_chriss` | Thực thi tối ưu A–C | η̃=η−γτ/2>0 | λ→0 là TWAP; tối ưu trước 50 nhiễu loạn; mô phỏng khớp E[chi phí] |

## 5 module ngoài tài chính (P1) • ưu tiên Y tế, Giáo dục, Cộng Đồng, Bảo vệ Sự Sống, Không Gian

| Module | Lĩnh vực • Chương (đề xuất) | Kiểm chứng |
| --- | --- | --- |
| `health_seir` | Y tế • 1 Sự Sống | Bảo toàn dân số; kích thước dịch cuối khớp phương trình s∞ = e^{−R0(1−s∞)} |
| `life_cusum` | Bảo vệ Sự Sống • 1 Sự Sống | ARL0 đạt mục tiêu 365 ngày; ARL1 ngắn hơn 10 lần |
| `education_irt` | Giáo dục • Đào tạo • 2 Con Người | Khôi phục tham số câu hỏi; chấm điểm ngoài mẫu r > 0.85; sai số chuẩn hiệu chỉnh đúng |
| `community_queue` | Cộng Đồng Chi Hội • 5 | Erlang C khớp mô phỏng sự kiện rời rạc; số quầy tối thiểu |
| `space_orbit` | Không Gian • 0 | Bảo toàn năng lượng, mô-men động lượng (1e-9); khớp nghiệm Kepler < 1 m |

Mọi kết quả có `compute_class` (CLASSICAL / QUANTUM_SIMULATION / HYBRID_SIMULATION / QPU — QPU bị tắt) và `domain`.
Lộ trình: `ROADMAP.md`. Kiểm chứng chéo: `WORK_ORDER_9_AGENTS.md`. Máy SBT Windows: `deploy/windows/README_WINDOWS.md`.

## P2 • Siêu Bộ Tam và Gateway 3.0 tự chủ (sandbox candidate)

| Thành phần | Tệp | Nội dung |
| --- | --- | --- |
| 1 Siêu Bộ Tam | `cfpq/sbt/model.py` | Ba nhánh ngang quyền 6789 • 6788 • 6776; quyết định cần đủ 3/3; Link Mẫu = Website = `https://cfp.plus/<ID>`; Team chủ nhà mặc định là chính ID |
| 1 Team Siêu Bộ Tam | `cfpq/sbt/model.py` | Team trong Team: mỗi nhánh có Team SBT hỗ trợ; chặn thiếu nhánh, trùng người, mất cân bằng |
| 1 Tổng Team 111 | `cfpq/sbt/model.py` | Đúng 111 Siêu Bộ Tam; độ phủ theo Chương và 5 Nhóm |
| Bất biến 1 ID | `cfpq/sbt/invariants.py` | 1 ID = 1 Siêu Bộ Tam = 1 Team chủ nhà = 1 Link Mẫu = 1 Website; chặn ID chưa có trong danh mục (không cấp mới) |
| Danh mục ID hiện hữu | `cfpq/sbt/existing_ids.py` | Đọc từ kho: thư mục trang, `registry/ai-entity-registry.json`, `registry/<ID>.md`; đánh dấu vùng xung đột 69110–69119 |
| Gateway 3.0 | `cfpq/gw3/` | Python chuẩn + SQLite; giao việc theo năng lực/nhánh; chống chồng chéo; lease tự phục hồi; thử lại có lùi; kiểm toán nối chuỗi băm; sao lưu/khôi phục SHA256; kiểm duyệt độc lập; không tự ACK |

API Gateway 3.0: `POST /gw3/workers`, `POST /gw3/tasks`, `POST /gw3/workers/{id}/run-once`, `POST /gw3/workers/{id}/claim`,
`POST /gw3/tasks/{id}/result`, `POST /gw3/tasks/{id}/review`, `GET /gw3/tasks/{id}`, `POST /gw3/reap`, `GET /gw3/status`.
Lưu bền: `CFPQ_GW3_DB=<đường dẫn tệp .db>`.

## P3 • Công thức nâng cấp 87788

`cfpq/upgrade/` + `UPGRADE_FORMULA_87788.md`: 8 chiều năng lực × 3 nhánh × cấp 0–9; lên cấp chỉ khi có bằng chứng được
kiểm chứng độc lập nhiều vòng, nhiều lớp, nhiều hướng; cấp 7–9 cần Human Governance; sổ tri thức 366 ngày chỉ ghi thêm,
nối chuỗi băm; ba nhánh tự sinh việc hỗ trợ lẫn nhau qua Gateway 3.0; hàng rào tự nâng cấp mặc định từ chối.
API chỉ đọc: `GET /upgrade/formula`, `GET /upgrade/guard/{action}`.

## P4 • Backend 87788 dùng chung toàn hệ thống

`cfpq/upgrade/service.py`, `cfpq/upgrade/store.py`: sổ tri thức bền vững có neo chống thay thế lịch sử, phân quyền tác nhân
theo năng lực bằng token riêng, tích hợp Registry (ID trong kho + `config/governance_codes.json`), Gateway 3.0 và
Backend SBT. API ghi (cần `X-Agent-Token`): `POST /upgrade/evidence`, `POST /upgrade/verify`, `POST /upgrade/revoke`;
đọc: `GET /upgrade/profile/{subject}`, `GET /upgrade/integrity`. Cấp token: `scripts/issue_agent_tokens.py` (máy SBT,
khoá Human Governance, tệp bí mật ngoài kho). Cấu hình 9 tác nhân: `config/agents_wo_6789_qlab.json`.

## P5 • Tự vận hành và nhân rộng Siêu Bộ Tam

- `cfpq/ops/orchestrator.py`: chu kỳ định vị → kiểm tra → phát hiện lỗi → phục hồi → phân công kiểm chứng → phối hợp ba
  nhánh → tích luỹ → đề xuất nâng cấp; mất toàn vẹn → SAFE_MODE (dừng, báo Human Governance, không tự sửa lịch sử).
- Dữ liệu và quyền phân định theo ID (phạm vi nộp của từng tác nhân); ba lớp định danh: ID Số chủ thể • thực thể AI
  trong Registry • phiên `S-…` • token. Nghiệm thu chỉ tới `READY_FOR_HUMAN_GOVERNANCE`, cần PASS của 87783.
- `spawn_mission_team`: nhân bản Team SBT theo nhiệm vụ, nhánh nào cũng được, giữ cân bằng, không cấp ID.
- Báo cáo theo giờ UTC+7: `python scripts/hourly_report.py [--with-tests]`; trên máy SBT chạy kèm `health.ps1`.

Hạ tầng dùng chung: `cfpq/core.py` (phong bì kết quả, SHA256 vào/ra, kiểm ID Số — không cấp ID mới),
`cfpq/sim.py` (trạng thái thị trường calm/volatile/crisis, sổ lệnh L1), `cfpq/backtest.py`
(walk-forward có embargo, dò nhìn trước, chi phí spread + tác động căn bậc hai, cú sốc thanh khoản).

## Chạy

```bash
pip install numpy scipy pandas statsmodels arch scikit-learn pytest fastapi httpx uvicorn
cd sandbox/6789-quant-lab
python -m pytest                       # 353 kiểm thử (290 chạy trên SQLite, 63 cần PostgreSQL)
python scripts/make_evidence.py        # evidence/model_runs.json
CFPQ_API_TOKEN=… uvicorn cfpq.api:app_from_env --factory --port 8000
```

## API cho các Team SBT

| Phương thức | Đường dẫn | Ghi chú |
| --- | --- | --- |
| GET | `/health` | Không cần token |
| GET | `/models` | Danh sách 15 module (lĩnh vực, Chương đề xuất, compute_class) |
| POST | `/models/{name}/run` | `{"owner_id": "<ID Số hiện hữu>", "seed": 42, "params": {...}}` |
| POST | `/work-order` | Định dạng CMP Work Order (theo mẫu `sqz/api.py`); trả `NOT_SELF_ACK` |
| POST | `/gateway/execute` | Nhận nguyên Work Order của cfp-gateway 0.5.7, trả ExecutorResult `REVIEW_REQUIRED` hoặc `BLOCKED` |
| GET | `/gateway/contract` | Kho, tệp, SHA của hợp đồng Gateway đã đối chiếu |

Thiếu `CFPQ_API_TOKEN` → 503 (fail-closed). Sai token → 401. Vi phạm điều kiện toán học → 422.
Hợp đồng `cfp-gateway` 0.5.7 (main @ `f530739…`): **khớp trường, kiểm thử bằng mô hình sao chép**. Gateway ghi
`COMPLETED` khi status là PASS/COMPLETED/SUCCESS, nên adapter luôn trả `REVIEW_REQUIRED` (không tự ACK).
"Gateway 3.0": **NOT VERIFIED** — không tìm thấy trong `main` và 3 nhánh P0 của `cfp-gateway`.
