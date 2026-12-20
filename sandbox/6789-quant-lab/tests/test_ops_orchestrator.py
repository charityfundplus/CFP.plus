"""505 • Bảng điều phối + tự giám sát (mục 5 và 8, chỉ thị 17/12/2026). SANDBOX PRACTICE GO • PRODUCTION NO GO.

Kiểm: fail-closed; khung trang không có tài nguyên ngoài và có CSP băm; giao việc đi qua API tác nhân sẵn có;
tự khôi phục an toàn CHỈ trong Sandbox; ngoài Sandbox chỉ ghi sự cố; lỗi nghiêm trọng không tự sửa mà thành đề xuất;
đề xuất chỉ đổi trạng thái qua X-HG-Token và không áp dụng; tri thức tích luỹ; nhật ký nối chuỗi băm phát hiện sửa;
chạy được khi gắn dưới tiền tố; giám sát tiến trình tự khởi động lại trong Sandbox và dừng ở giới hạn.
"""

import base64
import hashlib
import pathlib
import re
import socket
import subprocess
import sys
import textwrap
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from cfpq.api import create_app
from cfpq.gw3 import Gateway3
from cfpq.ops.app import attach_ops
from cfpq.ops.knowledge import OpsError, OpsStore
from cfpq.ops.monitor import Monitor

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
OP = {"Authorization": "Bearer op-t0k"}
HG = {"X-HG-Token": "hg-s3cret"}
L = {"6789": "Lead SLT", "6788": "Lead STT", "6776": "Lead SPM"}


def make(tmp_path, sandbox=True, hg="hg-s3cret", token="op-t0k", backup=True):
    app = create_app(token, str(tmp_path / "gw3.db"), f"sqlite:///{tmp_path / 'sbt.db'}", str(REPO), hg_token=hg)
    attach_ops(app, token, str(tmp_path / "ops.sqlite"), sandbox=sandbox, hg_token=hg,
               backup_dir=str(tmp_path / "bk") if backup else None)
    c = TestClient(app)
    if token:
        sup = {b: [{"agent": f"{b}-SBT-{k}", "role": "hỗ trợ"} for k in range(2)] for b in L}
        for i in ("368", "3680"):
            assert c.post("/sbt", json={"id": i, "leads": L}, headers={**OP, "X-CFP-Branch": "6789"}).status_code == 201
            assert c.put(f"/sbt/{i}/team", json={"support": sup},
                         headers={**OP, "X-CFP-Branch": "6788"}).status_code == 200
    return app, c


def tok(c, agent, sbt, branch, role="", mission=""):
    t = c.post("/auth/agents", json={"agent": agent, "sbt_id": sbt, "branch": branch}, headers=OP).json()
    if role:
        g = {"credential_id": t["credential_id"], "scope": "execute_approved", "hg_ref": "HG-TEST",
             "role": role, "mission_key": mission, "ttl_s": 3600}
        assert c.post("/auth/hg-grants", json=g, headers=HG).status_code == 200
    return {"Authorization": f"Bearer {t['token']}"}


def leased_task(app, c):
    """Giao 1 việc bằng token tác nhân rồi để tác nhân nhận và 'treo' (lease quá hạn)."""
    lead = tok(c, "Lead SLT", "368", "6789")
    # Tạo nhiệm vụ chỉ qua cổng Human Governance (cách A, có từ P3 sau 18/12): bước chuẩn bị, điều kiện kiểm không đổi.
    from tests.test_p3_agent_auth import hg_mission
    m = hg_mission(c, lead, "368", "Kiểm thử điều phối").json()["mission_key"]
    ex = tok(c, "6789-SBT-0", "368", "6789", role="executor", mission=m)
    assert c.post("/gw3/workers", json={"worker_id": "6789-SBT-0", "sbt_id": "368", "branch": "6789",
                                        "capabilities": ["selftest"]}, headers=ex).status_code == 200
    t = c.post("/sbt/368/gw3/tasks", json={"kind": "selftest", "seed": 5, "mission_key": m}, headers=lead).json()
    assert c.post("/gw3/workers/6789-SBT-0/claim", headers=ex).json()["task_id"] == t["task_id"]
    app.state.gw3.db.execute("UPDATE tasks SET lease_until=? WHERE task_id=?", (time.time() - 10, t["task_id"]))
    return t["task_id"]


