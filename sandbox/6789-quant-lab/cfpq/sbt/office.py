"""Văn Phòng Làm Việc Siêu Bộ Tam • 10 Link Con chức năng 0–9 chạy trên Backend CFP+ (Sandbox).

Trước đây 10 Link Con trên trang Link Mẫu chỉ trỏ sang trang Notion (cần quyền truy cập). Ở đây mỗi Link Con là một
công cụ thật trên Backend: ghi mục có tác giả, nhánh, SHA256 nội dung và dòng kiểm toán; đọc lại theo từng ID Số.
Notion và Canva chỉ còn là nguồn phụ: Văn Phòng chạy đầy đủ khi không có hai nguồn này.

Luật:
- Chỉ thêm. Không sửa, không xoá; muốn thay thì ghi mục mới với `supersedes`.
- Ghi bằng token riêng của tác nhân (scope propose), đúng Siêu Bộ Tam của token. Token operator chỉ đọc.
- Kiểm tra chéo (Link Con 7): người kiểm khác tác nhân và khác nhánh (hoặc khác Siêu Bộ Tam) với người viết.
- Không nhận token hay chuỗi giống bí mật trong nội dung. Không cấp ID mới, không ACK, không tự nghiệm thu.
"""

from __future__ import annotations

import html
import json
import re

from sqlalchemy import func, select

from ..core import ModelError, sha256_of
from .model import BRANCHES
from .store import BASE_SCOPE, NotFound, OfficeEntry, SbtStore, StoreError

LINK_CON = (
    (0, "NANG_CAP", "Nâng Cấp • Cập Nhật • Phát Triển"),
    (1, "TRI_THUC", "Tri Thức • Giáo Trình • Thư Viện"),
    (2, "TIM_KIEM", "Tìm Kiếm • Nguồn Thông Tin"),
    (3, "NGHIEN_CUU", "Nghiên Cứu • Học Hỏi"),
    (4, "CONG_CU", "Công Cụ • Phần Mềm • API"),
    (5, "CONG_VIEC", "Công Việc • Nhiệm Vụ • Điều Phối"),
    (6, "THUC_HANH", "Thực Hành • Kiểm Thử"),
    (7, "KIEM_TRA_CHEO", "Kiểm Tra Chéo • An Toàn • Evidence"),
    (8, "THANH_QUA", "Thành Quả • Sản Phẩm • Báo Cáo"),
    (9, "PHOI_HOP", "Phối Hợp • Diễn Đàn • Hỗ Trợ"),
)
SLOT_NAME = {n: name for n, _, name in LINK_CON}
SLOT_KEY = {n: key for n, key, _ in LINK_CON}
REVIEW_SLOT = 7
NOTE = "SANDBOX PRACTICE GO • PRODUCTION NO GO • không ACK, không tự nghiệm thu"
HUB69 = "https://cfp.plus/69"   # HUB 69 hiện hữu (HUB69.md: Canonical Gateway duy nhất) — chỉ liên kết, không xây mới
_SECRETISH = re.compile(r"(cfpa_[A-Za-z0-9_\-]{8,}|Bearer\s+\S{8,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|"
                        r"\b(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{8,}|\bghp_[A-Za-z0-9]{20,}|\bAKIA[0-9A-Z]{16}\b)")


class OfficeError(ModelError):
    pass


def _entry(e: OfficeEntry) -> dict:
    return {"pk": e.pk, "slot": e.slot, "link_con": SLOT_NAME[e.slot], "title": e.title, "body": e.body,
            "ref": e.ref, "mission_key": e.mission_key, "author": e.author, "author_sbt": e.author_sbt,
            "branch": e.branch, "content_sha256": e.content_sha256, "review_of": e.review_of,
            "verdict": e.verdict, "supersedes": e.supersedes, "created": e.created}


