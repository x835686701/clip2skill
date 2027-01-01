# -*- coding: utf-8 -*-
"""构建期获取官方 whisper.cpp Windows 预编译引擎，并精简重打包为内置 zip。

为什么不把第三方二进制 zip 直接提交进 Git 仓库？
1. 源码仓库保持纯文本、轻量，方便代码审查与 diff。
2. 每次构建直接从 whisper.cpp 官方 GitHub Release 拉取固定版本并校验 SHA256，
   确保供应链可溯源、构建可复现。
"""
import argparse
import hashlib
import io
import os
import sys
import tempfile
import urllib.request
import zipfile


def _force_utf8_console():
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

WHISPER_CPP_TAG = "b5907"
ORIG_ZIP_URL = f"https://github.com/ggml-org/whisper.cpp/releases/download/{WHISPER_CPP_TAG}/whisper-bin-x64.zip"
ORIG_ZIP_SIZE = 9168428
ORIG_ZIP_SHA256 = "ECCA07B277D943E9B9F4712856A144B857271A6B333104E511E1988E80DB582B"
LICENSE_URL = f"https://raw.githubusercontent.com/ggml-org/whisper.cpp/{WHISPER_CPP_TAG}/LICENSE"

# 兜底许可证文本（离线环境下仍可生成完整的合规声明文件）
WHISPER_CPP_LICENSE_FALLBACK = """MIT License

Copyright (c) 2023 Georgi Gerganov

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def _download(url: str, dest: str) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "Clip2Skill-BuildScript"})
    with urllib.request.urlopen(req, timeout=120) as resp, open(dest, "wb") as out:
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)


def ensure_engine_assets(repo_root: str = REPO_ROOT, force: bool = False, local_zip: str = "") -> str:
    assets_dir = os.path.join(repo_root, "src", "assets")
    os.makedirs(assets_dir, exist_ok=True)
    out_zip = os.path.join(assets_dir, "whisper-engine-win-x64.zip")
    lic_path = os.path.join(assets_dir, "WHISPER_CPP_LICENSE.txt")

    # 1) 获取 whisper.cpp LICENSE 文本（用于随软件分发，履行 MIT 协议署名义务）
    if force or not os.path.isfile(lic_path):
        lic_text = WHISPER_CPP_LICENSE_FALLBACK
        try:
            req = urllib.request.Request(LICENSE_URL, headers={"User-Agent": "Clip2Skill-BuildScript"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                txt = resp.read().decode("utf-8").strip()
            if "MIT License" in txt:
                lic_text = txt + "\n"
        except Exception as e:
            print(f"[fetch-engine] 在线获取 LICENSE 失败，使用内置兜底文本：{e}")
        with open(lic_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(lic_text)

    # 2) 生成精简引擎 zip（只保留 whisper-cli.exe 与运行必需的 ggml*.dll / whisper.dll）
    if os.path.isfile(out_zip) and not force:
        print(f"[fetch-engine] 内置引擎 zip 已存在，跳过：{out_zip}")
        return out_zip

    local_zip = local_zip or os.environ.get("CLIP2SKILL_WHISPER_ZIP", "")
    if local_zip:
        if not os.path.isfile(local_zip):
            raise FileNotFoundError(f"指定的本地引擎 zip 不存在：{local_zip}")
        import shutil as _shutil
        tmp_dir = tempfile.mkdtemp(prefix="clip2skill_engine_")
        try:
            orig_zip = os.path.join(tmp_dir, "whisper-bin-x64.zip")
            _shutil.copyfile(local_zip, orig_zip)
            _extract_and_pack(orig_zip, out_zip)
        finally:
            _shutil.rmtree(tmp_dir, ignore_errors=True)
        print(f"[fetch-engine] 已从本地包生成精简引擎 zip：{out_zip}")
        return out_zip

    with tempfile.TemporaryDirectory(prefix="clip2skill_engine_") as tmp:
        orig_zip = os.path.join(tmp, "whisper-bin-x64.zip")
        print(f"[fetch-engine] 下载官方 whisper.cpp {WHISPER_CPP_TAG}：{ORIG_ZIP_URL}")
        print("[fetch-engine] 提示：若国内直连 GitHub 下载过慢，可先手动下载该 zip 后加参数 --local-zip <路径> 离线构建。")
        _download(ORIG_ZIP_URL, orig_zip)
        size = os.path.getsize(orig_zip)
        digest = _sha256_file(orig_zip)
        if size != ORIG_ZIP_SIZE or digest != ORIG_ZIP_SHA256:
            raise RuntimeError(
                f"官方引擎包校验失败！期望 size={ORIG_ZIP_SIZE}, sha256={ORIG_ZIP_SHA256}；"
                f"实际 size={size}, sha256={digest}。请检查官方 release 是否被篡改或版本号是否更新。"
            )
        _extract_and_pack(orig_zip, out_zip)
    if not os.path.isfile(out_zip):
        raise RuntimeError(f"引擎包生成失败，未找到输出文件：{out_zip}")
    print(f"[fetch-engine] 精简引擎 zip 生成完成：{out_zip}")
    return out_zip


def _extract_and_pack(orig_zip: str, out_zip: str) -> None:
    size = os.path.getsize(orig_zip)
    digest = _sha256_file(orig_zip)
    if size != ORIG_ZIP_SIZE or digest != ORIG_ZIP_SHA256:
        raise RuntimeError(
            f"引擎包校验失败！期望 size={ORIG_ZIP_SIZE}, sha256={ORIG_ZIP_SHA256}；"
            f"实际 size={size}, sha256={digest}。请确认使用的是官方 b5907 的 whisper-bin-x64.zip。"
        )
    keep = {}
    with zipfile.ZipFile(orig_zip, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            base = os.path.basename(info.filename)
            low = base.lower()
            if low == "whisper-cli.exe" or low == "whisper.dll" or (low.startswith("ggml") and low.endswith(".dll")):
                keep[base] = zf.read(info.filename)

    required = {"whisper-cli.exe", "whisper.dll"}
    if not required.issubset(keep.keys()) or not any(k.lower().startswith("ggml") for k in keep):
        raise RuntimeError(f"引擎包内缺少必需文件，实际提取到：{sorted(keep.keys())}")

    # 固定时间戳与排序，保证输出 zip 字节可复现
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for name in sorted(keep.keys()):
            zi = zipfile.ZipInfo(name, date_time=(2024, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            out.writestr(zi, keep[name])

    print(f"[fetch-engine] 精简引擎文件：{', '.join(sorted(keep))}（{os.path.getsize(out_zip)} 字节）")


if __name__ == "__main__":
    _force_utf8_console()
    parser = argparse.ArgumentParser(description="下载并精简打包官方 whisper.cpp 引擎")
    parser.add_argument("--force", action="store_true", help="强制重新下载生成")
    parser.add_argument("--local-zip", default="", help="使用本地已下载的官方 whisper-bin-x64.zip（免下载，仍需通过 SHA256 校验）")
    args = parser.parse_args()
    ensure_engine_assets(force=args.force, local_zip=args.local_zip)
