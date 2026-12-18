"""Cấp token kiểm chứng cho tác nhân theo config/agents_wo_6789_qlab.json — chạy trên máy SBT bởi Human Governance.

Bản hợp nhất 18/12/2026: dùng hệ xác thực DUY NHẤT `cfpq.agent_auth.AgentAuth` (Backend SBT).
  • Tác nhân phải đã là thành viên nhánh `branch` của Siêu Bộ Tam `sbt_id` trong Backend SBT (HG lập Team trước).
  • Token gốc chỉ có read + propose; quyền kiểm chứng `verify_evidence` cấp theo TỪNG LỚP, `revoke_evidence` cho 87783,
    đều qua cổng HG (CFPQ_HG_TOKEN + --hg-ref), có hạn ≤ 7 ngày.
  • Chỉ SHA256 của token được lưu. Token bản rõ ghi một lần vào tệp bí mật NGOÀI kho mã.
Ví dụ: CFPQ_HG_TOKEN=… python scripts/issue_agent_tokens.py --sbt-db sqlite:///C:/CFP/sbt.db \
           --secrets C:/CFP-secrets/agent_tokens.json --hg-ref HG-505-20261218-01
"""

import argparse
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cfpq.agent_auth import AgentAuth  # noqa: E402
from cfpq.sbt import catalog  # noqa: E402
from cfpq.sbt.store import SbtStore  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sbt-db", required=True)
    ap.add_argument("--secrets", required=True)
    ap.add_argument("--hg-ref", required=True)
    ap.add_argument("--ttl-s", type=float, default=86400.0)
    a = ap.parse_args()
    sec = pathlib.Path(a.secrets).resolve()
    repo = ROOT.parents[1].resolve()
    if repo in sec.parents:
        raise SystemExit("Tệp bí mật không được nằm trong kho mã")
    if sec.exists():
        raise SystemExit("Tệp bí mật đã tồn tại — không ghi đè")
    hg = os.environ.get("CFPQ_HG_TOKEN", "")
    if not hg:
        raise SystemExit("Thiếu CFPQ_HG_TOKEN (cổng Human Governance đóng)")
    store = SbtStore(a.sbt_db, catalog.build(repo))
    auth = AgentAuth(store, hg)
    cfg = json.loads((ROOT / "config" / "agents_wo_6789_qlab.json").read_text(encoding="utf-8"))
    tokens, skipped = {}, []
    for ag in cfg["agents"]:
        sbt, br = ag["sbt_id"], ag["branch"]
        if not sbt:
            skipped.append(f"{ag['slot']}: chưa có ID Số chủ thể")
            continue
        try:
            member = store.agent_in_branch(sbt, br, ag["agent_id"])
        except Exception:
            member = False
        if not member:
            skipped.append(f"{ag['slot']}: chưa thuộc Team SBT {sbt}/{br}")
            continue
        t = auth.issue(ag["agent_id"], sbt, br)
        for r in ag["roles"]:
            if r.startswith("verify:"):
                auth.hg_grant(hg, t["credential_id"], "verify_evidence", a.hg_ref, role=r.split(":", 1)[1], ttl_s=a.ttl_s)
            elif r == "revoke":
                auth.hg_grant(hg, t["credential_id"], "revoke_evidence", a.hg_ref, ttl_s=a.ttl_s)
        tokens[ag["agent_id"]] = {"token": t["token"], "credential_id": t["credential_id"], "expires": t["expires"]}
    sec.parent.mkdir(parents=True, exist_ok=True)
    sec.write_text(json.dumps(tokens, indent=2), encoding="utf-8")
    try:
        os.chmod(sec, 0o600)
    except OSError:
        pass
    print(f"Đã cấp {len(tokens)} token → {sec}")
    for s in skipped:
        print("Bỏ qua:", s)


if __name__ == "__main__":
    main()
