"""Dựng thực tế trong Sandbox: 1 Siêu Bộ Tam 368, 1 Team Siêu Bộ Tam, 1 Tổng Team 111 Siêu Bộ Tam (DRY-RUN).

Đi đúng đường của người dùng thật: qua API FastAPI (TestClient, chạy cục bộ, không mạng, không chi phí),
operator chỉ tạo Siêu Bộ Tam và cấp token; đề xuất, đội hình và giao việc dùng token riêng (read + propose).
Không dùng nhãn vai giả: trưởng nhánh và thành viên Team là "vị trí trống, chờ chỉ định" cho tới khi Human
Governance chỉ định tác nhân thật. Script dựng giữ tạm token của vị trí trống (chỉ read + propose, trong bộ nhớ)
để dựng cấu trúc, không bỏ phiếu thay ai, nên đề xuất Tổng Team 111 để ngỏ (OPEN) và manifest ghi "chưa nghiệm
thu". Không cấp ID mới.
Không cấp execute_approved (cổng Human Governance tắt khi dựng), nên việc dừng ở "Đã giao, chờ nhận".
Token operator sinh ngẫu nhiên mỗi lần chạy và không ghi ra đĩa; manifest không chứa token.

Dùng:  python scripts/build_sbt_368_sandbox.py <thư_mục_ra_mới> [config/sbt_mau.json]

Nhân rộng: chép config/sbt_mau.json, đổi "host" sang một ID Số đã có trong danh mục; không sửa mã.
"""

from __future__ import annotations

import json
import pathlib
import secrets
import sys

from fastapi.testclient import TestClient

from cfpq.api import create_app
from cfpq.gw3 import KINDS
from cfpq.sbt import catalog

CFG_DEFAULT = pathlib.Path(__file__).resolve().parents[1] / "config" / "sbt_mau.json"


# Chủ nhà chưa có trang trong Registry nhưng Human Governance đã duyệt làm mẫu (không mở rộng qua cấu hình).
HG_HOST_NO_PAGE = {"368": "HG 17/12/2026: 368 là Siêu Bộ Tam mẫu trong Sandbox, Team chủ nhà theo PR #261"}


def load_cfg(path: str | pathlib.Path = CFG_DEFAULT) -> dict:
    """Cấu hình nhân rộng (config/sbt_mau.json). Chỉ nhận ba nhánh gốc; không có trường nào tạo ID."""
    cfg = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    if sorted(cfg["nhanh"]) != ["6776", "6788", "6789"]:
        raise SystemExit("Cấu hình phải có đúng ba nhánh gốc 6789, 6788, 6776")
    if not (1 <= int(cfg["vi_tri_team_moi_nhanh"]) <= 4):
        raise SystemExit("vi_tri_team_moi_nhanh ngoài khoảng 1–4")
    if int(cfg["tong_team"]["so_thanh_vien_ngoai_host"]) != 110:
        raise SystemExit("Tổng Team 111 = host + 110 Siêu Bộ Tam")
    return cfg


_CFG = load_cfg()
HOST = _CFG["host"]
BR = tuple(_CFG["nhanh"])
SCALE = tuple(_CFG["khung_nhan_rong"])


UNASSIGNED = "Chưa chỉ định"                         # vị trí trống, không phải danh tính
TEST_ACTOR = "Script dựng Sandbox"                   # giữ tạm vị trí trống để dựng cấu trúc; không bỏ phiếu


def leads(i: str) -> dict:
    return {b: f"{UNASSIGNED} • trưởng nhánh {b}" for b in BR}


def ok(r, code: int = 200) -> dict:
    if r.status_code != code:
        raise SystemExit(f"{r.request.method} {r.request.url.path} -> {r.status_code}: {r.text}")
    return r.json()


