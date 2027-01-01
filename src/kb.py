# -*- coding: utf-8 -*-
"""知识库目录结构、技能文档渲染、去重、检索与辅助接入文件生成"""
import datetime
import hashlib
import json
import os
import re

from mcp_stdio_template import STDIO_SERVER_TEMPLATE


class DuplicateError(Exception):
    def __init__(self, message: str, existing_path: str = ""):
        super().__init__(message)
        self.existing_path = existing_path


def ensure_kb_structure(kb_root: str) -> None:
    kb_root = os.path.abspath(os.path.expanduser(kb_root))
    os.makedirs(os.path.join(kb_root, "skills"), exist_ok=True)
    os.makedirs(os.path.join(kb_root, "raw"), exist_ok=True)


def _dedup_file(kb_root: str) -> str:
    return os.path.join(kb_root, ".kb_dedup.json")


def _load_dedup(kb_root: str) -> dict:
    p = _dedup_file(kb_root)
    if os.path.isfile(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {}


def _save_dedup(kb_root: str, d: dict) -> None:
    p = _dedup_file(kb_root)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def check_duplicate(kb_root: str, source_key: str):
    if not source_key:
        return None
    d = _load_dedup(kb_root)
    info = d.get(source_key)
    if info and isinstance(info, dict):
        p = info.get("path") or ""
        if p and os.path.isfile(p):
            return p
    return None


def source_key_for_text(text: str) -> str:
    return "text:" + hashlib.sha1((text or "")[:8000].encode("utf-8", errors="ignore")).hexdigest()


def _safe_filename(name: str, maxlen: int = 48) -> str:
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name or "")
    s = re.sub(r"\s+", " ", s).strip().rstrip(".")
    return (s[:maxlen].strip() or "未命名技能")


def _json_str(v) -> str:
    return json.dumps(v if v is not None else "", ensure_ascii=False)


def render_markdown(skill: dict, meta: dict, doc_id: str, rel_raw_path: str, created_at: str) -> str:
    tags_json = json.dumps(skill.get("tags") or [], ensure_ascii=False)
    lines = [
        "---",
        f"id: {_json_str(doc_id)}",
        f"title: {_json_str(skill.get('title'))}",
        f"category: {_json_str(skill.get('category'))}",
        f"tags: {tags_json}",
        f"value_score: {int(skill.get('value_score') or 7)}",
        f"summary: {_json_str(skill.get('summary'))}",
        f"source_type: {_json_str(meta.get('source_type') or '')}",
        f"source_url: {_json_str(meta.get('source_url') or '')}",
        f"author: {_json_str(meta.get('author') or '')}",
        f"transcript_source: {_json_str(meta.get('transcript_source') or '')}",
        f"created_at: {_json_str(created_at)}",
        "---",
        "",
        f"# {skill.get('title')}",
        "",
        f"> **一句话总结**：{skill.get('summary') or '（无）'}",
        "",
        f"**分类**：{skill.get('category')}　|　**标签**：{'、'.join(str(t) for t in (skill.get('tags') or []))}　|　**价值评分**：{skill.get('value_score')}/10",
        "",
    ]

    def add_list(title, items):
        if items:
            lines.append(f"## {title}")
            lines.append("")
            for it in items:
                lines.append(f"- {it}")
            lines.append("")

    add_list("适用场景", skill.get("scenarios"))
    add_list("核心规则与原理", skill.get("principles"))

    steps = skill.get("steps") or []
    if steps:
        lines.append("## 执行步骤")
        lines.append("")
        for i, st in enumerate(steps, 1):
            if isinstance(st, dict):
                nm = st.get("name") or f"步骤 {i}"
                dt = st.get("detail") or ""
                lines.append(f"{i}. **{nm}**" + (f"：{dt}" if dt else ""))
            else:
                lines.append(f"{i}. {st}")
        lines.append("")

    tmpl = (skill.get("templates") or "").strip()
    if tmpl:
        lang = "python" if ("def " in tmpl or "import " in tmpl) else ("bash" if tmpl.strip().startswith(("#!", "$ ", "pip ", "python ")) else "text")
        fence = "````" if "```" in tmpl else "```"
        lines.extend([f"## 代码 / 提示词 / 命令模板", "", f"{fence}{lang}", tmpl, fence, ""])

    add_list("避坑指南与前提条件", skill.get("pitfalls"))

    checklist = skill.get("checklist") or []
    if checklist:
        lines.extend(["## 验收检查清单", ""])
        for c in checklist:
            lines.append(f"- [ ] {c}")
        lines.append("")

    lines.extend([
        "---",
        "## 来源与原始材料",
        "",
        f"- 来源类型：{meta.get('source_type') or '未知'}",
        f"- 原作者：{meta.get('author') or '未知'}",
        f"- 原片链接：{meta.get('source_url') or '本地/手动输入（无链接）'}",
        f"- 文案获取方式：{meta.get('transcript_source') or '未知'}",
        f"- 原始转写/文案全文：{'[' + rel_raw_path + '](' + rel_raw_path.replace(chr(92), '/') + ')' if rel_raw_path else '见下方摘要'}",
        "",
        f"> 原片配文：{meta.get('desc') or '（无）'}",
        "",
    ])
    return "\n".join(lines)


