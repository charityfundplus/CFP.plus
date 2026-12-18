"""Backend dùng chung của Công thức 87788 cho toàn hệ thống CFP+ (không riêng 6789).

Gắn kết: sổ tri thức bền vững (store.py) • Registry (ID hiện hữu + mã theo chỉ thị) • Gateway 3.0 (việc hỗ trợ
giữa ba nhánh) • Backend SBT (hồ sơ Siêu Bộ Tam, Team, Tổng Team 111) • danh tính và phân quyền tác nhân.

Chống lạm quyền:
  - Mỗi tác nhân có token riêng; chỉ lưu SHA256 của token, không lưu bản rõ.
  - Đăng ký/đổi quyền tác nhân và ghi neo chỉ bằng khoá Human Governance (CFPQ_HG_KEY). Tác nhân không tự cấp quyền.
  - Quyền theo năng lực: submit:<nhánh>, verify:<lớp>, revoke, execute:<module>, review.
  - Chống tự kiểm chứng: người kiểm không phải người nộp, không thuộc chủ thể, không thuộc nhóm xây dựng (6789/6788/6776).
  - Không có đường nào để tác nhân tự tạo HG_APPROVE hay tự nâng cấp vượt công thức.
Ngưỡng: v0.1 • SANDBOX_TRIAL — được phép thử nghiệm, chưa phải tiêu chuẩn chính thức.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import pathlib
import re
import secrets
from datetime import datetime

from ..core import ModelError
from .formula import profile, rollup, support_plan
from .ledger import BRANCHES, LAYERS
from .store import PersistentLedger

FORMULA_VERSION = "v0.1"
FORMULA_STATUS = "SANDBOX_TRIAL • chưa công nhận tiêu chuẩn chính thức"
BUILDER_GROUP = {"6789", "6788", "6776"}
_ROLE = re.compile(r"^(submit:(6789|6788|6776)|verify:(" + "|".join(LAYERS) + r")|revoke|review|execute:[a-z_]+)$")

AGENT_SCHEMA = """
CREATE TABLE IF NOT EXISTS agents(agent_id TEXT PRIMARY KEY, label TEXT NOT NULL, sbt_id TEXT NOT NULL,
  roles TEXT NOT NULL, token_sha256 TEXT NOT NULL UNIQUE, active INTEGER NOT NULL DEFAULT 1,
  scope TEXT NOT NULL DEFAULT '[]', entity_ref TEXT);
