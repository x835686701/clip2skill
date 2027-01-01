# -*- coding: utf-8 -*-
"""语音转文字：本地离线 whisper.cpp（内置引擎 + 国内高速模型源）或 OpenAI 兼容云端接口"""
import hashlib
import math
import os
import shutil
import struct
import subprocess
import tempfile
import time
import wave
import zipfile

import requests

from config import find_ffmpeg, get_app_dir
from llm import normalize_base_url

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

MODEL_SOURCES = {
    "ggml-small.bin": [
        ("kitkatl/whisper.cpp", "ggml-small.bin"),
        ("42ailab/Whisper-Small-GGML", "ggml-small.bin"),
        ("cjc1887415157/whisper.cpp", "ggml-small.bin"),
        ("teshoudong/whisper.cpp", "ggml-small.bin"),
        ("hunter23333/whisper.cpp", "ggml-small.bin"),
    ],
    "ggml-small-q5_1.bin": [
        ("cjc1887415157/whisper.cpp", "ggml-small-q5_1.bin"),
        ("SixStons/whisper.cpp", "ggml-small-q5_1.bin"),
        ("onemira/whisper-small-ggml", "ggml-small-q5_1.bin"),
    ],
    "ggml-base.bin": [
        ("kitkatl/whisper.cpp", "ggml-base.bin"),
        ("cjc1887415157/whisper.cpp", "ggml-base.bin"),
        ("hunter23333/whisper.cpp", "ggml-base.bin"),
        ("teshoudong/whisper.cpp", "ggml-base.bin"),
    ],
}


def _resource_path(rel: str) -> str:
    import sys
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def _progress(progress_cb, pct, text):
    if progress_cb:
        try:
            progress_cb(pct, text)
        except Exception:
            pass


def asr_root() -> str:
    d = os.path.join(get_app_dir(), "asr")
    os.makedirs(d, exist_ok=True)
    return d


def _engine_exe_names() -> tuple:
    if os.name == "nt":
        return ("whisper-cli.exe", "main.exe")
    return ("whisper-cli", "main")


def find_engine_exe() -> str:
    eng_dir = os.path.join(asr_root(), "engine")
    names = _engine_exe_names()
    for name in names:
        p = os.path.join(eng_dir, name)
        if os.path.isfile(p):
            return p
    if os.path.isdir(eng_dir):
        for root, _, files in os.walk(eng_dir):
            for name in names:
                if name in files:
                    p = os.path.join(root, name)
                    if os.name != "nt" and not os.access(p, os.X_OK):
                        try:
                            os.chmod(p, 0o755)
                        except OSError:
                            pass
                    return p
    return ""


def model_path(model_name: str) -> str:
    return os.path.join(asr_root(), "models", model_name)


def is_model_ready(model_name: str) -> bool:
    p = model_path(model_name)
    return os.path.isfile(p) and os.path.getsize(p) > 50 * 1024 * 1024


def ensure_engine(progress_cb=None, cancel_event=None) -> str:
    exe = find_engine_exe()
    if exe:
        return exe
    zip_src = _resource_path(os.path.join("assets", "whisper-engine-win-x64.zip"))
    eng_dir = os.path.join(asr_root(), "engine")
    os.makedirs(eng_dir, exist_ok=True)
    if os.path.isfile(zip_src):
        _progress(progress_cb, None, "正在解压内置本地转写引擎…")
        with zipfile.ZipFile(zip_src, "r") as zf:
            for m in zf.infolist():
                # 防目录穿越
                target = os.path.abspath(os.path.join(eng_dir, m.filename))
                if not target.startswith(os.path.abspath(eng_dir) + os.sep) and target != os.path.abspath(eng_dir):
                    continue
                zf.extract(m, eng_dir)
        # 同步释放第三方引擎的 MIT 许可证文本（若随包内置）
        lic_src = _resource_path(os.path.join("assets", "WHISPER_CPP_LICENSE.txt"))
        if os.path.isfile(lic_src):
            try:
                shutil.copyfile(lic_src, os.path.join(eng_dir, "LICENSE-whisper.cpp.txt"))
            except OSError:
                pass
        exe = find_engine_exe()
        if exe:
            return exe

    # 兜底在线下载
    url = "https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip"
    _progress(progress_cb, 0, "内置引擎缺失，正在在线下载转写引擎…")
    _download_stream([url], os.path.join(asr_root(), "engine_dl.zip"), progress_cb, cancel_event, min_mb=2)
    with zipfile.ZipFile(os.path.join(asr_root(), "engine_dl.zip"), "r") as zf:
        zf.extractall(eng_dir)
    exe = find_engine_exe()
    if not exe:
        raise RuntimeError("转写引擎解压后未找到 whisper-cli.exe，请检查杀毒软件是否拦截。")
    return exe


