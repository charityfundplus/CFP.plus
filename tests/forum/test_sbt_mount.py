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


def test_forum_3374_chu_trinh_01_evidence_is_read_only_noindex_and_token_free(monkeypatch, tmp_path):
    """Diễn đàn 3374 • Chu trình 01: trang Evidence chỉ đọc dưới /sbt-view/, không token, đủ bước chống trùng."""
    import json
    import pathlib
    import re
    c = TestClient(_load(monkeypatch, tmp_path, True))
    base = "/sbt-view/368/chu-trinh-01/"
    r = c.get(base + "index.html")
    assert r.status_code == 200 and r.headers["x-robots-tag"] == "noindex, nofollow"
    assert "Chu trình 01" in r.text and "PRODUCTION NO GO" in r.text and "<form" not in r.text
    assert c.post(base + "index.html").status_code in (404, 405)
    root = pathlib.Path(__file__).resolve().parents[2] / "sandbox/6789-quant-lab/linkmau-368/368/chu-trinh-01"
    secretish = re.compile(r"cfpa_[A-Za-z0-9_\-]{8,}|Bearer\s+\S{8,}|\b(?:op|hg)-[A-Za-z0-9_\-]{20,}")
    for p in root.iterdir():
        assert not secretish.search(p.read_text(encoding="utf-8")), p.name
    log = [json.loads(x) for x in (root / "nhat_ky_tung_buoc.jsonl").read_text(encoding="utf-8").splitlines()]
    assert all(x["ok"] for x in log)
    by = {x["step"]: x for x in log}
    assert by["7 B2 nhận trùng khi lease của B còn hiệu lực"]["response"] == {"idle": True}
    assert by["5b A gửi lại cùng idem_key (chống giao trùng)"]["response"]["duplicate"] is True
    assert by["10a B tự kiểm chính việc mình (phải bị chặn)"]["status"] == 403
    assert by["12c Token B sau thu hồi"]["status"] == 401
    s = json.loads((root / "tom_tat.json").read_text(encoding="utf-8"))
    assert s["trang_thai_cuoi"] == "REVIEWED_PASS" and s["gateway_audit"]["ok"] and s["sbt_audit"]["ok"]
