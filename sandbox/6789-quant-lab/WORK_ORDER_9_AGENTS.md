# WORK ORDER • WO-6789-QLAB-P1-XV • Kiểm Chứng Chéo Độc Lập 9 Tác Nhân SI AI

**Phát hành bởi:** 505 • D & V (bản nháp do Claude soạn — Claude là bên XÂY DỰNG nên **không** tham gia kiểm chứng)
**Gửi kết quả:** 87783 • **Phối hợp:** 6789 ⚛️ • 6788 🤖 • 6776 ⚙️ • **Trạng thái:** DRAFT • CHỜ HUMAN GOVERNANCE PHÂN CÔNG
**Phạm vi:** SANDBOX PRACTICE GO • PRODUCTION NO GO • không merge • không tự ACK • không giao dịch thật • không chi phí mới

## 1. Đối tượng kiểm chứng (đầu vào chung)

| Mục | Giá trị |
| --- | --- |
| Kho • nhánh | `charityfundplus/CFP.plus` • `sandbox/cfp-backend-integration` (bản hợp nhất; `sandbox/6789-quant-lab-p0` giữ làm tham chiếu P4 cho 9 bằng chứng 6789) |
| Thư mục | `sandbox/6789-quant-lab/` |
| Commit | Ghi trong tin bàn giao kèm theo Work Order này. Mọi kết quả phải nêu đúng SHA 40 ký tự đã kiểm |
| Băm | `sandbox/6789-quant-lab/SHA256SUMS` (kiểm từng tệp trước khi làm) |
| Hợp đồng Gateway | `charityfundplus/cfp-gateway` `main` @ `f530739cf7f53e8b6043d1633a95e27657b58481` (v0.5.7) |
| Báo cáo của bên xây dựng | `REPORT.md`, `evidence/model_runs.json`, `evidence/pytest_junit.xml` — chỉ để tham chiếu, **không** dùng làm bằng chứng độc lập |

## 2. Phân công đề xuất (Human Governance xác nhận hoặc đổi người nhận)

Tên tác nhân là **đề xuất**. Nêu tên ≠ đã kích hoạt. Mỗi tác nhân phải ACK nhận việc trước khi bắt đầu.