def main(out: pathlib.Path, cfg_path: str | pathlib.Path | None = None) -> dict:
    global HOST, BR, SCALE
    cfg = load_cfg(cfg_path or CFG_DEFAULT)
    HOST, BR, SCALE = cfg["host"], tuple(cfg["nhanh"]), tuple(cfg["khung_nhan_rong"])
    slots, n_members = int(cfg["vi_tri_team_moi_nhanh"]), int(cfg["tong_team"]["so_thanh_vien_ngoai_host"])
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} đã có dữ liệu, không ghi đè")
    out.mkdir(parents=True, exist_ok=True)
    repo = pathlib.Path(__file__).resolve().parents[3]
    cat = catalog.build(repo)
    if HOST not in cat or cat[HOST]["conflict_range"]:
        raise SystemExit(f"{HOST} không có trong danh mục hiện hữu (không cấp ID mới)")
    if not cat[HOST]["has_page"] and HOST not in HG_HOST_NO_PAGE:
        raise SystemExit(f"{HOST} chưa có trang trong Registry: không dựng Link Mẫu cho ID chưa có trang "
                         "(Một ID Số = Một Link Mẫu)")
    members = sorted(i for i, v in cat.items() if v["has_page"] and not v["conflict_range"] and i != HOST)[:n_members]
    if len(members) != n_members:
        raise SystemExit(f"Danh mục chỉ có {len(members)} ID có trang, cần {n_members} (không cấp ID mới)")
    op = secrets.token_urlsafe(24)
    c = TestClient(create_app(op, str(out / "gw3.sqlite"), f"sqlite:///{out / 'sbt.sqlite'}", str(repo)))
    OP = {"Authorization": f"Bearer {op}"}

    def opw(b: str = "6789") -> dict:
        return {**OP, "X-CFP-Branch": b}

    # 1. Siêu Bộ Tam 368 + Team Siêu Bộ Tam (Team trong Team)
    ok(c.post("/sbt", json={"id": HOST, "leads": leads(HOST)}, headers=opw()), 201)
    sup = {b: [{"agent": f"{UNASSIGNED} • {b} • vị trí {k}", "role": "vị trí trống, chờ chỉ định"} for k in range(1, slots + 1)]
           for b in BR}
    ok(c.put(f"/sbt/{HOST}/team", json={"support": sup}, headers=opw()))

    tok = {}
    for b in BR:
        t = ok(c.post("/auth/agents", json={"agent": leads(HOST)[b], "sbt_id": HOST, "branch": b,
                                            "scopes": ["read", "propose"]}, headers=OP), 201)
        tok[b] = {"Authorization": f"Bearer {t['token']}"}

    # Tạo nhiệm vụ chỉ qua cổng Human Governance (write_noncanonical). Bản dựng thử chạy với cổng HG đóng,
    # nên không tạo nhiệm vụ: ghi lại rằng token trưởng nhánh bị từ chối và nhiệm vụ chờ Human Governance.
    m_try = c.post(f"/sbt/{HOST}/missions", json={"title": f"Website và Link Mẫu {HOST} (mẫu)"}, headers=tok["6789"])
    if m_try.status_code != 403:
        raise SystemExit(f"token trưởng nhánh tạo được nhiệm vụ ({m_try.status_code}) — trái THIET-KE điểm 1")
    mission = {"status": "CHO_HUMAN_GOVERNANCE", "lead_token_http": m_try.status_code}
    dec = ok(c.post(f"/sbt/{HOST}/decisions", json={"subject": "Lập Tổng Team 111 Siêu Bộ Tam trong Sandbox (DRY-RUN)"},
                    headers=tok["6789"]), 201)
    # Không bỏ phiếu: chỉ trưởng nhánh thật do Human Governance chỉ định mới bỏ phiếu.

    # 2. Tổng Team 111: chủ nhà 368 + 110 Siêu Bộ Tam từ ID hiện hữu có trang
    for i in members:
        ok(c.post("/sbt", json={"id": i, "leads": leads(i)}, headers=opw()), 201)
    ok(c.post("/sbt/formations", json={"kind": "TONG_TEAM_111", "host_team": HOST,
                                       "name": "Tổng Team 111 Siêu Bộ Tam (DRY-RUN)"}, headers=tok["6788"]), 201)
    t111 = ok(c.post(f"/sbt/formations/TONG_TEAM_111/{HOST}/members", json={"sbt_ids": [HOST] + members},
                     headers=tok["6776"]))
    # 3. Khung nhân rộng (rỗng, DRY-RUN): 366 Team Ngày, 200 Dự án gốc, 249×10×10
    scale = [ok(c.post("/sbt/formations", json={"kind": k, "host_team": HOST, "name": f"{k} (khung, DRY-RUN)"},
                       headers=tok["6789"]), 201) for k in SCALE]

    # 4. Giao việc qua Gateway 3.0 (chờ nhận: nhận việc cần execute_approved do Human Governance cấp)
    kind = sorted(KINDS)[0]
    task = ok(c.post(f"/sbt/{HOST}/gw3/tasks", json={"kind": kind, "seed": 368, "idem_key": f"sandbox-{HOST}-1"},
                     headers=tok["6789"]))
    hg = c.post("/auth/hg-grants", json={"credential_id": "x", "scope": "execute_approved", "hg_ref": "x"})

    # 4b. Văn Phòng Làm Việc: 10 Link Con chạy trên Backend (Notion/Canva là nguồn phụ).
    #     Chỉ ghi dữ kiện kiểm được (đường dẫn, nguồn, module); KHÔNG tự kiểm tra chéo (Link Con 7 để trống cho
    #     tác nhân thật), nên mọi mục ở trạng thái "CHƯA KIỂM TRA CHÉO".
    from cfpq import __version__
    office = [
        (0, "6776", "Phiên bản Backend", f"cfpq {__version__} • mã nguồn và lịch sử thay đổi theo Git",
         "sandbox/6789-quant-lab", ""),
        (1, "6788", "Kho tri thức chung", "Dùng chung kho CFP.plus (registry/, docs/), không tạo kho trùng",
         "registry/", ""),
        (2, "6788", f"Nguồn của ID {HOST}", "; ".join(cat[HOST]["sources"]) or "chưa có nguồn", "", ""),
        (3, "6789", "Hướng nghiên cứu Gateway 3.0",
         "Fencing lần giao • lùi lại có jitter • neo chuỗi kiểm toán • ngưỡng người kiểm duyệt", "", ""),
        (4, "6776", "Module Gateway 3.0", ", ".join(sorted(KINDS)), "/sbt/{ID}/office/4", ""),
        (5, "6789", "Điều phối nhiệm vụ mẫu", "Giao qua Gateway 3.0; nhận việc cần execute_approved do HG cấp",
         task["task_id"], ""),
        (6, "6776", "Bộ kiểm thử", "python -m pytest tests (đặt CFPQ_TEST_PG_URL để chạy thêm PostgreSQL)",
         "sandbox/6789-quant-lab/tests", ""),
        (8, "6789", f"Báo cáo tự động {HOST}", "Báo cáo chỉ đọc từ Backend; kết quả đạt vẫn chờ Human Governance",
         f"/sbt/{HOST}/report", ""),
        (9, "6788", "Diễn Đàn và hỗ trợ", "Phối hợp qua Diễn Đàn trên cùng dịch vụ Sandbox", "/_internal/forum/", ""),
    ]
    for slot, b, title, body, ref, mk in office:
        ok(c.post(f"/sbt/{HOST}/office/{slot}", json={"title": title, "body": body, "ref": ref, "mission_key": mk},
                  headers=tok[b]), 201)

    # 5. Kiểm tra, báo cáo, Website
    inv, audit = ok(c.get("/sbt/invariants", headers=OP)), ok(c.get("/sbt/audit/verify", headers=OP))
    report = ok(c.get(f"/sbt/{HOST}/report", headers=OP))
    (out / "site" / HOST).mkdir(parents=True)
    (out / "site" / HOST / "index.html").write_text(c.get(f"/sbt/{HOST}/page", headers=OP).text, encoding="utf-8")
    (out / "site" / HOST / "board.html").write_text(c.get(f"/sbt/{HOST}/board", headers=OP).text, encoding="utf-8")
    (out / "site" / HOST / "office.html").write_text(c.get(f"/sbt/{HOST}/office/page", headers=OP).text,
                                                     encoding="utf-8")
    prof = ok(c.get(f"/sbt/{HOST}/office", headers=OP))
    (out / f"office_{HOST}.json").write_text(json.dumps(prof, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / f"report_{HOST}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    handoff = ok(c.get(f"/sbt/{HOST}/handoff", headers=OP))      # chưa có việc kiểm chứng thì gói bàn giao trống
    (out / f"handoff_{HOST}.json").write_text(json.dumps(handoff, ensure_ascii=False, indent=1), encoding="utf-8")
    sbt = ok(c.get(f"/sbt/{HOST}", headers=OP))
    # HG 19/12/2026: Một ID Số = Một Link Mẫu = Một SBT = Một Team chủ nhà
    one = {"id_so": HOST, "link_mau": sbt["link_mau"], "sbt": sbt["id"], "team_chu_nha": sbt["host_team"]}
    if not (sbt["id"] == sbt["host_team"] == HOST and sbt["link_mau"].rstrip("/").rsplit("/", 1)[-1] == HOST):
        raise SystemExit(f"Vi phạm Một ID Số = Một Link Mẫu = Một SBT = Một Team chủ nhà: {one}")
    dec_now = ok(c.get(f"/sbt/decisions/{dec['decision_key']}", headers=tok["6789"]))
    manifest = {
        "note": "SANDBOX PRACTICE GO • PRODUCTION NO GO • không chứa token",
        "host": HOST, "mot_id_mot_link_mot_sbt_mot_team": one, "host_source": cat[HOST]["sources"], "host_in_registry_page": cat[HOST]["has_page"],
        "sbt": {k: sbt[k] for k in ("id", "host_team", "link_mau", "website", "branches", "team")},
        "mission": mission, "decision": {"key": dec["decision_key"], "outcome": dec_now["outcome"],
                                                     "votes": len(dec_now["votes"])},
        "acceptance": "chưa nghiệm thu • chờ Human Governance chỉ định tác nhân thật",
        "actors": f"{TEST_ACTOR} giữ tạm vị trí trống (read + propose); trưởng nhánh và Team: {UNASSIGNED}",
        "tong_team_111": {k: t111[k] for k in ("count", "capacity", "status", "dry_run", "coverage_by_first_digit")},
        "scale_frames": [{k: f[k] for k in ("kind", "capacity", "count", "status", "dry_run", "grid")} for f in scale],
        "gw3_task": {"task_id": task["task_id"], "status": task["status"], "kind": kind},
        "hg_gate_when_closed": hg.status_code, "handoff_items": len(handoff["items"]),
        "office_link_con": {x["so"]: x["muc"] for x in prof["link_con"]},
        "office_note": "10 Link Con chạy trên Backend; Link Con 7 chờ tác nhân thật kiểm tra chéo",
        "invariants_ok": inv["ok"], "audit_ok": audit["ok"], "sbt_total": 1 + len(members),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    cfg_arg = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else None
    print(json.dumps(main(pathlib.Path(sys.argv[1]), cfg_arg), ensure_ascii=False, indent=1)[:4000])
