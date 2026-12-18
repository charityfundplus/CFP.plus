"""Công thức nâng cấp dùng chung • 87788 • đề xuất (DRAFT • chờ Human Governance).

Cấp năng lực L ∈ {0..9} cho từng (Siêu Bộ Tam, nhánh, chiều năng lực). Cấp ĐÃ KIỂM CHỨNG là L lớn nhất mà
mọi điều kiện của 1..L cùng đạt (đơn điệu). Điều kiện để giữ cấp L ≥ 1, tính trên bằng chứng HỢP LỆ
(có ≥1 VERIFY PASS, không có VERIFY FAIL, chưa bị REVOKE):

  E(L) = L                          số bằng chứng hợp lệ
  R(L) = ⌈L / 3⌉                    số vòng kiểm chứng (ngày khác nhau)            — nhiều vòng
  V(L) = min(3, 1 + ⌊(L−1)/3⌋)      số người kiểm độc lập khác nhau                — nhiều hướng
  S(L) = min(3, 1 + ⌊(L−1)/3⌋)      số Siêu Bộ Tam khác nhau của người kiểm        — nhiều hướng
  Y(L) = min(5, 1 + ⌊L/2⌋)          số lớp khác nhau (code/test/data/domain/safety/ethics) — nhiều lớp
  L ≥ 4: phải có lớp "safety";  L ≥ 6: phải có thêm lớp "ethics"
  L ≥ 7: phải có bản ghi HG_APPROVE của Human Governance cho đúng cấp đó trở lên

Tri thức chỉ tích luỹ (sổ không xoá). Cấp có thể giảm khi bằng chứng bị thu hồi hoặc kiểm chứng FAIL —
đó là trung thực, không phải mất tri thức: bằng chứng cũ vẫn nằm trong sổ.
Hệ thống KHÔNG tự nâng cấp chính nó: cấp chỉ tăng khi có kiểm chứng của bên khác; cấp 7–9 cần con người.
"""

from __future__ import annotations

import math
from collections import defaultdict

from .ledger import BRANCHES, DIMENSIONS, Ledger

MAX_LEVEL = 9


def requirements(L: int) -> dict:
    return {"evidence": L, "rounds": math.ceil(L / 3), "verifiers": min(3, 1 + (L - 1) // 3),
            "verifier_sbts": min(3, 1 + (L - 1) // 3), "layers": min(5, 1 + L // 2),
            "must_layers": (["safety"] if L >= 4 else []) + (["ethics"] if L >= 6 else []),
            "human_governance": L >= 7}


def _valid_evidence(ledger: Ledger) -> dict[int, dict]:
    ev = {e["seq"]: {"rec": e, "pass": [], "fail": False, "revoked": False}
          for e in ledger.entries if e["kind"] == "EVIDENCE"}
    for e in ledger.entries:
        if e["kind"] == "VERIFY":
            if e["verdict"] == "PASS":
                ev[e["evidence"]]["pass"].append(e)
            else:
                ev[e["evidence"]]["fail"] = True
        elif e["kind"] == "REVOKE":
            ev[e["evidence"]]["revoked"] = True
    return {k: v for k, v in ev.items() if v["pass"] and not v["fail"] and not v["revoked"]}


def level_for(ledger: Ledger, subject: str, branch: str, dimension: str, _valid=None) -> dict:
    valid = _valid if _valid is not None else _valid_evidence(ledger)
    mine = [v for v in valid.values() if v["rec"]["subject"] == subject and v["rec"]["branch"] == branch
            and v["rec"]["dimension"] == dimension]
    checks = [x for v in mine for x in v["pass"]]
    have = {"evidence": len(mine), "rounds": len({c["round"] for c in checks}),
            "verifiers": len({c["verifier"] for c in checks}), "verifier_sbts": len({c["verifier_sbt"] for c in checks}),
            "layers": len({c["layer"] for c in checks})}
    layer_set = {c["layer"] for c in checks}
    hg = max([e["level"] for e in ledger.entries if e["kind"] == "HG_APPROVE" and e["subject"] == subject
              and e["branch"] == branch and e["dimension"] == dimension] or [0])
    level, blocker = 0, None
    for L in range(1, MAX_LEVEL + 1):
        req = requirements(L)
        miss = [k for k in ("evidence", "rounds", "verifiers", "verifier_sbts", "layers") if have[k] < req[k]]
        miss += [f"layer:{m}" for m in req["must_layers"] if m not in layer_set]
        if req["human_governance"] and hg < L:
            miss.append("human_governance")
        if miss:
            blocker = {"next_level": L, "missing": miss, "need": req}
            break
        level = L
    return {"level": level, "have": have, "next": blocker}


def profile(ledger: Ledger, subject: str) -> dict:
    """Hồ sơ năng lực một Siêu Bộ Tam: cấp từng nhánh × chiều; cấp chung = nhánh yếu nhất (cả đội cùng lên)."""
    valid = _valid_evidence(ledger)
    grid = {d: {b: level_for(ledger, subject, b, d, valid)["level"] for b in BRANCHES} for d in DIMENSIONS}
    return {"subject": subject, "grid": grid,
            "sbt_level": {d: min(v.values()) for d, v in grid.items()},
            "overall": min(min(v.values()) for v in grid.values())}


def support_plan(prof: dict, gap: int = 2) -> list[dict]:
    """Ba nhánh bình đẳng hỗ trợ lẫn nhau: chiều nào lệch ≥ gap cấp → nhánh mạnh nhất kèm nhánh yếu nhất."""
    plan = []
    for d, lv in prof["grid"].items():
        hi = max(lv, key=lambda b: (lv[b], b)); lo = min(lv, key=lambda b: (lv[b], b))
        if lv[hi] - lv[lo] >= gap:
            plan.append({"subject": prof["subject"], "dimension": d, "mentor_branch": hi, "learner_branch": lo,
                         "from_level": lv[lo], "target_level": lv[lo] + 1,
                         "idem_key": f"SUPPORT-{prof['subject']}-{d}-{lo}-L{lv[lo] + 1}"})
    return plan


def rollup(ledger: Ledger, subjects: list[str], group_of=None) -> dict:
    """Tổng hợp cho Team / Tổng Team / 5 Nhóm / 10 Chương: phân bố cấp chung và theo nhóm."""
    valid = _valid_evidence(ledger)
    idx: dict[str, dict] = defaultdict(dict)
    for k, v in valid.items():
        idx[v["rec"]["subject"]][k] = v
    dist = defaultdict(int)
    by_group = defaultdict(lambda: defaultdict(int))
    for s in subjects:
        mine = idx.get(s)
        lvl = min(level_for(ledger, s, b, d, mine)["level"] for d in DIMENSIONS for b in BRANCHES) if mine else 0
        dist[lvl] += 1
        if group_of:
            by_group[group_of(s)][lvl] += 1
    return {"subjects": len(subjects), "level_distribution": dict(sorted(dist.items())),
            "by_group": {g: dict(sorted(v.items())) for g, v in sorted(by_group.items())}}