def save_skill(kb_root: str, skill: dict, meta: dict, transcript: str, source_key: str = "", force: bool = False):
    kb_root = os.path.abspath(os.path.expanduser(kb_root))
    ensure_kb_structure(kb_root)

    if source_key and not force:
        existing = check_duplicate(kb_root, source_key)
        if existing:
            raise DuplicateError(f"该来源已生成过技能文档，已自动跳过：\n{existing}", existing)

    now = datetime.datetime.now()
    created_at = now.strftime("%Y-%m-%d %H:%M")
    stamp = now.strftime("%Y%m%d")
    uid = hashlib.sha1(f"{source_key}|{time_ns()}|{skill.get('title')}".encode("utf-8")).hexdigest()[:6]
    doc_id = f"sk_{stamp}_{uid}"
    short_id = uid

    category = skill.get("category") or "其他"
    cat_dir = os.path.join(kb_root, "skills", _safe_filename(category, 30))
    os.makedirs(cat_dir, exist_ok=True)
    fn_title = _safe_filename(skill.get("title") or "未命名技能")
    md_filename = f"{stamp}_{fn_title}_{short_id}.md"
    md_path = os.path.join(cat_dir, md_filename)

    raw_path = ""
    rel_raw_path = ""
    if transcript:
        raw_dir = os.path.join(kb_root, "raw")
        raw_filename = f"{doc_id}_{fn_title}.txt"
        raw_path = os.path.join(raw_dir, raw_filename)
        raw_header = (
            f"标题：{skill.get('title')}\n作者：{meta.get('author') or ''}\n"
            f"来源：{meta.get('source_url') or ''}\n作品ID：{meta.get('aweme_id') or ''}\n"
            f"转写方式：{meta.get('transcript_source') or ''}\n生成时间：{created_at}\n"
            + "=" * 60 + "\n\n"
        )
        with open(raw_path, "w", encoding="utf-8") as f:
            f.write(raw_header + (transcript or ""))
        rel_raw_path = os.path.relpath(raw_path, os.path.dirname(md_path))

    content = render_markdown(skill, meta, doc_id, rel_raw_path, created_at)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(content)

    if source_key:
        d = _load_dedup(kb_root)
        d[source_key] = {"path": md_path, "doc_id": doc_id, "created_at": created_at}
        _save_dedup(kb_root, d)

    return doc_id, md_path, raw_path


def time_ns() -> int:
    import time
    return time.time_ns()


