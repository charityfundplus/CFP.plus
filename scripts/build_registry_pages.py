"""Sinh phần tĩnh theo Registry 1,558 cho website Sandbox: 10 Con của từng Chương, trang Tổng Team 111, khung
366 Team Ngày, cây nền 1.110 (10 Chương + 100 Con + 1.000 Cháu) và danh sách Văn Phòng 146 ID chủ nhà. Chỉ đọc Registry, không cấp ID mới, không gán Team chủ nhà, không kích hoạt gì (DRY-RUN).

Nguồn duy nhất: Registry 1,558 (6789-registry-coverage.json, commit 28eeb03, SHA256 kiểm cứng như
sandbox/6789-quant-lab/scripts/xuat_registry.py). Quyết định Human Governance 20/12/2026 22:24Z: 1.110 nền =
10 Chương + 100 Con + 1.000 Cháu; Tổng Team 111 là cấu trúc riêng; giữ 82 Chuyên trách, 18 vị trí thiếu để HOLD;
không gán ID Tổng SBT khi chưa đối chiếu nguồn (505 là Trung Tâm Tổng Điều Phối, 69 là HUB). 366 Team Ngày đối chiếu
366/366 với Sheet 9397 (366_Team_Ngay!M2:M367); cả 366 ID còn unbound.

    git show 28eeb03:research/quantum-vault/evidence/6789-registry-coverage.json > /tmp/cov.json
    python3 scripts/build_registry_pages.py /tmp/cov.json           # ghi
    python3 scripts/build_registry_pages.py /tmp/cov.json --check   # chỉ kiểm, báo lỗi nếu lệch
"""
from __future__ import annotations

import hashlib
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
REGISTRY_1558_SHA256 = "413ca14a59624155ad43e6772351358efae5d6e1da9ab78fdcf519c1c04c8380"
BEGIN, END = "<!-- registry-1558:begin -->", "<!-- registry-1558:end -->"
NOTE = "SANDBOX PRACTICE GO • PRODUCTION NO GO"
STATUS = {"source_match": "có nguồn", "unbound": "chưa có nguồn", "review_overlap": "đang xem lại"}
MONTH = ("Tháng 1", "Tháng 2", "Tháng 3", "Tháng 4", "Tháng 5", "Tháng 6", "Tháng 7", "Tháng 8", "Tháng 9", "Tháng 10",
         "Tháng 11", "Tháng 12")
CHAPTER = {"0": "Nền Tảng", "1": "Sự Sống", "2": "Con Người", "3": "Ba Quỹ", "4": "Tôn Giáo", "5": "Cộng Đồng",
           "6": "AI & Công Nghệ", "7": "Doanh Nghiệp", "8": "Tổ Chức", "9": "Quốc Gia"}
# Mọi Chương ghi nhóm theo Registry (Chương 0 thuộc Nhóm 000). Thẻ D & V trên lưới 5 Nhóm dẫn tới /505/ (HG 23:47Z).
NO_GROUP_LINE: set[str] = set()

e = lambda x: html.escape(str(x), quote=True)
key = lambda i: (len(i), i)


def load(path: pathlib.Path) -> dict:
    raw = pathlib.Path(path).read_bytes()
    h = hashlib.sha256(raw).hexdigest()
    if h != REGISTRY_1558_SHA256:
        raise SystemExit(f"SHA256 của Registry 1,558 không khớp: {h}")
    return json.loads(raw)["records"]


def has_page(i: str) -> bool:
    return (ROOT / i / "index.html").is_file()


def chip(i: str, rec: dict) -> str:
    st = STATUS.get(rec["status"], rec["status"])
    inner = f'<span class="chapter-id">{e(i)}</span><small>{e(st)}</small>'
    attrs = f'data-id="{e(i)}" data-status="{e(rec["status"])}"'
    if has_page(i):
        return f'<a class="chapter-card" href="/{e(i)}/" {attrs}>{inner}</a>'
    return f'<div class="chapter-card" {attrs}>{inner}</div>'


