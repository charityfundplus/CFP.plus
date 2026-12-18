"""505 • Giám sát tiến trình CFP+ • tự khởi động lại trong Sandbox • ghi sự cố/tri thức/đề xuất.

Chỉ dùng thư viện chuẩn Python, chạy như nhau trên Windows, máy chủ riêng (systemd/cron) và đám mây. Không cần n8n hay
bất kỳ nền tảng điều phối ngoài nào.

    python scripts/cfp_supervisor.py --ops-db <ops.sqlite> --health-url http://127.0.0.1:8765/health -- \
        python -m uvicorn cfpq.ops.app:app_from_env --factory --host 127.0.0.1 --port 8765

- Tiến trình con thoát hoặc /health lỗi liên tiếp → mở sự cố `process_down`.
- CHỈ khi CFPQ_SANDBOX=1 (hoặc --sandbox): tự khởi động lại, tối đa --max-restarts lần mỗi giờ. Vượt giới hạn → dừng,
  ghi đề xuất chờ Human Governance (không vòng lặp khởi động vô hạn).
- Ngoài Sandbox: chỉ ghi sự cố và dừng giám sát khi tiến trình đã thoát (không tự sửa).
- Mỗi --checks-every vòng: gọi POST /ops/api/checks/run (tự kiểm tra) bằng token đọc từ biến CFPQ_API_TOKEN.
  Token chỉ được gửi tới địa chỉ loopback (127.0.0.1, localhost, ::1); không in token ra nhật ký.
  Mọi lần gọi đi thẳng, không qua proxy (kể cả HTTP_PROXY và proxy hệ thống) và không theo chuyển hướng.

Mã thoát: 0 dừng theo yêu cầu/hết vòng • 2 tiến trình thoát ngoài Sandbox • 3 vượt giới hạn khởi động lại (chờ HG).
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cfpq.ops.knowledge import OpsStore  # noqa: E402
from cfpq.ops.monitor import PROPOSAL_RULES  # noqa: E402

LOOPBACK = {"127.0.0.1", "localhost", "::1"}
CHECK = "process_down"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Không đi theo chuyển hướng: urllib mang cả header Authorization sang địa chỉ mới."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


# Gọi thẳng, KHÔNG qua proxy (bỏ HTTP_PROXY/HTTPS_PROXY và proxy hệ thống Windows), không theo chuyển hướng.
# Lý do: urlopen mặc định đi qua proxy, nên token vận hành có thể rời máy dù URL là 127.0.0.1 (87783, F-505-1).
_DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def _get(url: str, timeout: float) -> int:
    try:
        with _DIRECT.open(url, timeout=timeout) as r:    # URL do người vận hành cấu hình
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, OSError, ValueError):
        return 0


def _post_checks(url: str, token: str, timeout: float) -> dict:
    host = urllib.parse.urlsplit(url).hostname or ""
    if host not in LOOPBACK:
        return {"ok": False, "reason": "Chỉ gửi token tới địa chỉ loopback"}
    req = urllib.request.Request(url, data=b"", method="POST", headers={"Authorization": f"Bearer {token}"})
    try:
        with _DIRECT.open(req, timeout=timeout) as r:
            body = json.loads(r.read().decode("utf-8"))
            return {"ok": True, "overall": body.get("overall"), "actions": len(body.get("actions", []))}
    except urllib.error.HTTPError as e:
        return {"ok": False, "status": e.code}
    except (urllib.error.URLError, OSError, ValueError) as e:
        return {"ok": False, "reason": type(e).__name__}


class Supervisor:
    def __init__(self, cmd: list[str], health_url: str, ops: OpsStore, sandbox: bool, interval: float = 10.0,
                 fail_threshold: int = 3, max_restarts: int = 5, startup_wait: float = 30.0,
                 checks_url: str | None = None, checks_every: int = 0, log_file: str | None = None,
                 cwd: str | None = None, clock=time.time, sleep=time.sleep):
        if not cmd:
            raise ValueError("Thiếu lệnh tiến trình con")
        self.cmd, self.health_url, self.ops, self.sandbox = cmd, health_url, ops, sandbox
        self.interval, self.fail_threshold, self.max_restarts = interval, fail_threshold, max_restarts
        self.startup_wait, self.checks_url, self.checks_every = startup_wait, checks_url, checks_every
        self.log_file = pathlib.Path(log_file) if log_file else None
        self.cwd, self.clock, self.sleep = cwd, clock, sleep
        self.proc: subprocess.Popen | None = None
        self.restarts: list[float] = []
        self.stop = False

    def log(self, event: str, **data) -> None:
        line = json.dumps({"ts": self.clock(), "event": event, **data}, ensure_ascii=False)
        print(line, flush=True)
        if self.log_file:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            with self.log_file.open("a", encoding="utf-8") as f:
                f.write(line + "\n")

    def start(self) -> None:
        self.proc = subprocess.Popen(self.cmd, cwd=self.cwd)       # noqa: S603 — lệnh do người vận hành cấu hình
        self.log("CHILD_STARTED", pid=self.proc.pid)

    def kill(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=10)

    def wait_healthy(self) -> bool:
        end = self.clock() + self.startup_wait
        while self.clock() < end:
            if self.proc and self.proc.poll() is not None:
                return False
            if _get(self.health_url, 3) == 200:
                return True
            self.sleep(min(0.5, self.interval))
        return False

    def _propose(self, why: str) -> None:
        title, rationale, risk = PROPOSAL_RULES[CHECK]
        day = time.strftime("%Y%m%d", time.gmtime(self.clock()))
        p = self.ops.propose(f"{CHECK}:{why}:{day}", f"{title} • {why}", rationale,
                             {"check": CHECK, "restarts_last_hour": len(self.restarts),
                              "knowledge": self.ops.knowledge_for(CHECK, "restart")}, risk)
        if not p["duplicate"]:
            self.log("PROPOSAL_CREATED", proposal_id=p["proposal_id"])

    def handle_failure(self, reason: str) -> int | None:
        inc = self.ops.open_or_bump(CHECK, "CRITICAL", reason)
        self.log("FAILURE", reason=reason, incident_id=inc["incident_id"])
        if self.ops.recent_occurrences(CHECK, 86400) >= 3:
            self._propose("Lặp lại nhiều lần trong 24 giờ")
        if not self.sandbox:
            self.ops.note_recovery(inc["incident_id"], "restart",
                                   {"ok": False, "skipped": "Ngoài Sandbox: không tự khởi động lại"})
            return 2 if self.proc and self.proc.poll() is not None else None
        now = self.clock()
        self.restarts = [t for t in self.restarts if t > now - 3600]
        if len(self.restarts) >= self.max_restarts:
            self.ops.note_recovery(inc["incident_id"], "restart",
                                   {"ok": False, "reason": f"Vượt {self.max_restarts} lần/giờ — dừng, chờ HG"})
            self._propose("Vượt giới hạn tự khởi động lại")
            self.log("RESTART_LIMIT", restarts_last_hour=len(self.restarts))
            self.kill()
            return 3
        self.kill()
        self.restarts.append(now)
        self.start()
        ok = self.wait_healthy()
        self.ops.learn(CHECK, "restart", ok, f"{reason} → {'health 200' if ok else 'chưa khoẻ sau khởi động lại'}")
        if ok:
            self.ops.mark_recovered(inc["incident_id"], "restart", {"ok": True, "reason": reason})
        else:
            self.ops.note_recovery(inc["incident_id"], "restart", {"ok": False, "reason": "chưa khoẻ"})
        self.log("RESTARTED", ok=ok, restarts_last_hour=len(self.restarts))
        return None

    def run(self, max_cycles: int | None = None) -> int:
        self.start()
        self.wait_healthy()
        fails, cycle = 0, 0
        token = os.getenv("CFPQ_API_TOKEN") or ""
        try:
            while not self.stop and (max_cycles is None or cycle < max_cycles):
                cycle += 1
                self.sleep(self.interval)
                exited = self.proc.poll() if self.proc else 0
                if exited is not None:
                    rc = self.handle_failure(f"Tiến trình thoát với mã {exited}")
                    fails = 0
                elif _get(self.health_url, 3) != 200:
                    fails += 1
                    rc = None
                    if fails >= self.fail_threshold:
                        rc = self.handle_failure(f"/health lỗi {fails} lần liên tiếp")
                        fails = 0
                else:
                    fails, rc = 0, None
                    if self.ops.clear(CHECK):
                        self.log("CLEARED")
                    if self.checks_url and self.checks_every and token and cycle % self.checks_every == 0:
                        self.log("SELF_CHECK", **_post_checks(self.checks_url, token, 30))
                if rc is not None:
                    return rc
            return 0
        finally:
            self.kill()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ops-db", required=True)
    ap.add_argument("--health-url", required=True)
    ap.add_argument("--sandbox", action="store_true", help="Bật tự khởi động lại (hoặc đặt CFPQ_SANDBOX=1)")
    ap.add_argument("--interval", type=float, default=10.0)
    ap.add_argument("--fail-threshold", type=int, default=3)
    ap.add_argument("--max-restarts", type=int, default=5)
    ap.add_argument("--startup-wait", type=float, default=30.0)
    ap.add_argument("--checks-url", default=None)
    ap.add_argument("--checks-every", type=int, default=0)
    ap.add_argument("--log-file", default=None)
    ap.add_argument("--max-cycles", type=int, default=None)
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)
    cmd = a.cmd[1:] if a.cmd[:1] == ["--"] else a.cmd
    sup = Supervisor(cmd, a.health_url, OpsStore(a.ops_db), a.sandbox or os.getenv("CFPQ_SANDBOX") == "1",
                     a.interval, a.fail_threshold, a.max_restarts, a.startup_wait, a.checks_url, a.checks_every,
                     a.log_file)

    def _stop(*_):
        sup.stop = True
    signal.signal(signal.SIGINT, _stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _stop)
    return sup.run(a.max_cycles)


if __name__ == "__main__":
    sys.exit(main())
