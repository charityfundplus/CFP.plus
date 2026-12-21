"""Một luồng điều phối: điều kiện kích hoạt SBT • Team SBT • Tổng Team theo ID hiện hữu (HG 21/12/2026 04:37Z mục 4, 5).

Chỉ đọc, không kích hoạt gì. Ghép bốn nguồn đã có thành một bảng điều kiện cho từng ID:
- Registry / danh mục ID hiện hữu (cfpq.sbt.catalog): ID có nguồn, làm chủ nhà được (cùng luật 146 ID chủ nhà).
- Kho Siêu Bộ Tam (SbtStore): bản ghi SBT 3 nhánh, Team gốc, nhiệm vụ (mission_key), đội hình Tổng Team.
- Gateway 3.0 (workers): tác nhân của từng nhánh đã đăng ký và còn nhịp tim (đúng điều kiện kết nối của bộ giao việc).
- Cổng Human Governance: HG TOKEN và quyền execute_approved; Worker thực thi luôn TẮT tới khi anh duyệt riêng.
Mỗi điều kiện ghi rõ đạt hay chưa, lý do, và ai làm được bước đó. Không cấp ID, không tạo bản ghi, không tự ACK.
"""
from __future__ import annotations

from .model import BRANCHES, TONG_TEAM_SIZE
from .store import NotFound

HG_HOST_NO_PAGE = {"368"}         # cùng ngoại lệ với services/forum/hosts.py (HG 17/12/2026)
# Quyết định mở của anh cho Tổng Team (de-xuat-tong-team-111-20261221/DE-XUAT.md): chưa có thì chưa kích hoạt.
TONG_TEAM_HG_MO = ("ID Tổng SBT (Registry không có vai Tổng)", "Tầng 100 theo cách A, B hay C")


def _dk(ma: str, dat: bool, ly_do: str, ai_lam: str) -> dict:
    return {"ma": ma, "dat": bool(dat), "ly_do": ly_do, "ai_lam": ai_lam}


def chu_nha_duoc(cfp_id: str, id_catalog: dict) -> bool:
    c = id_catalog.get(cfp_id)
    return bool(c) and not c["conflict_range"] and (c["has_page"] or cfp_id in HG_HOST_NO_PAGE)


