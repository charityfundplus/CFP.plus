"""Chạy thử chuyển 158 Website tĩnh sang Mẫu Gốc HUB 69 — CHỈ ĐỌC, không sửa trang gốc.

Mỗi trang <ID>/index.html → cấu hình JSON (tiêu đề, nội dung <main>/<body>, liên kết) → dựng lại bằng
khung HUB 69 chung (header + nav của /69, styles.css) → so khớp văn bản và liên kết với bản gốc.

Cách chạy (từ gốc kho):  python sandbox/artifacts-claude/chuyen-doi-158/chuyen_doi.py --out /tmp/out
Kết quả: /tmp/out/<ID>/config.json, /tmp/out/<ID>/index.html, /tmp/out/BAO-CAO.json
"""
from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path

NAV = ('<header class="site-header"><a class="brand" href="/">CFP+</a><nav aria-label="Điều hướng HUB 69">'
       '<a href="/69/">HUB 69</a><a href="/000/">Giới Thiệu</a><a href="/0123456789/">10 Chương</a>'
       '<a href="/6/">AI 🤖</a><a href="/28882/">CTTTC</a><a href="/267/">CMP Review</a></nav></header>')
SKIP = {"script", "style", "noscript", "template"}


class Extract(HTMLParser):
    """Lấy tiêu đề, văn bản hiển thị, liên kết và đoạn HTML nội dung (trong <main>, nếu không có thì <body>)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title, self.text, self.links = "", [], []
        self._stack: list[str] = []
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        self._stack.append(tag)
        if tag == "title":
            self._in_title = True
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        while self._stack and self._stack.pop() != tag:
            pass

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not any(t in SKIP for t in self._stack):
            if data.strip():
                self.text.append(data.strip())


def norm(words: list[str]) -> list[str]:
    return re.sub(r"\s+", " ", " ".join(words)).strip().split(" ")


NAV_LINKS = set(re.findall(r'href="([^"]+)"', NAV))


def body_fragment(src: str) -> str:
    """Giữ nguyên toàn bộ <body>. Chỉ bỏ header/nav cũ khi mọi liên kết của nó đã có trong thanh điều hướng
    HUB 69 mới (so cả dạng có và không có dấu / cuối); nếu không, giữ lại để không mất đường dẫn."""
    m = re.search(r"<body\b[^>]*>(.*)</body>", src, re.S | re.I)
    frag = m.group(1) if m else src
    canon = {h.rstrip("/") for h in NAV_LINKS}
    for tag in ("header", "nav"):
        mm = re.search(rf"<{tag}\b.*?</{tag}>", frag, re.S | re.I)
        if mm and {h.rstrip("/") for h in re.findall(r'href="([^"]+)"', mm.group(0))} <= canon:
            frag = frag[:mm.start()] + frag[mm.end():]
    return frag


def head_styles(src: str) -> str:
    """Giữ <style> riêng của trang trong giai đoạn chuyển tiếp, để không mất hiển thị."""
    return "\n".join(re.findall(r"<style\b.*?</style>", src, re.S | re.I))


def render(cfg: dict) -> str:
    return ("<!DOCTYPE html>\n<html lang=\"vi\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            f"<title>{html.escape(cfg['title'])}</title>\n<link rel=\"stylesheet\" href=\"/styles.css\">\n"
            f"{cfg['legacy_styles']}\n</head>\n<body>\n{NAV}\n{cfg['content_html']}\n</body>\n</html>\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    repo, out = Path(a.repo).resolve(), Path(a.out)
    files = subprocess.run(["git", "-C", str(repo), "ls-files", "*index.html"], capture_output=True, text=True,
                           check=True).stdout.split()
    # Chỉ các trang Website theo ID ở gốc kho (bỏ services/, sandbox/, review/ …)
    pages = [f for f in files if f.count("/") == 1 and f != "index.html"] + (["index.html"] if "index.html" in files else [])
    report = []
    for f in sorted(pages):
        pid = f.split("/")[0] if "/" in f else "/"
        src = (repo / f).read_text(encoding="utf-8", errors="replace")
        e = Extract(); e.feed(src)
        cfg = {"id": pid, "source": f, "title": e.title.strip() or f"CFP+ • {pid}",
               "content_html": body_fragment(src), "legacy_styles": head_styles(src)}
        new = render(cfg)
        n = Extract(); n.feed(new)
        old_w, new_w = norm(e.text), norm(n.text)
        lost_words = sum(1 for w in set(old_w) if w and w not in set(new_w))
        lost_links = sorted({h for h in e.links if h.rstrip("/") not in {x.rstrip("/") for x in n.links}})
        d = out / pid.strip("/") if pid != "/" else out / "_root"
        d.mkdir(parents=True, exist_ok=True)
        (d / "config.json").write_text(json.dumps({k: v for k, v in cfg.items() if k != "content_html"} |
                                                  {"content_chars": len(cfg["content_html"])}, ensure_ascii=False, indent=1))
        (d / "index.html").write_text(new, encoding="utf-8")
        report.append({"id": pid, "words": len(old_w), "lost_distinct_words": lost_words,
                       "links": len(set(e.links)), "lost_links": lost_links,
                       "had_main": bool(re.search(r"<main\b", src, re.I)), "legacy_style": bool(cfg["legacy_styles"]),
                       "used_styles_css": "styles.css" in src})
    ok = [r for r in report if r["lost_distinct_words"] == 0 and not r["lost_links"]]
    summary = {"pages": len(report), "fully_preserved": len(ok), "need_review": len(report) - len(ok),
               "legacy_style_pages": sum(r["legacy_style"] for r in report),
               "without_styles_css": sum(not r["used_styles_css"] for r in report)}
    (out / "BAO-CAO.json").write_text(json.dumps({"summary": summary, "pages": report}, ensure_ascii=False, indent=1))
    print(json.dumps(summary, ensure_ascii=False))
    for r in report:
        if r["lost_distinct_words"] or r["lost_links"]:
            print("REVIEW", r["id"], "lost_words", r["lost_distinct_words"], "lost_links", r["lost_links"][:5])


if __name__ == "__main__":
    main()
