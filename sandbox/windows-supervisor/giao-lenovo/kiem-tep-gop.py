#!/usr/bin/env python3
"""Tách tệp văn bản gộp Evidence Lenovo (v0.4.2, kiểm chặt từ v0.4.2.1) và đối chiếu SHA256 từng phần.
Dùng: python3 kiem-tep-gop.py evidence-lenovo-<giờ>.txt [thư-mục-ghi-ra]
Mỗi phần: dòng '===== BẮT ĐẦU <tên> • sha256 <hex> • bom=0|1 • bytes=N • ma=utf8|base64 =====',
rồi đúng N byte nội dung, rồi '\\n===== KẾT THÚC <tên> ====='."""
import sys, re, hashlib, base64, os
data = open(sys.argv[1], 'rb').read()
out = sys.argv[2] if len(sys.argv) > 2 else None
hdr = re.compile(rb'^===== \S+ \S+ (.+?) \xe2\x80\xa2 sha256 ([0-9a-f]{64}) \xe2\x80\xa2 bom=([01]) \xe2\x80\xa2 bytes=(\d+) \xe2\x80\xa2 ma=(utf8|base64) =====\n', re.M)
pos, ok, n, sums, got = 0, True, 0, {}, {}
while True:
    m = hdr.search(data, pos)
    if not m: break
    name = m.group(1).decode(); want = m.group(2).decode(); bom = m.group(3) == b'1'; size = int(m.group(4)); enc = m.group(5).decode()
    body = data[m.end():m.end() + size]
    end_re = re.compile(rb'\n===== \S+ \S+ ' + re.escape(m.group(1)) + rb' =====\n')
    if not end_re.match(data, m.end() + size): print(f"SAI KHUÔN  {name}"); ok = False
    raw = base64.b64decode(body) if enc == 'base64' else (b'\xef\xbb\xbf' if bom else b'') + body
    h = hashlib.sha256(raw).hexdigest(); got[name] = h; n += 1
    good = h == want; ok &= good
    print(f"{'KHỚP ' if good else 'LỆCH '} {h}  {name}")
    if name == 'SHA256SUMS':
        for line in raw.decode().splitlines():
            if line.strip(): hh, nm = line.split('  ', 1); sums[nm] = hh
    if out:
        safe = os.path.basename(name)
        if safe != name or safe in ('', '.', '..'): print(f"BỎ GHI (tên lạ)  {name}"); ok = False
        else: os.makedirs(out, exist_ok=True); open(os.path.join(out, safe), 'wb').write(raw)
    pos = m.end() + size
# v0.4.2.1 (87783 ghi chú m3): bắt buộc có phần SHA256SUMS; mọi phần khác phải có dòng trong SHA256SUMS và ngược lại.
if 'SHA256SUMS' not in got: print("THIẾU phần SHA256SUMS"); ok = False
for nm, hh in sums.items():
    if got.get(nm) != hh: print(f"LỆCH SHA256SUMS  {nm}"); ok = False
for nm in got:
    if nm != 'SHA256SUMS' and nm not in sums: print(f"KHÔNG CÓ TRONG SHA256SUMS  {nm}"); ok = False
print(f"{n} phần, {len(sums)} dòng SHA256SUMS: " + ("TẤT CẢ KHỚP" if ok and n else "CÓ LỆCH"))
sys.exit(0 if ok and n else 1)
