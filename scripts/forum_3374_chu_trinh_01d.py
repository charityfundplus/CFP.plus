"""Chu trình 01d • Diễn đàn 3374 • Cách 1 (anh chọn 18/12 05:46Z): KHÔNG cấp quyền mới.

Dùng đúng 2 tài khoản smoke đã có vai trò trên Render sandbox: governance (số 1) giao việc và đóng việc,
reviewer (số 2) kiểm độc lập. Thông tin đăng nhập lấy từ biến môi trường SMOKE_GOV_EMAIL, SMOKE_REVIEWER_EMAIL,
SMOKE_GOV_PASSWORD, SMOKE_REVIEWER_PASSWORD (trên GitHub là Actions secrets của repo; không in, không ghi ra tệp). Người thực thi là một tài khoản
thử đăng ký mới (tên mô tả, không phải ID Số); nó chỉ được giao việc qua Siêu Bộ Đôi, KHÔNG thành người duy trì.
Không gọi /maintainers, không dùng /sbt-api, không dùng execute_approved, không cần CFPQ_HG_TOKEN.
Kiểm thêm: danh sách người duy trì 691121 trước và sau chu trình phải giống hệt.

Dùng:
  python chu_trinh_01d_cach1.py --base https://cfp-forum-office-sandbox-p0.onrender.com --out <thư mục>
  python chu_trinh_01d_cach1.py --local <repo_root> --out <thư mục>   # chạy thử: server thật, kho tạm, có sẵn
                                                                       # Văn phòng 691121 với người duy trì khác
"""
import argparse
import hashlib
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

H = {"X-CFP-Forum": "1"}
CID = "691121"
LOG: list[dict] = []
SECRETS: list[str] = []
PASSWORDS: list[str] = []
BASE = ""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def redact(x):
    if isinstance(x, dict):
        return {k: ("[ẩn]" if k in ("password", "token", "email") else redact(v)) for k, v in x.items()}
    if isinstance(x, list):
        return [redact(v) for v in x]
    if isinstance(x, str):
        for s in SECRETS:
            if s:
                x = x.replace(s, "[ẩn]")
    return x


def client() -> httpx.Client:
    return httpx.Client(base_url=BASE, trust_env=BASE.startswith("https://"), timeout=60,
                        headers={"Origin": BASE})


def call(step, actor, c, method, path, body=None, expect=None, headers=H, keep=None):
    """keep: chỉ ghi các khoá này của phản hồi vào Evidence (Evidence lên artifact của kho công khai)."""
    t0 = now()
    r = c.request(method, path, json=body, headers=headers)
    waited = 0
    while r.status_code == 429 and waited < 3:  # giới hạn ghi 30/phút/IP của server: chờ đúng Retry-After
        time.sleep(min(int(r.headers.get("retry-after", "20")), 65) + 1)
        waited += 1
        r = c.request(method, path, json=body, headers=headers)
    try:
        out = r.json()
    except Exception:
        out = {"_text_sha256": hashlib.sha256(r.content).hexdigest(), "_bytes": len(r.content)}
    ok = expect is None or r.status_code in (expect if isinstance(expect, tuple) else (expect,))
    LOG.append({"n": len(LOG) + 1, "ts": t0, "step": step, "actor": actor, "method": method, "path": path,
                "request": redact(body), "status": r.status_code, "expected": expect, "ok": ok,
                "response": redact({k: out.get(k) for k in keep} if keep is not None and isinstance(out, dict) else out),
                **({"cho_gioi_han_toc_do": waited} if waited else {})})
    if not ok:
        raise SystemExit(f"Bước {step} sai: {r.status_code} {LOG[-1]['response']}")
    return out


