"""P9 • Xuất bảng đối chiếu ID hiện hữu (CSV + JSON) từ Registry 1,558 và danh mục Backend (HG 20/12/2026 điểm 6, 8).

Chỉ đọc, không cấp ID mới; luật chủ nhà trùng với bản dựng (có trang, ngoài dải xung đột, riêng 368 theo HG 17/12).
"""
import csv
import hashlib
import importlib.util
import json
import pathlib
import subprocess

import pytest

from cfpq.sbt.scaling import REGISTRY_1558_SHA256

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]


def _x():
    s = importlib.util.spec_from_file_location("xr", ROOT / "scripts" / "xuat_registry.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def test_rows_follow_host_rule_and_add_no_id():
    x = _x()
    cov = {"records": {"1": {"roles": ["Chương"], "chapter": "1", "group": "135", "status": "source_match",
                             "sources": ["a.md:1"]},
                       "777": {"roles": ["Con"], "chapter": "7", "group": "789", "status": "unbound", "sources": []}}}
    cat = {"1": {"has_page": True, "conflict_range": False, "sources": ["page"]},
           "368": {"has_page": False, "conflict_range": False, "sources": []},
           "69110": {"has_page": True, "conflict_range": True, "sources": []},
           "22682": {"has_page": False, "conflict_range": False, "sources": []}}
    rows = {r["id"]: r for r in x.build(cov, cat)}
    assert set(rows) == {"1", "777", "368", "69110", "22682"}                     # đúng hợp hai nguồn, không thêm
    assert rows["1"]["co_the_lam_chu_nha"] and rows["1"]["link_mau"] == "https://cfp.plus/1"
    assert rows["368"]["co_the_lam_chu_nha"]                                        # ngoại lệ HG 17/12
    for i in ("777", "69110", "22682"):                                             # ngoài danh mục / xung đột / chưa có trang
        assert not rows[i]["co_the_lam_chu_nha"] and rows[i]["link_mau"] == ""
    assert rows["1"]["nguon"] == "a.md:1;page"


def test_refuses_wrong_registry_and_overwrite(tmp_path):
    x = _x()
    p = tmp_path / "cov.json"
    p.write_text('{"records": {}}', encoding="utf-8")
    with pytest.raises(SystemExit, match="SHA256"):
        x.main(p, tmp_path / "o")


def test_real_registry_1558_if_available(tmp_path):
    r = subprocess.run(["git", "-C", str(REPO), "show",
                        "28eeb03:research/quantum-vault/evidence/6789-registry-coverage.json"], capture_output=True)
    if r.returncode != 0:
        pytest.skip("commit 28eeb03 không có trong bản sao này")
    assert hashlib.sha256(r.stdout).hexdigest() == REGISTRY_1558_SHA256
    (tmp_path / "cov.json").write_bytes(r.stdout)
    s = _x().main(tmp_path / "cov.json", tmp_path / "o")
    assert s["trong_registry_1558"] == 1558 and s["trang_thai_nguon"]["unbound"] == 1427
    rows = list(csv.DictReader(open(tmp_path / "o" / "registry_doi_chieu.csv", encoding="utf-8")))
    assert len(rows) == s["tong_id"] == len({r["id"] for r in rows})
    j = json.loads((tmp_path / "o" / "registry_doi_chieu.json").read_text(encoding="utf-8"))
    assert len(j["ids"]) == len(rows) and j["tom_tat"]["co_the_lam_chu_nha"] == sum(
        r["co_the_lam_chu_nha"] == "True" for r in rows)
    with pytest.raises(SystemExit, match="không ghi đè"):
        _x().main(tmp_path / "cov.json", tmp_path / "o")
