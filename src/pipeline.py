# -*- coding: utf-8 -*-
"""一键处理流水线：抖音链接 / 本地音视频文件 / 手动文案 -> 技能文档"""
import os
import shutil
import tempfile

import asr
import douyin
import llm
from config import env_key_for_asr
from kb import DuplicateError, check_duplicate, save_skill, source_key_for_text, write_support_files


def _prog(cb, pct, text):
    if cb:
        try:
            cb(pct, text)
        except Exception:
            pass


def _log(cb, text):
    if cb:
        try:
            cb(text)
        except Exception:
            pass


def _check_cancel(cancel_event):
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("用户停止了本次任务")


def _transcribe_video_file(cfg, video_path: str, meta: dict, item_base: float, progress_cb, log_cb, cancel_event) -> str:
    mode = cfg.get("asr_mode", "local")
    if mode == "caption":
        meta["caption_only"] = True
        meta["transcript_source"] = "仅视频标题/配文（未转写）"
        return meta.get("desc") or ""

    def asr_progress(pct, msg):
        mapped = item_base + (pct or 0) * 0.35
        _prog(progress_cb, min(85.0, mapped), msg)

    try:
        if mode == "local":
            text = asr.transcribe_local(video_path, cfg.get("local_model") or "ggml-small.bin", asr_progress, cancel_event)
            meta["transcript_source"] = "本地离线 whisper.cpp 转写"
        else:
            text = asr.transcribe_cloud(video_path, cfg.get("asr_base_url") or "", env_key_for_asr(cfg), cfg.get("asr_model") or "", cancel_event)
            meta["transcript_source"] = f"云端接口转写（{cfg.get('asr_model')}）"
        if not (text or "").strip() or len(text.strip()) < 12:
            _log(log_cb, "  [提示] 语音转写文本过短（可能是纯配乐或无人声视频），自动回退使用视频配文提炼。")
            meta["caption_only"] = True
            meta["transcript_source"] += "（结果过短，回退标题文案）"
            return meta.get("desc") or ""
        return text
    except InterruptedError:
        raise
    except Exception as e:
        desc = (meta.get("desc") or "").strip()
        if len(desc) >= 8:
            _log(log_cb, f"  [警告] 转写失败（{str(e)[:160]}），自动回退使用视频标题/配文继续总结。")
            meta["caption_only"] = True
            meta["transcript_source"] = f"转写失败后回退标题文案（原因：{str(e)[:80]}）"
            return desc
        raise


def _summarize_and_save(cfg, transcript: str, meta: dict, source_key: str,
                       category_hint: str, filter_ads: bool, force: bool,
                       log_cb, progress_cb, cancel_event) -> dict:
    _check_cancel(cancel_event)
    _prog(progress_cb, 88, "正在调用大模型提炼技能规范…")
    _log(log_cb, f"  正在调用大模型提炼（素材长度 {len(transcript)} 字）…")
    skill = llm.summarize_skill(cfg, transcript, meta, category_hint, filter_ads)

    if not skill.get("is_worthy"):
        reason = skill.get("skip_reason") or "模型判断无实质技能干货（疑似广告或低价值内容）"
        _log(log_cb, f"  [未入库] {reason}")
        return {"status": "skipped", "title": skill.get("title") or meta.get("desc") or "未命名", "message": reason, "skill": skill}

    _prog(progress_cb, 96, "正在写入知识库…")
    doc_id, md_path, raw_path = save_skill(cfg["kb_root"], skill, meta, transcript, source_key=source_key, force=force)
    write_support_files(cfg["kb_root"], int(cfg.get("mcp_port") or 8765))
    _log(log_cb, f"  [成功入库] 《{skill['title']}》 -> {os.path.relpath(md_path, cfg['kb_root'])}")
    return {
        "status": "success",
        "title": skill["title"],
        "doc_id": doc_id,
        "md_path": md_path,
        "raw_path": raw_path,
        "message": "已生成技能文档并保存到知识库",
        "skill": skill,
    }


