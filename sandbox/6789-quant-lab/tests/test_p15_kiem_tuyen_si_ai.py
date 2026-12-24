"""P15 • 6788 • Kiểm tuyến SI AI qua API thật của Gateway 3.0 (token riêng từng tác nhân, cổng HG, kho SBT).

Chứng minh bộ kiểm chỉ công nhận tuyến khi đủ: kết nối → giao → nhận → thực thi đúng → trả → kiểm chứng độc lập và
phản hồi về tác nhân. Tuyến chưa có token hay mất nhịp tim không bị giao việc. Tuyến trả sai hay không nhận việc không
được công nhận. Evidence không chứa token. Dữ liệu thử cục bộ; không token thật, không ID mới.
"""
import json

import pytest

from cfpq.gw3.tuyen import BUOC, TacNhanCucBo, gia_tri_selftest, kiem_tuyen

HG = {"X-HG-Token": "hg-s3cret"}


def _dung(tmp_path, monkeypatch):
    monkeypatch.setenv("CFPQ_DIEU_PHOI_CHU_KY_S", "0")
    from tests.test_p3_agent_auth import LEADS, OP, REPO, bearer, hg_mission, tok
    from fastapi.testclient import TestClient

    from cfpq.api import create_app
    app = create_app("op-t0k", str(tmp_path / "gw3.db"), f"sqlite:///{tmp_path / 'sbt.db'}", str(REPO),
                     agent_auth=True, hg_token="hg-s3cret")
    c = TestClient(app)
    # Team SBT 368 (Team chủ nhà dùng thử từ 17/12) có 2 tuyến SI AI ở nhánh 6788; 87783 kiểm chứng độc lập.
    team = {"6789": [{"agent": "6789-SBT-0", "role": "hỗ trợ"}],
            "6788": [{"agent": "A7-gpt", "role": "hỗ trợ"}, {"agent": "A1-gemini", "role": "hỗ trợ"},
                     {"agent": "A8-groksi", "role": "hỗ trợ"}],
            "6776": [{"agent": "6776-SBT-0", "role": "hỗ trợ"}]}
    for sbt, sup in (("368", team), ("87783", {b: [{"agent": f"87783-kiem-{b}", "role": "hỗ trợ"}] for b in LEADS})):
        assert c.post("/sbt", json={"id": sbt, "leads": LEADS}, headers={**OP, "X-CFP-Branch": "6789"}).status_code == 201
        assert c.put(f"/sbt/{sbt}/team", json={"support": sup},
                     headers={**OP, "X-CFP-Branch": "6788"}).status_code == 200
    lead = tok(c, "Lead STT", "368", "6788").json()
    mk = hg_mission(c, bearer(lead), "368", "6788 kiểm tuyến SI AI").json()["mission_key"]

    def tac_nhan(agent, sbt="368", vai="executor"):
        t = tok(c, agent, sbt, "6788").json()
        g = {"credential_id": t["credential_id"], "scope": "execute_approved", "hg_ref": "HG-THU-6788",
             "role": vai, "mission_key": mk}
        assert c.post("/auth/hg-grants", json=g, headers=HG).status_code == 200
        body = {"worker_id": agent, "sbt_id": sbt, "branch": "6788", "capabilities": ["selftest"]}
        assert c.post("/gw3/workers", json=body, headers=bearer(t)).status_code == 200
        return t["token"]

    kiem = tac_nhan("87783-kiem-6788", "87783", "reviewer")
    return {"c": c, "mk": mk, "lead": lead["token"], "kiem": kiem, "tac_nhan": tac_nhan, "op": "op-t0k"}


@pytest.fixture()
def mt(tmp_path, monkeypatch):
    monkeypatch.delenv("CFPQ_GW3_MCP", raising=False)
    return _dung(tmp_path, monkeypatch)


def _tuyen(mt, agent):
    return {"ten": agent, "agent_id": agent, "sbt_id": "368", "branch": "6788", "mission_key": mt["mk"],
            "kiem_id": "87783-kiem-6788"}


def _chay(mt, agent, tok, **kw):
    return kiem_tuyen(mt["c"], _tuyen(mt, agent), token_tac_nhan=tok, token_giao=mt["lead"], token_kiem=mt["kiem"],
                      token_doc=mt["op"], han_s=0, ngu=lambda s: None, **kw)


