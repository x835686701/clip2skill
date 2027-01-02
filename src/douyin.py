# -*- coding: utf-8 -*-
"""抖音分享文本/链接解析与无水印视频下载（纯 HTTP，无需 Cookie）"""
import datetime
import json
import os
import re
import time
from urllib.parse import urlparse

import requests

from config import get_app_dir

MOBILE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)
DESKTOP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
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


# ---------------- 收藏夹登录态与自动拉取 ----------------
# 说明：收藏夹属于登录态私有数据，网页接口带运行时签名（a_bogus / bd-ticket-guard）与风控，
# 纯 requests 直接调私有接口可能被拦截；浏览器路线通过真实本机 Chrome 会话绕开签名。
# 登录凭证仅保存在本机应用目录，不上传其他位置；不得用于抓取他人账号数据。

SESSION_FILENAME = "favorite_session.json"
FAVORITE_URL = "https://www.douyin.com/aweme/v1/web/aweme/listcollection/"
FAVORITE_PAGE = "https://www.douyin.com/user/self?showTab=favorite_collection"
COLLECTS_LIST_URL = "https://www.douyin.com/aweme/v1/web/collects/list/"
COLLECTS_VIDEO_URL = "https://www.douyin.com/aweme/v1/web/collects/video/list/"
_COOKIE_SESSION_KEYS = ("sessionid", "sessionid_ss", "sid_guard", "sid_tt")


class FavoriteSourceUnavailable(DouyinError):
    """所选拉取来源缺少必要组件或登录态。"""


def favorite_session_path() -> str:
    return os.path.join(get_app_dir(), SESSION_FILENAME)


