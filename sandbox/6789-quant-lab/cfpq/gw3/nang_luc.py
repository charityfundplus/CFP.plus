"""6788 • Bản đồ năng lực nhận việc của các Team SBT (HG 21/12/2026 23:48Z: "6788 tập trung tổ chức năng lực nhận việc
thực tế của các Team SBT").

Chỉ đọc. Ghép đúng dữ liệu bộ giao việc đang dùng (dispatch.Dispatcher.readiness/tier) thành một bảng để 505 và 87783
thấy trong vài giây:
- theo từng Team SBT (ID Số hiện hữu) và nhánh: tác nhân nào còn liên lạc, nhận đẩy hay chỉ kéo, năng lực, chỗ trống,
  có giới hạn nhiệm vụ không; Team đó lúc này có nhận được việc không, nếu không thì vì sao;
- theo từng loại việc (kind): bao nhiêu Team đang nhận được;
- theo từng việc đang chờ: ai nhận được và ở tầng nào (chủ nhà → cùng Chương → cùng Nhóm → bất kỳ), hoặc vì sao chưa ai
  nhận (đếm tác nhân trượt từng điều kiện kết nối / quyền / năng lực / tài nguyên).
Không giao việc, không gọi tick(), không đổi trạng thái, không lộ token hay payload. Không cấp ID, quyền hay token.
"""
from __future__ import annotations

from .dispatch import TIERS, Dispatcher

DIEU_KIEN = ("ket_noi", "quyen", "nang_luc", "tai_nguyen")


def ban_do(d: Dispatcher, so_viec: int = 50) -> dict:
    with d._lock:
        now = d.clock()
        ws = d.gw.workers()
        teams: dict[str, dict] = {}
        theo_kind: dict[str, set] = {}
        for w in ws:
            song = (now - w["last_seen"] <= d.hb_ttl_s) and w["worker_id"] not in d._down
            day = w["worker_id"] in d._res
            trong = max(0, w["max_leases"] - w["held"])
            ms = d._missions.get(w["worker_id"])
            nhan = song and day and trong > 0
            ly_do = [] if nhan else [x for x, ok in (("mat_lien_lac", song), ("chua_nhan_day", day),
                                                     ("het_cho", trong > 0)) if not ok]
            t = teams.setdefault(w["sbt_id"], {"sbt_id": w["sbt_id"], "nhanh": {}, "nhan_viec_duoc": False,
                                               "nang_luc": set()})
            t["nhanh"].setdefault(w["branch"], []).append({
                "worker_id": w["worker_id"], "lien_lac": song, "nhan_day": day, "cho_trong": trong,
                "dang_giu": w["held"], "nang_luc": sorted(w["capabilities"]),
                "gioi_han_nhiem_vu": None if ms is None else len(ms),
                "nhan_viec_duoc": nhan, "ly_do": ly_do, "giay_tu_nhip_tim": round(now - w["last_seen"], 1)})
            if nhan:
                t["nhan_viec_duoc"] = True
                t["nang_luc"] |= set(w["capabilities"])
                for k in w["capabilities"]:
                    theo_kind.setdefault(k, set()).add(w["sbt_id"])
        for t in teams.values():
            t["nang_luc"] = sorted(t["nang_luc"])
            t["nhanh_thieu"] = sorted({"6789", "6788", "6776"} - set(t["nhanh"]))
        viec = []
        for task in d.gw.queued(so_viec):
            excl = d._excluded.get(task["task_id"], set())
            truot = {k: 0 for k in DIEU_KIEN}
            ung = []
            for w in ws:
                if w["worker_id"] not in d._res or w["worker_id"] in excl:
                    continue
                r = d.readiness(w, task, now)
                if r["ok"]:
                    ung.append({"worker_id": w["worker_id"], "sbt_id": w["sbt_id"],
                                "tang": Dispatcher.tier(task["owner_sbt"], w["sbt_id"])})
                else:
                    for k in DIEU_KIEN:
                        truot[k] += 0 if r[k] else 1
            ung.sort(key=lambda u: (TIERS.index(u["tang"]), u["worker_id"]))
            viec.append({"task_id": task["task_id"], "kind": task["kind"], "owner_sbt": task["owner_sbt"],
                         "branch": task.get("branch"), "cho_giay": round(now - task["created"], 1),
                         "co_nhiem_vu": bool((task.get("payload") or {}).get("mission_key")),
                         "nguoi_nhan_duoc": ung[:5], "so_nguoi_nhan_duoc": len(ung),
                         "da_loai": len(excl), "truot_dieu_kien": truot if not ung else {},
                         "chu_nha_nhan_duoc": any(u["tang"] == "chu_nha" for u in ung)})
        return {"luc": now, "hb_ttl_s": d.hb_ttl_s,
                "tong": {"team": len(teams), "team_nhan_viec_duoc": sum(t["nhan_viec_duoc"] for t in teams.values()),
                         "tac_nhan": len(ws), "viec_cho": len(viec),
                         "viec_khong_ai_nhan": sum(1 for v in viec if not v["so_nguoi_nhan_duoc"])},
                "theo_kind": {k: sorted(v) for k, v in sorted(theo_kind.items())},
                "team": [teams[k] for k in sorted(teams)], "viec_cho": viec,
                "chi_doc": True, "self_ack_possible": False}