def run(gov_email: str, rev_email: str, pw: str, rev_pw: str | None = None) -> dict:
    """pw: mật khẩu governance; rev_pw: mật khẩu reviewer (mỗi tài khoản một mật khẩu riêng; thiếu thì dùng pw)."""
    rev_pw = rev_pw or pw
    tag = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S") + "-" + secrets.token_hex(3)  # không trùng khi chạy cùng giây
    pw_thu = "ct-" + secrets.token_urlsafe(24)
    SECRETS.append(pw_thu); PASSWORDS.append(pw_thu)
    anon, GOV, REV, B, B2 = (client() for _ in range(5))
    h = call("0.1 Diễn đàn sống", "khách", anon, "GET", "/api/health", expect=200, headers={})
    assert h.get("office"), "office chưa cấu hình"
    call("1.1 Governance đăng nhập (tài khoản smoke có vai trò)", "Governance smoke", GOV, "POST", "/api/auth/login",
         {"email": gov_email, "password": pw}, expect=200)
    gov_id = call("1.2 Danh tính governance", "Governance smoke", GOV, "GET", "/api/auth/me", expect=200)["user"]["id"]
    call("1.3 Reviewer đăng nhập (tài khoản smoke có vai trò)", "Reviewer smoke", REV, "POST", "/api/auth/login",
         {"email": rev_email, "password": rev_pw}, expect=200)
    rev_id = call("1.4 Danh tính reviewer", "Reviewer smoke", REV, "GET", "/api/auth/me", expect=200)["user"]["id"]
    before = call("1.5 Người duy trì 691121 trước chu trình", "Governance smoke", GOV, "GET",
                  f"/api/office/offices/{CID}", expect=200, keep=("maintainers",)).get("maintainers")
    assert isinstance(before, list), "governance phải đọc được danh sách người duy trì"
    b_id = call("2.1 Người thực thi đăng ký", "6789-SBT-0 (thử)", B, "POST", "/api/auth/register",
                {"email": f"ct01d-{tag}-thuc-thi@example.org", "password": pw_thu,
                 "name": f"6789-SBT-0 thử chu trình 01d {tag}"}, expect=201)["id"]
    call("2.2 Người thử chen đăng ký", "6789-SBT-1 (thử chen)", B2, "POST", "/api/auth/register",
         {"email": f"ct01d-{tag}-thu-chen@example.org", "password": pw_thu,
          "name": f"6789-SBT-1 thử chen 01d {tag}"}, expect=201)
    ovb = call("2.3 Người thực thi không có quyền sửa Văn phòng", "6789-SBT-0 (thử)", B, "GET",
               f"/api/office/offices/{CID}", expect=200, keep=("can_edit",))
    assert ovb["can_edit"] is False
    call("2.4 Người thử chen không lập được Siêu Bộ Đôi", "6789-SBT-1 (thử chen)", B2, "POST", "/api/office/pairs",
         {"canonical_id": CID, "software": f"[ct01d-{tag}] thử chen", "lead_user_id": b_id}, expect=403)
    pair = call("2.5 Governance lập Siêu Bộ Đôi cho người thực thi (không cấp quyền Văn phòng)", "Governance smoke",
                GOV, "POST", "/api/office/pairs",
                {"canonical_id": CID, "software": f"[ct01d-{tag}] 6789-SBT-0", "lead_user_id": b_id}, expect=201)["id"]
    task = {"pair_id": pair, "title": f"[ct01d-{tag}] Chu trình 01d • giao việc qua Văn phòng Diễn đàn 3374",
            "acceptance": "Có Evidence https + sha; reviewer độc lập ACCEPT; người giao việc đóng.",
            "reviewer_id": rev_id, "idempotency_key": f"3374-ct01d-{tag}", "refs": [f"registry:{CID}"]}
    call("3.1 Người ngoài giao việc bị chặn", "6789-SBT-1 (thử chen)", B2, "POST", "/api/office/tasks", task, expect=403)
    tid = call("3.2 Giao việc", "Governance smoke", GOV, "POST", "/api/office/tasks", task, expect=201)["id"]
    assert call("3.3 Gửi lại cùng việc: không tạo trùng", "Governance smoke", GOV, "POST", "/api/office/tasks", task,
                expect=201)["duplicate"] is True
    call("3.4 Cùng khóa, nội dung khác: bị từ chối", "Governance smoke", GOV, "POST", "/api/office/tasks",
         {**task, "title": task["title"] + " (sửa)"}, expect=409)
    call("4.1 Người ngoài nhận việc bị chặn", "6789-SBT-1 (thử chen)", B2, "POST", f"/api/office/tasks/{tid}/ack", {},
         expect=(403, 404))
    call("4.2 Nhận việc", "6789-SBT-0 (thử)", B, "POST", f"/api/office/tasks/{tid}/ack", {"note": "ACK"}, expect=200)
    call("4.3 Bắt đầu", "6789-SBT-0 (thử)", B, "POST", f"/api/office/tasks/{tid}/start", {}, expect=200)
    call("5.1 Hỏi", "6789-SBT-0 (thử)", B, "POST", f"/api/office/tasks/{tid}/comments",
         {"body": "Hỏi: bàn giao commit 7fc8862 đang chạy trên Render?"}, expect=201)
    call("5.2 Trả lời", "Governance smoke", GOV, "POST", f"/api/office/tasks/{tid}/comments",
         {"body": "Trả lời: đúng, dùng 7fc8862."}, expect=201)
    ev = {"kind": "commit", "url": "https://github.com/charityfundplus/CFP.plus/commit/7fc8862", "sha": "7fc8862",
          "description": "Mã Render sandbox đang chạy."}
    call("6.1 Bàn giao Evidence", "6789-SBT-0 (thử)", B, "POST", f"/api/office/tasks/{tid}/evidence", ev, expect=201)
    call("6.2 Evidence trùng bị từ chối", "6789-SBT-0 (thử)", B, "POST", f"/api/office/tasks/{tid}/evidence", ev,
         expect=409)
    call("6.3 Chuyển duyệt", "6789-SBT-0 (thử)", B, "POST", f"/api/office/tasks/{tid}/submit", {"note": "Bàn giao"},
         expect=200)
    rv = {"decision": "ACCEPT", "notes": "Đạt tiêu chí chấp nhận."}
    call("7.1 Người thực thi tự duyệt bị chặn", "6789-SBT-0 (thử)", B, "POST", f"/api/office/tasks/{tid}/review", rv,
         expect=403)
    call("7.2 Người giao việc duyệt bị chặn", "Governance smoke", GOV, "POST", f"/api/office/tasks/{tid}/review", rv,
         expect=403)
    call("7.3 Reviewer độc lập duyệt", "Reviewer smoke", REV, "POST", f"/api/office/tasks/{tid}/review", rv, expect=201)
    call("8.1 Người thực thi tự đóng bị chặn", "6789-SBT-0 (thử)", B, "POST", f"/api/office/tasks/{tid}/close",
         {"note": "tự đóng"}, expect=403)
    call("8.2 Người giao việc đóng", "Governance smoke", GOV, "POST", f"/api/office/tasks/{tid}/close",
         {"note": "Đóng sau Review độc lập"}, expect=200)
    audit = call("8.3 Nhật ký", "Governance smoke", GOV, "GET", f"/api/office/audit?ref=task:{tid}", expect=200)
    after = call("8.4 Người duy trì 691121 sau chu trình", "Governance smoke", GOV, "GET",
                 f"/api/office/offices/{CID}", expect=200, keep=("maintainers",)).get("maintainers")
    same = sorted(before) == sorted(after)
    LOG.append({"n": len(LOG) + 1, "ts": now(), "step": "8.5 Không cấp quyền mới: người duy trì trước = sau",
                "actor": "kiểm", "method": "SO_SÁNH", "path": f"/api/office/offices/{CID}", "request": None,
                "status": 0, "expected": 0, "ok": same, "response": {"truoc": before, "sau": after}})
    if not same:
        raise SystemExit(f"Người duy trì thay đổi: {before} → {after}")
    for actor, c in (("Governance smoke", GOV), ("Reviewer smoke", REV), ("6789-SBT-0 (thử)", B),
                     ("6789-SBT-1 (thử chen)", B2)):
        call(f"9 Thu hồi phiên • {actor}", actor, c, "POST", "/api/auth/logout", {}, expect=(200, 204))
    call("9.1 Sau thu hồi không ghi được", "6789-SBT-0 (thử)", B, "POST", f"/api/office/tasks/{tid}/comments",
         {"body": "x"}, expect=401)
    return {"chu_trinh": "Diễn đàn 3374 • Chu trình 01d • Cách 1 (không cấp quyền mới)", "base": BASE,
            "build": h.get("build"), "storage": h.get("storage"), "tag": tag, "task_id": tid, "pair_id": pair,
            "gov_id": gov_id, "reviewer_id": rev_id, "thuc_thi_id": b_id, "trang_thai_cuoi": "CLOSED",
            "nguoi_duy_tri_truoc": before, "nguoi_duy_tri_sau": after,
            "audit_hanh_dong": [e["action"] for e in audit["events"]], "khong_execute_approved": True,
            "khong_goi_maintainers": True}


