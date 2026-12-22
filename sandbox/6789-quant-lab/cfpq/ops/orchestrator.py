"""Công thức tự vận hành • một chu kỳ = định vị → phân công → phối hợp → kiểm tra → tích luỹ → phát hiện lỗi →
phục hồi → đề xuất nâng cấp. Chạy định kỳ (mỗi giờ) và in báo cáo giờ Việt Nam (UTC+7).

An toàn: chu kỳ chỉ làm việc trong danh sách tự làm được (guard.SELF_ALLOWED): xếp lại việc, sinh việc kiểm chứng
và việc hỗ trợ có khoá chống trùng. Khi phát hiện sổ hoặc nhật ký Gateway mất toàn vẹn, chu kỳ chuyển sang
SAFE_MODE: dừng sinh việc mới và báo Human Governance — KHÔNG tự "sửa" lịch sử.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..sbt.model import CHAPTERS, vi_tri
from ..upgrade import DIMENSIONS, classify
from ..upgrade.formula import _valid_evidence, profile, support_plan

VN = timezone(timedelta(hours=7))


def locate(subject: str) -> dict:
    """Định vị một ID Số trong cấu trúc 5 Nhóm • 10 Chương (không cấp ID): theo quyết định HG nếu có (505, 58), còn lại
    theo chữ số đầu."""
    v = vi_tri(subject)
    out = {"id": subject, "chapter": v["chuong"], "chapter_name": CHAPTERS.get(v["chuong"] or ""), "group": v["nhom"]}
    if v["dac_cach"]:
        out["dac_cach"] = True          # chỉ 58: ID khác giữ nguyên dạng kết quả cũ
    return out


def run_cycle(svc, gw, subjects: list[str], now: datetime, verifiers_by_layer: dict[str, list[str]] | None = None) -> dict:
    """Một chu kỳ tự vận hành. verifiers_by_layer: lớp → danh sách agent_id có quyền kiểm lớp đó (để giao việc kiểm)."""
    rep: dict = {"time_vn": now.astimezone(VN).strftime("%Y-%m-%d %H:%M UTC+7"), "mode": "NORMAL", "steps": {}}

    # 1. KIỂM TRA toàn vẹn trước mọi thứ
    led_ok = svc.integrity()
    gw_ok = gw.verify_audit()
    rep["steps"]["kiem_tra"] = {"ledger": led_ok, "gateway_audit_ok": gw_ok["ok"]}
    if not led_ok["ok"] or not gw_ok["ok"]:
        rep["mode"] = "SAFE_MODE"
        rep["human_governance_alert"] = "Mất toàn vẹn sổ hoặc nhật ký Gateway — dừng sinh việc, chờ Human Governance"
        return rep

    # 2. PHÁT HIỆN LỖI + 3. PHỤC HỒI (trong phạm vi an toàn)
    assert classify("requeue_task", True, True)["decision"] == "SELF_ALLOWED"
    reaped = gw.reap_expired()
    st = gw.status()
    rep["steps"]["phat_hien_loi"] = {"expired_leases_requeued_or_blocked": reaped, "blocked_tasks": st["counts"]["BLOCKED"],
                                     "oldest_queued_age_s": round(st["oldest_queued_age_s"], 1)}

    # 4. ĐỊNH VỊ
    rep["steps"]["dinh_vi"] = [locate(s) for s in subjects]

    # 5. PHÂN CÔNG việc kiểm chứng cho bằng chứng chưa hợp lệ (chống trùng bằng idem_key; không giao cho bên nộp)
    valid = _valid_evidence(svc.ledger)
    assigned = []
    vbl = verifiers_by_layer or {}
    for e in svc.ledger.entries:
        if e["kind"] != "EVIDENCE" or e["subject"] not in subjects or e["seq"] in valid:
            continue
        for layer, agents in sorted(vbl.items()):
            for ag in agents:
                if ag == e["submitted_by"]:
                    continue
                r = gw.submit("selftest", e["subject"], {"seed": e["seq"], "params": {"verify_evidence": e["seq"],
                              "layer": layer, "assignee": ag}}, idem_key=f"VERIFY-{e['seq']}-{layer}-{ag}")
                assigned.append({"evidence": e["seq"], "layer": layer, "assignee": ag, "duplicate": r["duplicate"]})
                break  # một người kiểm mỗi lớp mỗi chu kỳ
    rep["steps"]["phan_cong"] = {"new": sum(not a["duplicate"] for a in assigned),
                                 "already_assigned": sum(a["duplicate"] for a in assigned)}

    # 6. PHỐI HỢP ba nhánh: nhánh mạnh kèm nhánh yếu
    plans = []
    for s in subjects:
        for p in support_plan(profile(svc.ledger, s, )):
            r = gw.submit("selftest", s, {"seed": 1, "params": p}, idem_key=p["idem_key"], branch=p["mentor_branch"])
            plans.append(r["duplicate"])
    rep["steps"]["phoi_hop"] = {"support_tasks_new": plans.count(False), "support_tasks_existing": plans.count(True)}

    # 7. TÍCH LUỸ: thống kê sổ tri thức 366 ngày
    days = {e["day"] for e in svc.ledger.entries}
    rep["steps"]["tich_luy"] = {"entries": len(svc.ledger.entries), "distinct_days": len(days),
                                "valid_evidence": len(valid), "head": svc.ledger.head}

    # 8. NÂNG CẤP: chỉ đề xuất; mọi thay đổi ngoài danh sách an toàn đều chờ Human Governance
    levels = {s: profile(svc.ledger, s)["overall"] for s in subjects}
    rep["steps"]["nang_cap"] = {"overall_level": levels, "acceptance": {s: svc.acceptance_status(s)["status"] for s in subjects},
                                "proposals_need_human": [classify(a)["action"] for a in ("approve_level_7_plus",)]}
    rep["gateway_counts"] = st["counts"]
    return rep


def format_report(rep: dict) -> str:
    """Báo cáo theo giờ, tiếng Việt, UTC+7."""
    s = rep["steps"]
    lines = [f"505 • D & V • Báo cáo tự vận hành • {rep['time_vn']}", f"Chế độ: {rep['mode']}"]
    if rep["mode"] == "SAFE_MODE":
        lines.append("⚠️ " + rep["human_governance_alert"])
        return "\n".join(lines)
    k = s["kiem_tra"]
    lines += [f"Kiểm tra: sổ {'OK' if k['ledger']['ok'] else 'LỖI'} ({k['ledger'].get('entries', 0)} bản ghi) • "
              f"nhật ký Gateway {'OK' if k['gateway_audit_ok'] else 'LỖI'}",
              f"Phát hiện lỗi • phục hồi: {s['phat_hien_loi']['expired_leases_requeued_or_blocked']} lease quá hạn đã xử lý • "
              f"BLOCKED {s['phat_hien_loi']['blocked_tasks']}",
              f"Phân công kiểm chứng: mới {s['phan_cong']['new']} • đã có {s['phan_cong']['already_assigned']}",
              f"Phối hợp ba nhánh: việc hỗ trợ mới {s['phoi_hop']['support_tasks_new']}",
              f"Tích luỹ: {s['tich_luy']['valid_evidence']} bằng chứng hợp lệ • {s['tich_luy']['distinct_days']} ngày • "
              f"head {s['tich_luy']['head'][:16]}…",
              "Cấp đã kiểm chứng: " + ", ".join(f"{k2}={v}" for k2, v in s["nang_cap"]["overall_level"].items()),
              "Nghiệm thu: " + ", ".join(f"{k2}={v}" for k2, v in s["nang_cap"]["acceptance"].items()),
              "SANDBOX PRACTICE GO • PRODUCTION NO GO • NOT SELF-ACK"]
    return "\n".join(lines)


def dimensions() -> dict:
    return DIMENSIONS