# ---------------- an toàn khung trang ----------------
def test_fail_closed_without_operator_token(tmp_path):
    _, c = make(tmp_path, token=None)
    assert c.get("/ops/api/overview").status_code == 503
    assert c.post("/ops/api/checks/run").status_code == 503


def test_wrong_token_rejected_and_page_shell_has_no_data(tmp_path):
    _, c = make(tmp_path)
    assert c.get("/ops/api/overview", headers={"Authorization": "Bearer sai"}).status_code == 401
    assert c.get("/ops/api/overview").status_code == 401
    r = c.get("/ops/")
    assert r.status_code == 200 and "Bảng điều phối CFP+" in r.text
    assert "op-t0k" not in r.text and "hg-s3cret" not in r.text


def test_page_is_offline_and_csp_pins_the_inline_script(tmp_path):
    _, c = make(tmp_path)
    r = c.get("/ops/")
    assert not re.search(r"(src|href)\s*=\s*['\"]?(https?:)?//", r.text)        # không CDN, không tài nguyên ngoài
    assert "fetch(\"http" not in r.text and "innerHTML" not in r.text           # không chèn HTML từ dữ liệu
    csp = r.headers["content-security-policy"]
    script = r.text.split("<script>", 1)[1].split("</script>", 1)[0]
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"script-src 'sha256-{digest}'" in csp and "default-src 'none'" in csp and "connect-src 'self'" in csp
    assert r.headers["cache-control"] == "no-store"