def _download_stream(urls: list, dest_path: str, progress_cb=None, cancel_event=None, min_mb: int = 1) -> None:
    last_err = "无下载地址"
    os.makedirs(os.path.dirname(os.path.abspath(dest_path)), exist_ok=True)
    for url in urls:
        tmp = dest_path + ".part"
        try:
            with requests.get(url, stream=True, timeout=(15, 40), allow_redirects=True, headers={"User-Agent": "Clip2Skill/0.1.0"}) as r:
                if r.status_code != 200:
                    last_err = f"HTTP {r.status_code}"
                    continue
                total = int(r.headers.get("Content-Length") or 0)
                got = 0
                h = hashlib.sha256()
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(512 * 1024):
                        if cancel_event is not None and cancel_event.is_set():
                            raise InterruptedError("用户取消了下载")
                        if not chunk:
                            continue
                        f.write(chunk)
                        h.update(chunk)
                        got += len(chunk)
                        pct = (got / total * 100) if total > 0 else None
                        mb_done = got / 1048576
                        mb_total = total / 1048576
                        msg = f"下载本地模型中… {mb_done:.0f}/{mb_total:.0f} MB" if total else f"下载本地模型中… {mb_done:.1f} MB"
                        _progress(progress_cb, pct, msg)
                if got < min_mb * 1024 * 1024:
                    last_err = f"文件过小（{got} 字节），非有效模型"
                    continue
                # 校验 ModelScope 提供的 SHA256
                expected_sha = getattr(_download_stream, "_expected_sha", "")
                if expected_sha and h.hexdigest().lower() != expected_sha.lower():
                    last_err = "SHA256 校验不一致"
                    continue
                expected_size = getattr(_download_stream, "_expected_size", 0)
                if expected_size and got != expected_size:
                    last_err = f"文件大小不完整（期望 {expected_size}，实际 {got}）"
                    continue
                os.replace(tmp, dest_path)
                return
        except InterruptedError:
            raise
        except Exception as e:
            last_err = str(e)[:200]
    raise RuntimeError(f"模型下载失败：{last_err}")


def ensure_model(model_name: str, progress_cb=None, cancel_event=None, force: bool = False) -> str:
    dest = model_path(model_name)
    if not force and is_model_ready(model_name):
        return dest

    sources = MODEL_SOURCES.get(model_name, MODEL_SOURCES["ggml-small.bin"])
    _progress(progress_cb, 0, "正在获取模型信息…")

    for repo, remote in sources:
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("用户取消了任务")
        size = 0
        sha = ""
        try:
            r = requests.get(f"https://modelscope.cn/api/v1/models/{repo}/repo/files",
                             params={"Recursive": True}, timeout=10)
            files = r.json().get("Data", {}).get("Files", [])
            info = next((f for f in files if f.get("Path") == remote or f.get("Name") == model_name), None)
            if info:
                size = int(info.get("Size") or 0)
                sha = info.get("Sha256") or ""
        except Exception:
            pass

        url = f"https://modelscope.cn/models/{repo}/resolve/master/{remote}"
        try:
            _download_stream._expected_sha = sha
            _download_stream._expected_size = size
            _progress(progress_cb, 0, f"准备从国内镜像下载 {model_name}（约 {size/1048576:.0f}MB）…" if size else f"准备下载 {model_name}…")
            _download_stream([url], dest, progress_cb, cancel_event, min_mb=50)
            _progress(progress_cb, 100, "本地模型下载并校验完成")
            return dest
        except InterruptedError:
            raise
        except Exception:
            continue
        finally:
            _download_stream._expected_sha = ""
            _download_stream._expected_size = 0

    raise RuntimeError(f"未能从所有镜像下载到模型 {model_name}，请检查网络连接后重试。")


