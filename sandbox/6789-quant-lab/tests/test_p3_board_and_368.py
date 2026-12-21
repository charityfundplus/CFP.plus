"""P3 • Bảng giao việc / nhận việc / kiểm chứng / báo cáo tự động • Dựng thực tế 368, Team SBT, Tổng Team 111.

Đồng ý của Human Governance 17/12/2026: dùng 368 làm Siêu Bộ Tam mẫu trong Sandbox (Team chủ nhà theo PR #261).
Vòng đầy đủ chạy bằng token riêng từng tác nhân; execute_approved chỉ qua cổng HG (token HG của phép thử).
"""

import importlib.util
import json
import pathlib

import pytest
from fastapi.testclient import TestClient

from cfpq.api import create_app
from tests.test_p3_agent_auth import hg_mission

REPO = pathlib.Path(__file__).resolve().parents[3]
OP = {"Authorization": "Bearer op-t0k"}
HG = {"X-HG-Token": "hg-s3cret"}
L = {"6789": "Lead SLT", "6788": "Lead STT", "6776": "Lead SPM"}


@pytest.fixture
def c(tmp_path):
    c = TestClient(create_app("op-t0k", str(tmp_path / "gw3.db"), f"sqlite:///{tmp_path / 'sbt.db'}", str(REPO),
                              hg_token="hg-s3cret"))
    sup = {b: [{"agent": f"{b}-SBT-{k}", "role": "hỗ trợ"} for k in range(2)] for b in L}
    for i in ("368", "3680"):
        assert c.post("/sbt", json={"id": i, "leads": L}, headers={**OP, "X-CFP-Branch": "6789"}).status_code == 201
        assert c.put(f"/sbt/{i}/team", json={"support": sup}, headers={**OP, "X-CFP-Branch": "6788"}).status_code == 200
    return c


def tok(c, agent, sbt, branch, role="", mission=""):
    t = c.post("/auth/agents", json={"agent": agent, "sbt_id": sbt, "branch": branch}, headers=OP).json()
    if role:   # execute_approved chỉ qua cổng HG, theo vai trò, đúng 1 nhiệm vụ, có thời hạn
        g = {"credential_id": t["credential_id"], "scope": "execute_approved", "hg_ref": "HG-505-20261217",
             "role": role, "mission_key": mission, "ttl_s": 3600}
        assert c.post("/auth/hg-grants", json=g, headers=HG).status_code == 200
    return {"Authorization": f"Bearer {t['token']}"}


def stages(c):
    return c.get("/sbt/368/report", headers=OP).json()["by_stage"]


