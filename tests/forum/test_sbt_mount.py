"""Backend SBT + Gateway 3.0 gắn chung ASGI với Diễn đàn dưới /sbt-api, mặc định tắt (Sandbox)."""
import importlib
import os
import sys

from fastapi.testclient import TestClient


def _load(monkeypatch, tmp_path, mount):
    for k in ("CFPQ_MOUNT", "CFPQ_API_TOKEN", "CFPQ_SBT_DB", "CFPQ_GW3_DB", "CFPQ_HG_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    for k in [k for k in os.environ if k.startswith("CFP_FORUM_") or k in ("CFP_OFFICE_DB", "CFP_WORKER_DB")]:
        monkeypatch.delenv(k)                              # phép thử khác có thể để lại biến kho Diễn đàn
    monkeypatch.setenv("CFP_SANDBOX_EPHEMERAL", "1")      # Diễn đàn dùng SQLite tạm trong phép thử
    monkeypatch.chdir(tmp_path)
    if mount:
        monkeypatch.setenv("CFPQ_MOUNT", "1")
        monkeypatch.setenv("CFPQ_API_TOKEN", "op-t0k")
        monkeypatch.setenv("CFPQ_SBT_DB", f"sqlite:///{tmp_path / 'sbt.db'}")
        monkeypatch.setenv("CFPQ_GW3_DB", str(tmp_path / "gw3.db"))
    sys.modules.pop("services.forum.asgi", None)
    return importlib.import_module("services.forum.asgi").app


def test_default_off_forum_unchanged(monkeypatch, tmp_path):
    c = TestClient(_load(monkeypatch, tmp_path, False))
    assert c.get("/api/health").status_code == 200
    assert c.get("/sbt-api/health").status_code == 404


def test_mounted_backend_runs_beside_forum_with_its_own_auth(monkeypatch, tmp_path):
    c = TestClient(_load(monkeypatch, tmp_path, True))
    assert c.get("/api/health").status_code == 200                    # Diễn đàn vẫn chạy
    assert c.get("/sbt-api/health").status_code == 200
    assert c.get("/sbt-api/gw3/status").status_code == 401             # cần token riêng của Backend
    op = {"Authorization": "Bearer op-t0k", "X-CFP-Branch": "6789"}
    assert c.get("/sbt-api/gw3/status", headers=op).json()["self_ack_possible"] is False
    leads = {"6789": "a", "6788": "b", "6776": "c"}
    assert c.post("/sbt-api/sbt", json={"id": "368", "leads": leads}, headers=op).status_code == 201
    assert "noindex" in c.get("/sbt-api/sbt/368/page", headers=op).text
    g = {"credential_id": "x", "scope": "execute_approved", "hg_ref": "x"}
    assert c.post("/sbt-api/auth/hg-grants", json=g).status_code == 503   # cổng HG đóng khi không đặt CFPQ_HG_TOKEN
    assert c.post("/api/auth/login", json={"email": "x@example.org", "password": "y"},
                  headers=op).status_code != 200                         # token Backend không mở Diễn đàn


def test_mounted_backend_hides_api_schema_like_the_forum(monkeypatch, tmp_path):
    c = TestClient(_load(monkeypatch, tmp_path, True))
    op = {"Authorization": "Bearer op-t0k"}
    for path in ("/sbt-api/docs", "/sbt-api/redoc", "/sbt-api/openapi.json"):
        assert c.get(path).status_code == 404, path                     # 87783, 17/12/2026: trước đây trả 200
        assert c.get(path, headers=op).status_code == 404, path
    assert c.get("/sbt-api/health").status_code == 200


def test_linkmau_368_snapshot_is_read_only_noindex_and_off_by_default(monkeypatch, tmp_path):
    import hashlib
    import pathlib

    off = TestClient(_load(monkeypatch, tmp_path, False))
    assert off.get("/sbt-view/").status_code == 404                    # mặc định tắt cùng CFPQ_MOUNT
    c = TestClient(_load(monkeypatch, tmp_path, True))
    r = c.get("/sbt-view/")                                            # không cần token
    assert r.status_code == 200 and "Link Mẫu 368" in r.text
    assert r.headers["x-robots-tag"] == "noindex, nofollow"
    for page in ("368/index.html", "368/board.html", "368/office.html", "368/office_368.json", "SHA256SUMS"):
        assert c.get(f"/sbt-view/{page}").status_code == 200
    assert "KIỂM TRA CHÉO" in c.get("/sbt-view/368/office.html").text
    assert c.post("/sbt-view/368/office.html").status_code in (404, 405)    # chỉ đọc
    assert c.get("/sbt-view/../sbt.db").status_code == 404
    assert c.get("/api/health").status_code == 200                      # Diễn đàn không đổi
    root = pathlib.Path(__file__).resolve().parents[2] / "sandbox" / "6789-quant-lab" / "linkmau-368"
    for line in (root / "SHA256SUMS").read_text().splitlines():          # ảnh chụp khớp SHA256SUMS của nó
        h, name = line.split("  ", 1)
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == h


def test_health_bao_sbt_api_san_sang_va_kho_sai_dong_khi_loi(monkeypatch, tmp_path):
    """HG 21/12/2026 22:58Z: /api/health nói thật /sbt-api có sẵn sàng hay không; chuỗi PostgreSQL sai dạng không mở
    SQLite, không tạo tệp mang mật khẩu trong tên, Diễn đàn vẫn chạy (mật khẩu giả)."""
    c = TestClient(_load(monkeypatch, tmp_path, True))
    c.get("/sbt-api/health")
    h = c.get("/api/health").json()["sbt_api"]
    assert h == {"san_sang": True, "gw3": "sqlite", "sbt": "sqlite", "che_do_ben_vung": False,
                 "nguon_chinh_thuc": False, "loi_cau_hinh": False}
    monkeypatch.setenv("CFPQ_GW3_DB", "host=localhost user=cfpq_gw3_app password=MkGia9x7Q dbname=postgres")
    sys.modules.pop("services.forum.asgi", None)
    c = TestClient(importlib.import_module("services.forum.asgi").app)
    r = c.get("/sbt-api/gw3/status", headers={"Authorization": "Bearer op-t0k"})
    assert r.status_code == 503 and "MkGia9x7Q" not in r.text
    hr = c.get("/api/health")
    assert hr.status_code == 200 and "MkGia9x7Q" not in hr.text
    assert hr.json()["sbt_api"] == {"san_sang": False, "gw3": "khong_hop_le", "sbt": "sqlite", "che_do_ben_vung": True,
                                    "nguon_chinh_thuc": False, "loi_cau_hinh": True}
    assert not [p for p in tmp_path.rglob("*") if "MkGia9x7Q" in str(p)]
