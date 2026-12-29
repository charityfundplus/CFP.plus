"""P25 • HUB 69 V9.0 • Ca kiểm thử đầu tiên: Team chủ nhà 6873 (Muse) • Album 366 • bài mở đầu.

Chứng minh SI AI làm việc trực tiếp tại Gateway (qua MCP, token riêng từng danh tính), không cần người chuyển tin:
1. Tra cứu ID: 505, 466, 6873, 87783 đều thấy trong Registry 9397 kèm nguồn; ID không có thì ghi rõ đã tìm ở đâu.
2. Muse Admin nhận việc bàn giao, nộp manifest tệp (URL, SHA256, kích thước) đúng fence.
3. Muse ai69 không nhận được việc bàn giao (khác năng lực) và không giành được việc đã có người nhận.
4. Muse ai69 nhận việc QC phản biện của chính bản bàn giao đó, nộp kết quả QC.
5. Không ai tự kiểm chứng việc của mình; 87783 chấm độc lập; phản hồi PASS về tận tác nhân qua nhịp tim.
6. Lịch sử đọc lại được; Evidence không chứa token.
Dữ liệu thử cục bộ (SQLite), token thử, không token thật, không ID mới. SANDBOX PRACTICE GO • PRODUCTION NO GO.
"""
import hashlib
import json
import os
import pathlib

import pytest

HG = {"X-HG-Token": "hg-s3cret"}
OPH = {"Authorization": "Bearer op-t0k"}
ADMIN, AI69, KIEM = "M1-muse-admin", "M2-muse-ai69", "87783-kiem-6788"

# Manifest bàn giao: tên tệp, SHA256, kích thước lấy nguyên văn từ trang Notion
# "6873 • Muse • Kho tác phẩm chung • Album 366" (Evidence 24/12/2026). Chỉ là dữ liệu thử, không tải tệp.
MANIFEST = [
    ("Demo phối khí mở đầu Album 366.mp3", "f92b00da079d0b0f4c7b4fb8d159b58b0b958b25625c971dab31f295a2e3a01e", 1051420),
    ("Karaoke_Mo_Dau_Album_366_V2A_112BPM_QC.srt", "f799b611e2f3227ebe954d8e7d015a980baaf4142c2aa0ab4772efc3ff03adfd", 2154),
    ("V2A Festival 112 BPM.mp3", "04cf29d50f5c7cddb144614095beddfe789937105fad0ca0e0d571db46880869", 1193108),
    ("Karaoke_Mo_Dau_Album_366_V2B_84BPM_QC.srt", "2d62fc04f2fc46742ed3dfb8dc5976e77a860fd33fc6b6dcec9f8e8c738182df", 2154),
    ("Storyboard Dien Anh Mo Dau Album 366.md", "d69fedbf118427b0808fb6204e80db48b8878563f48e7018c5a66be605a8357d", 1783),
    ("evidence-qc-mo-dau.md", "c68204e6daa8f5b9980a0b0c95aa946f3b13c1689981332d7b63eca8a5723944", 1480),
    ("Loi V2 Album 366 20261224.md", "a30e5fb6784490e9e0a4609c6c825dc721aec4bb695a4b2e09e267cd05581048", 5255),
    ("V2B Ấm Áp 84 BPM.mp3", "6cee03c834ce4cbd9ca48827ade55388697f6a78ee2d9577a13068c14187358f", 1569898),
    ("Ban Ghi Demo Phoi Khi Album 366 20261224.md", "9658fae85c652ada7f69cdf08b7eebf5662caaf5f52ba9ad513a67d7c8c2c396", 1412),
    ("Karaoke Mo Dau Album 366 V2A 112BPM.srt", "fca55fef518e4a2959b7b8da92daf847d3975e44a396d87db21a0a8db8e81fc2", 1958),
    ("Review Loi Bai Hat Album 366 20261224.md", "86ee91e8aa5efa2ea503dbef976bc0fc63b274aada493d7504b0922373e8ff1b", 3735),
]


