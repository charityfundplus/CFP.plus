"""Backend dùng chung của Công thức 87788 cho toàn hệ thống CFP+ (không riêng 6789) • BẢN HỢP NHẤT 18/12/2026.

Hợp nhất (phương án A, Human Governance): xác thực DUY NHẤT là `cfpq.agent_auth.AgentAuth` (nhánh Duet):
token riêng `cfpa_…` gắn cố định (tác nhân, Siêu Bộ Tam, nhánh), chỉ lưu SHA256, có hạn, thu hồi không xoá; quyền
cao chỉ qua cổng Human Governance (`X-HG-Token` = CFPQ_HG_TOKEN + mã phê duyệt `hg_ref`, có thời hạn ≤ 7 ngày).
Bảng tác nhân/phiên riêng của bản P4–P5 được bỏ; mọi cơ chế bảo vệ của nó chuyển thành điều kiện dưới đây.

Quyền theo năng lực:
  - Nộp bằng chứng: scope `propose`; CHỈ cho chính Siêu Bộ Tam và chính nhánh trong token (dữ liệu phân định theo ID).
  - Kiểm chứng: scope `verify_evidence` do HG cấp theo TỪNG LỚP (code/test/data/domain/safety/ethics).
  - Thu hồi bằng chứng: scope `revoke_evidence` do HG cấp.
Chống tự kiểm chứng: người kiểm không thuộc chủ thể, không thuộc nhóm xây dựng 6789/6788/6776, không cùng Siêu Bộ Tam
với người nộp. Hai phiên (hai credential) cùng một Siêu Bộ Tam chỉ tính MỘT hướng kiểm chứng.
Ba lớp định danh: ID Số chủ thể (sbt_id) • định danh kỹ thuật/phiên (credential_id, UUID) • token (chỉ SHA256).
Nghiệm thu: tối đa READY_FOR_HUMAN_GOVERNANCE, bắt buộc có PASS của 87783; không bao giờ ACCEPTED.
Ngưỡng: v0.1 • SANDBOX_TRIAL — được phép thử nghiệm, chưa phải tiêu chuẩn chính thức.
"""

from __future__ import annotations

import hmac
import os
import pathlib
from datetime import datetime

from ..core import ModelError
from .formula import _valid_evidence, profile, rollup, support_plan
from .ledger import BRANCHES
from .store import PersistentLedger

FORMULA_VERSION = "v0.1"
FORMULA_STATUS = "SANDBOX_TRIAL • chưa công nhận tiêu chuẩn chính thức"
BUILDER_GROUP = {"6789", "6788", "6776"}
VERIFIER_LEAD = "87783"


def load_registry(repo_root: str | pathlib.Path, governance_file: str | pathlib.Path | None = None) -> dict[str, str]:
    """ID dùng được = danh mục hợp nhất của Backend SBT (kho + ID HG đã nêu tên + config/governance_codes.json).
    Trả {id: 'repo' | 'directive'} cho tương thích P4–P5."""
    from ..sbt import catalog
    cat = catalog.build(repo_root, governance_file or catalog.GOVERNANCE_FILE)
    return {i: ("repo" if any(not s.startswith(("PR #261", "Chỉ đạo", "config/")) for s in v["sources"]) else "directive")
            for i, v in cat.items()}


def _submitter_sbt(submitted_by: str) -> str | None:
    """submitted_by dạng 'tác nhân@ID/nhánh' (bản hợp nhất). Bản ghi cũ (P4) không có '@' → None."""
    if "@" in submitted_by and "/" in submitted_by.split("@", 1)[1]:
        return submitted_by.split("@", 1)[1].split("/", 1)[0]
    return None


