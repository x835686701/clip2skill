# -*- coding: utf-8 -*-
"""用于在知识库目录生成独立的 kb_mcp_stdio.py（纯标准库、零第三方依赖）"""

STDIO_SERVER_TEMPLATE = r'''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Clip2Skill (技炼) - 独立检索与 MCP 服务（由 Clip2Skill 桌面软件自动生成）
用法：
  1) MCP stdio 服务（供 Claude Code / Cursor 等接入）：
     python kb_mcp_stdio.py
  2) 命令行搜索（供任何会执行命令的 AI 或人使用）：
     python kb_mcp_stdio.py --search "关键词" [--limit 5] [--full]
"""
import io
import json
import os
import re
import sys

DEFAULT_KB_ROOT = r"__KB_ROOT_PLACEHOLDER__"


def get_kb_root():
    if "--kb-root" in sys.argv:
        i = sys.argv.index("--kb-root")
        if i + 1 < len(sys.argv):
            return os.path.abspath(sys.argv[i + 1])
    return DEFAULT_KB_ROOT


def _parse_frontmatter(text):
    meta = {}
    body = text
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            block = text[3:end].strip("\n")
            body = text[end + 4:].lstrip("\r\n")
            for line in block.splitlines():
                if ":" not in line:
                    continue
                k, v = line.split(":", 1)
                k, v = k.strip(), v.strip()
                if v.startswith('"') or v.startswith("[") or v.startswith("{"):
                    try:
                        meta[k] = json.loads(v)
                        continue
                    except Exception:
                        pass
                meta[k] = v.strip('"')
    return meta, body


def _unwrap(v):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except Exception:
            return v
    return v


def list_skills(kb_root, category=None):
    base = os.path.join(kb_root, "skills")
    out = []
    if not os.path.isdir(base):
        return out
    for root, _, files in os.walk(base):
        for fn in files:
            if not fn.lower().endswith(".md"):
                continue
            p = os.path.join(root, fn)
            try:
                with open(p, "r", encoding="utf-8", errors="replace") as f:
                    txt = f.read()
                meta, body = _parse_frontmatter(txt)
                cat = str(meta.get("category") or os.path.basename(os.path.dirname(p)) or "其他")
                if category and category != "全部" and cat != category:
                    continue
                title = str(meta.get("title") or os.path.splitext(fn)[0])
                tags = _unwrap(meta.get("tags", []))
                if isinstance(tags, str):
                    tags = [t.strip() for t in re.split(r"[,，]", tags) if t.strip()]
                summary = str(meta.get("summary") or "")
                if not summary:
                    m = re.search(r"一句话总结[：:]\*?\*?\s*(.+)", body)
                    summary = m.group(1).strip().rstrip("*") if m else body.strip()[:120]
                try:
                    score_val = int(meta.get("value_score") or 7)
                except Exception:
                    score_val = 7
                out.append({
                    "id": str(meta.get("id") or fn),
                    "title": title,
                    "category": cat,
                    "tags": tags if isinstance(tags, list) else [],
                    "summary": summary,
                    "value_score": score_val,
                    "source_url": str(meta.get("source_url") or ""),
                    "author": str(meta.get("author") or ""),
                    "created_at": str(meta.get("created_at") or ""),
                    "path": p,
                    "body": body,
                    "raw": txt,
                })
            except Exception:
                continue
    out.sort(key=lambda x: (x.get("created_at") or "", x.get("title") or ""), reverse=True)
    return out


STOP_WORDS = re.compile(r"(怎么做|怎么做|如何|怎么|什么|哪些|怎样|有没有|帮我|我想|我要|一个|可以|能不能|请问|一下|教程|方法|的|了|和|与|在|用|做|关于)")


def _tokens(query):
    q = (query or "").lower().strip()
    if not q:
        return [], ""
    toks = {}
    for w in re.findall(r"[a-z0-9_+#.-]{2,}", q):
        toks[w] = 4
    cleaned = STOP_WORDS.sub(" ", q)
    for seg in re.findall(r"[\u4e00-\u9fff]+", cleaned):
        if len(seg) >= 2:
            toks[seg] = 6
            if len(seg) > 4:
                for i in range(len(seg) - 1):
                    bg = seg[i:i+2]
                    toks.setdefault(bg, 2)
    return [(t, w) for t, w in toks.items()], q


def search_skills(kb_root, query, limit=5, category=None):
    items = list_skills(kb_root, category)
    toks, raw_q = _tokens(query)
    if not raw_q:
        return items[:limit]
    scored = []
    for it in items:
        title = it["title"].lower()
        tags = " ".join(str(t) for t in it["tags"]).lower()
        summary = it["summary"].lower()
        cat = it["category"].lower()
        body = it["body"].lower()
        score = 0.0
        if raw_q and raw_q in title:
            score += 30
        elif raw_q and raw_q in tags:
            score += 20
        for t, w in toks:
            if t in title:
                score += w * 2.5
            if t in tags:
                score += w * 2.5
            if t in summary:
                score += w * 1.5
            if t in cat:
                score += w
            cnt = body.count(t)
            if cnt:
                score += min(cnt, 10) * (w * 0.25)
        if score > 0:
            rec = dict(it)
            rec["score"] = round(score, 2)
            scored.append(rec)
    scored.sort(key=lambda x: (-x["score"], -x["value_score"]))
    return scored[:limit]


def read_skill(kb_root, identifier):
    identifier = str(identifier or "").strip()
    if not identifier:
        return None
    items = list_skills(kb_root)
    for it in items:
        if it["id"] == identifier or it["title"] == identifier or os.path.basename(it["path"]) == identifier:
            return it
    low = identifier.lower()
    for it in items:
        if low in it["title"].lower():
            return it
    return None


def _fmt_brief(r):
    return (
        f"[{r['id']}] {r['title']}\n"
        f"分类：{r['category']} | 价值评分：{r['value_score']}/10 | 标签：{', '.join(str(t) for t in r['tags'])}\n"
        f"摘要：{r['summary']}\n"
        f"文件：{r['path']}"
        + (f"\n来源：{r['source_url']}" if r.get("source_url") else "")
    )


def tool_search(query, limit=5, category=None):
    kb_root = get_kb_root()
    res = search_skills(kb_root, query, int(limit or 5), category)
    if not res:
        return f"知识库（{kb_root}）中未检索到与「{query}」匹配的技能文档。"
    parts = []
    for r in res:
        parts.append(_fmt_brief(r) + "\n\n" + r["raw"].strip())
    return ("\n\n" + "=" * 60 + "\n\n").join(parts)


def tool_get(identifier):
    r = read_skill(get_kb_root(), identifier)
    if not r:
        return f"未找到技能文档：{identifier}"
    return r["raw"]


def tool_list_categories():
    items = list_skills(get_kb_root())
    cats = {}
    for it in items:
        cats[it["category"]] = cats.get(it["category"], 0) + 1
    return json.dumps({"kb_root": get_kb_root(), "total": len(items), "categories": cats}, ensure_ascii=False, indent=2)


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


def _handle_rpc(req):
    method = req.get("method")
    rid = req.get("id")
    params = req.get("params") or {}
    is_notify = rid is None

    def ok(result):
        return None if is_notify else {"jsonrpc": "2.0", "id": rid, "result": result}

    def err(code, msg):
        return None if is_notify else {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": msg}}

    if method == "initialize":
        pv = params.get("protocolVersion") or "2024-11-05"
        return ok({
            "protocolVersion": pv,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "clip2skill", "version": "0.1.0"},
        })
    if method == "ping":
        return ok({})
    if method and method.startswith("notifications/"):
        return None
    if method == "tools/list":
        return ok({"tools": TOOLS_DEF})
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            if name == "search_skills":
                text = tool_search(args.get("query") or "", args.get("limit") or 5, args.get("category"))
            elif name == "get_skill":
                text = tool_get(args.get("identifier") or args.get("id") or args.get("title") or "")
            elif name == "list_categories":
                text = tool_list_categories()
            else:
                return err(-32602, f"未知工具: {name}")
            return ok({"content": [{"type": "text", "text": text}], "isError": False})
        except Exception as e:
            return ok({"content": [{"type": "text", "text": f"执行出错：{e}"}], "isError": True})
    if method == "resources/list":
        return ok({"resources": []})
    if method == "prompts/list":
        return ok({"prompts": []})
    if is_notify:
        return None
    return err(-32601, f"Method not found: {method}")


def run_stdio():
    # Windows 下强制 UTF-8 且禁止 stdout 打印任何非协议内容
    inp = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8", errors="replace") if hasattr(sys.stdin, "buffer") else sys.stdin
    out = sys.stdout.buffer if hasattr(sys.stdout, "buffer") else sys.stdout
    for line in inp:
        line = line.strip()
        if not line:
            continue
        # 兼容 LSP Content-Length 头（若客户端使用）
        if line.lower().startswith("content-length:"):
            length = int(line.split(":", 1)[1].strip())
            inp.readline()
            payload = inp.read(length)
            try:
                req = json.loads(payload)
            except Exception:
                continue
            resp = _handle_rpc(req)
            if resp is not None:
                data = json.dumps(resp, ensure_ascii=False).encode("utf-8")
                out.write(f"Content-Length: {len(data)}\r\n\r\n".encode("ascii") + data)
                out.flush()
            continue
        try:
            msg = json.loads(line)
        except Exception:
            continue
        reqs = msg if isinstance(msg, list) else [msg]
        resp_list = []
        for r in reqs:
            if isinstance(r, dict):
                ans = _handle_rpc(r)
                if ans is not None:
                    resp_list.append(ans)
        if resp_list:
            payload = resp_list if isinstance(msg, list) else resp_list[0]
            out.write((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
            out.flush()


def _write_line(text=""):
    # 显式按 UTF-8 字节写出，避免非中文 Windows（如英文系统 cp1252/charmap）打印中文报错
    s = str(text) + "\n"
    buf = getattr(sys.stdout, "buffer", None)
    if buf is not None:
        buf.write(s.encode("utf-8", errors="replace"))
        buf.flush()
    elif sys.stdout is not None:
        sys.stdout.write(s)


def main():
    if "--search" in sys.argv:
        i = sys.argv.index("--search")
        q = sys.argv[i + 1] if i + 1 < len(sys.argv) else ""
        limit = 5
        if "--limit" in sys.argv:
            j = sys.argv.index("--limit")
            try:
                if j + 1 < len(sys.argv):
                    limit = int(sys.argv[j + 1])
            except Exception:
                limit = 5
        res = search_skills(get_kb_root(), q, limit)
        if not res:
            _write_line(f"未检索到与「{q}」相关的技能文档。")
            return
        for idx, r in enumerate(res, 1):
            _write_line(f"=== 结果 {idx} ===")
            _write_line(_fmt_brief(r))
            if "--full" in sys.argv:
                _write_line("\n" + r["raw"])
            _write_line()
        return
    run_stdio()


if __name__ == "__main__":
    main()
'''
