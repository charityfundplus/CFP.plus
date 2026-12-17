# 6789 ⚛️ • Quantitative Research Lab (P0) • Backend Python dùng chung

**SANDBOX PRACTICE GO • PRODUCTION NO GO • HUMAN GOVERNANCE REVIEW REQUIRED**

Phối hợp: 6789 ⚛️ Siêu Lượng Tử • 6788 🤖 Siêu Trí Tuệ • 6776 ⚙️ Siêu Phần Mềm. Báo cáo về 87783.
Mọi kết quả chạy trên **dữ liệu mô phỏng**. Không kết nối sàn, không gửi lệnh, không giao dịch tiền thật
(`cfpq.core.LIVE_TRADING_ENABLED = False`, có kiểm thử khoá cứng). Không gọi API trả phí, không truy cập mạng.

## 10 module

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

Hạ tầng dùng chung: `cfpq/core.py` (phong bì kết quả, SHA256 vào/ra, kiểm ID Số — không cấp ID mới),
`cfpq/sim.py` (trạng thái thị trường calm/volatile/crisis, sổ lệnh L1), `cfpq/backtest.py`
(walk-forward có embargo, dò nhìn trước, chi phí spread + tác động căn bậc hai, cú sốc thanh khoản).

## Chạy

```bash
pip install numpy scipy pandas statsmodels arch scikit-learn pytest fastapi httpx uvicorn
cd sandbox/6789-quant-lab
python -m pytest                       # 79 kiểm thử
python scripts/make_evidence.py        # evidence/model_runs.json
CFPQ_API_TOKEN=… uvicorn cfpq.api:app_from_env --factory --port 8000
```

## API cho các Team SBT

| Phương thức | Đường dẫn | Ghi chú |
| --- | --- | --- |
| GET | `/health` | Không cần token |
| GET | `/models` | Danh sách 10 module |
| POST | `/models/{name}/run` | `{"owner_id": "<ID Số hiện hữu>", "seed": 42, "params": {...}}` |
| POST | `/work-order` | Định dạng CMP Work Order (theo mẫu `sqz/api.py`); trả `NOT_SELF_ACK` |

Thiếu `CFPQ_API_TOKEN` → 503 (fail-closed). Sai token → 401. Vi phạm điều kiện toán học → 422.
Tương thích HUB 69 / Gateway 3.0: **NOT VERIFIED** (xem `REPORT.md`).
