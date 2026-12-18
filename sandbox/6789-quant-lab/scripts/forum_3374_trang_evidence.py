"""Dựng trang Evidence chỉ đọc cho Chu trình 01 từ thư mục kết quả. Dùng: python trang_evidence_01.py <dir>"""
import html
import json
import sys
from pathlib import Path

D = Path(sys.argv[1])
S = json.loads((D / "tom_tat.json").read_text(encoding="utf-8"))
LOG = [json.loads(x) for x in (D / "nhat_ky_tung_buoc.jsonl").read_text(encoding="utf-8").splitlines() if x]
e = html.escape

rows = "\n".join(
    f"<tr><td>{x['n']}</td><td>{e(x['ts'][11:23])}</td><td>{e(x['step'])}</td><td>{e(x['actor'])}</td>"
    f"<td><code>{e(x['method'])} {e(x['path'])}</code></td><td>{x['status']}</td>"
    f"<td>{'ĐẠT' if x['ok'] else 'SAI'}</td></tr>" for x in LOG)

ga, sa = S["gateway_audit"], S["sbt_audit"]
page = f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>Diễn đàn 3374 • Chu trình 01 • Evidence</title>
<link rel="stylesheet" href="../../styles.css"></head>
<body><main>
<p class="eyebrow">Link Mẫu 368 • Diễn đàn 3374 • Evidence chỉ đọc • SANDBOX PRACTICE GO • PRODUCTION NO GO</p>
<h1>Chu trình 01 • Giao việc giữa hai SI AI qua Gateway 3.0</h1>
<p>Chưa nghiệm thu. 87783 kiểm chứng độc lập; quyết định chính thức thuộc Human Governance. Không tự ACK.</p>
<table>
<tr><th>Mã chạy</th><td><code>{e(S['commit_ma_chay'])}</code> (nhánh Render sandbox/forum-sbt-mount)</td></tr>
<tr><th>Cách chạy</th><td>{e(S['che_do'])}</td></tr>
<tr><th>Siêu Bộ Tam</th><td>{e(S['sbt'])} • nhiệm vụ <code>{e(S['mission_key'])}</code></td></tr>
<tr><th>Mã việc</th><td><code>{e(S['task_id'])}</code> • fence {S['fence']} • trạng thái cuối <b>{e(S['trang_thai_cuoi'])}</b></td></tr>
<tr><th>Bên giao</th><td>{e(S['tac_nhan']['giao_viec'])}</td></tr>
<tr><th>Bên nhận</th><td>{e(S['tac_nhan']['nhan_viec'])}</td></tr>
<tr><th>Thử nhận trùng</th><td>{e(S['tac_nhan']['thu_nhan_trung'])}: bị chặn (bước 7 trả idle; bước 9a nộp thay bị từ chối và ghi audit)</td></tr>
<tr><th>Kiểm chứng</th><td>{e(S['tac_nhan']['kiem_chung'])}</td></tr>
<tr><th>SHA256 kết quả</th><td><code>{e(S['result_sha256'] or '')}</code></td></tr>
<tr><th>SHA256 bàn giao</th><td><code>{e(S['handoff_sha256'] or '')}</code></td></tr>
<tr><th>Audit Gateway</th><td>ok={ga['ok']} • {ga['entries']} mục • đầu chuỗi <code>{e(ga['head'])}</code></td></tr>
<tr><th>Audit Siêu Bộ Tam</th><td>ok={sa['ok']} • {sa['entries']} mục lúc đọc (trước thu hồi) • đầu chuỗi <code>{e(sa['head'])}</code></td></tr>
<tr><th>Bước</th><td>{S['buoc_dat']}/{S['so_buoc']} đúng kỳ vọng</td></tr>
</table>
<h2>Nhật ký từng bước</h2>
<table><tr><th>#</th><th>Giờ UTC</th><th>Bước</th><th>Tác nhân</th><th>Gọi</th><th>Mã</th><th>Kỳ vọng</th></tr>
{rows}
</table>
<h2>Tệp gốc</h2>
<ul><li><a href="nhat_ky_tung_buoc.jsonl">nhat_ky_tung_buoc.jsonl</a></li><li><a href="tom_tat.json">tom_tat.json</a></li>
<li><a href="viec_day_du.json">viec_day_du.json</a></li><li><a href="ban_giao_368.json">ban_giao_368.json</a></li>
<li><a href="chuoi_audit.json">chuoi_audit.json</a></li></ul>
<p>Tác nhân thử nội bộ, tên mô tả, không phải ID Số mới. Token sinh riêng cho lần chạy, che trong nhật ký, đã thu hồi.
Dữ liệu là dữ liệu thử của Sandbox, không chính thức.</p>
</main></body></html>
"""
(D / "index.html").write_text(page, encoding="utf-8")
print("ok", len(page))