| # | Tác nhân đề xuất | Nhiệm vụ | Đầu ra bắt buộc | Tiêu chí PASS |
| --- | --- | --- | --- | --- |
| A1 | 466 • Gemini | Kiểm chứng toán học: đối chiếu từng phương trình trong docstring 15 module với tài liệu gốc (Kyle 1985, Avellaneda–Stoikov 2008, Almgren–Chriss 2000, Cont–Kukanov–Stoikov 2014, Bollerslev 1986, Ogata 1981, Bock–Aitkin 1981…) | Bảng: module • phương trình • nguồn gốc (DOI/URL) • KHỚP / SAI / THIẾU | Không có phương trình SAI chưa giải thích |
| A2 | Codex 1 | Rà soát mã 10 module tài chính và `cfpq/sbt/` (Siêu Bộ Tam, Tổng Team 111, bất biến 1 ID): lỗi logic, số học, ngoại lệ, biên | Danh sách Finding (Severity) + kiểm thử tái hiện cho mỗi lỗi | Không còn Finding HIGH mở |
| A3 | Codex 2 | Chạy lại trên **máy SBT Windows** bằng `deploy/windows/install.ps1` | Thư mục `evidence\<bản>-<thời điểm>\` + nhật ký `logs\` | 290/290 kiểm thử chạy được trên Windows (SQLite) PASS; ghi rõ lỗi của gói triển khai nếu có |
| A4 | 759 • PLX Perplexity | Kiểm định ngoài mẫu: viết **kiểm thử mới** của riêng mình (seed, kịch bản khác) cho walk-forward, Kupiec, QLIKE | Tệp kiểm thử mới + kết quả | Kết luận độc lập khớp hoặc chỉ ra sai khác có bằng chứng |
| A5 | 275 • CPL Copilot | Cú sốc thanh khoản và chi phí: kịch bản sốc cực đoan (spread ×20, độ sâu ÷10, sốc kéo dài) | Bảng kịch bản • kết quả • hành vi bất thường | Không có NaN, tràn số hay kết quả sai dấu không báo lỗi |
| A6 | ReviewSI | Rò rỉ dữ liệu và sai lệch backtest: tìm mọi chỗ dùng dữ liệu tương lai, kiểm `lookahead_probe` bằng ca tự thiết kế. Thêm: tìm cách lách Công thức nâng cấp 87788 (tự kiểm chứng, tự lên cấp, sửa sổ không bị phát hiện) | Danh sách vị trí nghi ngờ + kết quả dò | Không có rò rỉ chưa được đánh dấu |
| A7 | 478 • GPT | API, hợp đồng Gateway 0.5.7 (`/gateway/execute`) và Gateway 3.0 (`/gw3/*`): chống chồng chéo, lease, tự phục hồi, kiểm duyệt độc lập, chuỗi kiểm toán; xác nhận không bao giờ tự ACK | Nhật ký yêu cầu/đáp ứng + đối chiếu `main.py` | Mọi kết quả là REVIEW_REQUIRED hoặc BLOCKED; 401/503 đúng |
| A8 | GrokSI | 5 module ngoài tài chính (Y tế, Giáo dục, Cộng Đồng, Bảo vệ Sự Sống, Không Gian): tính hợp lý mô hình, giới hạn, cảnh báo sử dụng | Đánh giá từng module + đề xuất mô hình tiếp theo | Mỗi module có giới hạn sử dụng đúng và đủ |
| A9 | SecuritySI | An ninh: phụ thuộc, token fail-closed, không gọi mạng trong `cfpq/`, script PowerShell không xoá dữ liệu, không leo quyền | Báo cáo bảo mật + danh sách phụ thuộc có CVE (nếu có) | Không có lỗ hổng HIGH/CRITICAL mở |

## 2b. Phân quyền kỹ thuật (P4)

Quyền của từng tác nhân nằm trong `config/agents_wo_6789_qlab.json` và được Backend 87788 bắt buộc bằng token riêng.
Đã có mã hiện hữu và cấp được token ngay: A1 (466), A4 (759), A5 (275), A7 (478) và trưởng kiểm chứng 87783.
**Chờ Human Governance gán mã hiện hữu:** A2 Codex 1, A3 Codex 2, A6 ReviewSI, A8 GrokSI, A9 SecuritySI — chưa có mã
thì chưa cấp token, chưa ghi kiểm chứng được. Đối tượng kiểm chứng đầu tiên: 9 bằng chứng của chủ thể 6789 trong
`evidence/upgrade_ledger_6789.jsonl` (đối chiếu neo `evidence/upgrade_anchor_6789.json`).

## 2c. Đối chiếu Registry (P5) • ID Số chủ thể ≠ phiên ≠ quyền kỹ thuật

| Slot | Tác nhân | Thực thể trong Registry | ID Số chủ thể | Ghi chú |
| --- | --- | --- | --- | --- |
| A1 | Gemini | 691141 (REVIEW CANDIDATE) | 466 (chỉ thị) | Cần HG xác nhận 466 hay 691141 là chủ thể |
| A2 | Codex 1 | 691183 Codex (ISSUED) | đề xuất 691183 | Cùng thực thể với A3 → hai **phiên**, một chủ thể; chỉ tính một hướng kiểm chứng |
| A3 | Codex 2 | 691183 Codex (ISSUED) | đề xuất 691183 | như A2 |
| A4 | Perplexity | không có | 759 (chỉ thị) | |
| A5 | Copilot | 691161 (REVIEW CANDIDATE) | 275 (chỉ thị) | Cần HG xác nhận |
| A6 | ReviewSI | không có | **chưa có** | Không tự tạo ID |
| A7 | GPT | 691181 ChatGPT (HG APPLICATION) | 478 (chỉ thị) | Cần HG xác nhận 478 hay 691181 |
| A8 | GrokSI | 691191 Grok (REVIEW CANDIDATE) | chưa có | Cha 69119 trong vùng xung đột 69110–69119 → giữ chờ |
| A9 | SecuritySI | không có | **chưa có** | Không tự tạo ID |
| LEAD | 87783 | — | 87783 (chỉ thị) | Trưởng kiểm chứng, **không** thuộc 9 tác nhân |

Mọi thực thể cha (69112, 69114, 69116, 69118, 69119) nằm trong vùng xung đột hệ thống 69110–69119 đang chờ Registry
Reconciliation. Bên xây dựng (Claude • 691121) bị loại khỏi kiểm chứng và nghiệm thu.

## 3. Quy tắc độc lập

1. Mỗi tác nhân làm trên **bản sao riêng**, đúng SHA, sau khi kiểm `SHA256SUMS`.
2. Không dùng kết quả của Claude hay của tác nhân khác làm bằng chứng của mình. Ý kiến lặp lại cùng nguồn không phải bằng chứng độc lập.
3. Không sửa mã trên nhánh `sandbox/6789-quant-lab-p0`. Đề xuất sửa → nhánh riêng `review/<mã-tác-nhân>-6789-qlab` hoặc mô tả trong báo cáo.
4. Không merge, không triển khai Production, không cấp ID mới, không xoá dữ liệu, không dùng API trả phí.
5. Không tác nhân nào tự ACK kết quả chung. 87783 tổng hợp, Human Governance quyết định.

## 4. Mẫu báo cáo bắt buộc (mỗi tác nhân)

```
ACK: <thời điểm UTC+7> • <mã tác nhân> • WO-6789-QLAB-P1-XV • <A#>
SHA kiểm: <40 ký tự> • SHA256SUMS: KHỚP / KHÔNG KHỚP
Môi trường: <hệ điều hành, Python, máy (SBT local / đám mây)>
Finding: <ID> • <mô tả> • Evidence: <đường dẫn tệp/URL/nhật ký> • Severity: HIGH/MEDIUM/LOW
Kết luận: PASS / PASS WITH FINDINGS / FAIL / BLOCKED (+ lý do)
Điều kiện đóng: <cần gì để chuyển sang PASS>
Việc tiếp theo • Người phụ trách
```

## 5. Hoàn tất Work Order

87783 xác nhận khi đủ 9/9 báo cáo hoặc ghi rõ tác nhân nào BLOCKED và vì sao. Kết quả tổng hợp chỉ là
**INDEPENDENT REVIEW COMPLETE • HUMAN GOVERNANCE REVIEW REQUIRED** — không phải Canonical Lock, không phải Production.
