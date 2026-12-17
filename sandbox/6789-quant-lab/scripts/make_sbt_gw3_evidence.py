"""Evidence P2: danh mục ID hiện hữu • Tổng Team 111 (DRY-RUN) • Gateway 3.0 ở quy mô 366 / 200 / 24.900.

Chạy từ sandbox/6789-quant-lab: python scripts/make_sbt_gw3_evidence.py
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import time
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
sys.path.insert(0, str(ROOT))

from cfpq.core import canonical_json  # noqa: E402
from cfpq.gw3 import Gateway3, drain  # noqa: E402
from cfpq.sbt import TONG_TEAM_SIZE, Member, SieuBoTam, TeamSieuBoTam, TongTeam, existing_ids  # noqa: E402

LEADS = {"6789": "Lead SLT", "6788": "Lead STT", "6776": "Lead SPM"}


def main() -> None:
    ids = existing_ids.load(REPO)
    usable = sorted(i for i, v in ids.items() if v["has_page"] and not v["conflict_range"])
    teams = [TeamSieuBoTam(SieuBoTam(i, dict(LEADS)), {b: [Member(f"{b}-SBT-1", "hỗ trợ")] for b in LEADS})
             for i in usable[:TONG_TEAM_SIZE]]
    tt = TongTeam("Tổng Team 111 • DRY-RUN", "6789", teams)
    tt.validate(set(ids))

    gw = Gateway3()
    workers = []
    for b in LEADS:
        for k in range(3):
            gw.register_worker(f"{b}-w{k}", b, b, ["selftest"])
            workers.append(f"{b}-w{k}")
    t0 = time.perf_counter()
    for d in range(1, 367):
        gw.submit("selftest", "366", {"seed": d}, idem_key=f"DAY-{d:03d}")
    for p in range(1, 201):
        gw.submit("selftest", "6789", {"seed": 10_000 + p}, idem_key=f"DA-{p:03d}")
    for a in range(249):
        for b in range(10):
            for c in range(10):
                gw.submit("selftest", "6789", {"seed": 100_000 + a * 100 + b * 10 + c}, idem_key=f"G-{a:03d}{b}{c}")
    t1 = time.perf_counter()
    n = drain(gw, workers)
    t2 = time.perf_counter()
    st = gw.status()
    per = {r[0]: r[1] for r in gw.db.execute("SELECT executor, COUNT(*) FROM tasks GROUP BY executor")}

    report = {
        "title": "CFP+ P2 • Siêu Bộ Tam • Tổng Team 111 • Gateway 3.0 (sandbox candidate) • Evidence",
        "status": "SANDBOX PRACTICE GO • PRODUCTION NO GO • DRY-RUN • NOT SELF-ACK • HUMAN GOVERNANCE REVIEW REQUIRED",
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "existing_id_inventory": {
            "source_repo_head": (REPO / ".git" / "HEAD").read_text().strip() if (REPO / ".git").exists() else "unknown",
            "total_ids_found": len(ids),
            "ids_with_page": sum(v["has_page"] for v in ids.values()),
            "ids_in_conflict_range_69110_69119": sum(v["conflict_range"] for v in ids.values()),
            "usable_for_dry_run": len(usable),
            "note": "Có trong danh mục ≠ đã được phê duyệt. Không ID nào được tạo mới.",
        },
        "tong_team_111_dry_run": {"size": len(teams), "invariants": "PASS", **tt.coverage(),
                                  "roster_sha256": hashlib.sha256(",".join(usable[:111]).encode()).hexdigest(),
                                  "note": "Danh sách chỉ để kiểm thử bất biến, KHÔNG phải phân công chính thức."},
        "gw3_scale": {"tasks": {"team_ngay_366": 366, "du_an_goc_200": 200, "grid_249x10x10": 24_900},
                      "submitted": 366 + 200 + 24_900, "executed": n, "workers": len(workers),
                      "submit_s": round(t1 - t0, 2), "execute_s": round(t2 - t1, 2),
                      "per_worker_min": min(per.values()), "per_worker_max": max(per.values()),
                      "counts": st["counts"], "audit_ok": st["audit"]["ok"], "audit_entries": st["audit"]["entries"],
                      "audit_head": st["audit"]["head"], "self_ack_possible": st["self_ack_possible"]},
    }
    out = ROOT / "evidence" / "sbt_gw3_evidence.json"
    out.write_text(json.dumps(json.loads(canonical_json(report)), indent=2, ensure_ascii=False), encoding="utf-8")
    print(out, hashlib.sha256(out.read_bytes()).hexdigest())
    print(json.dumps(report["gw3_scale"], ensure_ascii=False))
    print(json.dumps(report["tong_team_111_dry_run"]["by_group"]))


if __name__ == "__main__":
    main()
