"""Bảng giao việc • nhận việc • kiểm chứng và báo cáo tự động cho 1 Siêu Bộ Tam (Sandbox, chỉ đọc).

Dựng trên Gateway 3.0 sẵn có (không thêm kho giao việc mới). Trang không có form, nút ghi hay ACK: giao việc,
nhận việc và kiểm chứng đi qua API với token riêng từng tác nhân; trang chỉ hiển thị trạng thái và báo cáo.
"""

from __future__ import annotations

import html
import time

from ..core import sha256_of
from .page import BRANCH_LABEL

STAGES = (  # trạng thái Gateway 3.0 -> cột trên bảng
    ("QUEUED", "Đã giao, chờ nhận"),
    ("LEASED", "Đang nhận và thực hiện"),
    ("REVIEW_REQUIRED", "Chờ kiểm chứng độc lập"),
    ("REVIEWED_PASS", "Kiểm chứng đạt"),
    ("REVIEWED_FAIL", "Kiểm chứng không đạt"),
    ("BLOCKED", "Bị chặn"),
)
NOTE = "SANDBOX PRACTICE GO • PRODUCTION NO GO"
# 5 Nhóm theo Human Governance 20/12/2026 22:24Z mục 2; D & V dẫn tới /505/ (HG 23:47Z). Cặp tên → liên kết giống
# /, /69/, /000/, /0123456789/.
# HG 21/12/2026 05:48Z mục 4 (phương án 2): Nhóm 135/246/789 dẫn tới neo trên bản đồ /0123456789/; /135/ /246/ /789/
# giữ cho ID Cháu, không đổi ID Số Sống.
NHOM_5 = (("D & V", "/505/"), ("000", "/000/"), ("135", "/0123456789/#nhom-135"), ("246", "/0123456789/#nhom-246"),
          ("789", "/0123456789/#nhom-789"))


def _e(x: object) -> str:
    return html.escape(str(x), quote=True)


def build_report(sbt: dict, tasks: list[dict], gw_status: dict, formations: list[dict] | None = None,
                 clock=time.time) -> dict:
    """Báo cáo tự động (JSON) cho 1 Siêu Bộ Tam. Không tự ACK: kết quả đạt vẫn chờ Human Governance."""
    counts = {k: 0 for k, _ in STAGES}
    for t in tasks:
        counts[t["status"]] = counts.get(t["status"], 0) + 1
    done = counts["REVIEWED_PASS"] + counts["REVIEWED_FAIL"]
    return {
        "sbt_id": sbt["id"], "host_team": sbt["host_team"], "link_mau": sbt["link_mau"], "website": sbt["website"],
        "branches": sbt["branches"], "missions": len(sbt["missions"]),
        "tasks_total": len(tasks), "by_stage": counts,
        "independent_review_done": done, "waiting_review": counts["REVIEW_REQUIRED"],
        "gateway_audit_ok": bool(gw_status.get("audit", {}).get("ok")),
        "self_ack_possible": bool(gw_status.get("self_ack_possible")),
        "formations": [{"kind": f["kind"], "name": f["name"], "count": f["count"], "capacity": f["capacity"],
                        "status": f["status"], "dry_run": f["dry_run"]} for f in (formations or [])],
        "nhom_5": {"thu_tu": " • ".join(n for n, _ in NHOM_5), "lien_ket": dict(NHOM_5),
                   "so": "Chương 0 • 135 • 246 • 789 (đếm theo chữ số đầu trong từng đội hình)"},
        "human_governance": "Kết quả đạt chỉ là đề xuất; quyết định chính thức chuyển Human Governance.",
        "note": NOTE, "generated_at": clock(),
    }


