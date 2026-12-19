"""P8 • Nhân rộng 1 SBT, 1 Team SBT, Tổng Team 111 bằng cấu hình trên Backend chung; việc định kỳ cho SLT, SPM.

Chỉ đạo Human Governance 19/12/2026: nhân rộng bằng cấu hình trên Backend chung; chuyển việc định kỳ sang SPM và
SLT để tiết kiệm hạn mức AI. Không cấp ID mới, không tự ACK.
"""

import importlib.util
import json
import pathlib

import pytest

from cfpq.sbt import catalog

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
CFG = ROOT / "config" / "sbt_mau.json"


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _cfg(tmp_path, **kw):
    c = json.loads(CFG.read_text(encoding="utf-8"))
    c.update(kw)
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    return p


def test_default_config_is_368_three_branches():
    c = json.loads(CFG.read_text(encoding="utf-8"))
    assert "host_team" not in c and "link_mau" not in c        # Team chủ nhà và Link Mẫu suy từ chính ID Số, không cấu hình riêng
    assert c["host"] == "368" and c["nhanh"] == {"6789": "SLT", "6788": "STT", "6776": "SPM"}
    assert c["tong_team"] == {"kind": "TONG_TEAM_111", "so_thanh_vien_ngoai_host": 110}
    assert set(c["viec_dinh_ky"]) - {"_ghi_chu"} == {"6789", "6776"}          # SLT và SPM


def test_replicate_by_config_only_for_existing_id(tmp_path):
    """Đổi host sang một ID Số đã có trong danh mục (69, có trang) là dựng được trọn bộ, không sửa mã."""
    m = _load("b_cfg", "scripts/build_sbt_368_sandbox.py").main(tmp_path / "o", _cfg(tmp_path, host="69"))
    assert m["sbt"]["id"] == "69" and m["sbt"]["host_team"] == "69"
    # HG 19/12/2026: Một ID Số = Một Link Mẫu = Một SBT = Một Team chủ nhà
    assert m["mot_id_mot_link_mot_sbt_mot_team"] == {"id_so": "69", "link_mau": "https://cfp.plus/69", "sbt": "69",
                                                     "team_chu_nha": "69"}
    assert [p.name for p in (tmp_path / "o" / "site").iterdir()] == ["69"]                 # một Link Mẫu
    assert set(m["sbt"]["branches"]) == {"6789", "6788", "6776"} and all(len(v) == 2 for v in m["sbt"]["team"].values())
    t = m["tong_team_111"]
    assert (t["count"], t["capacity"], t["dry_run"]) == (111, 111, True)
    assert m["mission"] == {"status": "CHO_HUMAN_GOVERNANCE", "lead_token_http": 403}
    assert m["decision"]["outcome"] == "OPEN" and m["decision"]["votes"] == 0 and m["invariants_ok"] and m["audit_ok"]
    assert (tmp_path / "o" / "report_69.json").is_file() and (tmp_path / "o" / "site" / "69" / "index.html").is_file()
    for p in (tmp_path / "o").rglob("*"):
        if p.is_file() and p.suffix in (".json", ".html"):
            assert "cfpa_" not in p.read_text(encoding="utf-8")


def test_team_slots_come_from_config(tmp_path):
    m = _load("b_slots", "scripts/build_sbt_368_sandbox.py").main(tmp_path / "o", _cfg(tmp_path, vi_tri_team_moi_nhanh=3))
    assert all(len(v) == 3 for v in m["sbt"]["team"].values())


def test_config_cannot_create_new_id(tmp_path):
    cat = catalog.build(REPO)
    new_id = "7" * 23
    assert new_id not in cat
    b = _load("b_new", "scripts/build_sbt_368_sandbox.py")
    with pytest.raises(SystemExit, match="không cấp ID mới"):
        b.main(tmp_path / "o", _cfg(tmp_path, host=new_id))


def test_host_without_registry_page_is_refused_except_hg_approved_368(tmp_path):
    """87783 m1 (P8 1120b30): ID có trong danh mục nhưng chưa có trang (22682) không được dựng Link Mẫu."""
    cat = catalog.build(REPO)
    assert "22682" in cat and not cat["22682"]["has_page"] and not cat["368"]["has_page"]
    b = _load("b_nopage", "scripts/build_sbt_368_sandbox.py")
    with pytest.raises(SystemExit, match="chưa có trang"):
        b.main(tmp_path / "o", _cfg(tmp_path, host="22682"))
    assert not (tmp_path / "o" / "site").exists()
    assert set(b.HG_HOST_NO_PAGE) == {"368"}                     # ngoại lệ duy nhất, chỉ đổi được bằng mã


