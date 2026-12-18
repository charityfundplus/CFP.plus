"""Chu trình 01 • Diễn đàn 3374 • một vòng giao việc hoàn chỉnh giữa các tác nhân SI AI thử nội bộ qua Gateway 3.0.

Chạy trên đúng mã của nhánh Render (ASGI services.forum.asgi với CFPQ_MOUNT=1), qua HTTP thật trên 127.0.0.1.
Token operator và token HG sinh ngẫu nhiên cho lần chạy này, chỉ nằm trong bộ nhớ và biến môi trường của tiến trình
con; không ghi ra tệp, không vào nhật ký. Token tác nhân bị che trong nhật ký và bị thu hồi cuối chu trình.

Dùng: python chu_trinh_01.py <repo_root> <out_dir>
"""
import hashlib
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
OUT.mkdir(parents=True, exist_ok=True)

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
LOG: list[dict] = []
SECRETS: list[str] = []
HG_REF = "HG-505-20261218T0455Z-3374-chu-trinh-01"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def redact(x):
    if isinstance(x, dict):
        return {k: ("[ẩn: token chỉ hiện một lần]" if k == "token" else redact(v)) for k, v in x.items()}
    if isinstance(x, list):
        return [redact(v) for v in x]
    if isinstance(x, str):
        for s in SECRETS:
            x = x.replace(s, "[ẩn]")
    return x


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


PORT = free_port()
BASE = f"http://127.0.0.1:{PORT}"


def call(step: str, actor: str, method: str, path: str, body=None, headers=None, expect=None) -> tuple[int, object]:
    h = {"Content-Type": "application/json", **(headers or {})}
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=h)
    t0 = now()
    try:
        with OPENER.open(req, timeout=60) as r:
            code, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        code, raw = e.code, e.read()
    try:
        out = json.loads(raw)
    except Exception:
        out = {"_text_sha256": hashlib.sha256(raw).hexdigest(), "_bytes": len(raw)}
    ok = (expect is None) or (code in (expect if isinstance(expect, tuple) else (expect,)))
    LOG.append({"n": len(LOG) + 1, "ts": t0, "step": step, "actor": actor, "method": method, "path": path,
                "request": redact(body), "status": code, "expected": expect, "ok": ok, "response": redact(out)})
    if not ok:
        raise SystemExit(f"Bước {step} sai: {code} {redact(out)}")
    return code, out


def main() -> None:
    op_tok = "op-" + secrets.token_urlsafe(32)
    hg_tok = "hg-" + secrets.token_urlsafe(32)
    SECRETS.extend([op_tok, hg_tok])
    tmp = Path(tempfile.mkdtemp(prefix="chu-trinh-01-"))
    env = {k: v for k, v in os.environ.items() if not k.upper().endswith("_PROXY")}
    env.update({
        "CFPQ_MOUNT": "1", "CFPQ_API_TOKEN": op_tok, "CFPQ_HG_TOKEN": hg_tok,
        "CFPQ_SBT_DB": f"sqlite:///{tmp / 'sbt.db'}", "CFPQ_GW3_DB": str(tmp / "gw3.db"),
        "CFPQ_REPO_ROOT": str(REPO), "CFP_SANDBOX_EPHEMERAL": "1", "CFP_EPHEMERAL_DIR": str(tmp / "forum"),
        "PYTHONPATH": str(REPO),
    })
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "services.forum.asgi:app", "--host", "127.0.0.1",
                            "--port", str(PORT), "--log-level", "warning"], cwd=REPO, env=env,
                           stdout=open(tmp / "uvicorn.log", "w"), stderr=subprocess.STDOUT)
    try:
        for _ in range(120):
            try:
                with OPENER.open(BASE + "/sbt-api/health", timeout=2):
                    break
            except Exception:
                time.sleep(0.5)
        run(op_tok, hg_tok)
    finally:
        srv.terminate()
        srv.wait(10)
    export_audit(tmp)
    log_text = (tmp / "uvicorn.log").read_text(errors="replace")
    leaked = [s for s in SECRETS if s in log_text]
    (OUT / "uvicorn_log_secret_scan.txt").write_text(
        f"Log uvicorn {len(log_text)} byte • số token tìm thấy trong log: {len(leaked)}\n", encoding="utf-8")


