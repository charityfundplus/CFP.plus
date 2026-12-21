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


# Năng lực thực tế hiện có (21/12/2026) theo luồng đang chạy, không phải năng lực tự khai.
NANG_LUC = (
    ("website", re.compile(r"website|cloud run|navigation|ux|content map|discoverab|root link|cfp\.plus", re.I),
     "Website Sandbox trên Render (luồng Website/Diễn Đàn của Duet)"),
    ("thu_muc_ai", re.compile(r"ai directory|country|countries|hoa kỳ|united states|canada|vietnam|6911|6910|6984|"
                              r"ai child|ai force|onboarding|contributor|participation|registry", re.I),
     "Danh mục AI toàn cầu và Registry (87788 nghiên cứu, Backend đối chiếu Registry; cấp ID mới bị chặn)"),
    ("dieu_phoi", re.compile(r"hub 69|8778|team support|sbt|super trio|đồng bộ|operating|work office|cmp|mcp|6776|"
                             r"6788|87783|87788|9397|3366|3374|7686|6873", re.I),
     "Điều phối HUB 69, Gateway 3.0, Lenovo/Temporal (Backend, 6776, 87783)"),
    ("ctttc", re.compile(r"ctttc|28882|\b366\b", re.I), "CTTTC 28882 và 366 ngày (đang có trang, chưa gán Team)"),
)
CANH_BAO = (
    (re.compile(r"claim/ack|ack fast|claim.*ack", re.I), "xung đột luật không tự ACK"),
    (re.compile(r"cloud run|google cloud|wif-oidc", re.I), "dựa trên Cloud Run/GCP đã dừng (dùng thử hết hạn)"),
    (re.compile(r"standing delegated|operating authority|execute approved", re.I), "xin quyền thường trực: cần HG quyết"),
    (re.compile(r"provision|preprovision|allocation|id/link completion|registration", re.I),
     "có thể cần cấp ID/Link mới: bị chặn khi chưa có nguồn"),
)


def phan_loai(r: dict) -> dict:
    """Phân loại để Human Governance xem, không phải quyết định: nhóm theo ID, năng lực thực tế, cảnh báo, trùng lặp."""
    if r["ids_chu_nha"]:
        nhom = "A_co_id_chu_nha"
    elif r["ids_co_trong_danh_muc"]:
        nhom = "B_co_id_chua_chu_nha"
    elif r["ai_ngoai"]:
        nhom = "C_lane_ai_ngoai"
    else:
        nhom = "D_chu_de_chung_khong_id"
    txt = r["dau_moi"]
    nl = [k for k, rx, _ in NANG_LUC if rx.search(txt)]
    cb = [m for rx, m in CANH_BAO if rx.search(txt)]
    if nhom == "C_lane_ai_ngoai":
        cb.append("cần token SI AI bên ngoài: chưa cấp, cần HG")
    return {"nhom": nhom, "nang_luc": nl, "canh_bao": cb}


# ---------- xử lý tổng thể theo quyết định HG 21/12/2026 01:37Z (chỉ là nhãn trong bảng mới, không đổi lệnh gốc) ----------
LO_TOI_DA = 10
_STOP = {"cfp", "plus", "the", "and", "for", "lane", "work", "link", "links", "team", "gate", "review", "batch", "chuan",
         "cong", "theo", "cua", "trang", "thai", "evidence", "stable", "mcp", "cmp", "now"}


