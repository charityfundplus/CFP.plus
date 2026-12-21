"""Cầu nối V2 -> Gateway 3.0 hiện hữu (cfpq.gw3, Backend f1f5357). Không có kho lease thứ hai.

Gia hạn lease dùng Gateway3.renew() (Backend P9 0f79ff1); renew thất bại = mất lease thì bước dừng, không nộp.
Chống trùng, lease, fencing đều do Gateway 3.0 làm: submit() theo idem_key không tạo trùng, claim() nguyên tử
có fence, complete() từ chối kết quả của lần giao cũ hoặc lease hết hạn. Gia hạn lease: nếu Gateway 3.0 có
renew() (Backend đang bổ sung) thì gọi trong lúc chạy; chưa có thì bước nào chạy quá lease_s sẽ bị Gateway thu
hồi và kết quả cũ bị từ chối (không ghi đè), giới hạn này ghi trong status_note().
"""
import os, re, sys, threading, time, urllib.parse


def _backend_path(cfg):
    p = cfg["gw3"].get("backend_path") or ""
    if p and p not in sys.path:
        sys.path.insert(0, p)


def _import_backend(cfg):
    """Chỉ nạp phần hàng việc của Gateway 3.0 (cfpq/gw3/core.py). Gói cfpq.gw3 khi nạp đầy đủ kéo theo mọi mô hình
    (scipy…); máy chỉ điều phối không cần những thư viện đó."""
    _backend_path(cfg)
    import importlib, importlib.util, types
    try:
        if "cfpq.gw3" not in sys.modules:
            cfpq = importlib.import_module("cfpq")
            pkg = types.ModuleType("cfpq.gw3"); pkg.__path__ = [os.path.join(os.path.dirname(cfpq.__file__), "gw3")]
            sys.modules["cfpq.gw3"] = pkg
        core = importlib.import_module("cfpq.gw3.core")
    except ImportError as e:
        raise RuntimeError("Không thấy Backend cfpq (Gateway 3.0). Đặt CFP_BACKEND_PATH tới sandbox/6789-quant-lab "
                           "của commit đã duyệt; không chép Backend sang đây.") from e
    return core.Gateway3, core.GatewayError, core.BRANCHES


def known_ids_from_registry(cfg):
    """Danh mục ID hiện hữu, đúng như api.py của Backend: catalog.build(repo_root), loại ID trong dải xung đột.
    Không đọc được danh mục thì từ chối mở Gateway (không có chế độ nhận mọi ID)."""
    _backend_path(cfg)
    from cfpq.sbt import catalog
    root = cfg["gw3"].get("repo_root") or os.path.normpath(os.path.join(cfg["gw3"]["backend_path"] or ".", "..", ".."))
    ids = catalog.build(root)
    if not ids:
        raise RuntimeError(f"Danh mục ID Registry trống ở {root} — không mở Gateway")
    return lambda i: i in ids and not ids[i]["conflict_range"]


GW3_HOST = "cfp-forum-office-sandbox-p0.onrender.com"   # Gateway 3.0 Sandbox duy nhất được phép (87783, 0013)
LOOPBACK = ("127.0.0.1", "localhost")                   # chỉ cho kiểm thử trên cùng máy


def is_db_url(v, core=None):
    """Địa chỉ CSDL (không phải tệp SQLite thử). Dùng is_pg_url của core khi có, cộng luật chặt hơn: mọi dạng
    postgres*/pg* (kể cả chữ hoa, +driver), mọi chuỗi có ://, có @, hoặc chuỗi khoá=giá trị kiểu libpq."""
    s = str(v or "").strip()
    if core is not None and core.is_pg_url(s):
        return True
    low = s.lower()
    return (low.startswith(("postgres", "pg:", "pgsql")) or "://" in s or "@" in s
            or bool(re.match(r"^[a-z_]+\s*=", low)))