def _rpc(c, tok, ten, args, n=[0]):
    n[0] += 1
    r = c.post("/gw3/mcp", json={"jsonrpc": "2.0", "id": n[0], "method": "tools/call",
                                 "params": {"name": ten, "arguments": args}},
               headers={"Authorization": f"Bearer {tok}"} if tok else {})
    res = r.json().get("result") or {}
    return {"loi": res.get("isError", True), **(res.get("structuredContent") or {})}


@pytest.fixture()
def hub(tmp_path, monkeypatch):
    monkeypatch.setenv("CFPQ_DIEU_PHOI_CHU_KY_S", "0")
    monkeypatch.setenv("CFPQ_GW3_MCP", "1")
    from fastapi.testclient import TestClient

    from cfpq.api import create_app
    from tests.test_p3_agent_auth import LEADS, OP, REPO, bearer, hg_mission, tok
    app = create_app("op-t0k", str(tmp_path / "gw3.db"), f"sqlite:///{tmp_path / 'sbt.db'}", str(REPO),
                     agent_auth=True, hg_token="hg-s3cret")
    c = TestClient(app)
    # Team chủ nhà 6873 (ID hiện hữu, Registry 9397 STT 28): hai Muse ở nhánh 6788 (Siêu Trí Tuệ), vai khác nhau.
    team = {"6789": [{"agent": "6789-SBT-0", "role": "hỗ trợ"}],
            "6788": [{"agent": ADMIN, "role": "hỗ trợ"}, {"agent": AI69, "role": "hỗ trợ"}],
            "6776": [{"agent": "6776-SBT-0", "role": "hỗ trợ"}]}
    for sbt, sup in (("6873", team), ("87783", {b: [{"agent": f"87783-kiem-{b}", "role": "hỗ trợ"}] for b in LEADS})):
        assert c.post("/sbt", json={"id": sbt, "leads": LEADS}, headers={**OP, "X-CFP-Branch": "6789"}).status_code == 201
        assert c.put(f"/sbt/{sbt}/team", json={"support": sup},
                     headers={**OP, "X-CFP-Branch": "6788"}).status_code == 200
    lead = tok(c, "Lead STT", "6873", "6788").json()
    mk = hg_mission(c, bearer(lead), "6873", "Album 366 • bài mở đầu • bàn giao và QC").json()["mission_key"]

    def tac_nhan(agent, caps, sbt="6873", vai="executor"):
        t = tok(c, agent, sbt, "6788").json()
        g = {"credential_id": t["credential_id"], "scope": "execute_approved", "hg_ref": "HG-THU-HUB69-V9",
             "role": vai, "mission_key": mk}
        assert c.post("/auth/hg-grants", json=g, headers=HG).status_code == 200
        body = {"worker_id": agent, "sbt_id": sbt, "branch": "6788", "capabilities": caps}
        assert c.post("/gw3/workers", json=body, headers=bearer(t)).status_code == 200
        return t["token"]

    return {"c": c, "mk": mk, "lead": lead["token"],
            "admin": tac_nhan(ADMIN, ["ban_giao"]), "ai69": tac_nhan(AI69, ["qc_phan_bien"]),
            "kiem": tac_nhan(KIEM, ["selftest"], "87783", "reviewer")}


def _giao(h, kind, params, seed):
    r = h["c"].post("/gw3/tasks", json={"kind": kind, "owner_sbt": "6873", "seed": seed, "branch": "6788",
                                        "params": params, "mission_key": h["mk"], "idem_key": f"{kind}-{seed}"},
                    headers={"Authorization": f"Bearer {h['lead']}"})
    assert r.status_code == 200, r.text
    return r.json()["task_id"]


def _viec(h, tok, tid):
    box = _rpc(h["c"], tok, "nhan_viec", {})
    assert not box["loi"], box
    return next((v for v in box.get("viec", []) if v["task_id"] == tid), None), box