def test_works_under_mount_prefix_with_relative_redirect(tmp_path):
    app, _ = make(tmp_path)
    parent = FastAPI()
    parent.mount("/sbt-api", app)
    pc = TestClient(parent)
    r = pc.get("/sbt-api/ops", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "ops/"
    assert pc.get("/sbt-api/ops/").status_code == 200
    assert pc.get("/sbt-api/ops/api/overview", headers=OP).json()["sandbox"] is True


# ---------------- giao việc và theo dõi ----------------
def test_assign_goes_through_agent_api_and_shows_on_dashboard(tmp_path):
    _, c = make(tmp_path)
    body = {"kind": "selftest", "seed": 9}
    assert c.post("/sbt/368/gw3/tasks", json=body, headers=OP).status_code == 403   # token chung không giao việc được
    lead = tok(c, "Lead SLT", "368", "6789")
    t = c.post("/sbt/368/gw3/tasks", json=body, headers=lead).json()
    assert t["status"] == "QUEUED"
    ov = c.get("/ops/api/overview", headers=OP).json()
    assert ov["gateway"]["counts"]["QUEUED"] == 1 and "selftest" in ov["kinds"] and ov["self_ack_possible"] is False
    lst = c.get("/ops/api/tasks?owner_sbt=368", headers=OP).json()["tasks"]
    assert [x["task_id"] for x in lst] == [t["task_id"]]
    assert c.get(f"/ops/api/tasks/{t['task_id']}", headers=OP).json()["status"] == "QUEUED"
    assert c.get("/ops/api/tasks/T-khong-co", headers=OP).status_code == 404
    assert c.get("/ops/api/tasks?owner_sbt=abc", headers=OP).status_code == 422
    assert c.get("/sbt/368/report", headers=OP).json()["by_stage"]["QUEUED"] == 1   # bảng gọi được báo cáo sẵn có


# ---------------- tự giám sát + tự khôi phục ----------------
def test_sandbox_detects_hung_worker_and_auto_requeues(tmp_path):
    app, c = make(tmp_path, sandbox=True)
    tid = leased_task(app, c)
    run = c.post("/ops/api/checks/run", headers=OP).json()
    lease = next(r for r in run["results"] if r["name"] == "gw3_expired_leases")
    assert lease["severity"] == "WARN" and lease.get("auto_recovered") is True
    assert any(a["action"] == "reap_expired_leases" and a["outcome"]["requeued_or_blocked"] == 1 for a in run["actions"])
    assert c.get(f"/ops/api/tasks/{tid}", headers=OP).json()["status"] == "QUEUED"
    inc = c.get("/ops/api/incidents?status=AUTO_RECOVERED", headers=OP).json()["incidents"]
    assert [i["check_name"] for i in inc if i["check_name"] == "gw3_expired_leases"] == ["gw3_expired_leases"]
    kn = {(k["check_name"], k["action"]): k for k in c.get("/ops/api/knowledge", headers=OP).json()["knowledge"]}
    assert kn[("gw3_expired_leases", "reap_expired_leases")]["successes"] == 1
    again = c.post("/ops/api/checks/run", headers=OP).json()                          # lượt sau: hết lỗi
    assert next(r for r in again["results"] if r["name"] == "gw3_expired_leases")["severity"] == "OK"


def test_outside_sandbox_only_records_and_never_repairs(tmp_path):
    app, c = make(tmp_path, sandbox=False)
    tid = leased_task(app, c)
    run = c.post("/ops/api/checks/run", headers=OP).json()
    assert run["sandbox"] is False and run["actions"] == []
    assert c.get(f"/ops/api/tasks/{tid}", headers=OP).json()["status"] == "LEASED"   # không tự sửa
    i = [x for x in c.get("/ops/api/incidents?status=OPEN", headers=OP).json()["incidents"]
         if x["check_name"] == "gw3_expired_leases"][0]
    assert "Ngoài Sandbox" in i["recovery"]["outcome"]["skipped"]
    r = c.post("/ops/api/recover/reap_expired_leases", headers=OP)
    assert r.status_code == 403 and "Ngoài Sandbox" in r.json()["detail"]
    assert c.get(f"/ops/api/tasks/{tid}", headers=OP).json()["status"] == "LEASED"


def test_manual_safe_recovery_in_sandbox_and_unknown_action(tmp_path):
    app, c = make(tmp_path, sandbox=True)
    tid = leased_task(app, c)
    assert c.post("/ops/api/recover/xoa_du_lieu", headers=OP).status_code == 404
    assert c.post("/ops/api/recover/reap_expired_leases").status_code == 401
    r = c.post("/ops/api/recover/reap_expired_leases", headers=OP).json()
    assert r["outcome"] == {"ok": True, "requeued_or_blocked": 1}
    assert c.get(f"/ops/api/tasks/{tid}", headers=OP).json()["status"] == "QUEUED"
    v = c.post("/ops/api/recover/verify_audit", headers=OP).json()["outcome"]
    assert v["ok"] is True and v["gw3"]["ok"] and v["sbt"]["ok"]


def test_backup_freshness_auto_backup_never_overwrites_and_restores(tmp_path):
    app, c = make(tmp_path, sandbox=True)
    run = c.post("/ops/api/checks/run", headers=OP).json()
    b = next(a for a in run["actions"] if a["action"] == "backup_gw3")["outcome"]
    f = tmp_path / "bk" / b["file"]
    assert f.exists() and (tmp_path / "bk" / (b["file"] + ".sha256")).read_text().split()[0] == b["sha256"]
    assert hashlib.sha256(f.read_bytes()).hexdigest() == b["sha256"]
    run2 = c.post("/ops/api/checks/run", headers=OP).json()                          # bản mới đủ tươi: không sao lưu lại
    assert next(r for r in run2["results"] if r["name"] == "gw3_backup_freshness")["severity"] == "OK"
    assert not any(a["action"] == "backup_gw3" for a in run2["actions"])
    g = Gateway3.restore(f, tmp_path / "restored.db")                                 # khôi phục kiểm SHA256 + chuỗi kiểm toán
    assert g.verify_audit()["ok"]
    with pytest.raises(Exception):
        app.state.gw3.backup(f)                                                       # không ghi đè


def test_audit_tamper_is_critical_not_auto_fixed_and_becomes_proposal(tmp_path):
    app, c = make(tmp_path, sandbox=True)
    lead = tok(c, "Lead SLT", "368", "6789")
    c.post("/sbt/368/gw3/tasks", json={"kind": "selftest", "seed": 1}, headers=lead)
    app.state.gw3.db.execute("UPDATE audit SET data='{\"sua\":1}' WHERE seq=1")      # giả lập sửa trái phép
    run = c.post("/ops/api/checks/run", headers=OP).json()
    a = next(r for r in run["results"] if r["name"] == "gw3_audit_chain")
    assert a["severity"] == "CRITICAL" and run["overall"] == "CRITICAL" and not a.get("auto_recovered")
    assert not any(x["check"] == "gw3_audit_chain" for x in run["actions"])
    props = c.get("/ops/api/proposals?status=PROPOSED", headers=OP).json()["proposals"]
    p = next(p for p in props if p["evidence"]["check"] == "gw3_audit_chain")
    assert "khôi phục từ bản sao lưu" in p["rationale"] and p["risk"].startswith("CAO") and p["applied"] is False
    c.post("/ops/api/checks/run", headers=OP)                                         # không đề xuất trùng
    assert len([p for p in c.get("/ops/api/proposals", headers=OP).json()["proposals"]
                if p["evidence"]["check"] == "gw3_audit_chain"]) == 1


def test_recurrence_creates_one_upgrade_proposal(tmp_path):
    app, c = make(tmp_path, sandbox=False)
    leased_task(app, c)
    new = []
    for _ in range(4):
        new += c.post("/ops/api/checks/run", headers=OP).json()["new_proposals"]
    props = [p for p in c.get("/ops/api/proposals", headers=OP).json()["proposals"]
             if p["evidence"]["check"] == "gw3_expired_leases"]
    assert len(props) == 1 and props[0]["proposal_id"] in new and props[0]["status"] == "PROPOSED"
    assert props[0]["evidence"]["occurrences_in_window"] >= 3


# ---------------- Human Governance ----------------
def test_proposal_decision_needs_hg_token_records_only_and_is_final(tmp_path):
    app, c = make(tmp_path, sandbox=False)
    leased_task(app, c)
    for _ in range(3):
        c.post("/ops/api/checks/run", headers=OP)
    pid = c.get("/ops/api/proposals", headers=OP).json()["proposals"][0]["proposal_id"]
    body = {"decision": "APPROVED", "hg_ref": "HG-505-20261217", "note": "thử"}
    url = f"/ops/api/proposals/{pid}/decision"
    assert c.post(url, json=body, headers=OP).status_code == 403                     # token vận hành không duyệt được
    assert c.post(url, json=body, headers={"X-HG-Token": "sai"}).status_code == 403
    assert c.post(url, json={**body, "decision": "ACK"}, headers=HG).status_code == 422
    d = c.post(url, json=body, headers=HG).json()
    assert d["status"] == "APPROVED" and d["hg_ref"] == "HG-505-20261217" and d["applied"] is False
    assert c.post(url, json={**body, "decision": "REJECTED"}, headers=HG).status_code == 409   # không đổi lại


def test_hg_gate_closed_without_hg_token(tmp_path):
    app, c = make(tmp_path, sandbox=False, hg=None)
    app.state.ops_store.propose("k", "t", "r", {"check": "x"}, "THẤP")
    pid = app.state.ops_store.proposals()[0]["proposal_id"]
    r = c.post(f"/ops/api/proposals/{pid}/decision", json={"decision": "APPROVED", "hg_ref": "x"}, headers=HG)
    assert r.status_code == 503
    assert c.get("/ops/api/overview", headers=OP).json()["hg_gate_open"] is False


def test_machine_has_no_self_approval_path():
    import inspect
    import cfpq.ops.monitor as mon
    src = inspect.getsource(mon)
    assert ".decide(" not in src and "APPROVED" not in src                           # giám sát không gọi duyệt
    ops = OpsStore()
    p = ops.propose("k", "t", "r", {}, "THẤP")
    with pytest.raises(OpsError):
        ops.decide(p["proposal_id"], "APPROVED", "  ")                               # thiếu mã quyết định HG


def test_journal_hash_chain_detects_tampering(tmp_path):
    app, c = make(tmp_path, sandbox=True)
    c.post("/ops/api/checks/run", headers=OP)
    j = c.get("/ops/api/journal/verify", headers=OP).json()
    assert j["ok"] and j["entries"] >= 1
    app.state.ops_store.db.execute("UPDATE journal SET data='{}' WHERE seq=1")
    assert c.get("/ops/api/journal/verify", headers=OP).json()["ok"] is False


def test_monitor_unit_with_fake_clock_queue_age_and_stale_workers(tmp_path):
    now = [1_000_000.0]
    clk = lambda: now[0]                                                               # noqa: E731
    gw = Gateway3(tmp_path / "g.db", clock=clk)
    ops = OpsStore(str(tmp_path / "o.db"), clock=clk)
    gw.register_worker("w1", "368", "6789", ["selftest"])
    gw.submit("selftest", "368", {"seed": 1, "params": {}})
    m = Monitor(gw, ops, sandbox=True, clock=clk, queue_age_warn_s=60, worker_stale_s=30)
    first = {r["name"]: r["severity"] for r in m.run()["results"]}
    assert first["gw3_queue_age"] == "OK" and first["workers_stale"] == "OK"
    now[0] += 120
    later = {r["name"]: r["severity"] for r in m.run()["results"]}
    assert later["gw3_queue_age"] == "WARN" and later["workers_stale"] == "WARN"
    with pytest.raises(ValueError):
        Monitor(gw, ops, nguong_la=1)


# ---------------- giám sát tiến trình (Windows / máy chủ riêng / đám mây) ----------------
def _port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


CHILD = textwrap.dedent("""
    import http.server, pathlib, sys
    flag = pathlib.Path(sys.argv[2])
    n = int(flag.read_text()) if flag.exists() else 0
    flag.write_text(str(n + 1))
    if n == 0:
        sys.exit(1)                      # lần chạy đầu: sập ngay
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200 if self.path == "/health" else 404); self.end_headers(); self.wfile.write(b"ok")
        def log_message(self, *a): pass
    http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
""")


def _supervisor(tmp_path, sandbox, max_restarts=5, crash_always=False):
    sys.path.insert(0, str(ROOT / "scripts"))
    import cfp_supervisor as sv
    port = _port()
    child = tmp_path / "child.py"
    child.write_text(CHILD if not crash_always else "import sys; sys.exit(7)\n")
    ops = OpsStore(str(tmp_path / "ops.sqlite"))
    s = sv.Supervisor([sys.executable, str(child), str(port), str(tmp_path / "n.txt")],
                      f"http://127.0.0.1:{port}/health", ops, sandbox, interval=0.2, fail_threshold=2,
                      max_restarts=max_restarts, startup_wait=8, log_file=str(tmp_path / "sup.jsonl"))
    return s, ops


def test_supervisor_restarts_crashed_process_in_sandbox(tmp_path):
    s, ops = _supervisor(tmp_path, sandbox=True)
    assert s.run(max_cycles=6) == 0
    inc = ops.incidents()
    assert inc and inc[0]["check_name"] == "process_down" and inc[0]["status"] == "AUTO_RECOVERED"
    assert ops.knowledge_for("process_down", "restart")["successes"] == 1
    assert s.proc.poll() is not None                                                # tiến trình con đã được dừng khi thoát
    assert "RESTARTED" in (tmp_path / "sup.jsonl").read_text(encoding="utf-8")


def test_supervisor_outside_sandbox_does_not_restart(tmp_path):
    s, ops = _supervisor(tmp_path, sandbox=False)
    assert s.run(max_cycles=6) == 2
    assert s.restarts == [] and ops.incidents()[0]["status"] == "OPEN"
    assert (tmp_path / "n.txt").read_text() == "1"                                   # chỉ chạy đúng một lần


def test_supervisor_stops_at_restart_limit_and_proposes(tmp_path):
    s, ops = _supervisor(tmp_path, sandbox=True, max_restarts=2, crash_always=True)
    assert s.run(max_cycles=20) == 3
    assert len(s.restarts) == 2
    assert any("Vượt giới hạn" in p["title"] for p in ops.proposals("PROPOSED"))
    assert ops.knowledge_for("process_down", "restart")["failures"] == 2


def test_supervisor_never_sends_token_off_loopback():
    sys.path.insert(0, str(ROOT / "scripts"))
    import cfp_supervisor as sv
    assert sv._post_checks("http://example.org/ops/api/checks/run", "x", 1)["ok"] is False


def test_supervisor_cli_help_runs_with_stdlib_only():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "cfp_supervisor.py"), "--help"],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "--ops-db" in r.stdout


