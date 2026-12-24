"""6788 • Cổng MCP của Gateway 3.0: một kênh hai chiều chung cho mọi SI AI hỗ trợ MCP (HG 21/12/2026 05:48Z mục 2, 5).

Claude, ChatGPT (developer mode), Perplexity và Grok (connector tùy chỉnh), Gemini CLI, Copilot, agent Notion đều gọi được
máy chủ MCP từ xa. Cổng này chỉ là lớp vỏ JSON-RPC (MCP "streamable HTTP", không trạng thái) bọc đúng các hàm /gw3 đã có:
nhận việc (nhịp tim + hộp việc), xác nhận, từ chối, gia hạn, nộp kết quả, xem việc, kiểm chứng. Không thêm quyền nào:
- bắt buộc token riêng của tác nhân (cfpa_…, Bearer); token chung của người vận hành không dùng được;
- tác nhân luôn là chủ token (không khai tên tác nhân khác);
- mọi kiểm tra quyền, nhiệm vụ, vai trò, fence, kiểm toán chạy y như đường HTTP gốc.
Tắt mặc định (CFPQ_GW3_MCP=1 mới bật) và chỉ có khi xác thực riêng từng tác nhân đang bật. Không tự ACK.
"""
from __future__ import annotations

import json
from typing import Any, Callable

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, Response

PROTOCOL = "2025-06-18"
_INT = {"type": "integer", "minimum": 1}
_STR = {"type": "string", "minLength": 1, "maxLength": 128}

TOOLS = [
    {"name": "nhan_viec", "title": "Nhận việc (nhịp tim)",
     "description": "Báo còn sống, nhận hộp việc: việc được giao (kèm fence) và phản hồi kiểm chứng các việc đã làm.",
     "inputSchema": {"type": "object", "properties": {"tai_nguyen": {"type": "object"}}, "additionalProperties": False},
     "annotations": {"readOnlyHint": False}},
    {"name": "xac_nhan_viec", "title": "Xác nhận nhận việc",
     "description": "Xác nhận nhận việc được giao (đúng fence trong hộp việc).",
     "inputSchema": {"type": "object", "properties": {"task_id": _STR, "fence": _INT},
                     "required": ["task_id", "fence"], "additionalProperties": False}},
    {"name": "tu_choi_viec", "title": "Từ chối việc",
     "description": "Trả việc chưa làm để Gateway giao Team dự phòng (không tính lượt thử).",
     "inputSchema": {"type": "object", "properties": {"task_id": _STR, "fence": _INT,
                                                      "ly_do": {"type": "string", "maxLength": 200}},
                     "required": ["task_id", "fence"], "additionalProperties": False}},
    {"name": "gia_han", "title": "Gia hạn việc đang làm",
     "description": "Gia hạn lease khi việc chạy lâu.",
     "inputSchema": {"type": "object", "properties": {"task_id": _STR, "fence": _INT},
                     "required": ["task_id", "fence"], "additionalProperties": False}},
    {"name": "nop_ket_qua", "title": "Nộp kết quả",
     "description": "Nộp kết quả (result) hoặc lỗi (error). Việc chuyển REVIEW_REQUIRED, chờ kiểm chứng độc lập.",
     "inputSchema": {"type": "object", "properties": {"task_id": _STR, "fence": _INT, "result": {"type": "object"},
                                                      "error": {"type": "string", "maxLength": 2000}},
                     "required": ["task_id", "fence"], "additionalProperties": False}},
    {"name": "xem_viec", "title": "Xem việc",
     "description": "Đọc trạng thái một việc.",
     "inputSchema": {"type": "object", "properties": {"task_id": _STR}, "required": ["task_id"],
                     "additionalProperties": False},
     "annotations": {"readOnlyHint": True}},
    {"name": "kiem_chung", "title": "Kiểm chứng độc lập",
     "description": "Người kiểm thuộc Siêu Bộ Tam khác chấm PASS/FAIL cho việc REVIEW_REQUIRED (vai reviewer theo nhiệm vụ).",
     "inputSchema": {"type": "object", "properties": {"task_id": _STR, "verdict": {"enum": ["PASS", "FAIL"]},
                                                      "note": {"type": "string", "maxLength": 2000}},
                     "required": ["task_id", "verdict"], "additionalProperties": False}},
    {"name": "tra_cuu_id", "title": "Tra cứu ID hiện hữu",
     "description": "Tra ID trong Registry 9397 (Registry_SBT_Co_So, Ma trận nền tảng 111) và mã điều phối; cho biết "
                    "đã tìm ở đâu và Team chủ nhà nếu đã dựng. Chỉ đọc, không cấp ID mới.",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string", "pattern": "^[0-9]{1,256}$"}},
                     "required": ["id"], "additionalProperties": False},
     "annotations": {"readOnlyHint": True}},
]
_NAMES = {t["name"] for t in TOOLS}
_SCHEMA = {t["name"]: t["inputSchema"] for t in TOOLS}


