# -*- coding: utf-8 -*-
"""一键打包桌面程序（默认输出 dist/Clip2Skill.exe）。

用法：
    pip install -r requirements-dev.txt
    python scripts/build.py
"""
import os
import shutil
import subprocess
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _force_utf8_console():
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def main():
    _force_utf8_console()
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    # 当 --local-zip 未提供时由 build.py 从 ensure_engine_assets 拉取，这里不重复导入 print 阻塞问题
    from fetch_whisper_engine import ensure_engine_assets, _force_utf8_console as _ff
    _ff()

    local_zip = ""
    if "--local-zip" in sys.argv:
        i = sys.argv.index("--local-zip")
        if i + 1 < len(sys.argv):
            local_zip = sys.argv[i + 1]

    assets_dir = os.path.join(REPO_ROOT, "src", "assets")
    engine_zip = ensure_engine_assets(REPO_ROOT, local_zip=local_zip)
    license_txt = os.path.join(assets_dir, "WHISPER_CPP_LICENSE.txt")
    icon_path = os.path.join(assets_dir, "icon.ico")

    # 使用独立 dist 与 build 目录，避免污染本地其它实验产物
    dist_dir = os.path.join(REPO_ROOT, "dist")
    build_dir = os.path.join(REPO_ROOT, "build")
    os.makedirs(dist_dir, exist_ok=True)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name", "Clip2Skill",
        "--paths", os.path.join(REPO_ROOT, "src"),
        "--distpath", dist_dir,
        "--workpath", build_dir,
        "--specpath", build_dir,
        "--add-data", f"{engine_zip}{os.pathsep}assets",
        "--add-data", f"{license_txt}{os.pathsep}assets",
    ]
    if os.path.isfile(icon_path):
        cmd += ["--icon", icon_path]
    cmd.append(os.path.join(REPO_ROOT, "src", "main.py"))

    print("[build] 执行：", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=REPO_ROOT, check=True)

    exe_name = "Clip2Skill.exe" if os.name == "nt" else "Clip2Skill"
    out_exe = os.path.join(dist_dir, exe_name)
    if not os.path.isfile(out_exe):
        raise RuntimeError(f"打包完成但未找到产物：{out_exe}")
    print(f"[build] 打包成功：{out_exe}（{os.path.getsize(out_exe) / 1048576:.2f} MB）")


if __name__ == "__main__":
    main()