def load_favorite_session() -> dict:
    """读取收藏登录态（独立于 config.json，便于退出登录时一并清空）。"""
    default = {"source": "browser", "account": "", "login_time": "", "cookie": "", "seen": [], "cursor": ""}
    p = favorite_session_path()
    if os.path.isfile(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                for k in default.keys():
                    if k in d and d[k] is not None:
                        default[k] = d[k]
        except Exception:
            pass
    if not isinstance(default.get("seen"), list):
        default["seen"] = []
    return default


def save_favorite_session(session: dict) -> None:
    p = favorite_session_path()
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(session, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def clear_favorite_session() -> None:
    p = favorite_session_path()
    try:
        if os.path.isfile(p):
            os.remove(p)
    except OSError:
        pass


def is_logged_in(session: dict) -> bool:
    """判断当前登录态是否有效（不发起网络请求）。"""
    src = (session.get("source") or "browser").lower()
    if src == "cookie":
        cookie = (session.get("cookie") or "").strip()
        if not cookie:
            return False
        head = cookie.lower()
        return any(k in head for k in _COOKIE_SESSION_KEYS)
    return bool((session.get("account") or "").strip() or (session.get("login_time") or "").strip())


def _pick_aweme_id(obj: dict) -> str:
    if not isinstance(obj, dict):
        return ""
    for k in ("aweme_id", "id", "group_id", "item_id"):
        v = obj.get(k)
        if v and re.fullmatch(r"\d{10,22}", str(v)):
            return str(v)
    detail = obj.get("aweme_detail")
    if isinstance(detail, dict):
        return _pick_aweme_id(detail)
    return ""


def normalize_favorite_item(raw: dict) -> dict:
    """把接口返回的单条原始记录规范成统一结构，无法识别返回 None。"""
    if not isinstance(raw, dict):
        return None
    detail = raw.get("aweme_detail") if isinstance(raw.get("aweme_detail"), dict) else raw
    aweme_id = _pick_aweme_id(raw) or _pick_aweme_id(detail)
    if not aweme_id:
        return None
    desc = detail.get("desc") or raw.get("desc") or ""
    author = ""
    au = detail.get("author")
    if isinstance(au, dict):
        author = au.get("nickname") or ""
    aweme_type = detail.get("aweme_type")
    is_note = bool(detail.get("is_image_post")) or str(aweme_type) == "68"
    return {
        "aweme_id": aweme_id,
        "is_note": is_note,
        "share_url": f"https://www.douyin.com/video/{aweme_id}",
        "desc": desc,
        "author": author,
    }


def _collect_items(payload: dict) -> list:
    if not isinstance(payload, dict):
        return []
    raw_list = payload.get("aweme_list") or payload.get("item_list") or []
    if not isinstance(raw_list, list):
        return []
    items = []
    for raw in raw_list:
        item = normalize_favorite_item(raw)
        if item:
            items.append(item)
    return items


def _dedupe_items(items: list) -> list:
    out, seen = [], set()
    for it in items:
        aid = it.get("aweme_id")
        if aid and aid not in seen:
            seen.add(aid)
            out.append(it)
    return out


def _collect_collections(payload: dict) -> list:
    """解析收藏夹列表返回，多字段名兜底；返回 [{"collects_id", "name", "count"}]。"""
    if not isinstance(payload, dict):
        return []
    raw_list = payload.get("collections") or payload.get("collects_list") or payload.get("list") or []
    if not isinstance(raw_list, list):
        return []
    out = []
    for raw in raw_list:
        if not isinstance(raw, dict):
            continue
        cid = str(raw.get("collects_id") or raw.get("id") or raw.get("collection_id") or "").strip()
        if not cid:
            continue
        name = str(raw.get("collects_name") or raw.get("name") or raw.get("title") or f"收藏夹 {cid}").strip()
        try:
            count = int(raw.get("count") or raw.get("item_count") or 0)
        except Exception:
            count = 0
        out.append({"collects_id": cid, "name": name, "count": count})
    return out


def _fetch_collections_via_cookie(cookie: str) -> list:
    try:
        r = requests.get(
            COLLECTS_LIST_URL,
            headers=_cookie_header(cookie),
            params={"count": 30, "cursor": 0, "device_platform": "webapp", "aid": "6383"},
            timeout=20,
        )
    except requests.RequestException as e:
        raise DouyinError(f"收藏夹列表请求失败（网络异常）：{str(e)[:160]}")
    if r.status_code != 200:
        raise DouyinError(f"收藏夹列表被拦截（HTTP {r.status_code}），建议改用浏览器扫码登录。")
    try:
        payload = r.json()
    except Exception:
        raise DouyinError("收藏夹列表返回非 JSON（可能触发验证码或风控页面），建议改用浏览器扫码登录。")
    return _collect_collections(payload)


def fetch_collections(cfg: dict, session: dict) -> list:
    """拉取当前账号的收藏夹列表，供界面下拉选择；返回 [{"collects_id", "name", "count"}]。"""
    source = (cfg.get("favorite_source") or "browser").lower()
    if source == "cookie":
        cookie = (session.get("cookie") or cfg.get("douyin_cookie") or "").strip()
        if not cookie:
            raise DouyinError("尚未填入网页版 Cookie，无法拉取收藏夹列表。")
        return _fetch_collections_via_cookie(cookie)
    # 浏览器路线：收藏夹分组 ID 难以从页面 DOM 可靠提取，需在实机校准 XHR 拦截后补充；
    # 这里先返回空列表，界面提示改用 Cookie 来源拉取收藏夹列表。
    return []


def _cookie_header(cookie: str) -> dict:
    return {
        "User-Agent": DESKTOP_UA,
        "Referer": "https://www.douyin.com/",
        "Cookie": cookie,
        "Accept": "application/json, text/plain, */*",
        "Origin": "https://www.douyin.com",
    }


def _fetch_via_cookie(cfg: dict, session: dict, max_pages: int = 3) -> list:
    cookie = (session.get("cookie") or cfg.get("douyin_cookie") or "").strip()
    if not cookie:
        raise DouyinError("尚未填入网页版 Cookie，无法拉取收藏列表。")
    coll_id = (cfg.get("favorite_collection_id") or "").strip()
    all_items, cursor = [], str(session.get("cursor") or "0")
    for _ in range(max_pages):
        try:
            if coll_id:
                r = requests.get(
                    COLLECTS_VIDEO_URL,
                    headers=_cookie_header(cookie),
                    params={"collects_id": coll_id, "cursor": cursor, "count": 20,
                            "device_platform": "webapp", "aid": "6383"},
                    timeout=20,
                )
            else:
                body = {
                    "count": 20,
                    "cursor": cursor,
                    "source": "1",
                    "device_platform": "webapp",
                    "aid": "6383",
                }
                r = requests.post(FAVORITE_URL, headers=_cookie_header(cookie), json=body, timeout=20)
        except requests.RequestException as e:
            raise DouyinError(f"收藏列表请求失败（网络异常）：{str(e)[:160]}")
        if r.status_code != 200:
            raise DouyinError(
                f"收藏列表被拦截（HTTP {r.status_code}）。网页接口有签名校验，纯 Cookie 可能过不了风控，"
                "建议改用浏览器扫码登录。"
            )
        try:
            payload = r.json()
        except Exception:
            raise DouyinError("收藏列表返回非 JSON（可能触发验证码或风控页面），建议改用浏览器扫码登录。")
        status_code = payload.get("status_code")
        if status_code not in (0, None):
            raise DouyinError(f"收藏接口返回错误（status_code={status_code}），登录态可能已失效，请重新登录。")
        page = _collect_items(payload)
        all_items.extend(page)
        cursor = str(payload.get("cursor") or cursor)
        if payload.get("has_more") in (0, False) or not page:
            break
    return _dedupe_items(all_items)


def _browser_profile_dir(cfg: dict) -> str:
    custom = (cfg.get("favorite_profile_dir") or "").strip()
    if custom:
        return os.path.abspath(os.path.expanduser(custom))
    return os.path.join(get_app_dir(), "browser_profile")


def _collect_items_from_page(page, max_pages: int) -> list:
    """从收藏页 DOM 提取作品 ID（浏览器路线的兜底解析；XHR 响应拦截可在此后续加强）。"""
    items, seen = [], set()
    for _ in range(max_pages):
        try:
            html = page.html or ""
        except Exception:
            html = ""
        for m in re.finditer(r"/(?:video|note)/(\d{10,22})", html):
            aid = m.group(1)
            if aid in seen:
                continue
            seen.add(aid)
            items.append({
                "aweme_id": aid,
                "is_note": "/note/" in html[max(0, m.start() - 12):m.start() + 12],
                "share_url": f"https://www.douyin.com/video/{aid}",
                "desc": "",
                "author": "",
            })
        try:
            page.scroll.to_bottom()
            time.sleep(1.0)
        except Exception:
            break
    return _dedupe_items(items)


def _fetch_via_browser(cfg: dict, session: dict, max_pages: int = 3) -> list:
    try:
        from DrissionPage import ChromiumPage, ChromiumOptions  # type: ignore
    except ImportError:
        raise FavoriteSourceUnavailable(
            "浏览器自动拉取需要 DrissionPage 组件（当前未安装）。\n"
            "可在命令行执行：pip install DrissionPage\n"
            "或在设置里把来源切换为「手动粘贴 Cookie」。"
        )
    profile_dir = _browser_profile_dir(cfg)
    os.makedirs(profile_dir, exist_ok=True)
    co = ChromiumOptions().set_user_data_path(profile_dir)
    try:
        page = ChromiumPage(co)
    except Exception as e:
        raise DouyinError(f"启动本机浏览器失败：{str(e)[:160]}")
    try:
        coll_id = (cfg.get("favorite_collection_id") or "").strip()
        url = FAVORITE_PAGE + (f"&collects_id={coll_id}" if coll_id else "")
        page.get(url)
        time.sleep(1.5)
        return _collect_items_from_page(page, max_pages)
    finally:
        # 保留浏览器进程以便会话延续，不在此处强制关闭
        pass


def fetch_favorites(cfg: dict, session: dict, max_pages: int = 3) -> list:
    """按配置来源拉取「我的收藏」，返回规范化条目列表。"""
    source = (cfg.get("favorite_source") or "browser").lower()
    if source == "cookie":
        return _fetch_via_cookie(cfg, session, max_pages)
    return _fetch_via_browser(cfg, session, max_pages)