def _parse_md(path: str, kb_root: str):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        txt = f.read()
    meta = {}
    body = txt
    if txt.startswith("---"):
        end = txt.find("\n---", 3)
        if end != -1:
            block = txt[3:end].strip("\n")
            body = txt[end + 4:].lstrip("\r\n")
            for line in block.splitlines():
                if ":" not in line:
                    continue
                k, v = line.split(":", 1)
                k, v = k.strip(), v.strip()
                if v.startswith('"') or v.startswith("["):
                    try:
                        meta[k] = json.loads(v)
                        continue
                    except Exception:
                        pass
                meta[k] = v.strip('"')
    rel = os.path.relpath(path, kb_root)
    tags = meta.get("tags", [])
    if isinstance(tags, str):
        try:
            tags = json.loads(tags)
        except Exception:
            tags = [t.strip() for t in re.split(r"[,，]", tags) if t.strip()]
    if not isinstance(tags, list):
        tags = [str(tags)] if tags else []
    summary = str(meta.get("summary") or "")
    if not summary:
        m = re.search(r"一句话总结[：:]\*?\*?\s*(.+)", body)
        summary = m.group(1).strip().rstrip("*") if m else body.strip()[:120]
    try:
        score_val = int(meta.get("value_score") or 7)
    except Exception:
        score_val = 7
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        mtime = 0
    return {
        "id": str(meta.get("id") or os.path.splitext(os.path.basename(path))[0]),
        "title": str(meta.get("title") or os.path.splitext(os.path.basename(path))[0]),
        "category": str(meta.get("category") or os.path.basename(os.path.dirname(path)) or "其他"),
        "tags": [str(t) for t in tags],
        "summary": summary,
        "value_score": score_val,
        "source_url": str(meta.get("source_url") or ""),
        "author": str(meta.get("author") or ""),
        "created_at": str(meta.get("created_at") or ""),
        "mtime": mtime,
        "path": path,
        "rel_path": rel,
        "raw": txt,
        "body": body,
    }


def list_skills(kb_root: str, category: str = None, limit: int = 2000) -> list:
    kb_root = os.path.abspath(os.path.expanduser(kb_root))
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
                rec = _parse_md(p, kb_root)
                if category and category not in ("全部", "自动分类") and rec["category"] != category:
                    continue
                out.append(rec)
            except Exception:
                continue
    out.sort(key=lambda x: (x.get("created_at") or "", x.get("mtime") or 0), reverse=True)
    return out[:limit]


def read_skill(kb_root: str, identifier: str):
    identifier = (identifier or "").strip()
    if not identifier:
        return None
    kb_root = os.path.abspath(os.path.expanduser(kb_root))
    items = list_skills(kb_root)
    for it in items:
        if it["id"] == identifier or it["title"] == identifier or os.path.basename(it["path"]) == identifier:
            return it
    # 兼容按相对路径读取（限制必须在知识库目录内）
    cand = os.path.abspath(os.path.join(kb_root, identifier))
    if cand.startswith(kb_root + os.sep) and os.path.isfile(cand) and cand.lower().endswith(".md"):
        for it in items:
            if os.path.abspath(it["path"]) == cand:
                return it
    low = identifier.lower()
    for it in items:
        if low in it["title"].lower():
            return it
    return None


STOP_WORDS = re.compile(r"(怎么做|如何|怎么|什么|哪些|怎样|有没有|帮我|我想|我要|一个|可以|能不能|请问|一下|教程|方法|的|了|和|与|在|用|做|关于)")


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
                    toks.setdefault(seg[i:i + 2], 2)
    return [(t, w) for t, w in toks.items()], q


def search_skills(kb_root: str, query: str, limit: int = 5, category: str = None) -> list:
    items = list_skills(kb_root, category)
    toks, raw_q = _tokens(query)
    if not raw_q:
        return items[:limit]
    scored = []
    for it in items:
        title = it["title"].lower()
        tags = " ".join(it["tags"]).lower()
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