def process_douyin_text(cfg: dict, input_text: str, category_hint="自动分类", filter_ads=True, force=False,
                        progress_cb=None, log_cb=None, cancel_event=None) -> list:
    targets = douyin.extract_douyin_targets(input_text)
    results = []
    if not targets:
        raise ValueError("没有识别到抖音链接或作品 ID。请直接粘贴抖音 App 里点「分享 → 复制链接」得到的整段文字。")

    if len(targets) > 50:
        raise ValueError(f"一次最多处理 50 条链接，本次识别到 {len(targets)} 条，请分批处理。")

    write_support_files(cfg["kb_root"], int(cfg.get("mcp_port") or 8765))
    _log(log_cb, f"共识别到 {len(targets)} 条抖音作品链接，开始逐条处理…")
    total = len(targets)

    for idx, target in enumerate(targets):
        _check_cancel(cancel_event)
        base = idx * 100.0 / total
        _prog(progress_cb, base, f"[{idx+1}/{total}] 解析作品链接…")
        _log(log_cb, f"\n[{idx+1}/{total}] 处理链接：{target}")

        item = {"target": target, "status": "error", "title": "", "message": ""}
        results.append(item)
        work_dir = tempfile.mkdtemp(prefix="dy_kb_vid_")
        try:
            aweme_id, is_note = douyin.resolve_aweme_id(target)
            info = douyin.fetch_aweme_info(aweme_id, is_note)
            source_key = f"aweme:{info['aweme_id']}"

            existing = None if force else check_duplicate(cfg["kb_root"], source_key)
            if existing:
                item["status"] = "skipped"
                item["title"] = info.get("desc") or target
                item["md_path"] = existing
                item["message"] = f"已处理过（去重跳过），已有文档：{existing}"
                _log(log_cb, f"  [跳过重复] 该作品已入库：{existing}")
                continue

            meta = {
                "source_type": "抖音链接",
                "aweme_id": info["aweme_id"],
                "desc": info["desc"],
                "author": info["author"],
                "duration_sec": info["duration_sec"],
                "source_url": info["source_url"],
                "create_time": info.get("create_time") or "",
            }
            _log(log_cb, f"  作品标题：{info['desc'] or '（无）'}")
            _log(log_cb, f"  作者：{info['author'] or '未知'} | 时长：{info['duration_sec']} 秒")

            if cfg.get("asr_mode") == "caption" or not info.get("has_video"):
                if not info.get("has_video") and cfg.get("asr_mode") != "caption":
                    _log(log_cb, "  [提示] 该作品未获取到视频流（可能是图文作品），将依据配文和图片文字提炼。")
                transcript = info.get("desc") or ""
                meta["caption_only"] = True
                meta["transcript_source"] = "仅视频标题/配文"
            else:
                _prog(progress_cb, base + 5, f"[{idx+1}/{total}] 下载视频…")
                video_path = os.path.join(work_dir, f"{aweme_id}.mp4")

                def dl_prog(got, tot, pct):
                    p = (pct if pct is not None else 50)
                    _prog(progress_cb, base + 5 + p * 0.2, f"[{idx+1}/{total}] 下载视频… {got/1048576:.1f}MB" + (f"/{tot/1048576:.1f}MB" if tot else ""))

                try:
                    douyin.download_video(info["play_urls"], video_path, dl_prog, cancel_event)
                except InterruptedError:
                    raise
                except Exception as e:
                    desc = (info.get("desc") or "").strip()
                    if len(desc) >= 8:
                        _log(log_cb, f"  [警告] 视频下载失败（{str(e)[:120]}），回退使用标题/配文提炼。")
                        transcript = desc
                        meta["caption_only"] = True
                        meta["transcript_source"] = "视频下载失败，使用标题/配文"
                        res = _summarize_and_save(cfg, transcript, meta, source_key, category_hint, filter_ads, force, log_cb, progress_cb, cancel_event)
                        item.update(res)
                        continue
                    else:
                        raise

                transcript = _transcribe_video_file(cfg, video_path, meta, base + 25, progress_cb, log_cb, cancel_event)

            res = _summarize_and_save(cfg, transcript, meta, source_key, category_hint, filter_ads, force, log_cb, progress_cb, cancel_event)
            item.update(res)
        except InterruptedError as e:
            item["status"] = "stopped"
            item["message"] = str(e)
            _log(log_cb, "任务已被用户停止。")
            break
        except Exception as e:
            item["status"] = "error"
            item["message"] = str(e)
            _log(log_cb, f"  [失败] {str(e)[:400]}")
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

    _prog(progress_cb, 100, "全部处理结束")
    return results


