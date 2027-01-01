# -*- coding: utf-8 -*-
"""本地 HTTP REST 与 MCP Streamable HTTP 服务（仅绑定 127.0.0.1）"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from config import APP_ID, APP_VERSION
from kb import list_skills, read_skill, search_skills


TOOLS_DEF = [
    {
        "name": "search_skills",
        "description": "在执行任务前检索本地抖音技能知识库，查找可复用的方法论、操作规范、提示词模板和避坑经验。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "任务关键词或自然语言问题，如「Godot 转盘抽奖」"},
                "limit": {"type": "integer", "description": "返回前几条完整技能文档，默认 5", "default": 5},
                "category": {"type": "string", "description": "可选分类过滤，如 编程开发 / AI工具与提示词"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_skill",
        "description": "按文档 ID、标题或文件名读取某一篇技能文档的完整 Markdown 内容。",
        "inputSchema": {
            "type": "object",
            "properties": {"identifier": {"type": "string", "description": "文档 ID 或标题"}},
            "required": ["identifier"],
        },
    },
    {
        "name": "list_categories",
        "description": "列出当前技能知识库中的全部分类及每个分类的文档数量。",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _brief(r):
    return {
        "id": r["id"],
        "title": r["title"],
        "category": r["category"],
        "tags": r["tags"],
        "summary": r["summary"],
        "value_score": r["value_score"],
        "source_url": r["source_url"],
        "author": r["author"],
        "created_at": r["created_at"],
        "path": r["path"],
        "score": r.get("score"),
    }


def _full_text(r):
    return (
        f"[{r['id']}] {r['title']}（分类：{r['category']}，评分 {r['value_score']}/10）\n\n"
        + r["raw"]
    )


class KnowledgeHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address, kb_root_getter):
        self.kb_root_getter = kb_root_getter
        super().__init__(server_address, _Handler)


class _Handler(BaseHTTPRequestHandler):
    server_version = f"Clip2Skill/{APP_VERSION}"

    def log_message(self, fmt, *args):
        pass  # 静默访问日志，避免刷屏或泄露查询内容

    def _origin_ok(self):
        origin = self.headers.get("Origin")
        if not origin:
            return True
        try:
            host = (urlparse(origin).hostname or "").lower()
        except Exception:
            return False
        return host in ("localhost", "127.0.0.1", "::1")

    @staticmethod
    def _bounded_int(raw, default: int, lo: int, hi: int) -> int:
        try:
            v = int(raw)
        except Exception:
            return default
        return max(lo, min(hi, v))

    def _send(self, status, body_bytes=b"", content_type="application/json; charset=utf-8", extra_headers=None):
        self.send_response(status)
        if content_type:
            self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body_bytes)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Mcp-Session-Id, MCP-Protocol-Version, Last-Event-ID")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Expose-Headers", "Mcp-Session-Id")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        if body_bytes:
            self.wfile.write(body_bytes)

    def _send_json(self, obj, status=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send(status, data)

    def do_OPTIONS(self):
        if not self._origin_ok():
            self._send_json({"error": "forbidden origin"}, 403)
            return
        self._send(204, b"", content_type=None)

    def do_GET(self):
        if not self._origin_ok():
            self._send_json({"error": "forbidden origin"}, 403)
            return
        p = urlparse(self.path)
        kb_root = self.server.kb_root_getter()
        qs = parse_qs(p.query)

        if p.path in ("/", "/api/health"):
            count = len(list_skills(kb_root, limit=100000))
            self._send_json({
                "ok": True,
                "service": APP_ID,
                "version": APP_VERSION,
                "kb_root": kb_root,
                "count": count,
                "endpoints": ["/api/search?q=...", "/api/doc?id=...", "POST /mcp"],
            })
            return

        if p.path == "/api/search":
            q = (qs.get("q") or [""])[0]
            limit = self._bounded_int((qs.get("limit") or ["5"])[0], 5, 1, 30)
            cat = (qs.get("category") or [""])[0] or None
            full = (qs.get("full") or [""])[0] in ("1", "true", "yes")
            items = search_skills(kb_root, q, limit, cat)
            results = []
            for r in items:
                d = _brief(r)
                if full:
                    d["content"] = _full_text(r)
                results.append(d)
            self._send_json({"ok": True, "query": q, "count": len(results), "results": results})
            return

        if p.path == "/api/doc":
            ident = (qs.get("id") or qs.get("identifier") or qs.get("title") or qs.get("path") or [""])[0]
            r = read_skill(kb_root, ident)
            if not r:
                self._send_json({"ok": False, "error": f"未找到文档：{ident}"}, 404)
                return
            d = _brief(r)
            d["content"] = _full_text(r)
            self._send_json({"ok": True, "doc": d})
            return

        if p.path == "/mcp":
            # 无状态 Streamable HTTP 服务不提供 SSE 长轮询流，按 MCP 规范返回 405
            self._send_json({"jsonrpc": "2.0", "error": {"code": -32000, "message": "SSE stream not supported; use POST /mcp"}}, 405)
            return

        self._send_json({"ok": False, "error": "not found"}, 404)

    def do_POST(self):
        if not self._origin_ok():
            self._send_json({"error": "forbidden origin"}, 403)
            return
        p = urlparse(self.path)
        if p.path != "/mcp":
            self._send_json({"ok": False, "error": "not found"}, 404)
            return

        try:
            length = int(self.headers.get("Content-Length") or 0)
        except Exception:
            length = 0
        if length <= 0 or length > 10 * 1024 * 1024:
            self._send_json({"jsonrpc": "2.0", "error": {"code": -32700, "message": "Invalid Content-Length"}}, 400)
            return
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            self._send_json({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}, 400)
            return

        session_id = self.headers.get("Mcp-Session-Id")
        extra = {"Mcp-Session-Id": session_id} if session_id else {}
        kb_root = self.server.kb_root_getter()

        if isinstance(payload, list):
            answers = [a for a in (_handle_rpc(r, kb_root) for r in payload if isinstance(r, dict)) if a is not None]
            if not answers:
                self._send(202, b"", content_type=None, extra_headers=extra)
            else:
                self._send(200, json.dumps(answers, ensure_ascii=False).encode("utf-8"), extra_headers=extra)
            return

        if not isinstance(payload, dict):
            self._send_json({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}, 400)
            return

        resp = _handle_rpc(payload, kb_root)
        if resp is None:
            self._send(202, b"", content_type=None, extra_headers=extra)
        else:
            sid_extra = dict(extra)
            if payload.get("method") == "initialize" and not sid_extra.get("Mcp-Session-Id"):
                # 无状态服务无需强制 session，但部分客户端读取该头；给一个稳定会话标识即可
                sid_extra["Mcp-Session-Id"] = "kb-session"
            self._send(200, json.dumps(resp, ensure_ascii=False).encode("utf-8"), extra_headers=sid_extra)


def _handle_rpc(req: dict, kb_root: str):
    method = req.get("method")
    rid = req.get("id")
    params = req.get("params") or {}
    is_notify = rid is None

    def ok(result):
        return None if is_notify else {"jsonrpc": "2.0", "id": rid, "result": result}

    def err(code, msg):
        return None if is_notify else {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": msg}}

    try:
        if method == "initialize":
            pv = params.get("protocolVersion") or "2024-11-05"
            return ok({
                "protocolVersion": pv,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": APP_ID, "version": APP_VERSION},
            })
        if method == "ping":
            return ok({})
        if method and method.startswith("notifications/"):
            return None
        if method == "tools/list":
            return ok({"tools": TOOLS_DEF})
        if method == "resources/list":
            return ok({"resources": []})
        if method == "prompts/list":
            return ok({"prompts": []})
        if method == "tools/call":
            name = params.get("name")
            args = params.get("arguments") or {}
            if name == "search_skills":
                q = args.get("query") or ""
                try:
                    limit = int(args.get("limit") or 5)
                except Exception:
                    limit = 5
                cat = args.get("category")
                res = search_skills(kb_root, q, max(1, min(20, limit)), cat)
                if not res:
                    text = f"知识库（{kb_root}）中未检索到与「{q}」匹配的技能文档。"
                else:
                    text = ("\n\n" + "=" * 60 + "\n\n").join(_full_text(r) for r in res)
                return ok({"content": [{"type": "text", "text": text}], "isError": False})
            if name == "get_skill":
                ident = args.get("identifier") or args.get("id") or args.get("title") or ""
                r = read_skill(kb_root, ident)
                text = _full_text(r) if r else f"未找到技能文档：{ident}"
                return ok({"content": [{"type": "text", "text": text}], "isError": False})
            if name == "list_categories":
                items = list_skills(kb_root)
                cats = {}
                for it in items:
                    cats[it["category"]] = cats.get(it["category"], 0) + 1
                return ok({"content": [{"type": "text", "text": json.dumps({"kb_root": kb_root, "total": len(items), "categories": cats}, ensure_ascii=False, indent=2)}], "isError": False})
            return err(-32602, f"Unknown tool: {name}")
    except Exception as e:
        if is_notify:
            return None
        if method == "tools/call":
            return ok({"content": [{"type": "text", "text": f"工具执行异常：{e}"}], "isError": True})
        return err(-32603, str(e))

    if is_notify:
        return None
    return err(-32601, f"Method not found: {method}")


class LocalServiceManager:
    """管理后台本地服务，支持端口自动避让"""

    def __init__(self, kb_root_getter):
        self.kb_root_getter = kb_root_getter
        self.httpd = None
        self.thread = None
        self.port = None

    def is_running(self) -> bool:
        return self.httpd is not None

    def start(self, preferred_port: int) -> int:
        if self.httpd is not None:
            return self.port
        last_err = None
        for port in range(int(preferred_port), int(preferred_port) + 10):
            try:
                httpd = KnowledgeHTTPServer(("127.0.0.1", port), self.kb_root_getter)
                self.httpd = httpd
                self.port = port
                self.thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.3}, daemon=True)
                self.thread.start()
                return port
            except OSError as e:
                last_err = e
                continue
        raise RuntimeError(f"端口 {preferred_port}~{int(preferred_port)+9} 均被占用，无法启动本地服务：{last_err}")

    def stop(self):
        if self.httpd is not None:
            try:
                self.httpd.shutdown()
            except Exception:
                pass
            try:
                self.httpd.server_close()
            except Exception:
                pass
            self.httpd = None
            self.thread = None
            self.port = None