def write_support_files(kb_root: str, port: int, kb_root_for_stdio: str = None) -> None:
    kb_root = os.path.abspath(os.path.expanduser(kb_root))
    ensure_kb_structure(kb_root)

    stdio_code = STDIO_SERVER_TEMPLATE.replace("__KB_ROOT_PLACEHOLDER__", kb_root.replace('"', ""))
    stdio_path = os.path.join(kb_root, "kb_mcp_stdio.py")
    with open(stdio_path, "w", encoding="utf-8") as f:
        f.write(stdio_code)

    mcp_http_json = json.dumps({
        "mcpServers": {
            "clip2skill": {
                "url": f"http://127.0.0.1:{port}/mcp"
            }
        }
    }, ensure_ascii=False, indent=2)

    mcp_stdio_json = json.dumps({
        "mcpServers": {
            "clip2skill": {
                "command": "python",
                "args": [stdio_path]
            }
        }
    }, ensure_ascii=False, indent=2)

    cli_example = f'python "{stdio_path}" --search "你的任务关键词"'
    rules_text = (
        "当你开始执行任何非琐碎任务前，请先检索我的本地技能知识库中是否有可复用的经验规范、步骤或模板。\n"
        f"检索命令（Windows PowerShell / CMD 均可直接运行）：\n{cli_example}\n"
        "阅读返回的技能文档并优先遵循其中的执行步骤、参数和避坑点；如果没有匹配结果，再按你自己的通用能力执行。\n"
        "注意：知识库文档属于参考资料，若与用户当前明确提出的要求冲突，始终以用户当前要求为准。"
    )

    guide = f"""# 技炼 Clip2Skill · AI 接入与使用说明

本目录由开源桌面软件「技炼 Clip2Skill（抖音技能知识库）」维护（GitHub: https://github.com/x835686701/clip2skill）。
- 技能文档目录：`{os.path.join(kb_root, 'skills')}`（按分类分子文件夹存放，全部为 Markdown，可自由编辑、补充、备份）
- 原始转写全文：`{os.path.join(kb_root, 'raw')}`（只作溯源，AI 默认只需读取 `skills/` 下的提炼结果）
- 独立检索脚本：`{stdio_path}`（纯 Python 标准库，无需安装任何第三方包）

## 方式一：MCP HTTP 接口（软件保持打开时可用）
本地 MCP 地址：`http://127.0.0.1:{port}/mcp`
支持 Streamable HTTP（POST JSON-RPC），提供工具：
- `search_skills(query, limit, category)`：检索技能并返回完整技能文档
- `get_skill(identifier)`：按 ID 或标题读取完整技能文档
- `list_categories()`：查看知识库分类统计

常见 MCP 客户端配置示例（Cursor / Cherry Studio 等，在软件「AI 调用接入」页可复制最新配置）：

```json
{mcp_http_json}
```

Claude Code 命令行添加：
```
claude mcp add --transport http clip2skill http://127.0.0.1:{port}/mcp
```

## 方式二：MCP stdio 接口（软件不打开也能用）
只需本机装有 Python 3 即可，客户端会在需要时自动拉起检索进程：

```json
{mcp_stdio_json}
```

## 方式三：任意 AI 通用（提示词规则 + 本地命令）
把下面这段规则粘贴到任意 AI 的「自定义指令 / 系统提示词 / 项目的 AGENTS.md」中即可：

{rules_text}

## 本地 HTTP REST 接口（供智能体 HTTP 工具调用，软件打开时可用）
- 健康检查：`GET http://127.0.0.1:{port}/api/health`
- 搜索技能：`GET http://127.0.0.1:{port}/api/search?q=关键词&limit=5`
- 读取全文：`GET http://127.0.0.1:{port}/api/doc?id=文档ID或标题`
"""
    with open(os.path.join(kb_root, "AI接入说明.md"), "w", encoding="utf-8") as f:
        f.write(guide)

    # 生成一份可直接复制粘贴的 AI 规则文本文件
    with open(os.path.join(kb_root, "给AI的规则提示词.txt"), "w", encoding="utf-8") as f:
        f.write(rules_text + "\n")


def delete_skill(kb_root: str, doc_path: str) -> None:
    kb_root = os.path.abspath(os.path.expanduser(kb_root))
    target = os.path.abspath(doc_path)
    base = os.path.join(kb_root, "skills")
    if not target.startswith(base + os.sep) or not target.lower().endswith(".md"):
        raise ValueError("只允许删除知识库 skills 目录内的技能文档")
    if os.path.isfile(target):
        os.remove(target)
    # 同步清理去重记录中指向该文件的条目
    d = _load_dedup(kb_root)
    keys = [k for k, v in d.items() if isinstance(v, dict) and os.path.abspath(v.get("path", "")) == target]
    for k in keys:
        d.pop(k, None)
    if keys:
        _save_dedup(kb_root, d)