def _run_proc_cancellable(cmd: list, cwd: str, cancel_event, timeout: int, log_path: str) -> str:
    flags = CREATE_NO_WINDOW
    start = time.time()
    with open(log_path, "wb") as lf:
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=lf, stderr=subprocess.STDOUT, creationflags=flags)
        try:
            while True:
                rc = proc.poll()
                if rc is not None:
                    break
                if cancel_event is not None and cancel_event.is_set():
                    proc.kill()
                    raise InterruptedError("用户取消了任务")
                if time.time() - start > timeout:
                    proc.kill()
                    raise TimeoutError(f"进程执行超时（>{timeout}秒）")
                time.sleep(0.25)
        finally:
            if proc.poll() is None:
                proc.kill()

    with open(log_path, "rb") as lf:
        txt = lf.read().decode("utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"命令执行失败（退出码 {proc.returncode}）：\n{txt[-1200:]}")
    return txt


def extract_wav(input_path: str, out_wav: str, ffmpeg_path: str, cancel_event=None) -> str:
    if not ffmpeg_path:
        raise RuntimeError("未找到 ffmpeg。本地转写需要 ffmpeg 转换音频：Windows 可将其加入 PATH（如 C:\\ffmpeg\\bin），macOS/Linux 可通过 brew/apt 安装；也可在设置中切换到「云端转写接口」。")
    cmd = [ffmpeg_path, "-y", "-i", input_path, "-vn", "-ac", "1", "-ar", "16000", "-f", "wav", out_wav]
    log_path = out_wav + ".log"
    _run_proc_cancellable(cmd, os.path.dirname(out_wav), cancel_event, 600, log_path)
    if not os.path.isfile(out_wav) or os.path.getsize(out_wav) < 1000:
        raise RuntimeError("ffmpeg 提取音频失败，文件可能损坏或没有音轨。")
    return out_wav


def prepare_cloud_audio(input_path: str, work_dir: str, cancel_event=None) -> str:
    """云端转写优先用 ffmpeg 压缩成轻量 mp3；若无 ffmpeg 且原文件本身受支持则直接上传"""
    ffmpeg_path = find_ffmpeg()
    out_mp3 = os.path.join(work_dir, "cloud_audio.mp3")
    if ffmpeg_path:
        try:
            cmd = [ffmpeg_path, "-y", "-i", input_path, "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", out_mp3]
            _run_proc_cancellable(cmd, work_dir, cancel_event, 600, out_mp3 + ".log")
            if os.path.isfile(out_mp3) and os.path.getsize(out_mp3) > 1000:
                return out_mp3
        except Exception:
            pass
    ext = os.path.splitext(input_path)[1].lower()
    if ext in (".mp3", ".wav", ".m4a", ".mp4", ".webm", ".ogg"):
        return input_path
    raise RuntimeError("云端转写需要 ffmpeg 转换音频格式，但未找到 ffmpeg。")


def transcribe_local(input_path: str, model_name: str, progress_cb=None, cancel_event=None) -> str:
    _progress(progress_cb, 5, "检查本地转写引擎…")
    exe = ensure_engine(progress_cb, cancel_event)
    _progress(progress_cb, 15, "检查本地离线模型（首次需自动下载一次）…")
    model = ensure_model(model_name, progress_cb, cancel_event)

    work_dir = tempfile.mkdtemp(prefix="dy_kb_asr_")
    try:
        wav_path = os.path.join(work_dir, "audio.wav")
        _progress(progress_cb, 45, "正在提取音频为 WAV…")
        extract_wav(input_path, wav_path, find_ffmpeg(), cancel_event)

        outbase = os.path.join(work_dir, "result")
        log_path = os.path.join(work_dir, "whisper.log")
        threads = str(min(8, os.cpu_count() or 4))
        cmd = [exe, "-m", model, "-f", wav_path, "-l", "zh", "-otxt", "-of", outbase, "-nt", "-t", threads]
        _progress(progress_cb, 55, f"正在本地离线转写（模型 {model_name.split('.')[0]}）…")
        _run_proc_cancellable(cmd, os.path.dirname(exe), cancel_event, 3600, log_path)

        txt_file = outbase + ".txt"
        if not os.path.isfile(txt_file):
            raise RuntimeError("转写完成但未生成文本文件。")
        with open(txt_file, "r", encoding="utf-8", errors="replace") as f:
            text = f.read().strip()
        _progress(progress_cb, 90, f"本地转写完成，共 {len(text)} 字")
        return text
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def transcribe_cloud(input_path: str, base_url: str, api_key: str, model: str, cancel_event=None) -> str:
    if not (api_key or "").strip():
        raise RuntimeError("未填写云端转写的 API Key，请在「设置」中配置，或将转写模式改为「本地离线转写」。")
    b = (base_url or "").strip().rstrip("/")
    if b.endswith("/audio/transcriptions"):
        url = b
    else:
        url = normalize_base_url(b) + "/audio/transcriptions"

    work_dir = tempfile.mkdtemp(prefix="dy_kb_cloud_")
    try:
        audio_path = prepare_cloud_audio(input_path, work_dir, cancel_event)
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("用户取消了任务")

        ext = os.path.splitext(audio_path)[1].lower()
        mime = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".mp4": "video/mp4", ".m4a": "audio/mp4"}.get(ext, "application/octet-stream")

        def _post(extra_data):
            with open(audio_path, "rb") as f:
                files = {"file": (os.path.basename(audio_path), f, mime)}
                return requests.post(
                    url,
                    headers={"Authorization": f"Bearer {api_key.strip()}"},
                    files=files,
                    data=extra_data,
                    timeout=(20, 300),
                )

        data = {"model": model.strip()}
        r = _post(data)
        if r.status_code == 400:
            # 部分服务对额外字段敏感，精简后重试一次
            r = _post({"model": model.strip()})

        if r.status_code != 200:
            detail = r.text[:400]
            try:
                detail = r.json().get("error", {}).get("message") or detail
            except Exception:
                pass
            raise RuntimeError(f"云端转写接口返回 HTTP {r.status_code}：{detail}")

        try:
            js = r.json()
            text = js.get("text") or ""
            if not text and isinstance(js.get("segments"), list):
                text = "".join(s.get("text", "") for s in js["segments"])
            text = str(text).strip()
        except Exception:
            text = r.text.strip()

        if not text:
            raise RuntimeError("云端转写返回了空文本，音频可能无清晰人声。")
        return text
    except requests.Timeout:
        raise RuntimeError("云端转写请求超时，请检查网络或改用本地离线转写。")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def make_test_wav(path: str, seconds: float = 1.0, freq: float = 440.0, rate: int = 16000) -> None:
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        frames = bytearray()
        for i in range(int(rate * seconds)):
            val = int(12000 * math.sin(2 * math.pi * freq * i / rate))
            frames += struct.pack("<h", val)
        wf.writeframes(bytes(frames))


def test_cloud_asr(base_url: str, api_key: str, model: str) -> str:
    tmp = os.path.join(tempfile.gettempdir(), f"dy_kb_test_{int(time.time())}.wav")
    make_test_wav(tmp, 1.0)
    try:
        text = transcribe_cloud(tmp, base_url, api_key, model)
        return f"云端转写接口连通正常（返回测试文本长度 {len(text)}）"
    except RuntimeError as e:
        msg = str(e)
        if "返回了空文本" in msg or "HTTP 200" in msg:
            return "云端转写接口鉴权与连通正常（测试静音波形未识别出文字属正常）"
        raise
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
