# -*- coding: utf-8 -*-
"""全局配置、常量与路径管理"""
import glob
import json
import os
import shutil
import sys

APP_NAME = "技炼 Clip2Skill"
APP_VERSION = "0.1.0"
APP_ID = "clip2skill"

CATEGORIES = [
    "编程开发",
    "AI工具与提示词",
    "游戏开发",
    "自媒体创作",
    "效率办公",
    "设计视觉",
    "生活技巧",
    "其他",
]

LLM_PRESETS = {
    "DeepSeek（推荐，便宜好用）": {
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "env_keys": ["DEEPSEEK_API_KEY"],
    },
    "火山方舟（豆包大模型）": {
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "model": "doubao-seed-1-6-250615",
        "env_keys": ["ARK_API_KEY"],
    },
    "通义千问（阿里云百炼）": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "env_keys": ["DASHSCOPE_API_KEY"],
    },
    "OpenAI": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "env_keys": ["OPENAI_API_KEY"],
    },
    "自定义（OpenAI 兼容接口）": {
        "base_url": "",
        "model": "",
        "env_keys": ["OPENAI_API_KEY"],
    },
}

ASR_PRESETS = {
    "硅基流动 SenseVoiceSmall（中文推荐）": {
        "base_url": "https://api.siliconflow.cn/v1",
        "model": "FunAudioLLM/SenseVoiceSmall",
        "env_keys": ["SILICONFLOW_API_KEY"],
    },
    "OpenAI Whisper": {
        "base_url": "https://api.openai.com/v1",
        "model": "whisper-1",
        "env_keys": ["OPENAI_API_KEY"],
    },
    "Groq Whisper": {
        "base_url": "https://api.groq.com/openai/v1",
        "model": "whisper-large-v3-turbo",
        "env_keys": ["GROQ_API_KEY"],
    },
    "自定义（OpenAI 兼容转写接口）": {
        "base_url": "",
        "model": "",
        "env_keys": [],
    },
}

LOCAL_MODELS = {
    "ggml-small.bin（约465MB，中文准确推荐）": "ggml-small.bin",
    "ggml-small-q5_1.bin（约181MB，均衡快速）": "ggml-small-q5_1.bin",
    "ggml-base.bin（约141MB，最轻量）": "ggml-base.bin",
}


def get_app_dir() -> str:
    # 支持通过 CLIP2SKILL_HOME 隔离运行数据目录（测试、CI、便携模式均可用）
    custom = os.environ.get("CLIP2SKILL_HOME", "").strip()
    if custom:
        path = os.path.abspath(os.path.expanduser(custom))
    else:
        # 沿用早期内部目录名 DouyinSkillKB，保证已下载的离线模型与配置可平滑复用
        home = os.path.expanduser("~")
        if os.name == "nt":
            base = os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
            path = os.path.join(base, "DouyinSkillKB")
        elif sys.platform == "darwin":
            path = os.path.join(home, "Library", "Application Support", "DouyinSkillKB")
        else:
            base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
            path = os.path.join(base, "DouyinSkillKB")
    os.makedirs(path, exist_ok=True)
    return path


def default_kb_root() -> str:
    if os.name == "nt" and os.path.isdir("D:\\"):
        return "D:\\AI-Knowledge"
    docs = os.path.join(os.path.expanduser("~"), "Documents")
    return os.path.join(docs, "AI-Knowledge")


def config_path() -> str:
    return os.path.join(get_app_dir(), "config.json")