def test_tuyen_du_sau_buoc_moi_cong_nhan(mt):
    tk = mt["tac_nhan"]("A7-gpt")
    ev = _chay(mt, "A7-gpt", tk, tac_nhan=TacNhanCucBo("A7-gpt", tk))
    assert ev["ket_luan"] == "HOAT_DONG", ev
    assert all(ev["buoc"][b]["dat"] for b in BUOC)
    assert ev["buoc"]["kiem_chung"]["phan_hoi_ve_tac_nhan"] is True
    t = mt["c"].get(f"/gw3/tasks/{ev['task_id']}", headers={"Authorization": "Bearer op-t0k"}).json()
    assert t["status"] == "REVIEWED_PASS" and t["result"]["outputs"]["value"] == gia_tri_selftest(ev["seed"])
    assert "cfpa_" not in json.dumps(ev) and tk not in json.dumps(ev)


def test_chua_co_token_thi_khong_giao_viec(mt):
    ev = _chay(mt, "A1-gemini", None)
    assert ev["ket_luan"] == "CHUA_KET_NOI" and ev["giao_viec"] is False and "task_id" not in ev
    rep = mt["c"].get("/gw3/dieu-phoi", headers={"Authorization": "Bearer op-t0k"}).json()
    assert rep["giao"] == 0                                   # không việc nào được tạo hay giao


def test_token_cua_tac_nhan_khac_khong_ket_noi_duoc(mt):
    mt["tac_nhan"]("A1-gemini")
    tk_gpt = mt["tac_nhan"]("A7-gpt")
    ev = _chay(mt, "A1-gemini", tk_gpt)                        # mượn token của tác nhân khác
    assert ev["ket_luan"] == "CHUA_KET_NOI" and ev["buoc"]["ket_noi"]["ma"] == 403 and ev["giao_viec"] is False


def test_tra_sai_ket_qua_bi_kiem_truot_khong_cong_nhan(mt):
    tk = mt["tac_nhan"]("A8-groksi")
    ev = _chay(mt, "A8-groksi", tk, tac_nhan=TacNhanCucBo("A8-groksi", tk, sai_ket_qua=True))
    assert ev["ket_luan"] == "CHUA_DAT:thuc_thi"
    t = mt["c"].get(f"/gw3/tasks/{ev['task_id']}", headers={"Authorization": "Bearer op-t0k"}).json()
    assert t["status"] == "REVIEWED_FAIL"                     # người kiểm tính lại, chấm FAIL; phản hồi về Team


def test_khong_nhan_viec_trong_han_thi_khong_cong_nhan(mt):
    tk = mt["tac_nhan"]("A1-gemini")
    ev = _chay(mt, "A1-gemini", tk, tac_nhan=TacNhanCucBo("A1-gemini", tk, khong_nhan=True))
    assert ev["ket_luan"] == "CHUA_DAT:nhan" and ev["giao_viec"] is True


def test_nguoi_kiem_cung_sbt_khong_duoc_cham(mt):
    tk = mt["tac_nhan"]("A7-gpt")
    tuyen = {**_tuyen(mt, "A7-gpt"), "kiem_id": "A7-gpt"}         # tự kiểm chính mình
    ev = kiem_tuyen(mt["c"], tuyen, token_tac_nhan=tk, token_giao=mt["lead"], token_kiem=tk, token_doc=mt["op"],
                    tac_nhan=TacNhanCucBo("A7-gpt", tk), han_s=0, ngu=lambda s: None)
    assert ev["ket_luan"] == "CHUA_DAT:kiem_chung" and ev["buoc"]["kiem_chung"]["ma"] == 403


@pytest.mark.parametrize("base,ok", [
    ("https://cfp-forum-office-sandbox-p0.onrender.com/sbt-api", True),
    ("http://127.0.0.1:8000", True),
    ("https://cfp.plus/sbt-api", False),                                   # Production: không
    ("https://cfp-forum-office-sandbox-p0.onrender.com.evil.io", False),
    ("https://x@cfp-forum-office-sandbox-p0.onrender.com", False),
    ("http://cfp-forum-office-sandbox-p0.onrender.com", False),
    ("https://cfp-forum-office-sandbox-p0.onrender.com:8443", False),
])
def test_cli_chi_sandbox(base, ok):
    from scripts.kiem_tuyen_si_ai import base_ok
    assert base_ok(base) is ok


def test_cli_dung_khi_khong_phai_sandbox(tmp_path):
    from scripts.kiem_tuyen_si_ai import main
    assert main(["--base", "https://cfp.plus/sbt-api", "--ra", str(tmp_path)]) == 5


def test_cau_hinh_tuyen_khong_token_va_dung_tac_nhan_hien_huu():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1] / "config"
    raw = (root / "tuyen_si_ai_6788.json").read_text(encoding="utf-8")
    assert "cfpa_" not in raw and "Bearer" not in raw
    cfg, src = json.loads(raw), json.loads((root / "agents_wo_6789_qlab.json").read_text(encoding="utf-8"))
    co = {a["agent_id"]: a for a in src["agents"]}
    for t in cfg["tuyen_gateway"]:
        assert t["agent_id"] in co and co[t["agent_id"]]["sbt_id"] == t["sbt_id"]   # không ID mới
        assert t["kiem_id"] == "L-87783" and t["sbt_id"] != "87783"