def test_board_follows_assign_claim_verify_handoff_and_report(c):
    from cfpq.core import sha256_of
    lead = tok(c, "Lead SLT", "368", "6789")
    m = hg_mission(c, lead, "368", "Website và Link Mẫu 368 (mẫu)").json()["mission_key"]
    ex = tok(c, "6789-SBT-0", "368", "6789", role="executor", mission=m)
    rv = tok(c, "6788-SBT-1", "3680", "6788", role="reviewer", mission=m)
    assert c.post("/gw3/workers", json={"worker_id": "6789-SBT-0", "sbt_id": "368", "branch": "6789",
                                        "capabilities": ["selftest"]}, headers=ex).status_code == 200
    assert c.post("/gw3/workers", json={"worker_id": "6788-SBT-1", "sbt_id": "3680", "branch": "6788",
                                        "capabilities": ["selftest"]}, headers=rv).status_code == 200
    other = c.post("/sbt/368/gw3/tasks", json={"kind": "selftest", "seed": 6}, headers=lead).json()  # ngoài nhiệm vụ
    t = c.post("/sbt/368/gw3/tasks", json={"kind": "selftest", "seed": 7, "mission_key": m}, headers=lead).json()  # giao
    assert t["status"] == "QUEUED" and stages(c)["QUEUED"] == 2
    assert c.post("/gw3/workers/6788-SBT-1/run-once", headers=rv).status_code == 403            # kiểm chứng không thực hiện
    assert c.post("/gw3/workers/6789-SBT-0/run-once", headers=ex).json()["status"] == "REVIEW_REQUIRED"  # nhận + thực thi
    assert c.post("/gw3/workers/6789-SBT-0/run-once", headers=ex).json() == {"idle": True}       # không nhận việc ngoài nhiệm vụ
    rep = c.get("/sbt/368/report", headers=OP).json()
    assert rep["by_stage"]["REVIEW_REQUIRED"] == 1 and rep["by_stage"]["QUEUED"] == 1 and rep["waiting_review"] == 1
    assert c.get("/sbt/368/handoff", headers=OP).json()["items"] == []                          # chưa kiểm thì chưa bàn giao
    assert c.post(f"/gw3/tasks/{t['task_id']}/review", json={"reviewer_worker": "6789-SBT-0", "verdict": "PASS"},
                  headers=ex).status_code == 403                                                 # không tự kiểm
    assert c.post(f"/gw3/tasks/{other['task_id']}/review", json={"reviewer_worker": "6788-SBT-1", "verdict": "PASS"},
                  headers=rv).status_code == 403                                                 # ngoài nhiệm vụ được cấp
    r = c.post(f"/gw3/tasks/{t['task_id']}/review", json={"reviewer_worker": "6788-SBT-1", "verdict": "PASS"},
               headers=rv)                                                                   # kiểm chứng độc lập
    assert r.json()["status"] == "REVIEWED_PASS"
    h = c.get("/sbt/368/handoff", headers=OP).json()                                         # bàn giao
    assert [i["task_id"] for i in h["items"]] == [t["task_id"]] and h["acknowledged"] is False
    it = h["items"][0]
    assert it["mission_key"] == m and it["executor_sbt"] == "368"
    assert it["reviews"] == [{"reviewer": "6788-SBT-1", "reviewer_sbt": "3680", "verdict": "PASS"}]
    task = c.get(f"/gw3/tasks/{t['task_id']}", headers=OP).json()
    assert it["result_sha256"] == sha256_of(task["result"])
    body = {k: h[k] for k in ("sbt_id", "host_team", "link_mau", "items", "audit_ok", "audit_head")}
    assert h["handoff_sha256"] == sha256_of(body) and h["audit_ok"] is True and "87783" in h["next"]
    assert c.get("/sbt/368/handoff", headers=ex).status_code == 200                          # scope read là đủ để đọc
    assert c.post("/sbt/368/handoff", headers=OP).status_code == 405
    rep = c.get("/sbt/368/report", headers=OP).json()                                        # báo cáo tự động
    assert rep["by_stage"]["REVIEWED_PASS"] == 1 and rep["independent_review_done"] == 1
    assert rep["gateway_audit_ok"] is True and rep["self_ack_possible"] is False
    assert rep["link_mau"] == "https://cfp.plus/368" and "Human Governance" in rep["human_governance"]
    assert c.get("/sbt/3680/report", headers=OP).json()["tasks_total"] == 0                 # chỉ việc của 368
    html = c.get("/sbt/368/board", headers=OP).text
    assert "Kiểm chứng đạt (1)" in html and "<form" not in html and "noindex" in html
    assert "SANDBOX PRACTICE GO • PRODUCTION NO GO" in html and "V • 0 • 135" not in html and "Nhóm V:" not in html
    # 5 Nhóm (HG 20/12/2026 22:24Z mục 2): cùng cặp tên → liên kết như /, /69/, /000/, /0123456789/
    import re
    pairs = re.findall(r'<a class="chapter-card" href="([^"]*)"><span class="chapter-id">([^<]*)</span>'
                       r'<strong>Nhóm ([^<]*)</strong>', html)
    # HG 21/12/2026 05:48Z mục 4 (phương án 2): Nhóm 135/246/789 → neo trên /0123456789/, /135/ /246/ /789/ cho ID Cháu
    nhom = {g: f"/0123456789/#nhom-{g}" for g in ("135", "246", "789")}
    assert [(n, h) for h, cid, n in pairs if cid == n] == [("D &amp; V", "/505/"), ("000", "/000/"), ("135", nhom["135"]),
                                                         ("246", nhom["246"]), ("789", nhom["789"])]
    assert rep["nhom_5"]["lien_ket"] == {"D & V": "/505/", "000": "/000/", **nhom}
    assert rep["nhom_5"]["thu_tu"] == "D & V • 000 • 135 • 246 • 789" and "V" not in rep["nhom_5"]


def test_board_and_report_are_read_only_and_need_a_token(c):
    assert c.get("/sbt/368/board").status_code == 401
    assert c.get("/sbt/368/report").status_code == 401
    assert c.post("/sbt/368/board", headers=OP).status_code == 405
    assert c.get("/sbt/99999999/report", headers=OP).status_code == 404
    lead = tok(c, "Lead STT", "368", "6788")
    assert c.get("/sbt/368/report", headers=lead).status_code == 200                       # scope read là đủ