def process_local_files(cfg: dict, file_paths: list, category_hint="自动分类", filter_ads=True, force=False,
                        progress_cb=None, log_cb=None, cancel_event=None) -> list:
    results = []
    files = [f for f in (file_paths or []) if f and os.path.isfile(f)]
    if not files:
        raise ValueError("请先选择要处理的本地视频或音频文件。")
    write_support_files(cfg["kb_root"], int(cfg.get("mcp_port") or 8765))
    total = len(files)

    for idx, fp in enumerate(files):
        _check_cancel(cancel_event)
        base = idx * 100.0 / total
        name = os.path.splitext(os.path.basename(fp))[0]
        st = os.stat(fp)
        source_key = f"file:{os.path.abspath(fp)}:{st.st_size}"

        item = {"target": fp, "status": "error", "title": name, "message": ""}
        results.append(item)
        try:
            existing = None if force else check_duplicate(cfg["kb_root"], source_key)
            if existing:
                item["status"] = "skipped"
                item["md_path"] = existing
                item["message"] = f"该文件已处理过（去重跳过）：{existing}"
                _log(log_cb, f"\n[{idx+1}/{total}] {name} 已处理过，跳过。")
                continue

            _log(log_cb, f"\n[{idx+1}/{total}] 本地文件：{fp}")
            meta = {
                "source_type": "本地音视频",
                "aweme_id": "",
                "desc": name,
                "author": "本地导入",
                "duration_sec": 0,
                "source_url": "",
            }
            work_dir = tempfile.mkdtemp(prefix="dy_kb_local_")
            try:
                if cfg.get("asr_mode") == "caption":
                    raise ValueError("当前选择的是「仅用视频标题文案（不转写）」模式，无法用于本地音视频转写。请在设置里改为「本地离线转写」或「云端转写」。")
                transcript = _transcribe_video_file(cfg, fp, meta, base + 5, progress_cb, log_cb, cancel_event)
                if not (transcript or "").strip():
                    raise ValueError("未能从该文件中提取到有效文字（可能无人声口播）。")
            finally:
                shutil.rmtree(work_dir, ignore_errors=True)

            res = _summarize_and_save(cfg, transcript, meta, source_key, category_hint, filter_ads, force, log_cb, progress_cb, cancel_event)
            item.update(res)
        except InterruptedError as e:
            item["status"] = "stopped"
            item["message"] = str(e)
            break
        except Exception as e:
            item["status"] = "error"
            item["message"] = str(e)
            _log(log_cb, f"  [失败] {str(e)[:400]}")

    _prog(progress_cb, 100, "全部处理结束")
    return results


def process_manual_text(cfg: dict, text: str, title: str = "", category_hint="自动分类", filter_ads=True, force=False,
                        progress_cb=None, log_cb=None, cancel_event=None) -> list:
    text = (text or "").strip()
    if len(text) < 20:
        raise ValueError("粘贴的文案内容太短（少于 20 字），无法提炼有效技能。")
    write_support_files(cfg["kb_root"], int(cfg.get("mcp_port") or 8765))
    source_key = source_key_for_text(text)
    existing = None if force else check_duplicate(cfg["kb_root"], source_key)
    if existing:
        return [{"status": "skipped", "title": title, "md_path": existing, "message": f"相同文案已处理过：{existing}"}]

    meta = {
        "source_type": "手动粘贴文案",
        "aweme_id": "",
        "desc": title.strip() or text[:80].splitlines()[0],
        "author": "手动录入",
        "duration_sec": 0,
        "source_url": "",
        "transcript_source": "手动粘贴文本",
    }
    _log(log_cb, "正在分析手动粘贴的文案…")
    try:
        res = _summarize_and_save(cfg, text, meta, source_key, category_hint, filter_ads, force, log_cb, progress_cb, cancel_event)
        return [res]
    except InterruptedError as e:
        return [{"status": "stopped", "title": title, "message": str(e)}]
