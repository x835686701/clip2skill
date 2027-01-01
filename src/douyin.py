# -*- coding: utf-8 -*-
"""抖音分享文本/链接解析与无水印视频下载（纯 HTTP，无需 Cookie）"""
import datetime
import json
import os
import re
from urllib.parse import urlparse

import requests

MOBILE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)
HEADERS = {"User-Agent": MOBILE_UA, "Referer": "https://www.iesdouyin.com/"}

URL_RE = re.compile(r"https?://[^\s，。；！？、）】》\"'<>]+", re.I)
ID_RE = re.compile(r"/(?:video|note)/(\d{10,})")
QUERY_ID_RE = re.compile(r"(?:aweme_id|modal_id|item_id|group_id)=(\d{10,})")


class DouyinError(Exception):
    pass


def extract_douyin_targets(text: str) -> list:
    """从任意分享文本中提取去重后的抖音链接（或纯作品ID）列表，保持出现顺序"""
    text = text or ""
    urls = []
    for m in URL_RE.finditer(text):
        raw = m.group(0).rstrip(".,;:!?)]}>，。；！？、）】》")
        low = raw.lower()
        if "douyin.com" in low or "iesdouyin.com" in low:
            if raw not in urls:
                urls.append(raw)
    if urls:
        return urls
    # 兜底：若用户只粘贴了作品 ID（19位左右的数字）
    ids = []
    for m in re.finditer(r"(?<!\d)(\d{15,22})(?!\d)", text):
        val = m.group(1)
        if val not in ids:
            ids.append(val)
    return ids


def resolve_aweme_id(target: str, timeout: int = 20):
    """解析短链接/长链接/ID，返回 (aweme_id, is_note)"""
    target = (target or "").strip()
    if re.fullmatch(r"\d{10,22}", target):
        return target, False

    parsed = urlparse(target)
    m = ID_RE.search(parsed.path or "")
    if m:
        is_note = "/note/" in (parsed.path or "")
        return m.group(1), is_note
    qm = QUERY_ID_RE.search(target)
    if qm:
        return qm.group(1), False

    # 短链接跳转（如 v.douyin.com/xxxx）
    try:
        r = requests.get(target, headers=HEADERS, allow_redirects=True, timeout=timeout, stream=True)
        try:
            candidates = [r.url] + [h.url for h in r.history]
            for u in candidates:
                mm = ID_RE.search(urlparse(u).path or "")
                if mm:
                    return mm.group(1), ("/note/" in (urlparse(u).path or ""))
            for u in candidates:
                qq = QUERY_ID_RE.search(u)
                if qq:
                    return qq.group(1), False
            # 读取少量 HTML 查找 ID
            chunk = r.raw.read(200000, decode_content=True).decode("utf-8", errors="ignore")
            mm = re.search(r'"aweme_id"\s*:\s*"(\d{10,})"', chunk)
            if mm:
                return mm.group(1), False
        finally:
            r.close()
    except requests.RequestException as e:
        raise DouyinError(f"短链接解析失败（网络超时或被拦截）：{target}\n{str(e)[:200]}")

    raise DouyinError(f"无法从链接中识别抖音作品 ID：{target}")


def _find_item_list(obj):
    if isinstance(obj, dict):
        vi = obj.get("videoInfoRes")
        if isinstance(vi, dict) and "item_list" in vi:
            return vi
        for v in obj.values():
            found = _find_item_list(v)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _find_item_list(v)
            if found is not None:
                return found
    return None