def check_gw3_url(url, allow_loopback=False):
    """Gateway chỉ được là https://cfp-forum-office-sandbox-p0.onrender.com (cổng mặc định), không user:mật khẩu.
    Loopback (127.0.0.1/localhost) mặc định bị chặn; chỉ test truyền allow_loopback=True (điều kiện 4 cấp token)."""
    u = urllib.parse.urlparse(str(url))
    if u.username or u.password or "@" in u.netloc:
        raise ValueError("Địa chỉ Gateway không được chứa tên đăng nhập hay mật khẩu")
    host = (u.hostname or "").lower()
    if allow_loopback and host in LOOPBACK:
        return
    try:
        port = u.port
    except ValueError:
        port = -1
    if u.scheme != "https" or host != GW3_HOST or port not in (None, 443):
        raise ValueError(f"Gateway chỉ được là https://{GW3_HOST}")


def _import_backend_cached():
    core = sys.modules.get("cfpq.gw3.core")
    if core is None:
        raise RuntimeError("Gateway 3.0 chưa nạp — gọi open_gateway trước")
    return core.Gateway3, core.GatewayError, core.BRANCHES


def open_gateway(cfg, clock=None, known_ids=None, _loopback_kiem_thu=False):
    """Mặc định qua HTTP API của Gateway 3.0 (CFP_GW3_URL + token tác nhân): Worker không có quyền CSDL trực tiếp,
    PostgreSQL Sandbox chỉ chạm qua Gateway. Chế độ trong tiến trình (SQLite) chỉ dùng cho kiểm thử."""
    url = cfg["gw3"].get("url") or ""
    db = str(cfg["gw3"]["db"])
    if url:
        check_gw3_url(url, allow_loopback=_loopback_kiem_thu)   # Worker thật: chỉ máy Sandbox qua https
        import gw3_http
        return gw3_http.GatewayHttp(url, os.environ.get("CFP_GW3_TOKEN", ""), lease_s=cfg["gw3"]["lease_s"])
    if is_db_url(db):
        raise RuntimeError("Không mở CSDL trực tiếp từ Worker (chỉ đạo 505, 20/12): dùng CFP_GW3_URL")
    Gateway3, *_ = _import_backend(cfg)
    if is_db_url(db, sys.modules["cfpq.gw3.core"]):   # luật của core (87783, 0013)
        raise RuntimeError("Không mở CSDL trực tiếp từ Worker (chỉ đạo 505, 20/12): dùng CFP_GW3_URL")
    kw = {"lease_s": float(cfg["gw3"]["lease_s"]),
          "known_ids": known_ids if known_ids is not None else known_ids_from_registry(cfg)}
    if clock is not None:
        kw["clock"] = clock
    os.makedirs(os.path.dirname(os.path.abspath(db)) or ".", exist_ok=True)
    return Gateway3(db, **kw)


def status_note(gw):
    return {"backend": gw.backend, "lease_s": gw.lease_s, "renew": hasattr(gw, "renew"),
            "xuyen_site": gw.backend == "postgresql"}


def register(cfg, gw, worker_id, kinds):
    """worker_sbt phải là ID Số hiện hữu (không cấp ID mới); nhánh thuộc BRANCHES của Gateway."""
    sbt, branch = cfg["gw3"]["worker_sbt"], cfg["gw3"]["worker_branch"]
    if not sbt or not str(sbt).isdigit():
        raise RuntimeError("Thiếu CFP_WORKER_SBT (ID Số hiện hữu của tác nhân) — không tự cấp ID")
    gw.register_worker(worker_id, str(sbt), str(branch), sorted(kinds), max_leases=1)


DONE_STATES = ("REVIEW_REQUIRED", "REVIEWED_PASS")
# REVIEWED_FAIL (87783/505 tạm thời, hướng an toàn): không coi là xong, không làm lại; workflow dừng kèm lý do.
NOT_FINISHED_IS_ERROR = "chua_nhan_duoc_viec"


def finished(r):
    """Bước chỉ tính là xong khi việc của mình đã có kết quả (do mình hoặc tác nhân khác) hoặc đã xong từ trước.
    Việc còn QUEUED/LEASED ở nơi khác, bị chặn, mất lease → chưa xong, Temporal phải thử lại."""
    return r["status"] in ("REVIEW_REQUIRED", "already_done") or bool(r.get("finished"))


