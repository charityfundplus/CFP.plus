"""Phân tích Work Order chờ duyệt chưa có bên nhận (HG 21/12/2026 00:38Z, mục 6). Chỉ đọc, không đổi trạng thái,
không tự duyệt (không tự ACK), không cấp ID, không gọi Gateway cũ.

Đầu vào: tệp TSV (id, dau_moi, tiep_nhan_utc) lấy từ bản chụp Work Order của Gateway MCP cũ (không có payload).
Với mỗi Work Order: tách các ID Số được nhắc trong đầu mối, đối chiếu danh mục ID của Backend (cfpq.sbt.catalog),
xem ID nào đủ điều kiện làm chủ nhà (cùng luật với /van-phong-146/), và đề xuất Team nhận theo thứ tự chủ nhà →
dự phòng cùng Chương → dự phòng cùng Nhóm, đúng như bộ giao việc Gateway 3.0. Đề xuất chỉ là đề xuất: Work Order
vẫn chờ Human Governance duyệt; sau khi duyệt mới thành nhiệm vụ và được giao (tự động, theo giây).

    PYTHONPATH=. python scripts/phan_tich_work_order.py <wo.tsv> <thư_mục_ra_mới>
"""

from __future__ import annotations

import collections
import csv
import json
import pathlib
import re
import sys
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cfpq.sbt import catalog  # noqa: E402
from cfpq.sbt.model import CHAPTER_GROUP  # noqa: E402

HG_HOST_NO_PAGE = {"368"}
AI_NGOAI = ("ChatGPT", "Notion AI", "Gemini", "GitHub Copilot", "Claude", "Meta", "Perplexity", "Grok")
_SO = re.compile(r"(?<![\w-])(\d{2,})(?![\w%])")
_KHONG_PHAI_ID = re.compile(r"^(366|100)\s*[- ]?(ngày|Day|Countries)", re.I)


def ids_in(text: str) -> list[str]:
    out = []
    for m in _SO.finditer(text):
        if _KHONG_PHAI_ID.match(text[m.start():m.start() + 16]):
            continue
        if m.group(1) not in out:
            out.append(m.group(1))
    for m in re.finditer(r"(?:^|/)\s*(\d)\s*(?=/)", text):     # "6 / HUB 69", "9 / CFP+": ID một chữ số giữa dấu /
        if m.group(1) not in out:
            out.append(m.group(1))
    return out


def hosts(cat: dict) -> list[str]:
    return sorted((i for i, c in cat.items() if not c["conflict_range"] and (c["has_page"] or i in HG_HOST_NO_PAGE)),
                  key=lambda x: (len(x), x))


def de_xuat(ids: list[str], cat: dict, host: list[str]) -> dict:
    trong = [i for i in ids if i in cat]
    chu = [i for i in trong if i in host]
    if chu:
        return {"team": chu[0], "bac": "chu_nha"}
    for i in trong:
        for bac, cond in (("du_phong_chuong", lambda h: h[0] == i[0]),
                          ("du_phong_nhom", lambda h: CHAPTER_GROUP.get(h[0]) == CHAPTER_GROUP.get(i[0]))):
            c = [h for h in host if cond(h)]
            if c:
                return {"team": c[0], "bac": bac, "thay_cho": i}
    return {"team": None, "bac": "khong_co_id_so"}


def main(tsv: pathlib.Path, out: pathlib.Path, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} đã có dữ liệu, không ghi đè")
    out.mkdir(parents=True, exist_ok=True)
    cat = catalog.build(ROOT.parents[1])
    host = hosts(cat)
    rows = list(csv.DictReader(open(tsv, encoding="utf-8"), delimiter="\t"))
    res = []
    for r in rows:
        ids = ids_in(r["dau_moi"])
        ai = [a for a in AI_NGOAI if a in r["dau_moi"]]
        age = (now - datetime.fromisoformat(r["tiep_nhan_utc"].replace("Z", "+00:00"))).days
        res.append({"id": r["id"], "ids_nhac": ids, "ids_co_trong_danh_muc": [i for i in ids if i in cat],
                    "ids_chu_nha": [i for i in ids if i in host], "ai_ngoai": ai, "tuoi_ngay": age,
                    "de_xuat": de_xuat(ids, cat, host), "trang_thai": "REVIEW_REQUIRED (chờ duyệt)",
                    "nguoi_nhan": None})
    bac = collections.Counter(x["de_xuat"]["bac"] for x in res)
    team = collections.Counter(x["de_xuat"]["team"] for x in res if x["de_xuat"]["team"])
    tom = {"so_work_order": len(res), "cho_duyet": len(res), "co_nguoi_nhan": 0,
           "co_id_so_trong_danh_muc": sum(bool(x["ids_co_trong_danh_muc"]) for x in res),
           "chi_nhac_ai_ngoai_khong_id": sum(bool(x["ai_ngoai"]) and not x["ids_co_trong_danh_muc"] for x in res),
           "de_xuat_theo_bac": dict(bac), "team_de_xuat_nhieu_nhat": team.most_common(10),
           "tuoi_ngay": {"nho_nhat": min(x["tuoi_ngay"] for x in res), "lon_nhat": max(x["tuoi_ngay"] for x in res)},
           "so_id_chu_nha_trong_danh_muc": len(host), "khong_tu_duyet": True}
    (out / "phan_tich.json").write_text(json.dumps({"tom_tat": tom, "work_order": res}, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    with open(out / "phan_tich.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "ids_nhac", "ids_chu_nha", "ai_ngoai", "tuoi_ngay", "team_de_xuat", "bac", "trang_thai"])
        for x in res:
            w.writerow([x["id"], " ".join(x["ids_nhac"]), " ".join(x["ids_chu_nha"]), " ".join(x["ai_ngoai"]),
                        x["tuoi_ngay"], x["de_xuat"]["team"] or "", x["de_xuat"]["bac"], x["trang_thai"]])
    return tom


if __name__ == "__main__":
    print(json.dumps(main(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])), ensure_ascii=False, indent=1))
