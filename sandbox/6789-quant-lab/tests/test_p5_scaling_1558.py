"""Công thức nhân rộng theo Registry 1,558: chỉ lập kế hoạch, không cấp ID, thiếu thì ghi thiếu."""
import hashlib
import json
import pathlib
import subprocess

import pytest

from cfpq.sbt.scaling import REGISTRY_1558_SHA256, plan

REPO = pathlib.Path(__file__).resolve().parents[3]


def _fixture():
    recs = {}
    for i in range(10):
        recs[str(i)] = {"roles": ["Chương"] + (["V"] if i == 5 else []), "chapter": str(i), "group": "000",
                        "additional_groups": ["V & D"] if i == 5 else [],
                        "status": "review_overlap" if i == 5 else "source_match", "sources": []}
    for i in range(100):
        recs[f"{i:02d}"] = {"roles": ["Con"], "chapter": str(i // 10), "group": "135", "additional_groups": [],
                            "status": "source_match" if i < 3 else "unbound", "sources": []}
    for i in range(1000):
        recs[f"{i:03d}"] = {"roles": ["Cháu"], "chapter": str(i // 100), "group": "246", "additional_groups": [],
                            "status": "unbound", "sources": []}
    import datetime
    d = datetime.date(2024, 1, 1)
    while d.year == 2024:
        recs[d.strftime("%m%d")] = {"roles": ["Ngày"], "chapter": "0", "group": "789", "additional_groups": [],
                                    "status": "unbound", "sources": []}
        d += datetime.timedelta(days=1)
    for i in range(1558 - len(recs)):
        recs[f"7{i:04d}"] = {"roles": ["Chuyên trách"], "chapter": "6", "group": "246", "additional_groups": [],
                             "status": "source_match", "sources": []}
    return {"groups": {"000": "0", "135": "135", "246": "246", "789": "789", "V & D": ""}, "records": recs}


def test_plan_uses_only_registry_ids_and_reports_gaps():
    cov = _fixture()
    p = plan(cov)
    assert p["tong_o"] == 1558 and p["trang_thai"].startswith("KẾ HOẠCH")
    assert set(p["id_dung_duoc_dot_1"]) <= set(cov["records"])               # không có ID ngoài Registry
    assert all(cov["records"][i]["status"] == "source_match" for i in p["id_dung_duoc_dot_1"])
    assert p["giu_lai"] == ["5"]
    t = {x["muc"]: x for x in p["muc_tieu"]}
    assert t["366 Team Ngày"]["co_trong_registry"] == 366 and t["366 Team Ngày"]["source_match"] == 0
    assert t["249 × 10 × 10"]["thieu"] == 24900 and t["200 Dự án gốc"]["thieu"] == 200
    assert "giữ lại Chương 5" in t["10 Chương"]["ket_luan"]
    assert [w["so_id"] for w in p["dot"]] == [len(p["id_dung_duoc_dot_1"]), 366, 0]


def test_plan_refuses_a_registry_that_is_not_1558():
    cov = _fixture()
    cov["records"].pop("0101")
    with pytest.raises(ValueError):
        plan(cov)


def test_real_registry_1558_if_available(tmp_path):
    r = subprocess.run(["git", "-C", str(REPO), "show",
                        "28eeb03:research/quantum-vault/evidence/6789-registry-coverage.json"], capture_output=True)
    if r.returncode != 0:
        pytest.skip("commit 28eeb03 không có trong bản sao này")
    assert hashlib.sha256(r.stdout).hexdigest() == REGISTRY_1558_SHA256
    p = plan(json.loads(r.stdout))
    assert p["theo_trang_thai"] == {"source_match": 129, "unbound": 1427, "review_overlap": 2}
    assert p["giu_lai"] == ["5", "500"] and len(p["id_dung_duoc_dot_1"]) == 129
    assert "368" not in p["id_dung_duoc_dot_1"]          # 368 chỉ có trong Registry Sandbox, không trong gốc
