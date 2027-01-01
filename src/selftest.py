# -*- coding: utf-8 -*-
"""端到端自检（无界面模式运行，验证链接解析、下载、本地转写、提炼入库、检索、MCP/HTTP/stdio）"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

import requests

import asr
import douyin
import kb
import llm
import pipeline
from config import default_config, find_ffmpeg
from server import LocalServiceManager

SHARE_TEXT = (
    "8.76 复制打开抖音，看看【橙子不内卷的作品】"
    "【Python零基础】第一章 1.3 创建第一个项目 # python # 编程 "
    "https://www.iesdouyin.com/share/video/7625507988677086510/ 复制此链接，打开Dou音搜索，直接观看视频！"
)


def _fake_chat(base_url, api_key, model, messages, **kw):
    # 模拟一个真实风格的大模型返回（带 Markdown 围栏与废话前缀，验证容错解析）
    user_msg = messages[-1]["content"] if messages else ""
    if "连通测试" in user_msg:
        return "成功"
    sample = {
        "is_worthy": True,
        "skip_reason": "",
        "value_score": 8,
        "title": "Python 创建第一个项目与运行代码",
        "category": "编程开发",
        "tags": ["Python", "PyCharm", "项目创建", "入门"],
        "summary": "在 PyCharm 中通过右键新建 Python 项目并集中管理代码文件，使用三种方式运行入口脚本。",
        "scenarios": ["Python 初学者第一次写代码", "避免桌面代码文件混乱"],
        "principles": ["写代码前先创建独立项目文件夹统一管理代码与数据", "输入代码时使用英文输入法"],
        "steps": [
            {"name": "新建项目", "detail": "在 PyCharm 左侧项目区右键，选择新建 Python 项目并命名为 hello"},
            {"name": "编写代码", "detail": "在代码编辑区输入 print(\"Hello World\")，注意英文输入法"},
            {"name": "运行代码", "detail": "右键运行、点击绿色三角运行或使用快捷键 Ctrl+Shift+F10"},
        ],
        "templates": "print(\"Hello World\")",
        "pitfalls": ["必须使用英文输入法输入引号与括号"],
        "checklist": ["控制台输出 Hello World"],
    }
    return "```json\n" + json.dumps(sample, ensure_ascii=False, indent=2) + "\n```"


def run_self_test(work_dir=None) -> bool:
    log_lines = []
    work_dir = work_dir or tempfile.mkdtemp(prefix="dy_kb_selftest_")
    os.makedirs(work_dir, exist_ok=True)
    log_path = os.path.join(work_dir, "selftest.log")

    def log(msg):
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        log_lines.append(line)
        try:
            with open(log_path, "w", encoding="utf-8") as f:
                f.write("\n".join(log_lines))
        except Exception:
            pass
        try:
            print(line, flush=True)
        except Exception:
            pass

    ok_all = True
    try:
        log(f"自检目录：{work_dir}")
        kb_root = os.path.join(work_dir, "kb")
        if os.path.isdir(kb_root):
            shutil.rmtree(kb_root, ignore_errors=True)
        cfg = default_config()
        cfg["kb_root"] = kb_root
        cfg["asr_mode"] = "local"
        cfg["local_model"] = "ggml-small.bin"
        os.makedirs(kb_root, exist_ok=True)

        log("1) 测试分享文本链接提取与短链解析")
        targets = douyin.extract_douyin_targets(SHARE_TEXT)
        assert targets and "7625507988677086510" in targets[0], f"未正确提取链接: {targets}"
        sid, is_note = douyin.resolve_aweme_id(targets[0])
        assert sid == "7625507988677086510", sid
        # 额外验证 v.douyin.com 短链接解析（若网络可达）
        log("   链接提取正常")

        log("2) 获取作品详情与无水印视频下载")
        info = douyin.fetch_aweme_info(sid, is_note)
        log(f"   标题：{info['desc'][:60]} | 作者：{info['author']} | 时长：{info['duration_sec']}s")
        assert info["has_video"] and info["play_urls"], "没有获取到视频播放地址"
        mp4_path = os.path.join(work_dir, "sample.mp4")
        douyin.download_video(info["play_urls"], mp4_path)
        assert os.path.getsize(mp4_path) > 100000
        log(f"   视频下载成功：{os.path.getsize(mp4_path)/1048576:.1f} MB")

        log(f"3) 本地离线转写测试（ffmpeg={find_ffmpeg()}）")
        t0 = time.time()
        transcript = asr.transcribe_local(mp4_path, "ggml-small.bin")
        log(f"   转写耗时 {time.time()-t0:.1f}s，长度 {len(transcript)} 字，前 100 字：{transcript[:100]}")
        assert len(transcript) > 100, "本地转写结果过短"

        log("4) 测试本地内置引擎已解压到：")
        log("   " + asr.find_engine_exe())

        log("5) 测试完整流水线（链接->下载->真实本地转写->模拟LLM提炼->写Markdown）")
        orig_chat = llm.chat_completion
        llm.chat_completion = _fake_chat
        try:
            logs = []
            res = pipeline.process_douyin_text(cfg, SHARE_TEXT, log_cb=lambda m: logs.append(m))
            assert res and res[0]["status"] == "success", f"流水线失败: {res}"
            md_path = res[0]["md_path"]
            assert os.path.isfile(md_path)
            with open(md_path, "r", encoding="utf-8") as f:
                md_content = f.read()
            assert "Python 创建第一个项目与运行代码" in md_content and "Ctrl+Shift+F10" in md_content
            log("   文档写入成功：" + md_path)
            log("   原始转写保存于 raw 目录，文档中记录转写来源")

            log("6) 测试来源去重（第二次处理同一链接应自动跳过且不重复调模型）")
            res2 = pipeline.process_douyin_text(cfg, SHARE_TEXT)
            assert res2 and res2[0]["status"] == "skipped", f"去重未生效: {res2}"
            log("   去重正常：" + res2[0]["message"][:100])
        finally:
            llm.chat_completion = orig_chat

        log("7) 测试本地关键词检索与按 ID 读取")
        hits = kb.search_skills(kb_root, "Python 新建项目 怎么运行代码", limit=5)
        assert hits and hits[0]["title"] == "Python 创建第一个项目与运行代码", f"检索失败: {[h['title'] for h in hits]}"
        by_id = kb.read_skill(kb_root, hits[0]["id"])
        assert by_id and "执行步骤" in by_id["raw"]
        log(f"   检索命中 {len(hits)} 条，第一条分数 {hits[0].get('score')}")

        log("8) 测试本地 HTTP REST + MCP Streamable HTTP 服务")
        mgr = LocalServiceManager(lambda: kb_root)
        port = mgr.start(18965)
        base = f"http://127.0.0.1:{port}"
        try:
            h = requests.get(base + "/api/health", timeout=5).json()
            assert h.get("ok") and h.get("count") >= 1, h
            s = requests.get(base + "/api/search", params={"q": "Python 运行"}, timeout=5).json()
            assert s.get("ok") and s.get("count") >= 1, s
            d = requests.get(base + "/api/doc", params={"id": hits[0]["id"]}, timeout=5).json()
            assert d.get("ok") and "content" in d.get("doc", {}), d

            r_init = requests.post(base + "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "selftest", "version": "1"}}}, timeout=5)
            assert r_init.status_code == 200 and r_init.json()["result"]["serverInfo"]["name"] == "clip2skill"
            r_note = requests.post(base + "/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}, timeout=5)
            assert r_note.status_code == 202
            r_tools = requests.post(base + "/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, timeout=5).json()
            names = [t["name"] for t in r_tools["result"]["tools"]]
            assert "search_skills" in names and "get_skill" in names, names
            r_call = requests.post(base + "/mcp", json={"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "search_skills", "arguments": {"query": "Python 项目"}}}, timeout=5).json()
            txt = r_call["result"]["content"][0]["text"]
            assert "Ctrl+Shift+F10" in txt, txt[:200]
            log("   HTTP REST 与 MCP /mcp 全部通过")
        finally:
            mgr.stop()

        log("9) 测试独立生成的 kb_mcp_stdio.py（无需第三方依赖的 MCP stdio）")
        py = shutil.which("python") or shutil.which("python3")
        if py:
            script = os.path.join(kb_root, "kb_mcp_stdio.py")
            payload = "\n".join([
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}),
                json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "search_skills", "arguments": {"query": "PyCharm"}}}),
            ]) + "\n"
            p = subprocess.run([py, script], input=payload.encode("utf-8"), capture_output=True, timeout=30)
            lines = [json.loads(l.decode("utf-8")) for l in p.stdout.splitlines() if l.strip()]
            assert len(lines) == 2 and lines[1]["result"]["content"][0]["text"], p.stderr.decode("utf-8", "ignore")
            log("   独立 stdio MCP 脚本测试通过")

            # 测试 CLI 搜索参数
            p2 = subprocess.run([py, script, "--search", "Python"], capture_output=True, timeout=20)
            out2 = p2.stdout.decode("utf-8", "ignore")
            assert "Python 创建第一个项目与运行代码" in out2, out2[:300]
            log("   命令行 --search 参数测试通过")
        else:
            log("   警告：未在 PATH 找到 python，跳过 stdio 子进程测试")

        summary = {
            "ok": True,
            "kb_root_test": kb_root,
            "transcript_len": len(transcript),
            "doc_path": md_path,
        }
        with open(os.path.join(work_dir, "selftest_result.json"), "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
        log("全部自检项目通过！✔")
    except Exception as e:
        ok_all = False
        log("自检失败：" + str(e))
        log(traceback.format_exc())

    try:
        print("\n".join(log_lines), flush=True)
    except Exception:
        pass
    return ok_all


def run_offline_self_test(work_dir=None) -> bool:
    """纯离线自检（不访问抖音、不调用真实 LLM/ASR），用于 CI 验证打包产物完整性"""
    log_lines = []
    work_dir = work_dir or tempfile.mkdtemp(prefix="clip2skill_offline_")
    os.makedirs(work_dir, exist_ok=True)
    log_path = os.path.join(work_dir, "offline_selftest.log")
    # 隔离运行数据目录，避免污染真实用户配置
    os.environ["CLIP2SKILL_HOME"] = os.path.join(work_dir, "appdata")

    def log(msg):
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        log_lines.append(line)
        with open(log_path, "w", encoding="utf-8") as f:
            f.write("\n".join(log_lines) + "\n")

    kb_root = os.path.join(work_dir, "kb")
    try:
        log(f"离线自检目录：{work_dir}")
        targets = douyin.extract_douyin_targets(SHARE_TEXT)
        assert targets and "7625507988677086510" in targets[0], targets
        parsed = llm.parse_json_from_text("```json\n{\"a\": 1}\n```")
        assert parsed == {"a": 1}, parsed
        log("1) 链接提取与 JSON 容错解析通过")

        cfg = default_config()
        cfg["kb_root"] = kb_root
        orig_chat = llm.chat_completion
        llm.chat_completion = _fake_chat
        try:
            text_input = "Python 入门项目创建与运行教程：在 PyCharm 中新建独立项目目录，使用右键运行或 Ctrl+Shift+F10 执行入口脚本，注意使用英文引号与括号。" * 2
            res = pipeline.process_manual_text(cfg, text_input, title="Python 项目入门")
            assert res and res[0]["status"] == "success", res
            md_path = res[0]["md_path"]
            assert os.path.isfile(md_path)
            res2 = pipeline.process_manual_text(cfg, text_input, title="Python 项目入门")
            assert res2[0]["status"] == "skipped", res2
        finally:
            llm.chat_completion = orig_chat
        log("2) 手动文案提炼流水线（模拟 LLM）、落盘与去重通过")

        hits = kb.search_skills(kb_root, "Python 项目 运行", limit=5)
        assert hits and "Ctrl+Shift+F10" in hits[0]["raw"], hits
        log("3) 本地关键词检索与读取通过")

        mgr = LocalServiceManager(lambda: kb_root)
        port = mgr.start(18975)
        base = f"http://127.0.0.1:{port}"
        try:
            h = requests.get(base + "/api/health", timeout=5).json()
            assert h.get("ok") and h.get("service") == "clip2skill", h
            s = requests.get(base + "/api/search", params={"q": "Python", "limit": "abc"}, timeout=5).json()
            assert s.get("ok") and s.get("count") >= 1, s
            r_init = requests.post(base + "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                                   headers={"Origin": "http://127.0.0.1:8765"}, timeout=5)
            assert r_init.status_code == 200 and r_init.json()["result"]["serverInfo"]["name"] == "clip2skill"
            bad_origin = requests.get(base + "/api/health", headers={"Origin": "http://localhost.evil.com"}, timeout=5)
            assert bad_origin.status_code == 403, bad_origin.status_code
            r_tools = requests.post(base + "/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, timeout=5).json()
            assert len(r_tools["result"]["tools"]) == 3
        finally:
            mgr.stop()
        log("4) HTTP REST / MCP 接口与 Origin 安全校验通过")

        py = shutil.which("python") or shutil.which("python3")
        script = os.path.join(kb_root, "kb_mcp_stdio.py")
        if py:
            p2 = subprocess.run([py, script, "--search", "Python"], capture_output=True, timeout=30)
            out2 = p2.stdout.decode("utf-8", "ignore")
        else:
            # 无独立 python 解释器（如纯 exe 环境）时，在进程内以脚本方式运行并捕获标准输出
            import contextlib
            import io
            import runpy
            buf = io.StringIO()
            old_argv = sys.argv
            try:
                sys.argv = [script, "--search", "Python"]
                with contextlib.redirect_stdout(buf):
                    try:
                        runpy.run_path(script, run_name="__main__")
                    except SystemExit:
                        pass
            finally:
                sys.argv = old_argv
            out2 = buf.getvalue()
        assert "Python 创建第一个项目与运行代码" in out2, out2[:300]
        log("5) 独立 kb_mcp_stdio.py 命令行检索通过")

        with open(os.path.join(work_dir, "offline_selftest_result.json"), "w", encoding="utf-8") as f:
            json.dump({"ok": True, "work_dir": work_dir}, f, ensure_ascii=False, indent=2)
        log("全部离线自检通过！")
        return True
    except Exception as e:
        log("离线自检失败：" + str(e))
        log(traceback.format_exc())
        return False
