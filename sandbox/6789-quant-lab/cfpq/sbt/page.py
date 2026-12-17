"""Trang Website và Link Mẫu cho Siêu Bộ Tam (bản Sandbox, chỉ đọc).

Trang dựng từ dữ liệu backend (không viết tay), theo khuôn trang ID tĩnh của CFP.plus (`/{ID}/index.html` dùng
`../styles.css`). Mỗi trang ghi rõ SANDBOX DRAFT • PRODUCTION NO GO. Không có nút ghi, form hay ACK.
`export_static` chỉ ghi ra thư mục được chỉ định (không ghi vào gốc website), để người đủ quyền review trước.
"""

from __future__ import annotations

import html
from pathlib import Path

from .model import BRANCHES

BRANCH_LABEL = {"6789": "6789 ⚛ Siêu Lượng Tử", "6788": "6788 🤖 Siêu Trí Tuệ", "6776": "6776 ⚙ Siêu Phần Mềm"}


def _e(x: object) -> str:
    return html.escape(str(x), quote=True)


def render_sbt_page(d: dict) -> str:
    """HTML cho 1 Siêu Bộ Tam từ kết quả `SbtStore.get_sbt` (đã kiểm 1 ID = 1 SBT = 1 Team = 1 Link Mẫu = 1 Website)."""
    i = _e(d["id"])
    rows = []
    for b in sorted(BRANCHES):
        lead = d["branches"].get(b, "")
        team = ", ".join(f"{_e(m['agent'])} ({_e(m['role'])})" for m in d["team"].get(b, [])) or "chưa có"
        rows.append(f"<tr><td>{_e(BRANCH_LABEL.get(b, b))}</td><td>{_e(lead)}</td><td>{team}</td></tr>")
    missions = "".join(f"<li>{_e(m['title'])} <small>(nhân bản từ: {_e(m['cloned_from'] or 'Team gốc')})</small></li>"
                       for m in d["missions"]) or "<li>chưa có</li>"
    chapter = d["chapter"] if d.get("chapter") is not None else f"{d['chapter_by_first_digit']} (theo chữ số đầu)"
    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex">
<title>{i} • Siêu Bộ Tam • CFP+ (Sandbox)</title>
<link rel="stylesheet" href="../styles.css">
</head>
<body>
<header class="site-header"><a class="brand" href="/">CFP+</a></header>
<main>
<section class="hero"><p class="eyebrow">ID Số {i} • {_e(d['status'])} • SANDBOX PRACTICE GO • PRODUCTION NO GO</p>
<h1>Siêu Bộ Tam {i}</h1>
<p class="lead"><strong>1 ID Số = 1 Siêu Bộ Tam = 1 Team chủ nhà = 1 Link Mẫu = 1 Website</strong></p>
<p><strong>Team chủ nhà:</strong> {_e(d['host_team'])} • <strong>Link Mẫu:</strong> <a href="{_e(d['link_mau'])}">{_e(d['link_mau'])}</a>
 • <strong>Website:</strong> {_e(d['website'])}</p>
<p><strong>Chương:</strong> {_e(chapter)} • <strong>Nhóm (chữ số đầu):</strong> {_e(d['group_by_first_digit'])}</p></section>
<section class="section panel"><h2>Ba nhánh ngang quyền • Team trong Team</h2>
<table><thead><tr><th>Nhánh</th><th>Dẫn dắt</th><th>Thành viên hỗ trợ</th></tr></thead><tbody>
{''.join(rows)}
</tbody></table></section>
<section class="section"><h2>Nhiệm vụ (Team nhân bản theo nhiệm vụ)</h2><ul>{missions}</ul></section>
<section class="section panel"><h2>Trạng thái</h2><p>Bản Sandbox dựng tự động từ backend. Chưa Governance Approved,
chưa Canonical Locked. Quyết định 3/3 nhánh chỉ chuyển Human Governance, không tự ACK.</p></section>
</main>
<footer><p>CFP+ • Siêu Bộ Tam {i} • Only Plus+ For Life</p></footer>
</body>
</html>
"""


def export_static(store, ids: list[str], out_dir: str | Path) -> list[Path]:
    """Ghi `{out_dir}/{ID}/index.html` cho từng Siêu Bộ Tam đã có trong backend. Không ghi đè tệp đã có."""
    out, written = Path(out_dir), []
    for i in ids:
        p = out / i / "index.html"
        if p.exists():
            raise FileExistsError(f"{p} đã tồn tại, không ghi đè")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(render_sbt_page(store.get_sbt(i)), encoding="utf-8")
        written.append(p)
    return written