def build_handoff(sbt: dict, tasks: list[dict], audit: dict, clock=time.time) -> dict:
    """Gói bàn giao (chỉ đọc): việc đã kiểm chứng độc lập, kèm SHA256 kết quả và SHA256 cả gói.

    tasks là chi tiết từ Gateway 3.0 (Gateway3.task). Không ACK, không ghi: 87783 đối chiếu độc lập,
    quyết định chính thức thuộc Human Governance.
    """
    items = []
    for t in tasks:
        if t["status"] not in ("REVIEWED_PASS", "REVIEWED_FAIL"):
            continue
        items.append({
            "task_id": t["task_id"], "kind": t["kind"], "status": t["status"],
            "mission_key": (t.get("payload") or {}).get("mission_key", ""),
            "executor": t["executor"], "executor_sbt": t["executor_sbt"],
            "result_sha256": sha256_of(t["result"]) if t.get("result") is not None else None,
            "reviews": sorted(({"reviewer": r["reviewer"], "reviewer_sbt": r["reviewer_sbt"], "verdict": r["verdict"]}
                               for r in t.get("reviews", [])), key=lambda r: r["reviewer"]),
        })
    items.sort(key=lambda x: x["task_id"])
    body = {"sbt_id": sbt["id"], "host_team": sbt["host_team"], "link_mau": sbt["link_mau"],
            "items": items, "audit_ok": bool(audit.get("ok")), "audit_head": audit.get("head")}
    return {**body, "handoff_sha256": sha256_of(body), "acknowledged": False,
            "next": "87783 kiểm chứng độc lập; quyết định chính thức chuyển Human Governance.",
            "note": NOTE, "generated_at": clock()}


def render_board(sbt: dict, tasks: list[dict], report: dict) -> str:
    i = _e(sbt["id"])
    cols = []
    for st, label in STAGES:
        items = [t for t in tasks if t["status"] == st]
        li = "".join(
            f"<li><code>{_e(t['task_id'][:12])}</code> {_e(t['kind'])} • nhánh {_e(t['branch'] or '-')}"
            f" • thực hiện: {_e(t['executor'] or '-')} • lượt kiểm: {_e(t['reviews'])}</li>" for t in items
        ) or "<li>trống</li>"
        cols.append(f"<section class='panel'><h3>{_e(label)} ({len(items)})</h3><ul>{li}</ul></section>")
    nhom = "".join(f'<a class="chapter-card" href="{_e(h)}"><span class="chapter-id">{_e(n)}</span>'
                   f'<strong>Nhóm {_e(n)}</strong></a>' for n, h in NHOM_5)
    leads = "".join(f"<li>{_e(BRANCH_LABEL.get(b, b))}: {_e(a)}</li>" for b, a in sorted(sbt["branches"].items()))
    forms = "".join(f"<li>{_e(f['name'])}: {_e(f['count'])}/{_e(f['capacity'])} • {_e(f['status'])}"
                    f"{' • DRY-RUN' if f['dry_run'] else ''}</li>" for f in report["formations"]) or "<li>chưa có</li>"
    return f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>{i} • Bảng giao việc • CFP+ (Sandbox)</title>
<link rel="stylesheet" href="../styles.css"></head>
<body><main>
<p class="eyebrow">ID Số {i} • {_e(NOTE)}</p>
<h1>Bảng giao việc, nhận việc, kiểm chứng • Siêu Bộ Tam {i}</h1>
<p>Team chủ nhà: {_e(sbt['host_team'])} • Link Mẫu: <a href="{_e(sbt['link_mau'])}">{_e(sbt['link_mau'])}</a></p>
<ul>{leads}</ul>
<h2>Báo cáo tự động</h2>
<p>Tổng việc: {report['tasks_total']} • Chờ kiểm chứng: {report['waiting_review']} • Đã kiểm độc lập:
{report['independent_review_done']} • Nhật ký Gateway 3.0 toàn vẹn: {'có' if report['gateway_audit_ok'] else 'KHÔNG'}
• Tự ACK: {'có thể' if report['self_ack_possible'] else 'không thể'}</p>
<h2>Đội hình</h2><ul>{forms}</ul>
<h2>5 Nhóm</h2><div class="chapter-grid">{nhom}</div>
{''.join(cols)}
<p>Trang chỉ đọc. Giao việc, nhận việc và kiểm chứng dùng API với token riêng của từng tác nhân.
Kết quả đạt chỉ là đề xuất, chuyển Human Governance.</p>
</main></body></html>
"""
