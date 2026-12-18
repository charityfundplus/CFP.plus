"""Cấp token cho tác nhân theo config/agents_wo_6789_qlab.json — chạy trên máy SBT bởi Human Governance.

Cần biến môi trường CFPQ_HG_KEY. Chỉ SHA256 của token được lưu trong CSDL. Token bản rõ ghi một lần vào tệp bí mật
NẰM NGOÀI kho mã (từ chối nếu đường dẫn nằm trong kho), để Human Governance trao riêng cho từng tác nhân.
Tác nhân chưa có mã hiện hữu (sbt_id null) bị bỏ qua.
Ví dụ: python scripts/issue_agent_tokens.py --db C:\\CFP\\upgrade.db --secrets C:\\CFP-secrets\\agent_tokens.json
"""

import argparse
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cfpq.upgrade.service import UpgradeService, load_registry  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--secrets", required=True)
    a = ap.parse_args()
    sec = pathlib.Path(a.secrets).resolve()
    repo = ROOT.parents[1].resolve()
    if repo in sec.parents:
        raise SystemExit("Tệp bí mật không được nằm trong kho mã")
    if sec.exists():
        raise SystemExit("Tệp bí mật đã tồn tại — không ghi đè")
    hg = os.environ.get("CFPQ_HG_KEY", "")
    svc = UpgradeService(a.db, load_registry(repo, ROOT / "config" / "governance_codes.json"))
    cfg = json.loads((ROOT / "config" / "agents_wo_6789_qlab.json").read_text(encoding="utf-8"))
    tokens, skipped = {}, []
    for ag in cfg["agents"]:
        if not ag["sbt_id"]:
            skipped.append(ag["slot"])
            continue
        tokens[ag["agent_id"]] = svc.register_agent(hg, ag["agent_id"], ag["label"], ag["sbt_id"], ag["roles"],
                                                     scope=ag.get("scope_submit", []), entity_ref=ag.get("entity_ref"))
    sec.parent.mkdir(parents=True, exist_ok=True)
    sec.write_text(json.dumps(tokens, indent=2), encoding="utf-8")
    try:
        os.chmod(sec, 0o600)
    except OSError:
        pass
    print(f"Đã cấp {len(tokens)} token → {sec}. Bỏ qua (chờ mã): {skipped}")


if __name__ == "__main__":
    main()