def test_tra_cuu_bon_id_deu_co_nguon(hub):
    for i, kl, nguon in (("505", "CO", "Registry_SBT_Co_So"), ("466", "THAM_CHIEU", "Ma trận nền tảng 111"),
                         ("6873", "CO", "Registry_SBT_Co_So"), ("87783", "CO", "Registry_SBT_Co_So"),
                         ("267", "CO", "Registry_SBT_Co_So"), ("691181", "THAM_CHIEU", "Ma trận nền tảng 111")):
        r = _rpc(hub["c"], hub["ai69"], "tra_cuu_id", {"id": i})
        assert not r["loi"] and r["ket_luan"] == kl, (i, r)
        assert r["co_the_cap_grant"] is False
        assert any(nguon in x["nguon"] for x in r["co_trong"]), (i, r)
    # 87783 (29/12): ID tham chiếu nền tảng không được gộp như ID Team
    r = _rpc(hub["c"], hub["ai69"], "tra_cuu_id", {"id": "691181"})
    assert all(x["loai"] != "team" for x in r["co_trong"]) and r["team_chu_nha"] is None
    assert _rpc(hub["c"], hub["ai69"], "tra_cuu_id", {"id": "753"})["ket_luan"] == "KHONG_TIM_THAY"
    for i, dong in (("691181", 2), ("368", 3), ("466", 5), ("275", 9), ("686", 11), ("6873", 16)):
        r = _rpc(hub["c"], hub["ai69"], "tra_cuu_id", {"id": i})       # số dòng Ma trận nền tảng 111 theo Sheet 9397
        assert dong in [x.get("dong") for x in r["co_trong"]], (i, r)
    r = _rpc(hub["c"], hub["ai69"], "tra_cuu_id", {"id": "6873"})
    assert r["kho_sbt"]["da_dung_sbt"] is True and r["team_chu_nha"] == "6873"
    r = _rpc(hub["c"], hub["ai69"], "tra_cuu_id", {"id": "999999999"})
    assert r["ket_luan"] == "KHONG_TIM_THAY" and len(r["da_tim"]) == 4 and "không có nghĩa ID bị mất" in r["ghi_chu"]


def test_tra_cuu_chi_doc_va_khong_nhan_ten(hub):
    from tests.test_p3_agent_auth import tok
    doc = tok(hub["c"], "6776-SBT-0", "6873", "6776").json()["token"]   # thành viên Team, chỉ read + propose, chưa có HG
    assert _rpc(hub["c"], doc, "tra_cuu_id", {"id": "505"})["ket_luan"] == "CO"
    r = hub["c"].post("/gw3/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                        "params": {"name": "tra_cuu_id", "arguments": {"id": "505", "x": 1}}},
                      headers={"Authorization": f"Bearer {doc}"}).json()
    assert r["error"]["code"] == -32602
    assert _rpc(hub["c"], None, "tra_cuu_id", {"id": "505"})["loi"] is True          # không token: 401


