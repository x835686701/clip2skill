# -*- coding: utf-8 -*-
"""供打包后的 exe 通过 --mcp-stdio 直接充当 MCP 标准输入输出服务"""
import io
import json
import sys

from kb import list_skills, read_skill, search_skills
from config import APP_ID, APP_VERSION

TOOLS = [
    {
        "name": "search_skills",
        "description": "检索本地技能知识库，返回匹配的技能规范全文。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "default": 5},
                "category": {"type": "string"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_skill",
        "description": "按文档 ID 或标题读取完整技能文档。",
        "inputSchema": {
            "type": "object",
            "properties": {"identifier": {"type": "string"}},
            "required": ["identifier"],
        },
    },
    {
        "name": "list_categories",
        "description": "列出知识库分类与文档数量。",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _ensure_streams():
    # PyInstaller --noconsole 打包时 sys.stdin/sys.stdout 为 None，但子进程管道 fd 0/1 已继承
    try:
        if sys.stdin is None or getattr(sys.stdin, "closed", True):
            sys.stdin = io.TextIOWrapper(open(0, "rb", closefd=False), encoding="utf-8", errors="replace")
        else:
            sys.stdin.reconfigure(encoding="utf-8", errors="replace") if hasattr(sys.stdin, "reconfigure") else None
    except Exception:
        try:
            sys.stdin = io.TextIOWrapper(open(0, "rb", closefd=False), encoding="utf-8", errors="replace")
        except Exception:
            pass
    try:
        if sys.stdout is None or getattr(sys.stdout, "closed", True):
            sys.stdout = io.TextIOWrapper(open(1, "wb", closefd=False), encoding="utf-8")
        else:
            sys.stdout.reconfigure(encoding="utf-8") if hasattr(sys.stdout, "reconfigure") else None
    except Exception:
        try:
            sys.stdout = io.TextIOWrapper(open(1, "wb", closefd=False), encoding="utf-8")
        except Exception:
            pass


def _full(r):
    return f"[{r['id']}] {r['title']}（{r['category']}，评分 {r['value_score']}/10）\n\n" + r["raw"]


def handle_rpc(req, kb_root):
    method = req.get("method")
    rid = req.get("id")
    params = req.get("params") or {}
    notify = rid is None

    def ok(res):
        return None if notify else {"jsonrpc": "2.0", "id": rid, "result": res}

    def err(code, msg):
        return None if notify else {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": msg}}

    if method == "initialize":
        return ok({
            "protocolVersion": params.get("protocolVersion") or "2024-11-05",
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": APP_ID, "version": APP_VERSION},
        })
    if method == "ping":
        return ok({})
    if method and method.startswith("notifications/"):
        return None
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            if name == "search_skills":
                items = search_skills(kb_root, args.get("query") or "", int(args.get("limit") or 5), args.get("category"))
                text = ("\n\n" + "=" * 60 + "\n\n").join(_full(r) for r in items) if items else f"未检索到与「{args.get('query')}」相关的技能文档。"
            elif name == "get_skill":
                r = read_skill(kb_root, args.get("identifier") or "")
                text = _full(r) if r else "未找到指定技能文档。"
            elif name == "list_categories":
                items = list_skills(kb_root)
                cats = {}
                for it in items:
                    cats[it["category"]] = cats.get(it["category"], 0) + 1
                text = json.dumps({"kb_root": kb_root, "total": len(items), "categories": cats}, ensure_ascii=False, indent=2)
            else:
                return err(-32602, f"Unknown tool {name}")
            return ok({"content": [{"type": "text", "text": text}], "isError": False})
        except Exception as e:
            return ok({"content": [{"type": "text", "text": f"执行失败：{e}"}], "isError": True})
    if method == "resources/list":
        return ok({"resources": []})
    if method == "prompts/list":
        return ok({"prompts": []})
    if notify:
        return None
    return err(-32601, f"Method not found: {method}")


def run_mcp_stdio(kb_root_getter):
    _ensure_streams()
    out_bin = open(1, "wb", closefd=False)
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        if line.lower().startswith("content-length:"):
            try:
                n = int(line.split(":", 1)[1].strip())
                sys.stdin.readline()
                req = json.loads(sys.stdin.read(n))
            except Exception:
                continue
            resp = handle_rpc(req, kb_root_getter())
            if resp is not None:
                b = json.dumps(resp, ensure_ascii=False).encode("utf-8")
                out_bin.write(f"Content-Length: {len(b)}\r\n\r\n".encode("ascii") + b)
                out_bin.flush()
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue
        resp = handle_rpc(req, kb_root_getter()) if isinstance(req, dict) else None
        if resp is not None:
            out_bin.write((json.dumps(resp, ensure_ascii=False) + "\n").encode("utf-8"))
            out_bin.flush()
