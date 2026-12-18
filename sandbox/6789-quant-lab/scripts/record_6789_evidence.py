"""Ghi 9 bằng chứng đề xuất cho chủ thể thử nghiệm 6789 vào sổ 87788 (SANDBOX) và xuất JSONL + neo.

Bằng chứng ở trạng thái CHỜ KIỂM CHỨNG: không có VERIFY nào → cấp đã kiểm chứng vẫn = 0.
Người nộp ghi rõ là bên xây dựng (Claude) để 87783 không nhầm với kiểm chứng.
Chạy từ sandbox/6789-quant-lab sau make_upgrade_catalog.py: python scripts/record_6789_evidence.py
"""

import hashlib
import json
import pathlib
import sys
import tempfile
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cfpq.upgrade import Ledger, profile  # noqa: E402
from cfpq.upgrade.ledger import save_jsonl  # noqa: E402

VN = timezone(timedelta(hours=7))


def main():
    cat = json.loads((ROOT / "evidence" / "upgrade_catalog.json").read_text(encoding="utf-8"))
    led = Ledger()
    ts = datetime(2026, 12, 18, 7, 0, tzinfo=VN)
    for k, it in enumerate(cat["items"]):
        art = hashlib.sha256(json.dumps(it["artifacts"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        led.add_evidence("6789", it["branch"], it["dimension"], it["claim"] + " | hiện vật: "
                         + ", ".join(a["path"] for a in it["artifacts"]), art,
                         "claude-builder (bên xây dựng, không phải kiểm chứng)", ts + timedelta(minutes=k))
    out = ROOT / "evidence" / "upgrade_ledger_6789.jsonl"
    if out.exists():
        raise SystemExit("Tệp sổ đã tồn tại — không ghi đè. Đổi tên tệp cũ trước khi tạo bản mới.")
    sha = save_jsonl(led, out)
    anchor = {"seq": len(led.entries), "head": led.head, "witness": "REPORT.md P4 + commit Git của nhánh sandbox"}
    (ROOT / "evidence" / "upgrade_anchor_6789.json").write_text(json.dumps(anchor, indent=2, ensure_ascii=False),
                                                                 encoding="utf-8")
    p = profile(led, "6789")
    print(out, sha)
    print("head", led.head, "entries", len(led.entries), "overall_verified_level", p["overall"])


if __name__ == "__main__":
    main()