CREATE TABLE IF NOT EXISTS sessions(session_id TEXT PRIMARY KEY, agent_id TEXT NOT NULL, started TEXT NOT NULL);
"""
# Ba lớp định danh, tách bạch:
#   sbt_id     — ID Số chủ thể (Registry/chỉ thị) mà tác nhân đại diện. Hai phiên cùng một sản phẩm dùng CHUNG ID này.
#   entity_ref — ID bản ghi thực thể AI trong Registry (vd 691183 Codex), chỉ để tham chiếu.
#   session_id — định danh phiên làm việc "S-…", KHÔNG phải chữ số, không bao giờ trùng ID Số.
#   token      — quyền truy cập kỹ thuật; chỉ lưu SHA256.
VERIFIER_LEAD = "87783"
_SESSION = re.compile(r"^S-[A-Za-z0-9_-]{1,64}-[0-9a-f]{12}$")


def _hg(key: str) -> None:
    exp = os.getenv("CFPQ_HG_KEY", "")
    if not exp or not hmac.compare_digest(key or "", exp):
        raise ModelError("Cần khoá Human Governance — từ chối")


def load_registry(repo_root: str | pathlib.Path, governance_file: str | pathlib.Path | None = None) -> dict[str, str]:
    """ID dùng được: ID hiện hữu trong kho (nguồn 'repo') + mã theo chỉ thị (nguồn 'directive')."""
    from ..sbt import existing_ids
    reg = {i: "repo" for i in existing_ids.load(repo_root)}
    if governance_file:
        for code in json.loads(pathlib.Path(governance_file).read_text(encoding="utf-8"))["codes"]:
            reg.setdefault(code, "directive")
    return reg


class UpgradeService:
    def __init__(self, ledger_path: str | pathlib.Path, registry: dict[str, str], gateway=None):
        self.ledger = PersistentLedger(ledger_path)
        self.registry = registry
        self.gw = gateway
        self.ledger.db.executescript(AGENT_SCHEMA)

    # ---------- danh tính & phân quyền ----------
    def register_agent(self, hg_key: str, agent_id: str, label: str, sbt_id: str, roles: list[str],
                       scope: list[str] | None = None, entity_ref: str | None = None) -> str:
        _hg(hg_key)
        if sbt_id not in self.registry:
            raise ModelError(f"sbt_id {sbt_id!r} chưa có trong Registry/chỉ thị — không cấp mới")
        if entity_ref is not None and entity_ref not in self.registry:
            raise ModelError(f"entity_ref {entity_ref!r} không có trong Registry")
        if agent_id.isdigit():
            raise ModelError("agent_id không được là chuỗi chữ số (tránh nhầm với ID Số)")
        scope = sorted(set(scope or []))
        if any(x not in self.registry for x in scope):
            raise ModelError("Phạm vi chứa ID chưa có trong Registry")
        bad = [r for r in roles if not _ROLE.match(r)]
        if bad or not roles:
            raise ModelError(f"Quyền không hợp lệ: {bad}")
        token = secrets.token_urlsafe(32)
        self.ledger.db.execute(
            "INSERT INTO agents VALUES(?,?,?,?,?,1,?,?) ON CONFLICT(agent_id) DO UPDATE SET label=excluded.label, "
            "sbt_id=excluded.sbt_id, roles=excluded.roles, token_sha256=excluded.token_sha256, active=1, "
            "scope=excluded.scope, entity_ref=excluded.entity_ref",
            (agent_id, label, sbt_id, json.dumps(sorted(set(roles))), hashlib.sha256(token.encode()).hexdigest(),
             json.dumps(scope), entity_ref))
        return token  # trả về một lần; không lưu bản rõ

    def deactivate_agent(self, hg_key: str, agent_id: str) -> None:
        _hg(hg_key)
        self.ledger.db.execute("UPDATE agents SET active=0 WHERE agent_id=?", (agent_id,))

    def auth(self, token: str) -> dict:
        h = hashlib.sha256((token or "").encode()).hexdigest()
        r = self.ledger.db.execute("SELECT agent_id,label,sbt_id,roles,active,scope,entity_ref FROM agents "
                                   "WHERE token_sha256=?", (h,)).fetchone()
        if not r or not r[4]:
            raise ModelError("Token không hợp lệ hoặc tác nhân đã bị vô hiệu")
        return {"agent_id": r[0], "label": r[1], "sbt_id": r[2], "roles": set(json.loads(r[3])),
                "scope": set(json.loads(r[5])), "entity_ref": r[6]}

    def start_session(self, token: str, ts: datetime) -> str:
        """Mở phiên làm việc: định danh phiên khác hẳn ID Số (tiền tố S-, có chữ cái)."""
        a = self.auth(token)
        sid = f"S-{a['agent_id']}-{secrets.token_hex(6)}"
        if not _SESSION.match(sid):
            raise ModelError("agent_id không hợp lệ cho định danh phiên")
        self.ledger.db.execute("INSERT INTO sessions VALUES(?,?,?)", (sid, a["agent_id"], ts.isoformat()))
        return sid

    def _session_of(self, agent: dict, session: str) -> str:
        if not session:
            return ""
        r = self.ledger.db.execute("SELECT agent_id FROM sessions WHERE session_id=?", (session,)).fetchone()
        if not r or r[0] != agent["agent_id"]:
            raise ModelError("Phiên không thuộc tác nhân này")
        return session

    @staticmethod
    def _need(agent: dict, role: str) -> None:
        if role not in agent["roles"]:
            raise ModelError(f"Tác nhân {agent['agent_id']} không có quyền {role}")

    # ---------- nghiệp vụ ----------
    def submit_evidence(self, token: str, subject: str, branch: str, dimension: str, claim: str,
                        artifact_sha256: str, ts: datetime) -> dict:
        a = self.auth(token)
        self._need(a, f"submit:{branch}")
        if subject not in self.registry:
            raise ModelError(f"Chủ thể {subject!r} chưa có trong Registry/chỉ thị — không cấp mới")
        if subject not in a["scope"]:
            raise ModelError(f"Tác nhân {a['agent_id']} không có quyền dữ liệu của ID {subject} (phân định theo ID)")
        return self.ledger.add_evidence(subject, branch, dimension, claim, artifact_sha256, a["agent_id"], ts)

    def verify(self, token: str, evidence_seq: int, layer: str, verdict: str, ts: datetime, note: str = "",
               session: str = "") -> dict:
        a = self.auth(token)
        session = self._session_of(a, session)
        self._need(a, f"verify:{layer}")
        ev = self.ledger.get(evidence_seq)
        if a["sbt_id"] in BUILDER_GROUP:
            raise ModelError("Không độc lập: tác nhân thuộc nhóm xây dựng 6789/6788/6776")
        if ev.get("kind") == "EVIDENCE" and a["sbt_id"] == ev["subject"]:
            raise ModelError("Không độc lập: tác nhân thuộc chủ thể")
        if ev.get("kind") == "EVIDENCE":
            sub = self.ledger.db.execute("SELECT sbt_id, entity_ref FROM agents WHERE agent_id=?",
                                         (ev["submitted_by"],)).fetchone()
            if sub and ((a["entity_ref"] and a["entity_ref"] == sub[1]) or a["sbt_id"] == sub[0]):
                raise ModelError("Không độc lập: cùng chủ thể hoặc cùng thực thể AI với bên nộp")
        return self.ledger.verify(evidence_seq, a["agent_id"], a["sbt_id"], layer, verdict, ts, note, session)

    def acceptance_status(self, subject: str) -> dict:
        """Nghiệm thu KHÔNG do bên xây dựng: mọi bằng chứng hợp lệ của chủ thể phải có PASS của 87783.
        Trạng thái cao nhất hệ thống trả là READY_FOR_HUMAN_GOVERNANCE — không bao giờ ACCEPTED."""
        from .formula import _valid_evidence
        evs = [e for e in self.ledger.entries if e["kind"] == "EVIDENCE" and e["subject"] == subject]
        valid = _valid_evidence(self.ledger)
        missing = []
        for e in evs:
            v = valid.get(e["seq"])
            if v is None:
                missing.append({"evidence": e["seq"], "why": "chưa hợp lệ (chưa kiểm, có FAIL hoặc đã thu hồi)"})
            elif not any(c["verifier_sbt"] == VERIFIER_LEAD for c in v["pass"]):
                missing.append({"evidence": e["seq"], "why": "chưa có PASS của 87783"})
        status = "READY_FOR_HUMAN_GOVERNANCE" if evs and not missing else "NOT_READY"
        return {"subject": subject, "status": status, "evidence": len(evs), "missing": missing,
                "builder_self_acceptance_possible": False}

    def revoke(self, token: str, evidence_seq: int, reason: str, ts: datetime) -> dict:
        a = self.auth(token)
        self._need(a, "revoke")
        return self.ledger.revoke(evidence_seq, a["agent_id"], reason, ts)

    def anchor(self, hg_key: str, witness: str, ts: datetime) -> dict:
        _hg(hg_key)
        return self.ledger.anchor(witness, ts)

    def profile(self, subject: str, push_support: bool = True) -> dict:
        p = profile(self.ledger, subject)
        plan = support_plan(p)
        pushed = []
        if push_support and self.gw is not None:
            for s in plan:
                pushed.append(self.gw.submit("selftest", subject, {"seed": 1, "params": s}, idem_key=s["idem_key"],
                                             branch=s["mentor_branch"]))
        return {**p, "support_plan": plan, "support_tasks": pushed,
                "formula": {"version": FORMULA_VERSION, "status": FORMULA_STATUS}}

    def team_profile(self, team) -> dict:
        """1 Team SBT: hồ sơ Siêu Bộ Tam + quy mô Team SBT hỗ trợ từng nhánh."""
        team.validate()
        return {**self.profile(team.sbt.id, push_support=False),
                "support_team_size": {b: len(team.support[b]) for b in BRANCHES}}

    def tong_team_rollup(self, tong_team, existing: set[str] | None = None) -> dict:
        tong_team.validate(existing)
        from ..sbt.model import CHAPTER_GROUP
        subs = [t.sbt.id for t in tong_team.teams]
        return {**rollup(self.ledger, subs, group_of=lambda s: CHAPTER_GROUP[s[0]]),
                "formula": {"version": FORMULA_VERSION, "status": FORMULA_STATUS}}

    def integrity(self, external_anchors=None) -> dict:
        return self.ledger.integrity(external_anchors)