def test_ca_6873_album_366_ban_giao_qc_kiem_chung(hub):
    c, ev = hub["c"], {"ca": "HUB 69 V9.0 • 6873 • Album 366 • bài mở đầu", "buoc": {}}
    files = [{"ten": n, "sha256": s, "kich_thuoc": k} for n, s, k in MANIFEST]
    t1 = _giao(hub, "ban_giao", {"tac_pham": "Album 366 • Mở đầu", "phien_ban": "V2A/V2B",
                                 "kho_chung": "Notion 6873 • Muse • Kho tác phẩm chung • Album 366"}, 366)

    # ai69 không có năng lực bàn giao: không thấy việc
    v_ai69, _ = _viec(hub, hub["ai69"], t1)
    assert v_ai69 is None
    v, _ = _viec(hub, hub["admin"], t1)
    assert v and v["fence"] >= 1
    assert not _rpc(c, hub["admin"], "xac_nhan_viec", {"task_id": t1, "fence": v["fence"]})["loi"]
    # chống giành việc: ai69 dùng đúng fence vẫn bị từ chối vì không giữ lease
    r = _rpc(c, hub["ai69"], "xac_nhan_viec", {"task_id": t1, "fence": v["fence"]})
    assert r["loi"] and r["ma"] in (403, 409), r
    ev["buoc"]["chong_gianh_viec"] = {"dat": True, "ma": r["ma"]}
    man = {"tac_pham": "Album 366 • Mở đầu", "tep": files,
           "manifest_sha256": hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest(),
           "nguoi_nhan": AI69, "ghi_chu": "3 demo không lời, 2 SRT QC; chưa có bản thu giọng"}
    r = _rpc(c, hub["admin"], "nop_ket_qua", {"task_id": t1, "fence": v["fence"],
                                              "result": {"model": "ban_giao", "outputs": man, "all_checks_pass": True}})
    assert not r["loi"], r
    assert _rpc(c, hub["admin"], "xem_viec", {"task_id": t1})["status"] == "REVIEW_REQUIRED"
    ev["buoc"]["ban_giao"] = {"dat": True, "task_id": t1, "so_tep": len(files), "manifest_sha256": man["manifest_sha256"]}

    # QC phản biện của chính bản bàn giao: chỉ ai69 nhận được
    t2 = _giao(hub, "qc_phan_bien", {"kiem_viec": t1, "manifest_sha256": man["manifest_sha256"]}, 3660)
    assert _viec(hub, hub["admin"], t2)[0] is None
    v2, _ = _viec(hub, hub["ai69"], t2)
    assert v2 and v2["payload"]["params"]["kiem_viec"] == t1
    assert not _rpc(c, hub["ai69"], "xac_nhan_viec", {"task_id": t2, "fence": v2["fence"]})["loi"]
    qc = {"kiem_viec": t1, "manifest_khop": True, "srt_v2a": "40/40", "srt_v2b": "40/40",
          "loi_phat_hien": ["Nguồn lời còn viết A-men 2 lần, SRT đã sửa Amen"], "ket_luan": "DAT_CO_GHI_CHU"}
    assert not _rpc(c, hub["ai69"], "nop_ket_qua", {"task_id": t2, "fence": v2["fence"],
                                                    "result": {"model": "qc_phan_bien", "outputs": qc,
                                                               "all_checks_pass": True}})["loi"]
    ev["buoc"]["qc"] = {"dat": True, "task_id": t2}

    # không tự kiểm chứng: hai Muse đều không có vai reviewer
    for tk, tid in ((hub["admin"], t1), (hub["ai69"], t2), (hub["ai69"], t1)):
        r = _rpc(c, tk, "kiem_chung", {"task_id": tid, "verdict": "PASS"})
        assert r["loi"] and r["ma"] == 403, r
    ev["buoc"]["khong_tu_ack"] = {"dat": True}
    for tid in (t1, t2):
        r = _rpc(c, hub["kiem"], "kiem_chung", {"task_id": tid, "verdict": "PASS",
                                                "note": "87783 thử cục bộ: manifest và QC khớp"})
        assert not r["loi"] and r["status"] == "REVIEWED_PASS", r
    ev["buoc"]["kiem_chung_87783"] = {"dat": True}

    # phản hồi về tận tác nhân qua nhịp tim, không cần người chuyển tin
    _, box = _viec(hub, hub["admin"], "-")
    assert any(p["task_id"] == t1 and p["verdict"] == "PASS" for p in box.get("phan_hoi", []))
    _, box = _viec(hub, hub["ai69"], "-")
    assert any(p["task_id"] == t2 and p["verdict"] == "PASS" for p in box.get("phan_hoi", []))
    ev["buoc"]["phan_hoi_ve_tac_nhan"] = {"dat": True}

    # lịch sử đọc lại được
    t = c.get(f"/gw3/tasks/{t1}", headers=OPH).json()
    assert t["status"] == "REVIEWED_PASS" and t["executor"] == ADMIN and len(t["result"]["outputs"]["tep"]) == 11
    t = c.get(f"/gw3/tasks/{t2}", headers=OPH).json()
    assert t["executor"] == AI69 and t["result"]["outputs"]["kiem_viec"] == t1
    ev["ket_luan"] = "DAT" if all(b["dat"] for b in ev["buoc"].values()) else "CHUA_DAT"
    s = json.dumps(ev, ensure_ascii=False, indent=1)
    for k in ("admin", "ai69", "kiem", "lead"):
        assert hub[k] not in s
    assert "cfpa_" not in s
    out = os.environ.get("CFPQ_P25_EVIDENCE")
    if out:
        pathlib.Path(out).write_text(s, encoding="utf-8")
    assert ev["ket_luan"] == "DAT"