def failed_review(r):
    return r["status"] in ("duplicate_reviewed_fail",)


CHUA_RO_HANG_VIEC = "chua_ro_hang_viec"


def with_task_queue(payload, task_queue):
    """87783 n1 (b7): mỗi bước mang tên hàng việc (Task Queue) của workflow, để việc kiểm trượt chuyển đúng Team.
    Giữ giá trị đã có trong payload (Schedule/người gửi đặt); thiếu thì lấy hàng việc đang chạy."""
    tq = payload.get("task_queue") or task_queue or ""
    return {**payload, "task_queue": tq}


def handoff_info(gw, r, payload):
    """Thông tin chuyển việc kiểm trượt về Team phụ trách: nguyên nhân lấy từ Gateway (ghi chú kiểm chứng), không bịa.
    Team sửa xong gửi lại bằng idempotency_key mới; Gateway cho làm lại việc REVIEWED_FAIL (P9)."""
    t = {}
    try:
        t = gw.task(r["task_id"]) or {}
    except Exception:
        pass
    return {"task_id": r.get("task_id"), "owner_sbt": str(payload.get("owner_sbt")), "kind": payload.get("kind"),
            "task_queue": payload.get("task_queue") or CHUA_RO_HANG_VIEC, "idempotency_key": payload.get("idempotency_key"),
            "nguyen_nhan": "; ".join(x.get("note", "") for x in (t.get("reviews") or []) if x.get("note"))
                           or t.get("last_error") or "chưa có ghi chú kiểm chứng trong Gateway"}


def run_step(gw, payload, worker_id, executor, renew_every_s=None, exec_for=None):
    """Một bước, đúng một lần trên mọi tác nhân dùng chung kho Gateway.
    payload: kind, owner_sbt (ID Số hiện hữu), idempotency_key, params, seed.
    Kết quả kèm thoi_gian_ms (gửi → nhận → xong, đo thật bằng đồng hồ đơn điệu) để điều phối theo giây (P0 21/12 mục 4)."""
    t0 = time.perf_counter()
    r = _run_step(gw, payload, worker_id, executor, renew_every_s, exec_for, t0)
    r.setdefault("thoi_gian_ms", {})["tong"] = round((time.perf_counter() - t0) * 1000, 2)
    return r


def _run_step(gw, payload, worker_id, executor, renew_every_s, exec_for, t0):
    key = payload["idempotency_key"]
    if getattr(gw, "backend", "") == "http":
        # Qua HTTP, việc tác nhân nhận được do nhiệm vụ trong token quyết định: phải gửi kèm đúng mã nhiệm vụ đã cấp
        # quyền (87783, b4), nếu không worker không bao giờ nhận được việc nó vừa gửi.
        mk = payload.get("mission_key") or ""
        if not mk:
            raise RuntimeError("Thiếu mission_key (nhiệm vụ đã cấp quyền cho token tác nhân) khi gửi việc qua HTTP")
    else:
        mk = key   # trong tiến trình (kiểm thử): lọc nhận việc theo khoá
    body = {"mission_key": mk, "params": payload.get("params") or {}, "seed": payload.get("seed", 0)}
    for lan in range(4):   # OVERLAP: hai tác nhân gửi cùng việc cùng lúc; gửi lại thì thấy việc đã có (duplicate)
        try:
            sub = gw.submit(payload["kind"], str(payload["owner_sbt"]), body, idem_key=key)
            break
        except Exception as e:   # GatewayError (trong tiến trình) hoặc GatewayHttpError (409 qua HTTP)
            if type(e).__name__ not in ("GatewayError", "GatewayHttpError"):
                raise
            if str(e).startswith("ALREADY_DONE"):   # P9: việc cùng nội dung đã xong (idem_key khác) — không làm lại
                return {"status": "already_done", "task_id": None, "detail": str(e)[:200]}
            if not str(e).startswith("OVERLAP") or lan == 3:
                if str(e).startswith("OVERLAP"):
                    return {"status": "overlap_blocked", "task_id": None}
                raise
            time.sleep(0.05 * (lan + 1))
    if sub["duplicate"] and sub["status"] not in ("QUEUED", "LEASED"):   # LEASED: claim() tự thu hồi lease quá hạn
        return {"status": "duplicate_" + sub["status"].lower(), "task_id": sub["task_id"],
                "finished": sub["status"] in DONE_STATES}   # Temporal chạy lại bước đã xong: không làm lại, báo xong
    for _ in range(50):
        t = gw.claim(worker_id, {key})
        if t is None:
            st = gw.task(sub["task_id"])["status"] if hasattr(gw, "task") else "LEASED"
            return {"status": "duplicate_" + st.lower() if st != "LEASED" else "duplicate_blocked",
                    "finished": st in DONE_STATES,
                    "task_id": sub["task_id"]}
        nhan_ms = round((time.perf_counter() - t0) * 1000, 2)
        fn = executor if t["kind"] == payload["kind"] else (exec_for(t["kind"]) if exec_for else None)
        if fn is None:   # không tự làm hỏng việc của người khác: trả việc bằng fail có thử lại
            gw.fail(t["task_id"], worker_id, f"tác nhân không có module {t['kind']}", fence=t["fence"])
            continue
        r = _execute(gw, t, worker_id, fn, renew_every_s)
        if t["task_id"] == sub["task_id"]:
            r["thoi_gian_ms"] = {"gui_den_nhan": nhan_ms}
            return r
    return {"status": "duplicate_blocked", "task_id": sub["task_id"]}