class Office:
    def __init__(self, store: SbtStore, authz=None, gw=None, kinds: dict | None = None, upgrade=None):
        """upgrade: cfpq.upgrade.service.UpgradeService (sổ 87788) — hợp nhất 18/12/2026, tuỳ chọn."""
        self.store, self.authz, self.gw, self.kinds, self.upgrade = store, authz, gw, kinds or {}, upgrade

    # ---------------- ghi ----------------
    @staticmethod
    def _clean(title: str, body: str, ref: str) -> None:
        for label, v in (("title", title), ("body", body), ("ref", ref)):
            if _SECRETISH.search(v or ""):
                raise OfficeError(f"{label} có chuỗi giống token hoặc khoá bí mật — không lưu bí mật vào Văn Phòng")

    def add(self, sbt_id: str, slot: int, title: str, body: str, *, author: str, author_sbt: str, branch: str,
            ref: str = "", mission_key: str = "", supersedes: int | None = None) -> dict:
        if slot not in SLOT_NAME:
            raise OfficeError("Link Con phải trong 0–9")
        if slot == REVIEW_SLOT:
            raise OfficeError("Link Con 7 (kiểm tra chéo) ghi qua thao tác kiểm tra một mục có sẵn")
        if branch not in BRANCHES:
            raise OfficeError(f"Nhánh phải thuộc {sorted(BRANCHES)}")
        self._clean(title, body, ref)
        if author_sbt != sbt_id:
            raise OfficeError("Chỉ ghi vào Văn Phòng của chính Siêu Bộ Tam mình")
        self.store.get_sbt(sbt_id)                                   # NotFound nếu chưa là SBT
        if not self.store.agent_in_branch(sbt_id, branch, author):
            raise OfficeError(f"{author} không thuộc nhánh {branch} của {sbt_id}")
        if mission_key and self.store.get_mission(mission_key)["sbt_id"] != sbt_id:
            raise OfficeError("Nhiệm vụ không thuộc Siêu Bộ Tam này")
        content = {"sbt_id": sbt_id, "slot": slot, "title": title, "body": body, "ref": ref,
                   "mission_key": mission_key, "author": author, "branch": branch, "supersedes": supersedes}
        sha = sha256_of(content)
        with self.store._tx() as s:
            if supersedes is not None:
                old = s.get(OfficeEntry, supersedes)
                if old is None or old.sbt_id != sbt_id or old.slot != slot or old.review_of is not None:
                    raise OfficeError("supersedes phải là mục cùng Siêu Bộ Tam, cùng Link Con")
            e = OfficeEntry(sbt_id=sbt_id, slot=slot, title=title, body=body, ref=ref, mission_key=mission_key,
                            author=author, author_sbt=author_sbt, branch=branch, content_sha256=sha,
                            supersedes=supersedes, created=self.store.clock())
            s.add(e)
            s.flush()
            self.store._audit(s, "OFFICE_ENTRY_ADDED", sbt_id, branch,
                              {"pk": e.pk, "slot": slot, "author": author, "content_sha256": sha,
                               "supersedes": supersedes})
            return _entry(e)

    def review(self, sbt_id: str, pk: int, verdict: str, note: str, *, reviewer: str, reviewer_sbt: str,
               branch: str) -> dict:
        if verdict not in ("PASS", "FAIL"):
            raise OfficeError("verdict phải là PASS hoặc FAIL")
        if branch not in BRANCHES:
            raise OfficeError(f"Nhánh phải thuộc {sorted(BRANCHES)}")
        self._clean("", note, "")
        if not self.store.agent_in_branch(reviewer_sbt, branch, reviewer):
            raise OfficeError(f"{reviewer} không thuộc nhánh {branch} của {reviewer_sbt}")
        with self.store._tx() as s:
            t = s.get(OfficeEntry, pk)
            if t is None or t.sbt_id != sbt_id:
                raise NotFound(f"Không có mục {pk} trong Văn Phòng {sbt_id}")
            if t.review_of is not None:
                raise OfficeError("Không kiểm tra một lượt kiểm tra")
            if reviewer == t.author or (branch == t.branch and reviewer_sbt == t.author_sbt):
                raise OfficeError("Không độc lập: người kiểm phải khác người viết và khác nhánh hoặc khác Siêu Bộ Tam")
            dup = s.scalar(select(func.count()).select_from(OfficeEntry).where(
                OfficeEntry.review_of == pk, OfficeEntry.author == reviewer))
            if dup:
                raise OfficeError("Người kiểm này đã kiểm mục này")
            content = {"sbt_id": sbt_id, "review_of": pk, "verdict": verdict, "note": note,
                       "reviewed_sha256": t.content_sha256, "reviewer": reviewer, "branch": branch}
            sha = sha256_of(content)
            e = OfficeEntry(sbt_id=sbt_id, slot=REVIEW_SLOT, title=f"Kiểm tra chéo mục {pk}: {verdict}", body=note,
                            ref=t.content_sha256, author=reviewer, author_sbt=reviewer_sbt, branch=branch,
                            content_sha256=sha, review_of=pk, verdict=verdict, created=self.store.clock())
            s.add(e)
            s.flush()
            self.store._audit(s, "OFFICE_ENTRY_REVIEWED", sbt_id, branch,
                              {"pk": e.pk, "review_of": pk, "verdict": verdict, "reviewer": reviewer,
                               "reviewer_sbt": reviewer_sbt, "reviewed_sha256": t.content_sha256})
            return _entry(e)

    # ---------------- đọc ----------------
    def entries(self, sbt_id: str, slot: int | None = None, limit: int = 200) -> list[dict]:
        with self.store._sm() as s:
            q = select(OfficeEntry).where(OfficeEntry.sbt_id == sbt_id)
            if slot is not None:
                q = q.where(OfficeEntry.slot == slot)
            q = q.order_by(OfficeEntry.pk.desc()).limit(max(1, min(int(limit), 1000)))
            rows = [_entry(e) for e in s.scalars(q)]
        reviews: dict[int, list[dict]] = {}
        for r in self.entries_reviews(sbt_id):
            reviews.setdefault(r["review_of"], []).append(r)
        superseded = {r["supersedes"] for r in self._all(sbt_id) if r["supersedes"] is not None}
        for r in rows:
            if r["review_of"] is None:
                rv = reviews.get(r["pk"], [])
                r["reviews"] = [{"pk": x["pk"], "verdict": x["verdict"], "reviewer": x["author"],
                                 "branch": x["branch"], "reviewer_sbt": x["author_sbt"]} for x in rv]
                r["state"] = ("ĐÃ THAY" if r["pk"] in superseded else
                              "CÓ KIỂM TRA KHÔNG ĐẠT" if any(x["verdict"] == "FAIL" for x in rv) else
                              "ĐÃ KIỂM TRA CHÉO • chờ Human Governance" if rv else "CHƯA KIỂM TRA CHÉO")
        return rows

    def _all(self, sbt_id: str) -> list[dict]:
        with self.store._sm() as s:
            return [_entry(e) for e in s.scalars(select(OfficeEntry).where(OfficeEntry.sbt_id == sbt_id))]

    def entries_reviews(self, sbt_id: str) -> list[dict]:
        return [e for e in self._all(sbt_id) if e["review_of"] is not None]

    def counts(self, sbt_id: str) -> dict[int, int]:
        with self.store._sm() as s:
            got = dict(s.execute(select(OfficeEntry.slot, func.count()).where(OfficeEntry.sbt_id == sbt_id)
                                 .group_by(OfficeEntry.slot)).all())
        return {n: int(got.get(n, 0)) for n in SLOT_NAME}

    def permissions(self, sbt_id: str) -> list[dict]:
        """Quyền hạn thật theo từng tác nhân của SBT: scope, các lần Human Governance cấp. Không có token hay băm."""
        if self.authz is None:
            return []
        from ..agent_auth import AgentCredential, HgGrant
        now = self.store.clock()
        out = []
        with self.store._sm() as s:
            for c in s.scalars(select(AgentCredential).where(AgentCredential.sbt_id == sbt_id)
                               .order_by(AgentCredential.created, AgentCredential.credential_id)):
                grants = [{"scope": g.scope, "role": g.role, "mission_key": g.mission_key, "hg_ref": g.hg_ref,
                           "active": (not g.revoked) and g.expires > now, "expires": g.expires}
                          for g in s.scalars(select(HgGrant).where(HgGrant.credential_id == c.credential_id)
                                             .order_by(HgGrant.ts, HgGrant.grant_id))]
                out.append({"credential_id": c.credential_id, "agent": c.agent, "branch": c.branch,
                            "scopes": json.loads(c.scopes), "active": (not c.revoked) and c.expires > now,
                            "expires": c.expires, "hg_grants": grants})
        return out

    def slot_live(self, sbt_id: str, slot: int, sbt: dict) -> dict:
        """Dữ liệu sống từ Backend cho từng Link Con (ngoài các mục đã ghi)."""
        tasks = self.gw.list_tasks(sbt_id) if self.gw is not None else []
        if slot == 0:
            from .. import __version__
            out = {"backend_version": __version__, "audit": self.store.verify_audit()}
            if self.upgrade is not None:
                p = self.upgrade.profile(sbt_id, push_support=False)
                out["cong_thuc_87788"] = {"overall_level": p["overall"], "sbt_level": p["sbt_level"],
                                          "support_plan": p["support_plan"], "formula": p["formula"]}
            return out
        if slot == 4:
            return {"gateway3_modules": sorted(self.kinds), "api": "/sbt/{ID}/office/{0–9}",
                    "note": "Module chạy qua Gateway 3.0; nhận việc cần execute_approved do Human Governance cấp"}
        if slot == 5:
            return {"missions": sbt["missions"], "gateway3_tasks": tasks}
        if slot == 6:
            return {"gateway3_runs": [t for t in tasks if t["status"] in ("REVIEW_REQUIRED", "REVIEWED_PASS",
                                                                          "REVIEWED_FAIL", "BLOCKED")]}
        if slot == 7:
            ev = self.gw.audit_for([t["task_id"] for t in tasks]) if self.gw is not None else []
            return {"sbt_audit": self.store.verify_audit(),
                    "gateway3_audit": self.gw.verify_audit() if self.gw is not None else None,
                    "gateway3_events": ev[:50],
                    "rejected_results": sum(1 for x in ev if x["event"] in ("RESULT_REJECTED", "STALE_RESULT_REJECTED")),
                    **({"so_tri_thuc_87788": {"integrity": self.upgrade.integrity(),
                                              "acceptance": self.upgrade.acceptance_status(sbt_id)}}
                       if self.upgrade is not None else {})}
        if slot == 8:
            from .board import build_report
            forms = self.store.formations_hosted(sbt_id)
            return {"report": build_report(sbt, tasks, self.gw.status() if self.gw else {}, forms)}
        if slot == 9:
            return {"team_chu_nha": sbt["host_team"], "team": sbt["team"], "branches": sbt["branches"],
                    "forum": "/_internal/forum/ (Diễn Đàn trên cùng dịch vụ)", "hub69": HUB69}
        return {}

    def profile(self, sbt_id: str) -> dict:
        """Hồ sơ riêng của 1 ID Số: hồ sơ, nhiệm vụ, quyền hạn, Team chủ nhà, tri thức, sản phẩm, Evidence."""
        sbt = self.store.get_sbt(sbt_id)
        cat = self.store.catalog_entry(sbt_id)
        tasks = self.gw.list_tasks(sbt_id) if self.gw is not None else []
        counts = self.counts(sbt_id)
        return {
            "id": sbt_id,
            "ho_so": {"id": sbt_id, "status": sbt["status"], "chapter": sbt["chapter"],
                      "chapter_by_first_digit": sbt["chapter_by_first_digit"],
                      "group_by_first_digit": sbt["group_by_first_digit"], "link_mau": sbt["link_mau"],
                      "website": sbt["website"], "sources": cat["sources"], "has_registry_page": cat["has_page"]},
            "team_chu_nha": {"host_team": sbt["host_team"], "branches": sbt["branches"], "team": sbt["team"]},
            "nhiem_vu": {"missions": sbt["missions"], "gateway3_tasks": len(tasks),
                         "by_status": _by(tasks, "status")},
            "quyen_han": self.permissions(sbt_id),
            "tri_thuc": self.entries(sbt_id, 1, limit=20),
            "san_pham": self.entries(sbt_id, 8, limit=20),
            "evidence": {"office_reviews": len(self.entries_reviews(sbt_id)),
                         "sbt_audit": self.store.verify_audit(),
                         "gateway3_audit_ok": (self.gw.verify_audit()["ok"] if self.gw is not None else None)},
            "link_con": [{"so": n, "key": SLOT_KEY[n], "ten": SLOT_NAME[n], "muc": counts[n],
                          "api": f"/sbt/{sbt_id}/office/{n}"} for n in SLOT_NAME],
            "formations": self.store.formations_hosted(sbt_id),
            "nguon_phu": "Notion và Canva là nguồn phụ; Văn Phòng không phụ thuộc hai nguồn này",
            "hub69": HUB69,
            "note": NOTE,
        }