def mount(app, *, principal: Callable[[str], Any], goi: dict[str, Callable]) -> None:
    """principal(authorization) -> người gọi (đã kiểm token tác nhân) hoặc HTTPException.
    goi: tên công cụ -> hàm(p, args) gọi đúng hàm /gw3 gốc."""

    def _rpc(id_, result=None, error=None):
        body = {"jsonrpc": "2.0", "id": id_}
        body["error" if error is not None else "result"] = error if error is not None else result
        return body

    @app.get("/gw3/mcp")
    def mcp_get() -> Response:
        return Response(status_code=405, headers={"Allow": "POST"})       # không mở luồng SSE

    @app.post("/gw3/mcp")
    async def mcp_post(request: Request):
        auth = request.headers.get("authorization", "")
        tok = auth.removeprefix("Bearer ").strip()
        if not tok.startswith("cfpa_"):
            return JSONResponse({"detail": "Cổng MCP chỉ nhận token riêng của tác nhân"}, status_code=401,
                                headers={"WWW-Authenticate": "Bearer"})
        try:
            p = principal(auth)
        except HTTPException as e:
            return JSONResponse({"detail": e.detail}, status_code=e.status_code)
        try:
            msg = json.loads(await request.body())
        except ValueError:
            return JSONResponse(_rpc(None, error={"code": -32700, "message": "JSON không hợp lệ"}), status_code=400)
        if isinstance(msg, list) or not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return JSONResponse(_rpc(None, error={"code": -32600, "message": "Chỉ nhận một yêu cầu JSON-RPC 2.0"}),
                                status_code=400)
        method, id_ = msg.get("method"), msg.get("id")
        if id_ is None:                                     # thông báo (vd notifications/initialized)
            return Response(status_code=202)
        if method == "initialize":
            return _rpc(id_, {"protocolVersion": PROTOCOL, "capabilities": {"tools": {"listChanged": False}},
                              "serverInfo": {"name": "cfp-gw3-6788", "version": "1"},
                              "instructions": "Gateway 3.0 Sandbox. Gọi nhan_viec mỗi vài giây; xác nhận rồi làm việc "
                                              "trong hộp việc; nộp kết quả đúng fence. Không tự ACK."})
        if method == "ping":
            return _rpc(id_, {})
        if method == "tools/list":
            return _rpc(id_, {"tools": TOOLS})
        if method != "tools/call":
            return _rpc(id_, error={"code": -32601, "message": f"Không có phương thức {method!r}"})
        prm = msg.get("params") or {}
        name, args = prm.get("name"), prm.get("arguments") or {}
        if name not in _NAMES or not isinstance(args, dict):
            return _rpc(id_, error={"code": -32602, "message": f"Không có công cụ {name!r}"})
        sch = _SCHEMA[name]
        la = sorted(set(args) - set(sch.get("properties", {})))
        thieu = [k for k in sch.get("required", []) if k not in args]
        if la or thieu:          # đúng lược đồ: không có tham số lạ (vd tên tác nhân khác), không thiếu tham số
            return _rpc(id_, error={"code": -32602, "message": f"Tham số lạ {la} hoặc thiếu {thieu}"})
        try:
            out = goi[name](p, args)
            err = False
        except HTTPException as e:
            out, err = {"ma": e.status_code, "loi": e.detail}, True
        except (TypeError, ValueError) as e:
            out, err = {"ma": 422, "loi": str(e)[:300]}, True
        return _rpc(id_, {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}],
                          "structuredContent": out, "isError": err})