def _bo_dau(t: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFD", t.replace("đ", "d").replace("Đ", "D"))
    return "".join(ch for ch in t if unicodedata.category(ch) != "Mn").lower()


def _tu(t: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{4,}", _bo_dau(t)) if w not in _STOP}


def link_mau(root: pathlib.Path) -> dict[str, set[str]]:
    """Từ khoá của từng Link Mẫu đã xuất bản (search-index.json: tiêu đề + mô tả), chỉ đọc."""
    f = root / "search-index.json"
    if not f.is_file():
        return {}
    return {x["id"]: _tu(x["t"] + " " + x["d"]) for x in json.loads(f.read_text(encoding="utf-8"))["items"]}


def ly_do_loai(x: dict, dai_dien: dict[str, str]) -> list[str]:
    """Lý do đưa lệnh nhóm A ra khỏi hàng đợi thực thi đề xuất (lệnh gốc giữ nguyên)."""
    ld = []
    if dai_dien.get(x["_khoa"]) not in (None, x["id"]):
        ld.append(f"trung: cùng đầu mối với {dai_dien[x['_khoa']]} (giữ lệnh cũ nhất làm đại diện)")
    for c in x["canh_bao"]:
        if "Cloud Run" in c:
            ld.append("loi_thoi: " + c)
        elif "không tự ACK" in c:
            ld.append("vi_pham_58: " + c)
        elif "cấp ID" in c or "quyền thường trực" in c or "token" in c:
            ld.append("vuot_quyen: " + c)
    return ld


def du_phong(i: str, host: list[str]) -> list[str]:
    """Team dự phòng cùng Chương, gần nhất trong cây ID (tiền tố chung dài nhất), tối đa 3."""
    def chung(a: str, b: str) -> int:
        n = 0
        while n < min(len(a), len(b)) and a[n] == b[n]:
            n += 1
        return n
    c = [h for h in host if h[0] == i[0] and h != i]
    return sorted(c, key=lambda h: (-chung(h, i), len(h), h))[:3]


def xu_ly_tong_the(res: list[dict], host: list[str], lm: dict[str, set[str]]) -> dict:
    dai_dien: dict[str, str] = {}            # đầu mối → lệnh cũ nhất (đại diện); các lệnh sau cùng đầu mối là "trung"
    for x in sorted(res, key=lambda x: (x["tiep_nhan_utc"], x["id"])):
        dai_dien.setdefault(x["_khoa"], x["id"])
    a = sorted((x for x in res if x["nhom"] == "A_co_id_chu_nha"), key=lambda x: (x["tiep_nhan_utc"], x["id"]))
    df = collections.Counter(w for v in lm.values() for w in v)   # độ phổ biến từ khoá trên các Link Mẫu
    hop_le, loai = [], []
    for x in a:
        ld = ly_do_loai(x, dai_dien)
        x["loc_nhom_a"] = {"hop_le": not ld, "ly_do": ld}
        (loai if ld else hop_le).append(x)
    hop_le.sort(key=lambda x: (x["de_xuat"]["team"], x["tiep_nhan_utc"]))
    for x in a:
        x["doi_chieu_bon_mat"] = doi_chieu_bon_mat(x)
    uu = [x for x in hop_le if x["doi_chieu_bon_mat"]["uu_tien_34"]]
    hop_le = uu + [x for x in hop_le if not x["doi_chieu_bon_mat"]["uu_tien_34"]]   # 34 ưu tiên lên trước
    lo = [{"lo": k + 1, "work_order": [x["id"] for x in uu[i:i + LO_TOI_DA]],
           "team": sorted({x["de_xuat"]["team"] for x in uu[i:i + LO_TOI_DA]}), "uu_tien_34": True}
          for k, i in enumerate(range(0, len(uu), LO_TOI_DA))]
    lo += [{"lo": len(lo) + 1, "work_order": [x["id"] for x in hop_le[len(uu):]],
            "team": sorted({x["de_xuat"]["team"] for x in hop_le[len(uu):]}), "uu_tien_34": False}] if hop_le[len(uu):] else []
    for x in (x for x in res if x["nhom"] == "B_co_id_chua_chu_nha"):
        ung = {i: du_phong(i, host) for i in x["ids_co_trong_danh_muc"]}
        x["doi_chieu_nhom_b"] = {
            "ung_vien_du_phong": ung,
            "nang_luc_can": x["nang_luc"] or ["chua_ro"],
            "quyen_thuc_te": "chưa Team nào có quyền executor cho lệnh này; cấp theo nhiệm vụ khi HG duyệt",
            "ly_do_loai": ly_do_loai(x, dai_dien)}
    for x in (x for x in res if x["nhom"] == "D_chu_de_chung_khong_id"):
        tu = _tu(x["dau_moi"])
        # Khớp khi chung >= 2 từ khoá và ít nhất một từ hiếm (xuất hiện ở <= 5 Link Mẫu); điểm = tổng 1/df.
        diem = sorted(((round(sum(1 / df[w] for w in tu & v), 3), k) for k, v in lm.items()
                       if k in host and len(tu & v) >= 2 and min(df[w] for w in tu & v) <= 5),
                      key=lambda t: (-t[0], len(t[1]), t[1]))[:3]
        x["doi_chieu_nhom_d"] = {"ung_vien_chu_nha": [{"id": k, "diem": d, "tu_khop": sorted(tu & lm[k])}
                                                       for d, k in diem],
                                 "ket_luan": "có ứng viên, HG chọn" if diem else "để trống: không khớp Link Mẫu nào",
                                 "ly_do_loai": ly_do_loai(x, dai_dien)}
    return {"nhom_a": {"tong": len(a), "hop_le": len(hop_le), "loai_khoi_hang_doi": len(loai), "uu_tien_34": len(uu),
                       "payload_da_doi_chieu": 0,
                       "ly_do": dict(collections.Counter(l.split(":")[0] for x in loai for l in x["loc_nhom_a"]["ly_do"])),
                       "lo_trinh_duyet": lo},
            "nhom_b": {"tong": sum(x["nhom"] == "B_co_id_chua_chu_nha" for x in res)},
            "nhom_d": {"tong": sum(x["nhom"] == "D_chu_de_chung_khong_id" for x in res),
                       "co_ung_vien": sum(bool(x.get("doi_chieu_nhom_d", {}).get("ung_vien_chu_nha")) for x in res)},
            "lich_su_giu_nguyen": True, "khong_dong_lenh": True, "khong_tu_ack": True, "khong_cap_id": True}


# ---------- đối chiếu bốn mặt cho nhóm A theo HG 21/12/2026 01:40Z mục 5 (ghi lý do từng lệnh, chỉ đề xuất) ----------
PAYLOAD_CHUA_DOC = ("chưa đối chiếu được: payload nằm ở Gateway cũ; bản Notion chỉ chép hồ sơ gốc "
                    "(đầu mối, thời điểm, trạng thái) và ghi rõ không chép payload; đối chiếu này chỉ dựa trên đầu mối")


def doi_chieu_bon_mat(x: dict) -> dict:
    """Payload, quyền, năng lực, trùng cho một lệnh nhóm A, mỗi mặt có lý do bằng lời để HG xem lại được."""
    team = x["de_xuat"]["team"]
    khop = {k: sorted({m.group(0).lower() for m in rx.finditer(x["dau_moi"])}) for k, rx, _ in NANG_LUC}
    nl = [f"{k}: khớp '{', '.join(v)}' trong đầu mối → {mo}" for (k, _, mo), v in zip(NANG_LUC, khop.values()) if v]
    quyen = [f"Team {team} là ID chủ nhà có trong Registry (không cần cấp ID mới)",
             "chưa Team nào có quyền executor cho lệnh này; cấp theo nhiệm vụ khi HG duyệt lô"]
    if x["ai_ngoai"]:
        quyen.append(f"đầu mối nhắc SI AI ngoài ({', '.join(x['ai_ngoai'])}): phần cần token SI AI chưa cấp, "
                     "Team nội bộ chỉ làm phần không cần token")
    if x["trung_dau_moi_voi"]:
        dd = "đại diện" if not x["loc_nhom_a"]["ly_do"] else "bản sau, giữ nguyên trong lịch sử"
        trung = f"cùng đầu mối với {', '.join(x['trung_dau_moi_voi'])}; lệnh này là {dd}"
    else:
        trung = "không trùng đầu mối với lệnh nào trong 100"
    uu_tien = not x["canh_bao"] and not x["trung_dau_moi_voi"]
    if x["loc_nhom_a"]["ly_do"]:
        ket = "loại khỏi hàng đợi thực thi đề xuất: " + "; ".join(x["loc_nhom_a"]["ly_do"])
    else:
        ket = ("ứng viên trình lô; trước khi thực thi cần đọc payload ở Gateway cũ"
               + ("" if uu_tien else " (ngoài 34 ưu tiên vì là đại diện của nhóm trùng)"))
    return {"uu_tien_34": uu_tien, "payload": PAYLOAD_CHUA_DOC, "quyen": quyen,
            "nang_luc": nl or ["không khớp từ khoá năng lực nào: cần người xem"],
            "nang_luc_luu_y": "xếp theo từ khoá đầu mối, không phải xác nhận năng lực; có thể nhầm khi dữ liệu đổi",
            "trung": trung, "ket_luan": ket}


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
        res.append({"id": r["id"], "dau_moi": r["dau_moi"], "tiep_nhan_utc": r["tiep_nhan_utc"], "ids_nhac": ids, "ids_co_trong_danh_muc": [i for i in ids if i in cat],
                    "ids_chu_nha": [i for i in ids if i in host], "ai_ngoai": ai, "tuoi_ngay": age,
                    "de_xuat": de_xuat(ids, cat, host), "trang_thai": "REVIEW_REQUIRED (chờ duyệt)",
                    "nguoi_nhan": None})
    trung = collections.defaultdict(list)          # cùng đầu mối (không phân biệt hoa thường) → có thể trùng
    for x in res:
        x.update(phan_loai(x))
        trung[re.sub(r"\s+", " ", x["dau_moi"].strip().lower())].append(x["id"])
    for x in res:
        x["_khoa"] = re.sub(r"\s+", " ", x["dau_moi"].strip().lower())
        x["trung_dau_moi_voi"] = [i for i in trung[x["_khoa"]] if i != x["id"]]
    tong_the = xu_ly_tong_the(res, host, link_mau(ROOT.parents[1]))
    for x in res:
        x.pop("_khoa")
    bac = collections.Counter(x["de_xuat"]["bac"] for x in res)
    team = collections.Counter(x["de_xuat"]["team"] for x in res if x["de_xuat"]["team"])
    tom = {"so_work_order": len(res), "cho_duyet": len(res), "co_nguoi_nhan": 0,
           "co_id_so_trong_danh_muc": sum(bool(x["ids_co_trong_danh_muc"]) for x in res),
           "chi_nhac_ai_ngoai_khong_id": sum(bool(x["ai_ngoai"]) and not x["ids_co_trong_danh_muc"] for x in res),
           "de_xuat_theo_bac": dict(bac), "team_de_xuat_nhieu_nhat": team.most_common(10),
           "tuoi_ngay": {"nho_nhat": min(x["tuoi_ngay"] for x in res), "lon_nhat": max(x["tuoi_ngay"] for x in res)},
           "so_id_chu_nha_trong_danh_muc": len(host), "khong_tu_duyet": True,
           "theo_nhom": dict(sorted(collections.Counter(x["nhom"] for x in res).items())),
           "theo_nang_luc": dict(sorted(collections.Counter(k for x in res for k in x["nang_luc"] or ["chua_ro"]).items())),
           "canh_bao": dict(collections.Counter(c for x in res for c in x["canh_bao"]).most_common()),
           "co_dau_moi_trung": sum(bool(x["trung_dau_moi_voi"]) for x in res), "xu_ly_tong_the": tong_the}
    (out / "phan_tich.json").write_text(json.dumps({"tom_tat": tom, "work_order": res}, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    with open(out / "phan_tich.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "nhom", "ids_nhac", "ids_chu_nha", "ai_ngoai", "nang_luc", "canh_bao", "trung_dau_moi_voi",
                    "tuoi_ngay", "team_de_xuat", "bac", "trang_thai", "uu_tien_34", "quyen", "nang_luc_ly_do", "trung",
                    "payload", "ket_luan"])
        for x in res:
            w.writerow([x["id"], x["nhom"], " ".join(x["ids_nhac"]), " ".join(x["ids_chu_nha"]), " ".join(x["ai_ngoai"]),
                        " ".join(x["nang_luc"]), "; ".join(x["canh_bao"]), " ".join(x["trung_dau_moi_voi"]),
                        x["tuoi_ngay"], x["de_xuat"]["team"] or "", x["de_xuat"]["bac"], x["trang_thai"]]
                       + ([b["uu_tien_34"], "; ".join(b["quyen"]), "; ".join(b["nang_luc"]), b["trung"], b["payload"],
                           b["ket_luan"]] if (b := x.get("doi_chieu_bon_mat")) else ["", "", "", "", "", ""]))
    return tom


if __name__ == "__main__":
    print(json.dumps(main(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])), ensure_ascii=False, indent=1))
