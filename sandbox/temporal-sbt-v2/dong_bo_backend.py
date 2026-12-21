"""Kiểm Backend chung giữa Lenovo Local và Cloud (Render Sandbox) có cùng mã hay không. Chỉ đọc, không sửa tệp.
So từng tệp trong sandbox/6789-quant-lab trên máy này với SHA256SUMS của commit đang chạy trên Render (165ebb7 lúc
21/12 00:33Z) hoặc với một tệp SHA256SUMS có sẵn. Mạng chỉ tới raw.githubusercontent.com của kho charityfundplus/CFP.plus.
Dùng: python3 dong_bo_backend.py <commit-hex | tệp SHA256SUMS> [đường dẫn Backend]"""
import hashlib, json, os, re, sys, urllib.request

KHO = "https://raw.githubusercontent.com/charityfundplus/CFP.plus/{commit}/sandbox/6789-quant-lab/SHA256SUMS"
HEX = re.compile(r"^[0-9a-f]{7,40}$")


def doc_sums(text):
    out = {}
    for dong in text.splitlines():
        dong = dong.strip()
        if not dong:
            continue
        h, _, ten = dong.partition("  ")
        ten = ten.strip().removeprefix("./")
        if not re.fullmatch(r"[0-9a-f]{64}", h) or not ten or ten.startswith("/") or ".." in ten.split("/"):
            raise ValueError("SHA256SUMS sai dạng")
        out[ten] = h
    if not out:
        raise ValueError("SHA256SUMS rỗng")
    return out


def lay_chuan(nguon, opener=urllib.request.urlopen):
    if os.path.isfile(nguon):
        return doc_sums(open(nguon, encoding="utf-8").read()), f"tep:{os.path.basename(nguon)}"
    if not HEX.match(nguon):
        raise ValueError("Nguồn phải là commit hex (7-40 ký tự) hoặc tệp SHA256SUMS")
    with opener(KHO.format(commit=nguon), timeout=30) as r:
        return doc_sums(r.read(2_000_000).decode("utf-8")), f"commit:{nguon}"


def so(chuan, goc):
    khop, lech, thieu = [], [], []
    for ten, h in sorted(chuan.items()):
        p = os.path.join(goc, ten)
        if not os.path.isfile(p):
            thieu.append(ten); continue
        with open(p, "rb") as f:
            (khop if hashlib.sha256(f.read()).hexdigest() == h else lech).append(ten)
    van_tay = hashlib.sha256("".join(f"{h}  {t}\n" for t, h in sorted(chuan.items())).encode()).hexdigest()
    return {"so_tep_chuan": len(chuan), "khop": len(khop), "lech": lech, "thieu": thieu,
            "dong_bo": not lech and not thieu, "van_tay_chuan": van_tay[:16]}


def main(argv):
    if not argv:
        print(__doc__); return 2
    goc = argv[1] if len(argv) > 1 else os.environ.get("CFP_BACKEND_PATH", "")
    if not goc or not os.path.isdir(goc):
        print(json.dumps({"loi": "Không thấy thư mục Backend (đặt CFP_BACKEND_PATH hoặc truyền đường dẫn)"},
                         ensure_ascii=False)); return 2
    chuan, nguon = lay_chuan(argv[0])
    r = {"nguon_chuan": nguon, "may": os.environ.get("SITE", "local"), **so(chuan, goc)}
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0 if r["dong_bo"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