def default_config() -> dict:
    return {
        "kb_root": default_kb_root(),
        "llm_provider": "DeepSeek（推荐，便宜好用）",
        "llm_base_url": LLM_PRESETS["DeepSeek（推荐，便宜好用）"]["base_url"],
        "llm_api_key": "",
        "llm_model": LLM_PRESETS["DeepSeek（推荐，便宜好用）"]["model"],
        "asr_mode": "local",  # local / cloud / caption
        "local_model": "ggml-small.bin",
        "asr_base_url": ASR_PRESETS["硅基流动 SenseVoiceSmall（中文推荐）"]["base_url"],
        "asr_model": "FunAudioLLM/SenseVoiceSmall",
        "asr_api_key": "",
        "asr_use_llm_key": False,
        "mcp_port": 8765,
        "auto_start_server": True,
        "filter_ads": True,
        "category_hint": "自动分类",
        # 剪贴板自动解析：开启后后台监听剪贴板，复制到抖音分享链接即自动提炼入库
        "auto_parse_enabled": False,
        "auto_parse_interval": 3,      # 剪贴板轮询间隔（秒）
        "auto_parse_silent": True,      # 自动任务静默入库，不弹完成提示窗
        # 收藏夹登录态自动拉取
        "favorite_poll_enabled": False,     # 是否后台定时拉取「我的收藏」
        "favorite_poll_interval": 300,      # 收藏轮询间隔（秒）
        "favorite_source": "browser",       # browser（本机浏览器扫码）/ cookie（手动粘贴 Cookie）
        "favorite_profile_dir": "",         # 浏览器独立会话目录（留空则用应用目录下 browser_profile）
        "douyin_cookie": "",                # 手动粘贴的网页版 Cookie（仅 cookie 来源使用，仅存本机）
        "favorite_collection_id": "",       # 指定收藏夹 ID；空表示解析全部收藏
        "favorite_collection_name": "",     # 指定收藏夹名称（仅用于界面展示）
    }


def load_config() -> dict:
    cfg = default_config()
    p = config_path()
    if os.path.isfile(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                for k in cfg.keys():
                    if k in saved and saved[k] is not None:
                        cfg[k] = saved[k]
        except Exception:
            pass
    try:
        cfg["mcp_port"] = int(cfg["mcp_port"])
    except Exception:
        cfg["mcp_port"] = 8765
    return cfg


def save_config(cfg: dict) -> None:
    p = config_path()
    tmp = p + ".tmp"
    clean = default_config()
    for k in clean.keys():
        if k in cfg and cfg[k] is not None:
            clean[k] = cfg[k]
    try:
        clean["mcp_port"] = int(clean["mcp_port"])
    except Exception:
        clean["mcp_port"] = 8765
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(clean, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def env_key_for_llm(cfg: dict) -> str:
    key = (cfg.get("llm_api_key") or "").strip()
    if key:
        return key
    base = (cfg.get("llm_base_url") or "").lower()
    prov = cfg.get("llm_provider", "")
    preset = LLM_PRESETS.get(prov, {})
    if "deepseek" in base:
        return os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if "volces.com" in base or "火山" in prov:
        return os.environ.get("ARK_API_KEY", "").strip()
    if "dashscope" in base or "通义" in prov:
        return os.environ.get("DASHSCOPE_API_KEY", "").strip()
    if "openai.com" in base:
        return os.environ.get("OPENAI_API_KEY", "").strip()
    for ek in preset.get("env_keys", []):
        v = os.environ.get(ek, "").strip()
        if v:
            return v
    return ""


def env_key_for_asr(cfg: dict) -> str:
    if cfg.get("asr_use_llm_key"):
        return env_key_for_llm(cfg)
    key = (cfg.get("asr_api_key") or "").strip()
    if key:
        return key
    base = (cfg.get("asr_base_url") or "").lower()
    if "siliconflow" in base:
        return os.environ.get("SILICONFLOW_API_KEY", "").strip()
    if "groq" in base:
        return os.environ.get("GROQ_API_KEY", "").strip()
    if "openai.com" in base:
        return os.environ.get("OPENAI_API_KEY", "").strip()
    return ""


def find_ffmpeg() -> str:
    """查找可用的 ffmpeg 可执行文件，找不到返回空字符串"""
    found = shutil.which("ffmpeg")
    if found and os.path.isfile(found):
        return found
    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    candidates = [
        os.path.join(get_app_dir(), "ffmpeg", exe),
        os.path.join(get_app_dir(), "ffmpeg", "bin", exe),
    ]
    if os.name == "nt":
        candidates.insert(0, r"C:\ffmpeg\bin\ffmpeg.exe")
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    matches = glob.glob(os.path.join(get_app_dir(), "ffmpeg", "**", exe), recursive=True)
    if matches:
        return matches[0]
    return ""