class UpgradeService:
    def __init__(self, ledger_path: str | pathlib.Path, registry: dict[str, object] | set[str], gateway=None,
                 hg_token: str | None = None):
        self.ledger = PersistentLedger(ledger_path)
        self.registry = registry
        self.gw = gateway
        self.hg_token = hg_token if hg_token is not None else os.getenv("CFPQ_HG_TOKEN")

    def _hg(self, supplied: str) -> None:
        if not self.hg_token:
            raise ModelError("Cổng Human Governance chưa cấu hình (CFPQ_HG_TOKEN) — đóng")
        if not supplied or not hmac.compare_digest(supplied, self.hg_token):
            raise ModelError("Cần khoá Human Governance — từ chối")

    @staticmethod
    def _need(p, scope: str) -> None:
        if scope not in p.scopes:
            raise ModelError(f"Tác nhân {p.agent} không có quyền {scope}")

    # ---------- nghiệp vụ (p = agent_auth.Principal) ----------
    def submit_evidence(self, p, subject: str, branch: str, dimension: str, claim: str,
                        artifact_sha256: str, ts: datetime) -> dict:
        self._need(p, "propose")
        if subject not in self.registry:
            raise ModelError(f"Chủ thể {subject!r} chưa có trong danh mục ID hiện hữu — không cấp mới")
        if subject != p.sbt_id or branch != p.branch:
            raise ModelError(f"Tác nhân {p.agent} chỉ nộp cho {p.sbt_id}/{p.branch} (phân định theo ID và nhánh)")
        return self.ledger.add_evidence(subject, branch, dimension, claim, artifact_sha256,
                                        f"{p.agent}@{p.sbt_id}/{p.branch}", ts)

    def verify(self, p, evidence_seq: int, layer: str, verdict: str, ts: datetime, note: str = "") -> dict:
        self._need(p, "verify_evidence")
        if layer not in p.evidence_layers():
            raise ModelError(f"Tác nhân {p.agent} không có quyền kiểm lớp {layer} (Human Governance cấp theo lớp)")
        ev = self.ledger.get(evidence_seq)
        if p.sbt_id in BUILDER_GROUP:
            raise ModelError("Không độc lập: tác nhân thuộc nhóm xây dựng 6789/6788/6776")
        if ev.get("kind") == "EVIDENCE":
            if p.sbt_id == ev["subject"]:
                raise ModelError("Không độc lập: tác nhân thuộc chủ thể")
            if _submitter_sbt(ev["submitted_by"]) == p.sbt_id:
                raise ModelError("Không độc lập: cùng Siêu Bộ Tam với bên nộp")
        return self.ledger.verify(evidence_seq, p.agent, p.sbt_id, layer, verdict, ts, note, session=p.credential_id)

    def revoke(self, p, evidence_seq: int, reason: str, ts: datetime) -> dict:
        self._need(p, "revoke_evidence")
        return self.ledger.revoke(evidence_seq, f"{p.agent}@{p.sbt_id}", reason, ts)

    def hg_approve(self, hg_token: str, subject: str, branch: str, dimension: str, level: int, ts: datetime) -> dict:
        self._hg(hg_token)
        return self.ledger.hg_approve(subject, branch, dimension, level, hg_token, ts)

    def anchor(self, hg_token: str, witness: str, ts: datetime) -> dict:
        self._hg(hg_token)
        return self.ledger.anchor(witness, ts)

    def acceptance_status(self, subject: str) -> dict:
        """Nghiệm thu KHÔNG do bên xây dựng: mọi bằng chứng hợp lệ của chủ thể phải có PASS của 87783.
        Trạng thái cao nhất hệ thống trả là READY_FOR_HUMAN_GOVERNANCE — không bao giờ ACCEPTED."""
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
        from ..sbt.model import vi_tri
        reg = rollup(self.ledger, subs, group_of=lambda s: "dac_cach" if vi_tri(s)["dac_cach"] else vi_tri(s)["nhom"])
        return {**rollup(self.ledger, subs, group_of=lambda s: CHAPTER_GROUP[s[0]]),
                "by_group_theo_registry": reg["by_group"],
                "formula": {"version": FORMULA_VERSION, "status": FORMULA_STATUS}}

    def integrity(self, external_anchors=None) -> dict:
        return self.ledger.integrity(external_anchors)