def fetch_aweme_info(aweme_id: str, is_note: bool = False, timeout: int = 20) -> dict:
    """获取作品详情（标题、作者、时长、播放地址等）"""
    kind_paths = [f"share/video/{aweme_id}", f"share/note/{aweme_id}"]
    if is_note:
        kind_paths.reverse()

    last_err = ""
    for path in kind_paths:
        url = f"https://www.iesdouyin.com/{path}"
        try:
            r = requests.get(url, headers=HEADERS, timeout=timeout)
            if r.status_code != 200:
                last_err = f"HTTP {r.status_code}"
                continue
            m = re.search(r"_ROUTER_DATA\s*=\s*(\{.*?\})\s*</script>", r.text, re.S)
            if not m:
                last_err = "页面未包含 _ROUTER_DATA 数据（可能触发风控）"
                continue
            data = json.loads(m.group(1))
            vi = _find_item_list(data)
            if not vi:
                last_err = "未找到作品信息字段"
                continue
            items = vi.get("item_list") or []
            if not items:
                filters = vi.get("filter_list") or []
                reason = ""
                if filters and isinstance(filters[0], dict):
                    reason = str(filters[0].get("filter_reason") or filters[0].get("detail_msg") or "")
                raise DouyinError(f"作品列表为空，可能已被作者删除、设为仅自己可见或需要登录查看。{reason}")

            item = items[0]
            video = item.get("video") or {}
            play_urls = list((video.get("play_addr") or {}).get("url_list") or [])
            duration_ms = video.get("duration") or 0
            try:
                duration_sec = int(duration_ms) // 1000
            except Exception:
                duration_sec = 0

            ct = item.get("create_time")
            create_str = ""
            if ct:
                try:
                    ts = int(ct)
                    if ts > 10**12:
                        ts = ts // 1000
                    create_str = datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
                except Exception:
                    create_str = str(ct)

            canonical = f"https://www.douyin.com/video/{aweme_id}"
            return {
                "aweme_id": str(item.get("aweme_id") or aweme_id),
                "desc": item.get("desc") or "",
                "author": (item.get("author") or {}).get("nickname") or "",
                "create_time": create_str,
                "duration_sec": duration_sec,
                "play_urls": play_urls,
                "has_video": bool(play_urls),
                "source_url": canonical,
                "aweme_type": item.get("aweme_type"),
            }
        except DouyinError:
            raise
        except Exception as e:
            last_err = str(e)[:200]

    raise DouyinError(f"获取作品信息失败（ID: {aweme_id}）：{last_err}\n提示：该链接可尝试改用「本地视频文件」模式导入。")


def download_video(play_urls: list, dest_path: str, progress_cb=None, cancel_event=None) -> str:
    """下载视频到本地，返回文件路径。优先无水印 play 地址。"""
    candidates = []
    for u in play_urls:
        if not u:
            continue
        no_wm = u.replace("/playwm/", "/play/")
        for c in [no_wm, u]:
            if c not in candidates:
                candidates.append(c)

    os.makedirs(os.path.dirname(os.path.abspath(dest_path)), exist_ok=True)
    last_err = "无可用播放地址"
    for url in candidates:
        tmp_path = dest_path + ".part"
        try:
            with requests.get(url, headers=HEADERS, stream=True, timeout=(15, 30), allow_redirects=True) as r:
                if r.status_code != 200:
                    last_err = f"HTTP {r.status_code}"
                    continue
                ctype = (r.headers.get("Content-Type") or "").lower()
                total = int(r.headers.get("Content-Length") or 0)
                downloaded = 0
                with open(tmp_path, "wb") as f:
                    for chunk in r.iter_content(256 * 1024):
                        if cancel_event is not None and cancel_event.is_set():
                            raise InterruptedError("用户取消了任务")
                        if not chunk:
                            continue
                        f.write(chunk)
                        downloaded += len(chunk)
                        if progress_cb:
                            pct = (downloaded / total * 100) if total > 0 else None
                            progress_cb(downloaded, total, pct)
                # 基本校验：非空且不是 HTML 错误页
                with open(tmp_path, "rb") as f:
                    head = f.read(512).lstrip().lower()
                if downloaded < 20000 or head.startswith(b"<html") or head.startswith(b"<!doctype"):
                    last_err = f"下载内容非有效视频（大小 {downloaded} 字节）"
                    continue
                if "text/html" in ctype and downloaded < 200000:
                    last_err = "返回了网页而非视频流"
                    continue
                os.replace(tmp_path, dest_path)
                return dest_path
        except InterruptedError:
            raise
        except Exception as e:
            last_err = str(e)[:200]

    raise DouyinError(f"视频下载失败：{last_err}。可手动保存视频后改用「本地视频文件」模式导入。")