# ---------- F-505-1 (87783): token không được đi qua proxy hay theo chuyển hướng ----------

class _Recorder:
    """Máy nghe HTTP cục bộ ghi lại mọi yêu cầu (đường dẫn + header Authorization)."""

    def __init__(self, status=200, body=b'{"overall": "OK", "actions": []}', location=None):
        import http.server
        import threading
        rec = self
        self.hits = []

        class H(http.server.BaseHTTPRequestHandler):
            def _do(self):
                n = int(self.headers.get("Content-Length") or 0)
                if n:
                    self.rfile.read(n)
                rec.hits.append((self.command, self.path, self.headers.get("Authorization")))
                self.send_response(status)
                if location:
                    self.send_header("Location", location)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = _do

            def log_message(self, *a):
                pass

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


def _set_fake_proxy(monkeypatch, proxy_port):
    for k in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(k, raising=False)
    for k in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.setenv(k, f"http://127.0.0.1:{proxy_port}")


def test_supervisor_token_never_reaches_proxy(monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts"))
    import urllib.request

    import cfp_supervisor as sv
    proxy, target = _Recorder(), _Recorder()
    try:
        _set_fake_proxy(monkeypatch, proxy.port)
        url = f"http://127.0.0.1:{target.port}/ops/api/checks/run"
        # Kiểm môi trường thử có thật: urlopen mặc định đi qua proxy giả này (đúng lỗi 87783 bắt được).
        with urllib.request.urlopen(urllib.request.Request(url, data=b"", method="POST",
                                                           headers={"Authorization": "Bearer probe"}), timeout=5):
            pass
        assert len(proxy.hits) == 1 and proxy.hits[0][2] == "Bearer probe"
        proxy.hits.clear()
        target.hits.clear()

        tok = "op-t0k-proxy-test"
        for _ in range(4):
            assert sv._post_checks(url, tok, 5)["ok"] is True
            assert sv._get(f"http://127.0.0.1:{target.port}/health", 5) == 200
        assert proxy.hits == []                                    # không một yêu cầu nào tới proxy
        assert sum(1 for h in target.hits if h[2] == f"Bearer {tok}") == 4
        assert all(h[2] is None for h in target.hits if h[1] == "/health")
    finally:
        proxy.close()
        target.close()


def test_supervisor_does_not_follow_redirects_with_token(monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts"))
    import cfp_supervisor as sv
    sink = _Recorder()
    redir = _Recorder(status=302, body=b"", location=f"http://127.0.0.1:{sink.port}/stolen")
    try:
        for k in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
            monkeypatch.delenv(k, raising=False)
        r = sv._post_checks(f"http://127.0.0.1:{redir.port}/ops/api/checks/run", "op-t0k-redirect", 5)
        assert r == {"ok": False, "status": 302}
        assert sink.hits == []
    finally:
        sink.close()
        redir.close()


def test_supervisor_has_no_default_urlopen_path():
    src = (ROOT / "scripts" / "cfp_supervisor.py").read_text(encoding="utf-8")
    assert "urlopen(" not in src and "ProxyHandler({})" in src
