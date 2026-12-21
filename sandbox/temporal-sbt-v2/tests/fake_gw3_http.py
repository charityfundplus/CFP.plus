"""Máy chủ giả lập các đường /gw3 của cfpq/api.py trên Gateway3 trong tiến trình, chỉ để kiểm client HTTP.
Không thay cho kiểm thử trên API thật của Backend (87783 làm phần đó)."""
import json, threading
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer


def serve(gw, token, missions=None, disp=None, tuan_tu=False):
    """missions: tập mã nhiệm vụ của token (như _exec_missions của api.py); None = không giới hạn.
    tuan_tu: xử lý từng yêu cầu một (như giao dịch tuần tự của PostgreSQL), để nhiều khách gọi song song an toàn."""
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, code, obj):
            b = json.dumps(obj).encode(); self.send_response(code)
            self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
            self.end_headers(); self.wfile.write(b)
        def _do(self, method):
            if self.headers.get("Authorization") != "Bearer " + token:
                return self._send(401, {"detail": "token"})
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}") if n else {}
            parts = self.path.strip("/").split("/")
            try:
                if method == "POST" and parts == ["gw3", "workers"]:
                    gw.register_worker(body["worker_id"], body["sbt_id"], body["branch"], body["capabilities"],
                                       body.get("max_leases", 1)); return self._send(200, {"ok": True})
                if method == "POST" and parts == ["gw3", "tasks"]:
                    pl = {"seed": body["seed"], "params": body["params"]}
                    if body.get("mission_key"):
                        pl["mission_key"] = body["mission_key"]
                    return self._send(200, gw.submit(body["kind"], body["owner_sbt"], pl, body["idem_key"]))
                if method == "POST" and parts[:2] == ["gw3", "workers"] and parts[3:] == ["claim"]:
                    t = gw.claim(parts[2]) if missions is None else gw.claim(parts[2], missions)
                    return self._send(200, t or {"idle": True})
                if method == "POST" and parts[:2] == ["gw3", "tasks"] and parts[3:] == ["result"]:
                    if body.get("error") is not None:
                        return self._send(200, {"status": gw.fail(parts[2], body["worker_id"], body["error"], fence=body["fence"])})
                    gw.complete(parts[2], body["worker_id"], body.get("result") or {}, fence=body["fence"])
                    return self._send(200, {"status": "REVIEW_REQUIRED"})
                if method == "POST" and parts[:2] == ["gw3", "tasks"] and parts[3:] == ["renew"]:
                    return self._send(200, gw.renew(parts[2], body["worker_id"], fence=body["fence"]))
                if disp is not None and method == "POST" and parts[:2] == ["gw3", "workers"] and parts[3:] == ["heartbeat"]:
                    return self._send(200, disp.heartbeat(parts[2], body.get("tai_nguyen"), missions))
                if disp is not None and method == "POST" and parts[:2] == ["gw3", "tasks"] and parts[3:] == ["accept"]:
                    return self._send(200, disp.accept(parts[2], body["worker_id"], body["fence"]))
                if disp is not None and method == "POST" and parts[:2] == ["gw3", "tasks"] and parts[3:] == ["decline"]:
                    return self._send(200, disp.decline(parts[2], body["worker_id"], body["fence"], body.get("ly_do", "")))
                if method == "GET" and parts[:2] == ["gw3", "tasks"] and len(parts) == 3:
                    return self._send(200, gw.task(parts[2]))
                return self._send(404, {"detail": "không có đường"})
            except Exception as e:
                if type(e).__name__ == "GatewayError":
                    return self._send(409, {"detail": str(e)})
                return self._send(500, {"detail": str(e)[:200]})
        def do_GET(self): self._do("GET")
        def do_POST(self): self._do("POST")
    srv = (HTTPServer if tuan_tu else ThreadingHTTPServer)(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
