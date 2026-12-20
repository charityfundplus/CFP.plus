"""Cặp địa chỉ chính thức / Sandbox (HG 20/12/2026 mục 2: Render là Website Sandbox chính; cfp.plus đang 503).

Trên Sandbox, các trang Danh bạ HUB 69, Văn Phòng, Văn Phòng Siêu Bộ Đôi và Link Mẫu dẫn tới /{ID}/ cùng dịch vụ.
`link` chính thức giữ nguyên; `sandbox_link` chỉ có khi trang có thật trên Sandbox, và mỗi đường dẫn đó phải mở được.
"""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from services.forum import sitelinks
from services.forum.app import Stores, create_app

WEB = Path(sitelinks.__file__).resolve().parent / "web"


@pytest.fixture(scope="module")
def c(tmp_path_factory):
    d = tmp_path_factory.mktemp("links")
    st = Stores(f"sqlite:///{d}/a.db", {"sieu-bo-doi": f"sqlite:///{d}/s.db", "si-ai-hstdn": f"sqlite:///{d}/h.db"},
                f"sqlite:///{d}/o.db")
    return TestClient(create_app(st))


def test_sandbox_path_only_for_existing_pages(monkeypatch):
    monkeypatch.delenv("CFP_SANDBOX_WEBSITE", raising=False)
    assert sitelinks.sandbox_path("https://cfp.plus/69/") == "/69/"
    assert sitelinks.sandbox_path("https://cfp.plus/") == "/"
    assert sitelinks.sandbox_path("https://cfp.plus/99999999999999/") is None          # không có trang → không dựng
    for bad in ("https://evil.example/69/", "https://cfp.plus/69/../x/", "https://cfp.plus/abc/", "/69/", None):
        assert sitelinks.sandbox_path(bad) is None
    monkeypatch.setenv("CFP_SANDBOX_WEBSITE", "0")                                       # tắt khung website
    assert sitelinks.sandbox_path("https://cfp.plus/69/") is None


def test_hub_directory_office_apis_give_openable_sandbox_links(c):
    h = c.get("/api/hub/69").json()
    items = [h["hub"], h["cmp"]] + h["chapters"] + h["connections"]
    t = c.get("/api/office/taxonomy").json()
    items += [t["hub"], t["cmp"]] + t["chapters"] + t["connections"]
    items += c.get("/api/directory/countries").json()["countries"]
    nav = c.get("/api/office/sieu-bo-doi").json()["nav"]
    assert h["hub"]["link"] == "https://cfp.plus/69/" and h["hub"]["sandbox_link"] == "/69/"
    seen = 0
    for it in items:
        sb = it.get("sandbox_link")
        if sb is None:
            continue
        seen += 1
        assert re.fullmatch(r"/([0-9]{1,32}/)?", sb) and it["link"] == "https://cfp.plus" + sb
        assert c.get(sb).status_code == 200, sb
    for n in nav:
        assert n["sandbox_url"] and n["url"] == "https://cfp.plus" + n["sandbox_url"]
        assert c.get(n["sandbox_url"]).status_code == 200
    assert seen >= 14


def test_no_hardcoded_cfp_plus_hrefs_in_sandbox_ui():
    for f in ("directory.js", "office.js", "vpsbd.js", "linkmau.js", "directory.html", "office.html"):
        s = (WEB / f).read_text(encoding="utf-8")
        assert not re.search(r"href\s*[:=]\s*['\"]https://cfp\.plus", s), f
        assert "'https://cfp.plus/' + encodeURIComponent" not in s, f
