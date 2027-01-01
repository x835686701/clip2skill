# -*- coding: utf-8 -*-
"""同步更新项目内所有版本号常量：python scripts/bump_version.py 0.2.0"""
import os
import re
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    if len(sys.argv) < 2 or not re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?", sys.argv[1]):
        print("用法: python scripts/bump_version.py <x.y.z>，例如 0.2.0")
        sys.exit(2)
    version = sys.argv[1]
    targets = [
        (os.path.join(REPO_ROOT, "src", "config.py"), r'APP_VERSION\s*=\s*"[^"]+"', f'APP_VERSION = "{version}"'),
        (os.path.join(REPO_ROOT, "src", "mcp_stdio_template.py"), r'"serverInfo":\s*\{"name":\s*"clip2skill",\s*"version":\s*"[^"]+"\}',
         f'"serverInfo": {{"name": "clip2skill", "version": "{version}"}}'),
    ]
    for path, pattern, repl in targets:
        with open(path, "r", encoding="utf-8", newline="") as f:
            text = f.read()
        new_text, n = re.subn(pattern, repl, text, count=1)
        if n != 1:
            raise RuntimeError(f"未能在 {path} 匹配到版本字段：{pattern}")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(new_text)
        print(f"已更新 {os.path.relpath(path, REPO_ROOT)} -> {version}")
    print(f"版本号已同步为 {version}。请记得同步整理 CHANGELOG.md 并提交 tag v{version}。")


if __name__ == "__main__":
    main()