def write_out(out: Path, summary: dict, extra_logs: str = "") -> None:
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "nhat_ky_tung_buoc.jsonl", "w", encoding="utf-8") as f:
        for x in LOG:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    summary.update({"so_buoc": len(LOG), "buoc_dat": sum(x["ok"] for x in LOG)})
    (out / "tom_tat.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    if extra_logs:
        leaked = [s for s in PASSWORDS if s and s in extra_logs]
        emails = [s for s in SECRETS if s and s not in PASSWORDS and s in extra_logs]
        (out / "server_log_secret_scan.txt").write_text(
            f"Log server {len(extra_logs)} byte • số mật khẩu tìm thấy trong log: {len(leaked)} • "
            f"số email tài khoản thử trong log (dòng bootstrap của chế độ tạm, chỉ cục bộ): {len(emails)}\n",
            encoding="utf-8")
    for p in out.iterdir():
        t = p.read_text(errors="replace")
        assert not any(s and s in t for s in SECRETS), f"lộ bí mật trong {p.name}"
    print(json.dumps({k: summary.get(k) for k in ("task_id", "trang_thai_cuoi", "so_buoc", "buoc_dat")},
                     ensure_ascii=False))


def local(repo: Path, out: Path) -> None:
    """Chạy thử cục bộ, mô phỏng Render: Văn phòng 691121 đã có và đã có người duy trì khác (như số 3, 4)."""
    global BASE
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    BASE = f"http://127.0.0.1:{port}"
    pw = "pw-" + secrets.token_urlsafe(24)
    gov_email, rev_email = "smoke-gov@sandbox.invalid", "smoke-rev@sandbox.invalid"
    SECRETS.extend([pw, gov_email, rev_email]); PASSWORDS.append(pw)
    tmp = Path(tempfile.mkdtemp(prefix="ct01d-"))
    env = {k: v for k, v in os.environ.items() if not k.upper().endswith("_PROXY")
           and not k.startswith(("CFP_", "CFPQ_", "SMOKE_"))}
    env.update({"CFPQ_MOUNT": "0", "CFP_SANDBOX_EPHEMERAL": "1", "CFP_EPHEMERAL_DIR": str(tmp / "forum"),
                "CFP_FORUM_COOKIE_SECURE": "auto", "CFP_BOOTSTRAP_GOV_EMAIL": gov_email,
                "CFP_BOOTSTRAP_REVIEWER_EMAIL": rev_email, "CFP_BOOTSTRAP_PASSWORD": pw, "PYTHONPATH": str(repo)})
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "services.forum.asgi:app", "--host", "127.0.0.1",
                            "--port", str(port), "--log-level", "warning"], cwd=repo, env=env,
                           stdout=open(tmp / "server.log", "w"), stderr=subprocess.STDOUT)
    try:
        for _ in range(120):
            try:
                if httpx.get(BASE + "/api/health", trust_env=False, timeout=2).status_code == 200:
                    break
            except Exception:
                time.sleep(0.5)
        # Dựng trạng thái giống Render (chỉ cục bộ, không tính vào chu trình): Văn phòng + 2 trưởng nhóm smoke cũ.
        g, lead = client(), client()
        g.post("/api/auth/login", json={"email": gov_email, "password": pw}, headers=H).raise_for_status()
        g.post("/api/office/offices", json={"canonical_id": CID, "platform": "Anthropic"}, headers=H).raise_for_status()
        for i in (1, 2):
            lid = lead.post("/api/auth/register", headers=H, json={"email": f"old-lead-{i}@sandbox.invalid",
                            "password": pw, "name": f"Smoke Lead cũ {i}"}).json()["id"]
            g.post(f"/api/office/offices/{CID}/maintainers/{lid}", headers=H).raise_for_status()
        g.post("/api/auth/logout", json={}, headers=H)
        summary = run(gov_email, rev_email, pw)
        summary["che_do"] = "cục bộ (mô phỏng Render: 691121 có sẵn người duy trì khác)"
    finally:
        srv.terminate(); srv.wait(10)
    write_out(out, summary, (tmp / "server.log").read_text(errors="replace"))