def san_sang_sbt(cfp_id: str, *, id_catalog: dict, store, gw, now: float, hb_ttl_s: float = 15.0,
                 hg_gate: bool = False) -> dict:
    c = id_catalog.get(cfp_id)
    dk = [_dk("id_hien_huu", c is not None and not c["conflict_range"],
              "có trong danh mục ID hiện hữu" if c and not c["conflict_range"] else
              ("nằm trong vùng xung đột 69110–69119" if c else "không có trong danh mục: không được cấp mới"),
              "Human Governance (nguồn Registry)"),
          _dk("chu_nha", chu_nha_duoc(cfp_id, id_catalog),
              "đủ điều kiện làm chủ nhà (có trang)" if chu_nha_duoc(cfp_id, id_catalog) else "chưa có trang ID",
              "Website (thêm trang theo nguồn)")]
    sbt = None
    if store is not None:
        try:
            sbt = store.get_sbt(cfp_id)
        except NotFound:                                       # chưa là SBT; lỗi khác (kết nối kho) phải nổi lên
            sbt = None
    dk.append(_dk("sbt_3_nhanh", sbt is not None,
                  "đã là Siêu Bộ Tam, đủ 3 nhánh dẫn dắt" if sbt else "chưa có bản ghi Siêu Bộ Tam trong kho",
                  "operator tạo bằng POST /sbt (propose), dry-run trước"))
    team = (sbt or {}).get("team") or {}
    thieu = [b for b in sorted(BRANCHES) if not team.get(b)]
    dk.append(_dk("team_goc", sbt is not None and not thieu,
                  "mỗi nhánh có thành viên hỗ trợ" if sbt and not thieu else
                  f"nhánh chưa có thành viên hỗ trợ: {', '.join(thieu) or 'chưa có SBT'}",
                  "operator đặt Team gốc (PUT /sbt/{id}/team)"))
    ms = (sbt or {}).get("missions") or []
    dk.append(_dk("nhiem_vu", bool(ms), f"{len(ms)} nhiệm vụ (mission_key)" if ms else
                  "chưa có nhiệm vụ: token tác nhân không thể giới hạn theo mission_key",
                  "Human Governance duyệt nhiệm vụ, operator tạo"))
    ws = [w for w in (gw.workers() if gw is not None else []) if w["sbt_id"] == cfp_id]
    for b in sorted(BRANCHES):
        mine = [w for w in ws if w["branch"] == b]
        song = [w for w in mine if now - w["last_seen"] <= hb_ttl_s]
        dk.append(_dk(f"tac_nhan_{b}", bool(song),
                      f"{len(song)}/{len(mine)} tác nhân còn nhịp tim" if mine else "chưa đăng ký tác nhân với Gateway",
                      f"nhánh {b} đăng ký tác nhân (POST /gw3/workers) và gửi nhịp tim"))
    dk.append(_dk("cong_hg", hg_gate, "cổng Human Governance đã cấu hình" if hg_gate else
                  "chưa đặt HG TOKEN: chưa cấp được execute_approved (đúng quyết định hiện hành)", "Human Governance"))
    ky_thuat = [x for x in dk if x["ma"] != "cong_hg"]
    return {"id": cfp_id, "cap": "SBT", "dieu_kien": dk,
            "con_thieu": [x["ma"] for x in dk if not x["dat"]],
            "trang_thai": ("SAN_SANG_TRINH_HG" if all(x["dat"] for x in ky_thuat) else "THIEU_DIEU_KIEN"),
            "worker_thuc_thi": "TAT", "kich_hoat": False}


def san_sang_tong_team(host_team: str, *, id_catalog: dict, store, gw, now: float, hb_ttl_s: float = 15.0,
                       hg_gate: bool = False) -> dict:
    chu = san_sang_sbt(host_team, id_catalog=id_catalog, store=store, gw=gw, now=now, hb_ttl_s=hb_ttl_s,
                       hg_gate=hg_gate)
    f = None
    if store is not None:
        try:
            f = store.formation("TONG_TEAM_111", host_team)
        except NotFound:
            f = None
    dk = [_dk("chu_nha_san_sang", chu["trang_thai"] == "SAN_SANG_TRINH_HG",
              "SBT chủ nhà đủ điều kiện kỹ thuật" if chu["trang_thai"] == "SAN_SANG_TRINH_HG" else
              "SBT chủ nhà còn thiếu: " + ", ".join(x for x in chu["con_thieu"] if x != "cong_hg"),
              "xem điều kiện của SBT chủ nhà"),
          _dk("doi_hinh", f is not None and f["count"] == TONG_TEAM_SIZE,
              (f"{f['count']}/{f['capacity']} SBT trong đội hình" + (" (dry-run)" if f["dry_run"] else ""))
              if f else "chưa có đội hình TONG_TEAM_111 của chủ nhà này",
              "operator lập đội hình dry-run từ ID trong Registry (POST /sbt/formations)")]
    dk += [_dk("hg_" + str(k + 1), False, f"chờ anh quyết: {q}", "Human Governance") for k, q in enumerate(TONG_TEAM_HG_MO)]
    return {"host_team": host_team, "cap": "TONG_TEAM_111", "chu_nha": chu, "dieu_kien": dk,
            "con_thieu": [x["ma"] for x in dk if not x["dat"]],
            "trang_thai": "THIEU_DIEU_KIEN" if any(not x["dat"] for x in dk[:2]) else "CHO_HG",
            "worker_thuc_thi": "TAT", "kich_hoat": False}
