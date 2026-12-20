"""scripts/forum_mo_van_phong.py chỉ gửi mật khẩu governance tới đúng Diễn Đàn Sandbox (87783 trên 1108667)."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("forum_mo_van_phong", ROOT / "scripts" / "forum_mo_van_phong.py")
mvp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mvp)

GOOD = ["https://cfp-forum-office-sandbox-p0.onrender.com", "https://cfp-forum-office-sandbox-p0.onrender.com/",
        "https://CFP-FORUM-OFFICE-SANDBOX-P0.onrender.com", "https://cfp-forum-office-sandbox-p0.onrender.com:443",
        "http://127.0.0.1:8765", "http://localhost:8000", "http://127.0.0.1"]
BAD = [
    # ba địa chỉ 87783 chỉ ra trên 1108667
    "https://cfp-forum-office-sandbox-p0.onrender.com.evil.invalid",
    "https://cfp-forum-office-sandbox-p0.onrender.com@evil.invalid",
    "http://127.0.0.1:80@evil.invalid",
    # thêm
    "https://user:pw@cfp-forum-office-sandbox-p0.onrender.com", "http://cfp-forum-office-sandbox-p0.onrender.com",
    "https://cfp-forum-office-sandbox-p0.onrender.com:8443", "https://cfp-forum-office-sandbox-p0.onrender.com/x",
    "https://cfp-forum-office-sandbox-p0.onrender.com/?u=evil", "https://cfp-forum-office-sandbox-p0.onrender.com#f",
    "https://evil.invalid/cfp-forum-office-sandbox-p0.onrender.com", "https://127.0.0.1:8765", "http://127.0.0.1.evil.invalid",
    "http://localhost@evil.invalid", "http://127.0.0.1:99999", "ftp://127.0.0.1", "", "cfp-forum-office-sandbox-p0.onrender.com",
]


@pytest.mark.parametrize("base", GOOD)
def test_base_ok_accepts_only_sandbox_or_local(base):
    assert mvp.base_ok(base)


@pytest.mark.parametrize("base", BAD)
def test_base_ok_rejects(base):
    assert not mvp.base_ok(base)


@pytest.mark.parametrize("base", BAD[:3])
def test_main_stops_before_any_request_or_password_prompt(base, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("không được mở kết nối hay hỏi mật khẩu")
    monkeypatch.setattr(mvp.httpx, "Client", boom)
    monkeypatch.setattr(mvp.getpass, "getpass", boom)
    monkeypatch.setenv("BASE", base)
    monkeypatch.setenv("SMOKE_GOV_EMAIL", "gov@example.org")
    monkeypatch.setenv("SMOKE_GOV_PASSWORD", "khong-duoc-gui")
    monkeypatch.setattr(sys, "argv", ["x", "--ids", "368"])
    assert mvp.main() == 5
    monkeypatch.delenv("SMOKE_GOV_PASSWORD")
    monkeypatch.setattr(sys, "argv", ["x", "--hoi-mat-khau", "--lo", "2"])
    assert mvp.main() == 5


@pytest.mark.parametrize("raw", [" https://cfp-forum-office-sandbox-p0.onrender.com",
                                 "https://cfp-forum-office-sandbox-p0.onrender.com/ \n", "\thttp://127.0.0.1:8765  "])
def test_main_strips_whitespace_before_check(raw, monkeypatch):
    """87783 trên 9c3125f: khoảng trắng đầu/cuối được bỏ rồi mới kiểm; địa chỉ đúng vẫn đi tiếp tới bước đăng nhập."""
    seen = {}

    class Stop(Exception):
        pass

    def fake_client(*a, base_url=None, **k):
        seen["base"] = base_url
        raise Stop
    monkeypatch.setattr(mvp.httpx, "Client", fake_client)
    monkeypatch.setenv("BASE", raw)
    monkeypatch.setenv("SMOKE_GOV_EMAIL", "gov@example.org")
    monkeypatch.setenv("SMOKE_GOV_PASSWORD", "thu")
    monkeypatch.setattr(sys, "argv", ["x", "--ids", "368"])
    with pytest.raises(Stop):
        mvp.main()
    assert seen["base"] == raw.strip().rstrip("/") and mvp.base_ok(seen["base"])


@pytest.mark.parametrize("raw", [" https://cfp-forum-office-sandbox-p0.onrender.com.evil.invalid ",
                                 " http://127.0.0.1:80@evil.invalid\n", "https://cfp-forum-office-sandbox-p0.onrender.com @evil.invalid"])
def test_whitespace_does_not_open_bypass(raw, monkeypatch):
    monkeypatch.setattr(mvp.httpx, "Client", lambda *a, **k: (_ for _ in ()).throw(AssertionError("không được kết nối")))
    monkeypatch.setenv("BASE", raw)
    monkeypatch.setenv("SMOKE_GOV_EMAIL", "gov@example.org")
    monkeypatch.setenv("SMOKE_GOV_PASSWORD", "khong-duoc-gui")
    monkeypatch.setattr(sys, "argv", ["x", "--ids", "368"])
    assert mvp.main() == 5