@pytest.mark.parametrize("bad", [{"nhanh": {"6789": "SLT", "6788": "STT"}},
                                 {"nhanh": {"6789": "SLT", "6788": "STT", "6776": "SPM", "9999": "X"}},
                                 {"vi_tri_team_moi_nhanh": 0},
                                 {"tong_team": {"kind": "TONG_TEAM_111", "so_thanh_vien_ngoai_host": 200}}])
def test_config_guardrails(tmp_path, bad):
    b = _load("b_bad", "scripts/build_sbt_368_sandbox.py")
    with pytest.raises(SystemExit):
        b.main(tmp_path / "o", _cfg(tmp_path, **bad))


def _dk():
    return _load("dk", "scripts/dinh_ky.py")


def test_periodic_spm_checks_pass_on_clean_tree(tmp_path):
    jobs = {"6776": [{"ma": "linkmau", "lenh": ["@sha256sums", "linkmau-368/SHA256SUMS"], "lich": "mỗi giờ"}]}
    r = _dk().main("6776", tmp_path / "o", _cfg(tmp_path, viec_dinh_ky=jobs))
    assert r["dat"] and r["vai"] == "SPM" and r["viec"]["linkmau"]["so_tep"] > 0
    assert json.loads((tmp_path / "o" / "dinh-ky-6776.json").read_text(encoding="utf-8"))["dat"] is True


def test_periodic_refuses_unknown_check_outside_scripts_and_path_escape(tmp_path):
    jobs = {"6789": [{"ma": "a", "lenh": ["@khong_co"], "lich": "x"},
                     {"ma": "b", "lenh": ["cfpq/api.py"], "lich": "x"},
                     {"ma": "c", "lenh": ["@sha256sums", "../../README.md"], "lich": "x"},
                     {"ma": "d", "lenh": ["@ghim_lenovo", "../../../etc/passwd"], "lich": "x"}]}
    r = _dk().main("6789", tmp_path / "o", _cfg(tmp_path, viec_dinh_ky=jobs))
    assert r["dat"] is False and not any(v["ok"] for v in r["viec"].values())


def test_periodic_detects_tampered_pin_table(tmp_path, monkeypatch):
    """Bảng SHA256 ghim của lệnh một dòng Lenovo: sửa một tệp là bị phát hiện (dựng trong thư mục tạm)."""
    dk = _dk()
    monkeypatch.setattr(dk, "ROOT", tmp_path / "sb" / "lab")
    lab = tmp_path / "sb" / "lab"
    (tmp_path / "sb" / "ws" / "giao-lenovo").mkdir(parents=True)
    lab.mkdir(parents=True)
    a = tmp_path / "sb" / "ws" / "a.ps1"
    a.write_text("x", encoding="utf-8")
    import hashlib
    good = hashlib.sha256(b"x").hexdigest()
    t = tmp_path / "sb" / "ws" / "giao-lenovo" / "TAI-VA-CHAY.ps1"
    t.write_text(f'$Files = [ordered]@{{\n    "a.ps1" = "{good}"\n}}\n', encoding="utf-8")
    assert dk.ghim_lenovo("../ws/giao-lenovo/TAI-VA-CHAY.ps1")["ok"] is True
    a.write_text("y", encoding="utf-8")
    r = dk.ghim_lenovo("../ws/giao-lenovo/TAI-VA-CHAY.ps1")
    assert r["ok"] is False and r["lech"] == ["a.ps1"]


def test_periodic_branch_must_be_configured_and_no_overwrite(tmp_path):
    with pytest.raises(SystemExit):
        _dk().main("6788", tmp_path / "o")                     # STT không có việc định kỳ trong cấu hình
    (tmp_path / "o2").mkdir()
    (tmp_path / "o2" / "x").write_text("1", encoding="utf-8")
    with pytest.raises(SystemExit, match="không ghi đè"):
        _dk().main("6776", tmp_path / "o2")
