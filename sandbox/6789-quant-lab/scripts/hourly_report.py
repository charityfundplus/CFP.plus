"""Báo cáo tự động theo giờ (UTC+7): chạy chu kỳ tự vận hành trên sổ 6789 đã bàn giao, tuỳ chọn chạy bộ kiểm thử.

Không ghi gì vào kho; CSDL tạm trong thư mục tạm. Dùng cho Task Scheduler trên máy SBT và tác vụ hẹn giờ.
Chạy: python scripts/hourly_report.py [--with-tests]
"""

import argparse
import json
import pathlib
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cfpq.gw3 import Gateway3  # noqa: E402
from cfpq.ops import format_report, run_cycle  # noqa: E402
from cfpq.upgrade.service import UpgradeService, load_registry  # noqa: E402
from cfpq.upgrade.store import PersistentLedger  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--with-tests", action="store_true")
    a = ap.parse_args()
    tests = None
    if a.with_tests:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=ROOT,
                           capture_output=True, text=True)
        tests = (r.stdout.strip().splitlines() or ["(không có đầu ra)"])[-1]
    with tempfile.TemporaryDirectory() as td:
        db = pathlib.Path(td) / "up.db"
        PersistentLedger.from_jsonl(ROOT / "evidence" / "upgrade_ledger_6789.jsonl", db).db.close()
        svc = UpgradeService(db, load_registry(ROOT.parents[1], ROOT / "config" / "governance_codes.json"))
        anchor = json.loads((ROOT / "evidence" / "upgrade_anchor_6789.json").read_text(encoding="utf-8"))
        anchor_ok = svc.integrity([anchor])["ok"]
        cfg = json.loads((ROOT / "config" / "agents_wo_6789_qlab.json").read_text(encoding="utf-8"))
        vbl: dict[str, list[str]] = {}
        for ag in cfg["agents"]:
            if ag["sbt_id"]:  # chỉ tác nhân đã có ID Số chủ thể
                for r in ag["roles"]:
                    if r.startswith("verify:"):
                        vbl.setdefault(r.split(":", 1)[1], []).append(ag["agent_id"])
        rep = run_cycle(svc, Gateway3(), ["6789"], datetime.now(timezone.utc), vbl)
        print(format_report(rep))
        print(f"Neo sổ 6789: {'KHỚP' if anchor_ok else 'KHÔNG KHỚP — CẢNH BÁO'}")
        if tests is not None:
            print(f"Kiểm thử: {tests}")
        svc.ledger.db.close()
    return 0 if anchor_ok and rep["mode"] == "NORMAL" else 1


if __name__ == "__main__":
    sys.exit(main())