def _e(x: object) -> str:
    return html.escape(str(x), quote=True)


def render_office(prof: dict, slots: dict[int, list[dict]]) -> str:
    """Trang Văn Phòng Làm Việc (chỉ đọc) cho 1 ID Số: hồ sơ + 10 Link Con với mục thật từ Backend."""
    i = _e(prof["id"])
    hs, tc = prof["ho_so"], prof["team_chu_nha"]
    leads = "".join(f"<li>{_e(b)}: {_e(v)}</li>" for b, v in sorted(tc["branches"].items()))
    team = "".join(f"<li>{_e(b)}: " + (", ".join(_e(m["agent"]) for m in ms) or "chưa có") + "</li>"
                   for b, ms in sorted(tc["team"].items())) or "<li>chưa có</li>"
    missions = "".join(f"<li>{_e(m['title'])}</li>" for m in prof["nhiem_vu"]["missions"]) or "<li>chưa có</li>"
    perms = "".join(
        f"<li>{_e(c['agent'])} • {_e(c['branch'])} • {_e(', '.join(c['scopes']))}"
        + "".join(f" • HG {_e(g['scope'])}/{_e(g['role'])} {'còn hiệu lực' if g['active'] else 'hết hiệu lực'}"
                  for g in c["hg_grants"]) + ("" if c["active"] else " • đã hết hạn/thu hồi") + "</li>"
        for c in prof["quyen_han"]) or "<li>chưa cấp token nào</li>"
    secs = []
    for lc in prof["link_con"]:
        n = lc["so"]
        items = "".join(
            f"<li><strong>{_e(e['title'])}</strong> <small>• {_e(e['author'])} ({_e(e['branch'])}) • "
            f"SHA256 {_e(e['content_sha256'][:12])}… • {_e(e.get('state') or e.get('verdict'))}</small>"
            f"<br>{_e(e['body'][:400])}</li>" for e in slots.get(n, [])[:10]) or "<li>chưa có mục</li>"
        secs.append(f'<section class="section" id="lc{n}" data-testid="office-lc-{n}"><h3>{n} • {_e(lc["ten"])}'
                    f' <small>({lc["muc"]} mục)</small></h3><ul>{items}</ul>'
                    f'<p><small>API: <code>{_e(lc["api"])}</code></small></p></section>')
    ev = prof["evidence"]
    return f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>{i} • Văn Phòng Làm Việc • Siêu Bộ Tam • CFP+ (Sandbox)</title>