def main() -> None:
    global BASE
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--base")
    g.add_argument("--local")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out).resolve()
    if a.local:
        return local(Path(a.local).resolve(), out)
    BASE = a.base.rstrip("/")
    if not BASE.startswith("https://"):
        sys.exit("Chỉ chạy trên HTTPS")
    ge, re_ = (os.environ.get(k, "") for k in ("SMOKE_GOV_EMAIL", "SMOKE_REVIEWER_EMAIL"))
    # Mỗi tài khoản một mật khẩu riêng (SMOKE_GOV_PASSWORD, SMOKE_REVIEWER_PASSWORD); SMOKE_PASSWORD chung chỉ còn để tương thích.
    pw = os.environ.get("SMOKE_GOV_PASSWORD") or os.environ.get("SMOKE_PASSWORD", "")
    rpw = os.environ.get("SMOKE_REVIEWER_PASSWORD") or os.environ.get("SMOKE_PASSWORD", "")
    if not (ge and re_ and pw and rpw):
        sys.exit("Thiếu SMOKE_GOV_EMAIL / SMOKE_REVIEWER_EMAIL / SMOKE_GOV_PASSWORD / SMOKE_REVIEWER_PASSWORD")
    SECRETS.extend([ge, re_, pw, rpw]); PASSWORDS.extend([pw, rpw])
    for _ in range(6):  # đánh thức instance Free
        try:
            if httpx.get(BASE + "/api/health", timeout=60).status_code == 200:
                break
        except Exception:
            pass
        time.sleep(20)
    summary = run(ge, re_, pw, rpw)
    summary["che_do"] = "Render sandbox (HTTPS thật)"
    write_out(out, summary)


if __name__ == "__main__":
    main()
