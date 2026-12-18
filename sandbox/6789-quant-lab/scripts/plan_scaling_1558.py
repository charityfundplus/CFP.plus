"""Lập kế hoạch nhân rộng theo Registry 1,558 (chỉ đọc). Ghi plan.json và PLAN.md vào thư mục mới.

    git show 28eeb03:research/quantum-vault/evidence/6789-registry-coverage.json > /tmp/cov.json
    PYTHONPATH=. python scripts/plan_scaling_1558.py /tmp/cov.json <thư mục mới>
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys

from cfpq.sbt.scaling import REGISTRY_1558_SHA256, plan


def main(cov_path: pathlib.Path, out: pathlib.Path) -> dict:
    raw = pathlib.Path(cov_path).read_bytes()
    h = hashlib.sha256(raw).hexdigest()
    if h != REGISTRY_1558_SHA256:
        raise SystemExit(f"SHA256 của Registry 1,558 không khớp: {h}")
    out = pathlib.Path(out)
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} đã có dữ liệu, không ghi đè")
    out.mkdir(parents=True, exist_ok=True)
    p = plan(json.loads(raw))
    (out / "plan.json").write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
    md = ["# Công thức nhân rộng Siêu Bộ Tam theo Registry 1,558", "",
          f"{p['trang_thai']} • SANDBOX PRACTICE GO • PRODUCTION NO GO • Nguồn SHA256 {h}", "",
          "## Mỗi ID Số (mẫu 368)", *[f"- {x}" for x in p["cong_thuc"]["moi_id"]], "",
          "## Theo trạng thái ô", *[f"- {k}: {p['theo_trang_thai'][k]} ô • {v}"
                                    for k, v in p["hanh_dong_theo_trang_thai"].items()], "",
          "## Mục tiêu", *[f"- **{t['muc']}**: cần {t['can']:,}, có {t['co_trong_registry']:,} ô. {t['ket_luan']}"
                           for t in p["muc_tieu"]], "",
          "## 5 Nhóm", *[f"- {n['nhom']}: {n['so_o']} ô (có nguồn {n['source_match']}, chưa gắn {n['unbound']},"
                         f" xem lại {n['review_overlap']}) {n['ghi_chu']}".rstrip() for n in p["nhom"]], "",
          "## 10 Chương", *[f"- Chương {c['id']}: có nguồn {c['source_match']}, chưa gắn {c['unbound']}, "
                            f"xem lại {c['review_overlap']}" for c in p["chuong"]], "",
          "## Các đợt", *[f"- Đợt {w['dot']} ({w['dieu_kien']}): {w['viec']} • {w['so_id']} ID" for w in p["dot"]], "",
          "## Nguyên tắc", *[f"- {x}" for x in p["nguyen_tac"]], ""]
    (out / "PLAN.md").write_text("\n".join(md), encoding="utf-8")
    sums = [f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}" for f in sorted(out.iterdir()) if f.is_file()]
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")
    return {"source_match": p["theo_trang_thai"]["source_match"], "dot_1": len(p["id_dung_duoc_dot_1"])}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    print(json.dumps(main(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])), ensure_ascii=False))
