"""Gateway 3.0 qua HTTP API hiện hữu của Backend (cfpq/api.py: /gw3/...). Tác nhân không có quyền CSDL trực tiếp:
PostgreSQL Sandbox chỉ được chạm qua Gateway. Xác thực bằng token riêng của tác nhân (CFP_GW3_TOKEN, biến môi trường;
không ghi vào tệp hay nhật ký). Cùng giao diện với Gateway3 mà gw3_bridge dùng: submit, claim, complete, fail,
renew, task, register_worker."""
import json, urllib.error, urllib.parse, urllib.request


class GatewayHttpError(Exception):
    """Lỗi 409 của Gateway giữ nguyên thông điệp (OVERLAP…, ALREADY_DONE…, STALE_FENCE…)."""


class GatewayHttp:
    backend = "http"

    def __init__(self, base_url, token, lease_s=300.0, timeout=30, opener=None):
        u = urllib.parse.urlparse(base_url)
        if u.scheme != "https" and u.hostname not in ("127.0.0.1", "localhost"):
            raise ValueError("Gateway HTTP phải là https (trừ 127.0.0.1/localhost)")
        if not token:
            raise ValueError("Thiếu token tác nhân (CFP_GW3_TOKEN)")
        self.base, self._tok, self.lease_s, self.timeout = base_url.rstrip("/"), token, float(lease_s), timeout
        self._open = opener or urllib.request.urlopen

    def _req(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        r = urllib.request.Request(self.base + path, data=data, method=method,
                                   headers={"Authorization": "Bearer " + self._tok, "Content-Type": "application/json"})
        try:
            with self._open(r, timeout=self.timeout) as resp:
                return json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                detail = json.loads(e.read() or b"{}").get("detail", "")
            except Exception:
                detail = ""
            if e.code == 409:
                raise GatewayHttpError(str(detail)) from None
            raise RuntimeError(f"Gateway HTTP {e.code} {path}: {str(detail)[:200]}") from None

    def register_worker(self, worker_id, sbt_id, branch, capabilities, max_leases=1):
        return self._req("POST", "/gw3/workers", {"worker_id": worker_id, "sbt_id": sbt_id, "branch": branch,
                                                  "capabilities": list(capabilities), "max_leases": max_leases})

    def submit(self, kind, owner_sbt, payload, idem_key=None, **_):
        body = {"kind": kind, "owner_sbt": owner_sbt, "seed": int(payload.get("seed", 0)),
                "params": payload.get("params") or {}, "idem_key": idem_key,
                "mission_key": payload.get("mission_key") or ""}
        return self._req("POST", "/gw3/tasks", body)

    def claim(self, worker_id, missions=None):
        # Nhiệm vụ được nhận do token quyết định (phía máy chủ), không do tác nhân tự khai.
        r = self._req("POST", f"/gw3/workers/{urllib.parse.quote(worker_id)}/claim")
        return None if r.get("idle") else r

    def complete(self, task_id, worker_id, result, fence=None):
        self._req("POST", f"/gw3/tasks/{urllib.parse.quote(task_id)}/result",
                  {"worker_id": worker_id, "fence": fence, "result": result})

    def fail(self, task_id, worker_id, error, retryable=True, fence=None):
        return self._req("POST", f"/gw3/tasks/{urllib.parse.quote(task_id)}/result",
                         {"worker_id": worker_id, "fence": fence, "error": error[:2000]})["status"]

    def renew(self, task_id, worker_id, fence=None):
        return self._req("POST", f"/gw3/tasks/{urllib.parse.quote(task_id)}/renew",
                         {"worker_id": worker_id, "fence": fence})

    def task(self, task_id):
        return self._req("GET", f"/gw3/tasks/{urllib.parse.quote(task_id)}")

    # ---------- chế độ nhận đẩy (Backend Lô 7, cfpq/gw3/dispatch.py) ----------
    def heartbeat(self, worker_id, tai_nguyen=None):
        """Nhịp tim mỗi vài giây: báo tài nguyên, nhận hộp việc (việc được giao + phản hồi kiểm chứng)."""
        return self._req("POST", f"/gw3/workers/{urllib.parse.quote(worker_id)}/heartbeat",
                         {"tai_nguyen": {k: float(v) for k, v in (tai_nguyen or {}).items()}})

    def accept(self, task_id, worker_id, fence):
        return self._req("POST", f"/gw3/tasks/{urllib.parse.quote(task_id)}/accept",
                         {"worker_id": worker_id, "fence": int(fence)})

    def decline(self, task_id, worker_id, fence, ly_do=""):
        return self._req("POST", f"/gw3/tasks/{urllib.parse.quote(task_id)}/decline",
                         {"worker_id": worker_id, "fence": int(fence), "ly_do": str(ly_do)[:200]})