def _execute(gw, t, worker_id, executor, renew_every_s):
    """Chạy một việc đã nhận: gia hạn theo nhịp, mất lease thì dừng (không nộp), xong thì nộp kèm fence."""
    p = t["payload"]
    stop, lost = threading.Event(), {}
    if renew_every_s and hasattr(gw, "renew"):
        def _beat():
            while not stop.wait(renew_every_s):
                try:
                    gw.renew(t["task_id"], worker_id, fence=t["fence"])
                except Exception as e:      # mất lease (hết hạn, fence cũ, không còn là chủ): dừng bước
                    lost["error"] = str(e)[:300]
                    stop.set()
                    return
        threading.Thread(target=_beat, daemon=True).start()
    try:
        res = executor(p.get("params") or {}, p.get("seed", 0))
    except Exception as e:
        stop.set()
        if lost:
            return {"status": "lease_lost", "task_id": t["task_id"], "detail": lost["error"]}
        return {"status": gw.fail(t["task_id"], worker_id, str(e)[:500], fence=t["fence"]), "task_id": t["task_id"]}
    stop.set()
    if lost:
        # Module đang chạy không ngắt giữa chừng được; dừng ở đây: không nộp kết quả, không gia hạn tiếp.
        return {"status": "lease_lost", "task_id": t["task_id"], "detail": lost["error"]}
    gw.complete(t["task_id"], worker_id, res, fence=t["fence"])
    return {"status": "REVIEW_REQUIRED", "task_id": t["task_id"]}


def executor_for(cfg, kind):
    """Việc thật = module có sẵn của Gateway 3.0 (cfpq.gw3.worker.KINDS); cần đủ thư viện của Backend."""
    _backend_path(cfg)
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "cfpq.gw3.worker", os.path.join(sys.modules["cfpq.gw3"].__path__[0], "worker.py")) if "cfpq.gw3" in sys.modules else None
    if spec is None:
        _import_backend(cfg)
        return executor_for(cfg, kind)
    mod = sys.modules.get("cfpq.gw3.worker")
    if mod is None:
        mod = importlib.util.module_from_spec(spec); sys.modules["cfpq.gw3.worker"] = mod
        try:
            spec.loader.exec_module(mod)
        except ImportError as e:
            del sys.modules["cfpq.gw3.worker"]
            raise RuntimeError(f"Máy này thiếu thư viện của Backend cho module thật ({e.name}); "
                               "dùng môi trường Python hiện hữu của Worker, không cài trùng") from e
    KINDS = mod.KINDS
    if kind not in KINDS:
        raise RuntimeError(f"Gateway 3.0 không có module {kind!r}")
    return KINDS[kind]