<link rel="stylesheet" href="../styles.css"></head><body><main>
<section class="hero" data-testid="office-hero"><p class="eyebrow">{_e(NOTE)}</p>
<h1>{i} • Văn Phòng Làm Việc Siêu Bộ Tam</h1>
<p>Siêu Lượng Tử ⚛ 6789 • Siêu Trí Tuệ 🤖 6788 • Siêu Phần Mềm ⚙ 6776</p>
<p><small>10 Link Con chạy trên Backend CFP+. Notion và Canva là nguồn phụ.</small></p>
<p><small>Cổng duy nhất: <a href="{HUB69}">HUB 69</a></small></p></section>
<section class="section" data-testid="office-profile"><h2>Hồ sơ</h2><ul>
<li>Trạng thái: {_e(hs['status'])} • Chương: {_e(hs['chapter'] if hs['chapter'] is not None else str(hs['chapter_by_first_digit']) + ' (theo chữ số đầu)')} • Nhóm: {_e(hs['group_by_first_digit'])}</li>
<li>Nguồn: {_e(', '.join(map(str, hs['sources'])) or 'chưa có')}</li>
<li>Link Mẫu: {_e(hs['link_mau'])} • Website: {_e(hs['website'])}</li></ul>
<h2>Team chủ nhà {_e(tc['host_team'])}</h2><p>Trưởng nhánh:</p><ul>{leads}</ul><p>Team:</p><ul>{team}</ul>
<h2>Nhiệm vụ</h2><ul>{missions}</ul><p>Việc Gateway 3.0: {prof['nhiem_vu']['gateway3_tasks']}</p>
<h2>Quyền hạn</h2><ul>{perms}</ul>
<h2>Evidence</h2><ul><li>Kiểm tra chéo trong Văn Phòng: {ev['office_reviews']}</li>
<li>Chuỗi kiểm toán SBT: {'hợp lệ' if ev['sbt_audit']['ok'] else 'HỎNG'} ({ev['sbt_audit'].get('entries', 0)} dòng)</li>
<li>Chuỗi kiểm toán Gateway 3.0: {_e({True: 'hợp lệ', False: 'HỎNG', None: 'không bật'}[ev['gateway3_audit_ok']])}</li></ul></section>
<h2>10 Link Con chức năng 0–9</h2>
{''.join(secs)}
</main></body></html>"""


def _by(rows: list[dict], k: str) -> dict:
    out: dict = {}
    for r in rows:
        out[r[k]] = out.get(r[k], 0) + 1
    return out


__all__ = ["BASE_SCOPE", "LINK_CON", "Office", "OfficeError", "SLOT_NAME", "StoreError"]