def test_board_escapes_task_and_agent_text(tmp_path):
    from cfpq.sbt.board import build_report, render_board
    sbt = {"id": "368", "host_team": "368", "link_mau": "https://cfp.plus/368", "website": "https://cfp.plus/368",
           "branches": {"6789": "<script>x</script>"}, "missions": []}
    t = [{"task_id": "T-<b>", "kind": "<i>k", "branch": None, "status": "QUEUED", "executor": None, "reviews": 0}]
    html = render_board(sbt, t, build_report(sbt, t, {"audit": {"ok": True}}, []))
    assert "<script>" not in html and "&lt;script&gt;" in html and "<i>k" not in html


def _builder():
    spec = importlib.util.spec_from_file_location("b368", REPO / "sandbox/6789-quant-lab/scripts/build_sbt_368_sandbox.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_builder_makes_368_team_and_tong_team_111_without_tokens_on_disk(tmp_path):
    out = tmp_path / "o"
    m = _builder().main(out)
    assert m["sbt"]["id"] == "368" and m["sbt"]["host_team"] == "368" and m["sbt"]["link_mau"] == "https://cfp.plus/368"
    assert set(m["sbt"]["branches"]) == {"6789", "6788", "6776"} and all(len(v) == 2 for v in m["sbt"]["team"].values())
    # Không nhãn vai giả: trưởng nhánh, Team là vị trí trống; không ai bỏ phiếu thay, đề xuất để ngỏ, chưa nghiệm thu.
    assert m["decision"] == {"key": m["decision"]["key"], "outcome": "OPEN", "votes": 0}
    assert m["acceptance"].startswith("chưa nghiệm thu")
    assert all(v.startswith("Chưa chỉ định") for v in m["sbt"]["branches"].values())
    assert all(x["agent"].startswith("Chưa chỉ định") for ms in m["sbt"]["team"].values() for x in ms)
    t = m["tong_team_111"]
    assert (t["count"], t["capacity"], t["dry_run"]) == (111, 111, True) and t["status"] == "DU_SUC_CHUA_CHO_HUMAN_GOVERNANCE"
    assert sum(t["coverage_by_first_digit"]["by_chapter"].values()) == 111
    assert {f["kind"]: f["capacity"] for f in m["scale_frames"]} == {"TEAM_NGAY_366": 366, "DU_AN_GOC_200": 200,
                                                                     "LUOI_249x10x10": 24900}
    assert m["gw3_task"]["status"] == "QUEUED" and m["hg_gate_when_closed"] == 503 and m["handoff_items"] == 0
    assert m["invariants_ok"] and m["audit_ok"] and m["sbt_total"] == 111
    assert m["host_in_registry_page"] is False and any("PR #261" in s for s in m["host_source"])
    for p in out.rglob("*"):
        if p.is_file() and p.suffix in (".json", ".html"):
            txt = p.read_text(encoding="utf-8")
            assert "cfpa_" not in txt and "-SLT" not in txt and "-STT" not in txt and "-SPM" not in txt
    with pytest.raises(SystemExit, match="không ghi đè"):
        _builder().main(out)
    json.loads((out / "report_368.json").read_text(encoding="utf-8"))


def test_export_link_mau_for_existing_ids_only_without_tokens(tmp_path):
    spec = importlib.util.spec_from_file_location("lm", REPO / "sandbox/6789-quant-lab/scripts/export_link_mau_sandbox.py")
    lm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lm)
    out = tmp_path / "lm"
    m = lm.main(out)
    from cfpq.sbt import catalog
    cat = catalog.build(REPO)
    usable = {i for i, v in cat.items() if v["has_page"] and not v["conflict_range"]}
    assert set(m["ids"]) == usable | {"368"} and m["count"] == len(m["ids"]) and m["invariants_ok"]
    assert all(i in cat for i in m["ids"])                                   # không cấp ID mới
    for i in m["ids"]:
        page = (out / "site" / i / "index.html").read_text(encoding="utf-8")
        assert f"https://cfp.plus/{i}" in page and "noindex" in page and "<form" not in page
        assert "Chưa chỉ định" in page and f"{i}-SLT" not in page                # không nhãn vai giả
    board = (out / "site" / "368" / "board.html").read_text(encoding="utf-8")
    assert "noindex" in board and "<form" not in board
    assert json.loads((out / "report_368.json").read_text(encoding="utf-8"))
    assert m["acceptance"] == "chưa nghiệm thu"
    for p in out.rglob("*"):
        if p.is_file() and p.suffix in (".json", ".html"):
            txt = p.read_text(encoding="utf-8")
            assert "cfpa_" not in txt and "-SLT" not in txt and "-STT" not in txt and "-SPM" not in txt
    lines = (out / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    assert len(lines) == sum(1 for p in out.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    with pytest.raises(SystemExit, match="không ghi đè"):
        lm.main(out)