# ---------- cổng MCP /gw3/mcp: một kênh hai chiều chung cho SI AI hỗ trợ MCP ----------
def _rpc(c, tok, method, params=None, id_=1):
    h = {"Authorization": f"Bearer {tok}"} if tok else {}
    return c.post("/gw3/mcp", json={"jsonrpc": "2.0", "id": id_, "method": method, "params": params or {}}, headers=h)


def test_mcp_tat_mac_dinh(mt):
    assert mt["c"].post("/gw3/mcp", json={}).status_code in (404, 405)


@pytest.fixture()
def mtm(tmp_path, monkeypatch):
    monkeypatch.setenv("CFPQ_GW3_MCP", "1")
    return _dung(tmp_path, monkeypatch)


def test_mcp_du_sau_buoc_qua_kenh_mcp(mtm):
    from cfpq.gw3.tuyen import TacNhanMCP
    tk = mtm["tac_nhan"]("A1-gemini")
    c = mtm["c"]
    ini = _rpc(c, tk, "initialize").json()["result"]
    assert ini["capabilities"]["tools"] and ini["serverInfo"]["name"] == "cfp-gw3-6788"
    names = {t["name"] for t in _rpc(c, tk, "tools/list").json()["result"]["tools"]}
    assert names == {"nhan_viec", "xac_nhan_viec", "tu_choi_viec", "gia_han", "nop_ket_qua", "xem_viec", "kiem_chung",
                     "tra_cuu_id"}
    ev = _chay(mtm, "A1-gemini", tk, tac_nhan=TacNhanMCP(tk))
    assert ev["ket_luan"] == "HOAT_DONG", ev
    t = c.get(f"/gw3/tasks/{ev['task_id']}", headers={"Authorization": "Bearer op-t0k"}).json()
    assert t["result"]["kenh"] == "mcp" and t["status"] == "REVIEWED_PASS"


def test_mcp_tu_choi_token_chung_va_khong_token(mtm):
    c = mtm["c"]
    assert _rpc(c, None, "tools/list").status_code == 401
    assert _rpc(c, "op-t0k", "tools/list").status_code == 401           # token người vận hành không dùng được
    assert _rpc(c, "cfpa_khong_ton_tai", "tools/list").status_code in (401, 403)


def test_mcp_token_chi_doc_khong_ghi_duoc_va_khong_mao_danh(mtm):
    from tests.test_p3_agent_auth import tok
    c = mtm["c"]
    doc = tok(c, "A8-groksi", "368", "6788").json()["token"]            # chỉ read + propose, chưa có HG
    r = _rpc(c, doc, "tools/call", {"name": "nhan_viec", "arguments": {}}).json()["result"]
    assert r["isError"] and r["structuredContent"]["ma"] == 403
    tk = mtm["tac_nhan"]("A7-gpt")
    r = _rpc(c, tk, "tools/call", {"name": "nhan_viec", "arguments": {"worker_id": "A1-gemini"}}).json()
    assert r["error"]["code"] == -32602                                 # không có tham số tên tác nhân để mạo danh
    r = _rpc(c, tk, "tools/call", {"name": "xac_nhan_viec", "arguments": {"task_id": "x", "fence": 0}}).json()
    assert r["result"]["isError"] and r["result"]["structuredContent"]["ma"] == 422
    assert _rpc(c, tk, "khong/co").json()["error"]["code"] == -32601
    assert c.post("/gw3/mcp", content=b"{", headers={"Authorization": f"Bearer {tk}"}).status_code == 400


def test_mcp_nguoi_kiem_cham_qua_mcp(mtm):
    from cfpq.gw3.tuyen import TacNhanCucBo
    tk = mtm["tac_nhan"]("A7-gpt")
    ev = _chay(mtm, "A7-gpt", tk, tac_nhan=TacNhanCucBo("A7-gpt", tk, sai_ket_qua=True))
    assert ev["ket_luan"] == "CHUA_DAT:thuc_thi"
    r = _rpc(mtm["c"], mtm["kiem"], "tools/call", {"name": "kiem_chung", "arguments": {
        "task_id": ev["task_id"], "verdict": "FAIL", "note": "tính lại từ seed không khớp"}}).json()["result"]
    assert r["isError"] and r["structuredContent"]["ma"] == 409            # đã có FAIL của bộ kiểm; không chấm hai lần
