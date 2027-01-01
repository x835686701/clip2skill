# -*- coding: utf-8 -*-
"""程序入口：默认启动桌面 GUI；支持 --mcp-stdio / --search / --self-test"""
import sys


def main():
    args = sys.argv[1:]

    if "--mcp-stdio" in args:
        from config import load_config
        from stdio_runner import run_mcp_stdio
        cfg = load_config()
        if "--kb-root" in args:
            i = args.index("--kb-root")
            if i + 1 < len(args):
                cfg["kb_root"] = args[i + 1]
        run_mcp_stdio(lambda: cfg["kb_root"])
        return

    if "--search" in args:
        from config import load_config
        from kb import search_skills
        cfg = load_config()
        if "--kb-root" in args:
            k = args.index("--kb-root")
            if k + 1 < len(args):
                cfg["kb_root"] = args[k + 1]
        i = args.index("--search")
        q = args[i + 1] if i + 1 < len(args) else ""
        limit = 5
        if "--limit" in args:
            n = args.index("--limit")
            try:
                limit = max(1, min(50, int(args[n + 1])))
            except Exception:
                pass
        for r in search_skills(cfg["kb_root"], q, limit):
            line = f"=== [{r['id']}] {r['title']} ({r['category']}, {r['value_score']}/10) ===\n{r['raw']}\n\n"
            if sys.stdout is not None and hasattr(sys.stdout, "buffer"):
                sys.stdout.buffer.write(line.encode("utf-8", errors="replace"))
                sys.stdout.buffer.flush()
            elif sys.stdout is not None:
                sys.stdout.write(line)
        return

    if "--self-test-offline" in args:
        from selftest import run_offline_self_test
        i = args.index("--self-test-offline")
        work_dir = args[i + 1] if i + 1 < len(args) and not args[i + 1].startswith("--") else None
        ok = run_offline_self_test(work_dir)
        sys.exit(0 if ok else 1)

    if "--self-test" in args:
        from selftest import run_self_test
        i = args.index("--self-test")
        work_dir = args[i + 1] if i + 1 < len(args) else None
        ok = run_self_test(work_dir)
        sys.exit(0 if ok else 1)

    # 默认启动 GUI
    import tkinter as tk
    from gui import SkillKBApp

    # Windows 高 DPI 清晰度适配
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    root = tk.Tk()

    def _report_cb_exc(exc, val, tb):
        import traceback
        from config import get_app_dir
        import os
        try:
            with open(os.path.join(get_app_dir(), "gui_callback_error.log"), "a", encoding="utf-8") as f:
                f.write("".join(traceback.format_exception(exc, val, tb)) + "\n")
        except Exception:
            pass

    root.reportcallbackexception = _report_cb_exc
    SkillKBApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