def by_role(rec: dict, role: str) -> list[str]:
    return sorted((i for i, r in rec.items() if role in r["roles"]), key=key)


def chapter_block(rec: dict, ch: str) -> str:
    con = [i for i in by_role(rec, "Con") if rec[i]["chapter"] == ch]
    if len(con) != 10:
        raise SystemExit(f"Chương {ch}: Registry có {len(con)} Con, cần 10")
    group = rec[ch]["group"]
    line = "" if ch in NO_GROUP_LINE else (
        f'<p data-group="{e(group)}">Chương {e(ch)} thuộc <a href="/0123456789/">Nhóm {e(group)}</a> theo Registry.</p>')
    return (f'{BEGIN}<section class="section" data-registry="con" data-chapter="{e(ch)}"><h2>10 Con của Chương {e(ch)} '
            f'theo Registry</h2>{line}<div class="chapter-grid">{"".join(chip(i, rec[i]) for i in con)}</div>'
            f'<p>Danh sách lấy từ Registry 1,558, không cấp ID mới. ID có trang thì mở được; ID chưa có trang hiển thị '
            f'trạng thái nguồn. Tổng Team 111 xem tại <a href="/tong-team-111/">Tổng Team 111</a>.</p></section>{END}')


def page(title: str, desc: str, eyebrow: str, h1: str, lead: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex">
<meta name="description" content="{e(desc)}">
<title>{e(title)}</title>
<link rel="stylesheet" href="../styles.css">
</head>
<body>
<header class="site-header"><a class="brand" href="/">CFP+</a><nav aria-label="Điều hướng"><a href="/505/">505 • Trung Tâm Tổng Điều Phối</a><a href="/69/">HUB 69</a><a href="/0123456789/">5 Nhóm • 10 Chương</a></nav></header>
<main>
<section class="hero"><p class="eyebrow">{e(eyebrow)}</p><h1>{e(h1)}</h1><p class="lead">{lead}</p></section>
{body}
</main>
<footer><p>CFP+ • 505 • D &amp; V • Phục Vụ Vô Vụ Lợi • Không Của Riêng Ai</p></footer>
</body></html>
"""


def tong_team(rec: dict) -> str:
    ch = [str(d) for d in range(10)]
    ct = by_role(rec, "Chuyên trách")
    rows = []
    for c in ch:
        con = [i for i in by_role(rec, "Con") if rec[i]["chapter"] == c]
        rows.append(f'<section class="section" data-tier="con" data-chapter="{c}"><h3>Chương {c} • {e(CHAPTER[c])}</h3>'
                    f'<div class="chapter-grid">{"".join(chip(i, rec[i]) for i in con)}</div></section>')
    ct_html = "".join(chip(i, rec[i]) for i in ct)
    hold = "".join(f'<div class="chapter-card" data-hold="{n}"><span class="chapter-id">HOLD {n}</span>'
                   f'<small>chưa có ID</small></div>' for n in range(1, 101 - len(ct)))
    body = f"""<section class="section panel" data-tier="tong"><h2>Tầng 1 • Tổng SBT</h2><p data-tong="HOLD">Chưa gán ID Tổng SBT (HOLD) cho tới khi đối chiếu đủ nguồn. <a href="/505/">505</a> là Trung Tâm Tổng Điều Phối, <a href="/69/">69</a> là HUB vận hành, Nhóm 000 giữ nguyên vai trò.</p></section>
<section class="section panel" data-tier="chuong"><h2>Tầng 10 • 10 Chương</h2><div class="chapter-grid">{"".join(chip(c, rec[c]) for c in ch)}</div></section>
<section class="section panel" data-tier="con-all"><h2>Tầng 100 • 100 Con</h2><p>Mỗi Chương 10 Con theo Registry (vai Con).</p></section>
{"".join(rows)}
<section class="section panel" data-tier="chuyen-trach"><h2>{len(ct)} SBT Chuyên trách • {100 - len(ct)} vị trí HOLD</h2><p>{len(ct)} ID mang vai Chuyên trách trong Registry. {100 - len(ct)} vị trí còn thiếu để HOLD, không cấp ID mới, không lấy ID từ vai khác.</p><div class="chapter-grid">{ct_html}{hold}</div></section>
<section class="section"><p>Cấu trúc DRY-RUN, chưa kích hoạt, chưa gán Team chủ nhà, chưa nghiệm thu. Nguồn: Registry 1,558 (SHA256 413ca14a…). Kết quả đạt chỉ là đề xuất, chuyển Human Governance.</p></section>"""
    return page("Tổng Team 111 • CFP+ (Sandbox)", "Tổng Team 111: 1 Tổng SBT (HOLD) + 10 Chương + 100 Con theo Registry; "
                f"{len(ct)} Chuyên trách, {100 - len(ct)} vị trí HOLD.", f"TỔNG TEAM 111 • {NOTE}",
                "Tổng Team 111 Siêu Bộ Tam", "1 Tổng SBT (HOLD) + 10 Chương + 100 Con, theo Registry 1,558. "
                "Cấu trúc riêng, tách khỏi 1.110 nền (10 Chương + 100 Con + 1.000 Cháu).", body)


def team_ngay(rec: dict) -> str:
    days = by_role(rec, "Ngày")
    if len(days) != 366:
        raise SystemExit(f"Registry có {len(days)} ID Ngày, cần 366")
    secs = []
    for m in range(1, 13):
        mm = f"{m:02d}"
        ds = [i for i in days if i[:2] == mm]
        secs.append(f'<section class="section" data-month="{mm}"><h3>{MONTH[m - 1]} • {len(ds)} ngày</h3>'
                    f'<div class="chapter-grid">{"".join(chip(i, rec[i]) for i in ds)}</div></section>')
    body = ('<section class="section panel"><h2>Khung 366 Team Ngày</h2><p>366 ID Ngày (MMDD) lấy từ Registry 1,558, '
            'khớp 366/366 với Sheet 9397 (366_Team_Ngay). Cả 366 ID chưa có nguồn gắn vai (unbound), chưa gán Team chủ '
            'nhà, chưa kích hoạt. Khung DRY-RUN để chờ Human Governance chỉ định.</p></section>' + "".join(secs))
    return page("366 Team Ngày • CFP+ (Sandbox)", "Khung 366 Team Ngày theo 366 ID Ngày trong Registry 1,558 (DRY-RUN).",
                f"366 TEAM NGÀY • {NOTE}", "366 Team Ngày", "366 ngày, mỗi ngày một ID có sẵn trong Registry. "
                "Không cấp ID mới.", body)


def nen_1110(rec: dict) -> str:
    cons = by_role(rec, "Con")
    chau = by_role(rec, "Cháu")
    if len(cons) != 100 or len(chau) != 1000:
        raise SystemExit(f"Registry có {len(cons)} Con, {len(chau)} Cháu; cần 100 và 1.000")
    secs = []
    for c in (str(d) for d in range(10)):
        parts = []
        for k in (i for i in cons if rec[i]["chapter"] == c):
            kids = [i for i in chau if i[:2] == k]
            if len(kids) != 10:
                raise SystemExit(f"Con {k}: Registry có {len(kids)} Cháu, cần 10")
            parts.append(f'<details data-con="{e(k)}"><summary>Con {e(k)} • 10 Cháu</summary>'
                         f'<div class="chapter-grid">{"".join(chip(i, rec[i]) for i in kids)}</div></details>')
        secs.append(f'<section class="section" data-chapter="{c}"><h2>Chương {c} • {e(CHAPTER[c])}</h2>'
                    f'<div class="chapter-grid">{chip(c, rec[c])}</div>{"".join(parts)}</section>')
    st = {k: sum(1 for i in chau if rec[i]["status"] == k) for k in ("source_match", "unbound", "review_overlap")}
    body = ('<section class="section panel"><h2>Cây nền 1.110</h2><p>10 Chương (0–9), 100 Con (00–99, mỗi Chương 10), '
            '1.000 Cháu (000–999, mỗi Con 10, hai chữ số đầu là Con). Theo Registry 1,558: Cháu có nguồn '
            f'{st["source_match"]}, chưa có nguồn {st["unbound"]}, đang xem lại {st["review_overlap"]}. Không cấp ID mới, '
            'chưa kích hoạt, chưa gán Team chủ nhà. Tổng Team 111 là cấu trúc riêng: <a href="/tong-team-111/">Tổng '
            'Team 111</a>.</p></section>' + "".join(secs))
    return page("1.110 • 10 Chương • 100 Con • 1.000 Cháu • CFP+ (Sandbox)",
                "Cây nền 1.110 theo Registry 1,558: 10 Chương, 100 Con, 1.000 Cháu (DRY-RUN).", f"NỀN 1.110 • {NOTE}",
                "10 Chương • 100 Con • 1.000 Cháu", "Cây nền 1.110 của CFP+, lấy nguyên từ Registry.", body)


def van_phong_146() -> str:
    sys.path.insert(0, str(ROOT))
    from services.forum import hosts
    ids = hosts.eligible()
    groups = {}
    for i in ids:
        groups.setdefault(i[0], []).append(i)
    secs = []
    for c in sorted(groups):
        cards = "".join(
            f'<div class="chapter-card" data-host="{e(i)}"><span class="chapter-id">{e(i)}</span>'
            f'<small>{"<a href=" + chr(34) + "/" + e(i) + "/" + chr(34) + ">Trang</a> • " if has_page(i) else ""}'
            f'<a href="/_internal/office/{e(i)}/">Văn Phòng</a></small></div>' for i in groups[c])
        secs.append(f'<section class="section" data-chapter="{e(c)}"><h3>Chữ số đầu {e(c)} • {len(groups[c])} ID</h3>'
                    f'<div class="chapter-grid">{cards}</div></section>')
    body = (f'<section class="section panel"><h2>{len(ids)} ID đủ điều kiện làm chủ nhà</h2><p>Theo danh mục Backend: có '
            'trang ID, ngoài dải xung đột 69110–69119 (riêng 368 theo quyết định Human Governance 17/12/2026). Đủ điều '
            'kiện chưa phải đã mở Văn Phòng, chưa phải SBT đã kích hoạt. Trạng thái mở Văn Phòng đọc trực tiếp tại '
            '<a href="/api/office/hosts">/api/office/hosts</a>. Mở Văn Phòng cần đăng nhập và quyền theo vai.</p></section>'
            + "".join(secs))
    return page(f"Văn Phòng {len(ids)} ID chủ nhà • CFP+ (Sandbox)", f"Danh sách {len(ids)} ID đủ điều kiện làm chủ nhà "
                "Văn Phòng Siêu Bộ Tam (Sandbox).", f"VĂN PHÒNG {len(ids)} ID CHỦ NHÀ • {NOTE}",
                f"Văn Phòng {len(ids)} ID chủ nhà", "Mỗi ID chủ nhà có trang và Văn Phòng riêng trong Sandbox.", body)


# Trang ID theo HG 21/12/2026 05:22Z (phương án 3): chỉ ID hiện hữu có nguồn Registry chính thức (source_match) và có
# mã điều phối Human Governance trong config/governance_codes.json. ID thiếu nguồn (505, 58, 4498, 500 …) KHÔNG sinh trang.
ID_PAGES = ("6776", "6789", "6788")
GOV_CODES = ROOT / "sandbox" / "6789-quant-lab" / "config" / "governance_codes.json"
BRANCH_MARK = {"6789": "⚛", "6788": "🤖", "6776": "⚙"}


def trang_id(i: str, rec: dict) -> str:
    r = rec.get(i)
    if r is None or r["status"] != "source_match":
        raise SystemExit(f"{i}: không có nguồn Registry chính thức (source_match), không sinh trang")
    gov = json.loads(GOV_CODES.read_text(encoding="utf-8"))["codes"].get(i)
    if not gov:
        raise SystemExit(f"{i}: không có mã điều phối Human Governance")
    ten = gov.split(" • ")[0]
    nguon = [x.split(":", 1)[1] if ":" in x else x for x in r["sources"]]
    c = r["chapter"]
    others = "".join(f'<a href="/{e(b)}/">{e(b)} {e(BRANCH_MARK[b])}</a> ' for b in ID_PAGES if b != i)
    body = f"""<section class="section panel" data-id-nguon="{e(r['status'])}"><h2>Định danh theo Registry</h2>
<dl><dt>ID Số</dt><dd>{e(i)}</dd><dt>Vai trong Registry</dt><dd>{e(", ".join(r["roles"]))}</dd>
<dt>Chương</dt><dd><a href="/{e(c)}/">Chương {e(c)} • {e(CHAPTER[c])}</a></dd><dt>Nhóm</dt><dd>{e(r["group"])}</dd>
<dt>Nguồn Registry</dt><dd>{e("; ".join(nguon))} ({e(STATUS[r["status"]])})</dd>
<dt>Mã điều phối Human Governance</dt><dd>{e(gov)}</dd></dl></section>
<section class="section"><h2>Siêu Bộ Tam • ba nhánh ngang quyền</h2><p>{e(i)} {e(BRANCH_MARK.get(i, ""))} là một nhánh của Siêu Bộ Tam,
ngang quyền với {others}. Quyết định chung cần đủ 3/3 nhánh.</p></section>
<section class="section"><h2>Team chủ nhà • Link Mẫu • Văn Phòng</h2><div class="chapter-grid">
<a class="chapter-card" href="/_internal/linkmau/{e(i)}/"><strong>Link Mẫu {e(i)}</strong><small>danh mục công trình</small></a>
<a class="chapter-card" href="/_internal/office/{e(i)}/"><strong>Văn Phòng {e(i)}</strong><small>10 Link Con</small></a>
<div class="chapter-card" data-sbt="CHUA_KICH_HOAT"><strong>SBT • Team chủ nhà</strong><small>có trang nên đủ điều kiện làm chủ
nhà; bản ghi SBT, Team, nhiệm vụ và tác nhân chờ Human Governance, kiểm tại /sbt-api/sbt/kich-hoat/{e(i)}</small></div></div>
<p><strong>Listed ≠ Authorized ≠ Active.</strong> Chưa kích hoạt, Worker TẮT, không cấp ID mới. LIVE: NO.</p></section>"""
    return page(f"{i} • {ten} • CFP+ (Sandbox)", f"CFP+ {i} • {ten} • {', '.join(r['roles'])} • Chương {c} • Nhóm "
                f"{r['group']} • theo Registry 1,558.", f"ID {i} • {NOTE}", f"{i} {BRANCH_MARK.get(i, '')} {ten}".strip(),
                f"<strong>{e(', '.join(r['roles']))} • Chương {e(c)} • Nhóm {e(r['group'])}</strong> • theo Registry 1,558 và "
                "mã điều phối Human Governance.", body)


# Trang đặc cách theo quyết định Human Governance 21/12/2026 05:48Z mục 1: ID 58 phương án A, đặc cách xuyên suốt
# 5 Nhóm • 10 Chương. Giữ nguyên dữ liệu xung đột để kiểm chứng (mục 5): Registry 9397 và Registry 1,558 ghi khác nhau.
# Không cấp mã con cho "Nhánh Con của 58" (9397 dòng 101). Bộ Tam cơ động 4498 • 58 • 505 hiện diện theo chức năng
# trong ba nhánh, không nhân bản ID, không thêm chủ nhà.
DAC_CACH = {
    "58": {"ten": "Luật Thép & Quy Chuẩn Bất Biến",
           "hg": "Human Governance 21/12/2026 05:48Z mục 1: ID 58 chọn phương án A, đặc cách xuyên suốt 5 Nhóm • 10 Chương",
           # 87728 nghiệm thu 21/12/2026 23:17Z: ô E41 đã ghi thật theo duyệt HG (87783 kiểm 22:56Z); ghi kèm giá trị cũ.
           "r9397": "Sheet 9397, Registry_SBT_Co_So dòng 41 (STT 40): Luật Thép & Quy Chuẩn Bất Biến • Chuyên Trách • "
                    "Đặc cách • xuyên suốt 5 Nhóm • 10 Chương (ghi 21/12/2026 theo duyệt Human Governance; trước ghi "
                    "000 • Chương 0)",
           # 87783 (21/12/2026 06:27Z): thêm dòng 101 của 9397 (Nhánh Con của 58, 135 • Chương 5), giữ nguyên để kiểm chứng.
           "r9397_con": "Sheet 9397, Registry_SBT_Co_So dòng 101 (STT 100): Diễn Đàn Tiếng Nói Cộng Đồng Cơ Sở • Nhánh "
                        "Con của 58 • 135 • Chương 5 (Cộng Đồng) • ID Cha 58 • chờ ID con, chưa cấp mã con (chỉ đạo 07/12)"},
}


def trang_dac_cach(i: str, rec: dict) -> str:
    d = DAC_CACH[i]
    r = rec.get(i)
    if r is None:
        raise SystemExit(f"{i}: không có trong Registry 1,558, không sinh trang")
    c = r["chapter"]
    chuong = " • ".join(f'<a href="/{k}/">{k}</a>' for k in sorted(CHAPTER))
    body = f"""<section class="section panel" data-id-nguon="hg-dac-cach"><h2>Định danh</h2>
<dl><dt>ID Số</dt><dd>{e(i)}</dd><dt>Tên</dt><dd>{e(d["ten"])}</dd>
<dt>Vị trí</dt><dd>Đặc cách xuyên suốt 5 Nhóm • 10 Chương ({e(d["hg"])})</dd></dl></section>
<section class="section"><h2>Nguồn và dữ liệu xung đột (giữ nguyên để kiểm chứng)</h2><ul>
<li>{e(d["r9397"])}</li>
<li>{e(d["r9397_con"])}</li>
<li>Registry 1,558: {e(", ".join(r["roles"]))} • Chương {e(c)} • Nhóm {e(r["group"])} ({e(STATUS[r["status"]])})</li>
</ul><p>Hai nguồn ghi khác nhóm và chương. Trang này theo quyết định đặc cách của Human Governance, không sửa nguồn gốc.</p></section>
<section class="section"><h2>Xuyên suốt 5 Nhóm • 10 Chương</h2><p><a href="/505/">D &amp; V</a> • <a href="/000/">000</a> •
<a href="/0123456789/#nhom-135">135</a> • <a href="/0123456789/#nhom-246">246</a> • <a href="/0123456789/#nhom-789">789</a></p>
<p>Chương {chuong}</p>
<p>Bộ Tam Tổng Team SBT cơ động <a href="/bo-tam-co-dong/">4498 • 58 • 505</a> hiện diện theo chức năng trong cả ba nhánh
<a href="/6789/">6789 ⚛ SLT</a>, <a href="/6788/">6788 🤖 STT</a>, <a href="/6776/">6776 ⚙ SPM</a>. Hiện diện theo chức năng,
không nhân bản ID 58 vào từng nhánh. Theo nguyên tắc 1 ID = 1 Team chủ nhà, 58 có đúng một Team chủ nhà của chính nó
(danh sách chủ nhà 149 → 150), không thêm chủ nhà nào khác.</p></section>
<section class="section"><h2>Team chủ nhà • Link Mẫu • Văn Phòng</h2><div class="chapter-grid">
<a class="chapter-card" href="/_internal/linkmau/{e(i)}/"><strong>Link Mẫu {e(i)}</strong><small>danh mục công trình</small></a>
<a class="chapter-card" href="/_internal/office/{e(i)}/"><strong>Văn Phòng {e(i)}</strong><small>10 Link Con</small></a>
<div class="chapter-card" data-sbt="CHUA_KICH_HOAT"><strong>SBT • Team chủ nhà</strong><small>bản ghi SBT, Team, nhiệm vụ
và tác nhân chờ Human Governance, kiểm tại /sbt-api/sbt/kich-hoat/{e(i)}</small></div></div>
<p><strong>Listed ≠ Authorized ≠ Active.</strong> Chưa kích hoạt, Worker TẮT, không cấp ID mới, không mã con. LIVE: NO.</p></section>"""
    return page(f"{i} • {d['ten']} • CFP+ (Sandbox)", f"CFP+ {i} • {d['ten']} • đặc cách xuyên suốt 5 Nhóm • 10 Chương "
                "theo quyết định Human Governance.", f"ID {i} • {NOTE}", f"{i} • {d['ten']}",
                "<strong>Đặc cách xuyên suốt 5 Nhóm • 10 Chương</strong> • theo quyết định Human Governance; dữ liệu "
                "xung đột giữa các Registry giữ nguyên để kiểm chứng.", body)


def outputs(rec: dict) -> dict[pathlib.Path, str]:
    out = {}
    for c in (str(d) for d in range(10)):
        f = ROOT / c / "index.html"
        s = f.read_text(encoding="utf-8")
        s = re.sub(re.escape(BEGIN) + ".*?" + re.escape(END), "", s, flags=re.S)
        out[f] = s.replace("</main>", chapter_block(rec, c) + "</main>", 1)
    out[ROOT / "tong-team-111" / "index.html"] = tong_team(rec)
    out[ROOT / "team-ngay-366" / "index.html"] = team_ngay(rec)
    out[ROOT / "nen-1110" / "index.html"] = nen_1110(rec)
    for i in ID_PAGES:
        out[ROOT / i / "index.html"] = trang_id(i, rec)
    for i in DAC_CACH:
        out[ROOT / i / "index.html"] = trang_dac_cach(i, rec)
    out[ROOT / "van-phong-146" / "index.html"] = van_phong_146()
    # 87783 (21/12/2026 06:39Z): nút dẫn tới Văn Phòng chủ nhà trên trang viết tay ghi đúng số thật, không cố định 146.
    sys.path.insert(0, str(ROOT))
    from services.forum import hosts
    n = len(hosts.eligible())
    for trang in ("0123456789", "trung-tam-tong-dieu-phoi"):
        f = ROOT / trang / "index.html"
        s = f.read_text(encoding="utf-8")
        s2 = re.sub(r'(<a class="button secondary" href="/van-phong-146/">Văn Phòng )\d+( ID chủ nhà</a>)',
                    lambda m: f"{m.group(1)}{n}{m.group(2)}", s)
        if s2 == s and f"Văn Phòng {n} ID chủ nhà" not in s:
            raise SystemExit(f"{trang}: không thấy nút Văn Phòng chủ nhà")
        out[f] = s2
    return out


if __name__ == "__main__":
    rec = load(pathlib.Path(sys.argv[1]))
    if "--check" not in sys.argv:          # trang ID ghi trước: trang khác (Tổng Team, Văn Phòng chủ nhà) đọc chúng
        for i in ID_PAGES:
            f = ROOT / i / "index.html"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(trang_id(i, rec), encoding="utf-8")
        for i in DAC_CACH:
            f = ROOT / i / "index.html"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(trang_dac_cach(i, rec), encoding="utf-8")
    bad = []
    for f, s in outputs(rec).items():
        if "--check" in sys.argv:
            if not f.is_file() or f.read_text(encoding="utf-8") != s:
                bad.append(str(f.relative_to(ROOT)))
        else:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(s, encoding="utf-8")
    if bad:
        sys.exit("lệch với Registry: " + ", ".join(bad))
    print("đã kiểm" if "--check" in sys.argv else "đã ghi", len(outputs(rec)), "trang")