def export_audit(tmp: Path) -> None:
    """Xuất nguyên chuỗi audit của Gateway 3.0 và Siêu Bộ Tam (không xuất bảng credential: chỉ có băm token)."""
    import sqlite3
    out = {}
    for db, tables in (("gw3.db", ("audit",)), ("sbt.db", ("sbt_audit", "sbt_audit_head"))):
        c = sqlite3.connect(tmp / db)
        c.row_factory = sqlite3.Row
        for t in tables:
            out[f"{db}:{t}"] = [dict(r) for r in c.execute(f"SELECT * FROM {t} ORDER BY rowid")]
        c.close()
    txt = json.dumps(redact(out), ensure_ascii=False, indent=2) + "\n"
    assert not any(s in txt for s in SECRETS)
    (OUT / "chuoi_audit.json").write_text(txt, encoding="utf-8")


def run(op_tok: str, hg_tok: str) -> None:
    OP = {"Authorization": f"Bearer {op_tok}"}
    HG = {"X-HG-Token": hg_tok}
    S = "368"                       # Siêu Bộ Tam mẫu Sandbox đã được HG đồng ý (17/12), không phải ID mới
    leads = {"6789": "Lead SLT", "6788": "Lead STT", "6776": "Lead SPM"}
    support = {b: [{"agent": f"{b}-SBT-{k}", "role": "hỗ trợ"} for k in range(2)] for b in leads}
    call("0.1 Kiểm Gateway sống", "operator", "GET", "/sbt-api/health", expect=200)
    call("0.2 Khóa khi không token", "khách", "GET", "/sbt-api/gw3/status", expect=401)
    call("0.3 Dựng Siêu Bộ Tam 368 (Sandbox)", "operator", "POST", "/sbt-api/sbt", {"id": S, "leads": leads},
         {**OP, "X-CFP-Branch": "6789"}, expect=201)
    call("0.4 Đặt Team hỗ trợ 3 nhánh", "operator", "PUT", f"/sbt-api/sbt/{S}/team", {"support": support},
         {**OP, "X-CFP-Branch": "6788"}, expect=200)
    V = "87783"                     # Team kiểm chứng độc lập (ID có sẵn trong danh mục), chỉ dựng trong SQLite tạm
    call("0.5 Dựng Team kiểm chứng 87783 (Sandbox, SQLite tạm)", "operator", "POST", "/sbt-api/sbt",
         {"id": V, "leads": {"6789": "Kiểm chứng 87783 SLT", "6788": "Kiểm chứng 87783 STT",
                             "6776": "Kiểm chứng 87783 SPM"}}, {**OP, "X-CFP-Branch": "6789"}, expect=201)

    creds: dict[str, dict] = {}

    def issue(name: str, branch: str, sbt: str = S) -> dict:
        _, t = call(f"1 Cấp token riêng cho {name}", "operator", "POST", "/sbt-api/auth/agents",
                    {"agent": name, "sbt_id": sbt, "branch": branch}, OP, expect=201)
        SECRETS.append(t["token"])
        creds[name] = {"credential_id": t["credential_id"], "h": {"Authorization": f"Bearer {t['token']}"},
                       "branch": branch, "sbt": sbt}
        return creds[name]["h"]

    A = issue("Lead SLT", "6789")                 # bên giao việc
    B = issue("6789-SBT-0", "6789")               # bên nhận việc
    B2 = issue("6789-SBT-1", "6789")              # bên thử nhận trùng
    RV = "Kiểm chứng 87783 STT"
    C = issue(RV, "6788", V)                      # bên kiểm chứng (Siêu Bộ Tam khác)

    # Tạo nhiệm vụ chỉ qua cổng HG (THIET-KE điểm 1, cách A của 87783): token người dẫn dắt bị 403.
    title = {"title": "Diễn đàn 3374 • Chu trình 01 • giao nhận thử"}
    call("2 A tự tạo nhiệm vụ bằng token tác nhân (bị từ chối)", "Lead SLT", "POST", f"/sbt-api/sbt/{S}/missions",
         title, A, expect=403)
    _, gw = call("2a Cổng HG cấp write_noncanonical tạm cho A", "Human Governance (cổng thử)", "POST",
                 "/sbt-api/auth/hg-grants", {"credential_id": creds["Lead SLT"]["credential_id"],
                                             "scope": "write_noncanonical", "hg_ref": HG_REF}, HG, expect=200)
    _, m = call("2b A tạo nhiệm vụ qua cổng HG", "Lead SLT", "POST", f"/sbt-api/sbt/{S}/missions", title, A,
                expect=201)
    call("2c Thu hồi ngay write_noncanonical của A", "Human Governance (cổng thử)", "POST",
         f"/sbt-api/auth/hg-grants/{gw['grant_id']}/revoke", None, HG, expect=200)
    call("2d A không còn tạo được nhiệm vụ", "Lead SLT", "POST", f"/sbt-api/sbt/{S}/missions", title, A, expect=403)
    mk = m["mission_key"]
    call("2e Chưa có quyền HG thì không nhận được việc", "6789-SBT-0", "POST", "/sbt-api/gw3/workers",
         {"worker_id": "6789-SBT-0", "sbt_id": S, "branch": "6789", "capabilities": ["selftest"]}, B, expect=403)
    grants = {}
    for name, role in (("6789-SBT-0", "executor"), ("6789-SBT-1", "executor"), (RV, "reviewer")):
        _, g = call(f"3 Cổng HG cấp {role} cho {name} (1 nhiệm vụ, 1 giờ)", "Human Governance (cổng thử)", "POST",
                    "/sbt-api/auth/hg-grants", {"credential_id": creds[name]["credential_id"],
                                                "scope": "execute_approved", "hg_ref": HG_REF, "role": role,
                                                "mission_key": mk, "ttl_s": 3600}, HG, expect=200)
        grants[name] = g["grant_id"]
    for name, h in (("6789-SBT-0", B), ("6789-SBT-1", B2), (RV, C)):
        call(f"4 {name} đăng ký worker", name, "POST", "/sbt-api/gw3/workers",
             {"worker_id": name, "sbt_id": creds[name]["sbt"], "branch": creds[name]["branch"], "capabilities": ["selftest"]},
             h, expect=200)

    idem = "3374-chu-trinh-01-viec-1"
    _, t = call("5 A giao việc", "Lead SLT", "POST", f"/sbt-api/sbt/{S}/gw3/tasks",
                {"kind": "selftest", "seed": 3374, "mission_key": mk, "idem_key": idem}, A, expect=200)
    tid = t["task_id"]
    _, t2 = call("5b A gửi lại cùng idem_key (chống giao trùng)", "Lead SLT", "POST", f"/sbt-api/sbt/{S}/gw3/tasks",
                 {"kind": "selftest", "seed": 3374, "mission_key": mk, "idem_key": idem}, A, expect=200)
    assert t2["task_id"] == tid, "giao trùng tạo việc mới"

    call("6a B2 thử nhận việc bằng tên B (token không khớp)", "6789-SBT-1", "POST",
         "/sbt-api/gw3/workers/6789-SBT-0/claim", None, B2, expect=403)
    _, cl = call("6 B nhận việc (lease)", "6789-SBT-0", "POST", "/sbt-api/gw3/workers/6789-SBT-0/claim", None, B,
                 expect=200)
    assert cl.get("task_id") == tid, cl
    fence = cl["fence"]
    _, dup = call("7 B2 nhận trùng khi lease của B còn hiệu lực", "6789-SBT-1", "POST",
                  "/sbt-api/gw3/workers/6789-SBT-1/claim", None, B2, expect=200)
    assert dup == {"idle": True}, dup

    _, q = call("8a B hỏi hỗ trợ trên Văn Phòng (Link Con 9)", "6789-SBT-0", "POST", f"/sbt-api/sbt/{S}/office/9",
                {"title": "Hỏi: tham số chuẩn cho việc selftest", "body": f"Việc {tid}: giữ nguyên tham số mặc định "
                 "hay thêm params? Em đang giữ lease.", "ref": tid, "mission_key": mk}, B, expect=201)
    _, a = call("8b A trả lời trên Văn Phòng (Link Con 9)", "Lead SLT", "POST", f"/sbt-api/sbt/{S}/office/9",
                {"title": "Trả lời: giữ tham số mặc định", "body": f"Việc {tid}: giữ mặc định, seed 3374. "
                 f"Trả lời mục {q['id'] if 'id' in q else q.get('pk')}.", "ref": tid, "mission_key": mk}, A, expect=201)

    sys.path.insert(0, str(REPO / "sandbox" / "6789-quant-lab"))
    from cfpq.gw3.worker import KINDS                         # B thực hiện việc bằng đúng module của Gateway
    result = KINDS["selftest"](cl["payload"].get("params") or {}, cl["payload"]["seed"])

    call("9a B2 nộp kết quả cho việc B đang giữ (fence giả)", "6789-SBT-1", "POST", f"/sbt-api/gw3/tasks/{tid}/result",
         {"worker_id": "6789-SBT-1", "fence": fence, "result": {"x": 1}}, B2, expect=409)
    call("9b B nộp thiếu fence", "6789-SBT-0", "POST", f"/sbt-api/gw3/tasks/{tid}/result",
         {"worker_id": "6789-SBT-0", "result": result}, B, expect=422)
    _, done = call("9 B bàn giao kết quả (đúng fence)", "6789-SBT-0", "POST", f"/sbt-api/gw3/tasks/{tid}/result",
                   {"worker_id": "6789-SBT-0", "fence": fence, "result": result}, B, expect=200)
    _, ho = call("9c B ghi bàn giao trên Văn Phòng (Link Con 8)", "6789-SBT-0", "POST", f"/sbt-api/sbt/{S}/office/8",
                 {"title": "Bàn giao: kết quả việc selftest", "body": f"Việc {tid} đã nộp, chờ kiểm chứng độc lập.",
                  "ref": tid, "mission_key": mk}, B, expect=201)

    call("10a B tự kiểm chính việc mình (phải bị chặn)", "6789-SBT-0", "POST", f"/sbt-api/gw3/tasks/{tid}/review",
         {"reviewer_worker": "6789-SBT-0", "verdict": "PASS"}, B, expect=403)
    call("10b A kiểm khi không có vai trò reviewer (phải bị chặn)", "Lead SLT", "POST",
         f"/sbt-api/gw3/tasks/{tid}/review", {"reviewer_worker": "Lead SLT", "verdict": "PASS"}, A, expect=403)
    _, rv = call("10 C kiểm chứng độc lập", RV, "POST", f"/sbt-api/gw3/tasks/{tid}/review",
                 {"reviewer_worker": RV, "verdict": "PASS", "note": "Kết quả khớp module selftest"},
                 C, expect=200)
    ho_pk = ho.get("pk", ho.get("id"))
    call("10c C kiểm mục bàn giao trên Văn Phòng (vào Link Con 7)", RV, "POST",
         f"/sbt-api/sbt/{S}/office/entries/{ho_pk}/review", {"verdict": "PASS", "note": "Bàn giao khớp việc " + tid},
         C, expect=201)

    _, task = call("11 Đọc việc đầy đủ", "operator", "GET", f"/sbt-api/gw3/tasks/{tid}", None, OP, expect=200)
    _, hand = call("11b Báo cáo bàn giao", "operator", "GET", f"/sbt-api/sbt/{S}/handoff", None, OP, expect=200)
    _, rep = call("11c Báo cáo tự động", "operator", "GET", f"/sbt-api/sbt/{S}/report", None, OP, expect=200)
    _, st = call("11d Trạng thái Gateway + kiểm chuỗi audit", "operator", "GET", "/sbt-api/gw3/status", None, OP,
                 expect=200)
    _, sa = call("11e Kiểm chuỗi audit Siêu Bộ Tam", "operator", "GET", "/sbt-api/sbt/audit/verify", None, OP,
                 expect=200)
    _, off = call("11f Đọc Link Con 9 (trao đổi)", "operator", "GET", f"/sbt-api/sbt/{S}/office/9", None, OP,
                  expect=200)

    for name in ("6789-SBT-0", "6789-SBT-1", RV):
        call(f"12a Thu hồi quyền HG của {name}", "Human Governance (cổng thử)", "POST",
             f"/sbt-api/auth/hg-grants/{grants[name]}/revoke", None, HG, expect=200)
    for name in creds:
        call(f"12b Thu hồi token {name}", "operator", "POST",
             f"/sbt-api/auth/agents/{creds[name]['credential_id']}/revoke", None, OP, expect=200)
    call("12c Token B sau thu hồi", "6789-SBT-0", "GET", f"/sbt-api/gw3/tasks/{tid}", None, B, expect=401)
    call("12d Token A sau thu hồi", "Lead SLT", "POST", f"/sbt-api/sbt/{S}/gw3/tasks",
         {"kind": "selftest", "seed": 1, "mission_key": mk}, A, expect=401)

    summary = {
        "chu_trinh": "Diễn đàn 3374 • Chu trình 01", "commit_ma_chay": os.environ.get("CT_COMMIT", ""),
        "che_do": "HTTP thật 127.0.0.1, ASGI services.forum.asgi (CFPQ_MOUNT=1), SQLite tạm, token sinh cho lần chạy",
        "sbt": S, "mission_key": mk, "task_id": tid, "fence": fence,
        "tac_nhan": {"giao_viec": "Lead SLT (6789)", "nhan_viec": "6789-SBT-0 (6789)",
                     "thu_nhan_trung": "6789-SBT-1 (6789)", "kiem_chung": "Kiểm chứng 87783 STT (6788, Siêu Bộ Tam 87783)"},
        "trang_thai_cuoi": task.get("status"), "review": rv, "result_sha256": hand["items"][0]["result_sha256"]
        if hand.get("items") else None, "handoff_sha256": hand.get("handoff_sha256"),
        "gateway_audit": st.get("audit"), "sbt_audit": sa, "report_by_stage": rep.get("by_stage"),
        "office_trao_doi": [{k: e.get(k) for k in ("author", "title", "ref", "ts")} for e in off.get("entries", [])],
        "so_buoc": len(LOG), "buoc_dat": sum(1 for x in LOG if x["ok"]),
        "khong_tu_ack": True, "ghi_chu": "Tác nhân thử nội bộ, tên mô tả, không phải ID Số mới. Token đã thu hồi.",
    }
    (OUT / "nhat_ky_tung_buoc.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in LOG) + "\n",
                                                encoding="utf-8")
    (OUT / "tom_tat.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "viec_day_du.json").write_text(json.dumps(redact(task), ensure_ascii=False, indent=2) + "\n",
                                          encoding="utf-8")
    (OUT / "ban_giao_368.json").write_text(json.dumps(redact(hand), ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")
    for p in OUT.iterdir():
        txt = p.read_text(encoding="utf-8", errors="replace")
        assert not any(s in txt for s in SECRETS), f"lộ token trong {p.name}"
    print(json.dumps({"task_id": tid, "status": task.get("status"), "steps": len(LOG)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
