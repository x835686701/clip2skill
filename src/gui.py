# -*- coding: utf-8 -*-
"""桌面图形界面（Tkinter）"""
import os
import queue
import subprocess
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

import asr
import douyin
import kb
import llm
import pipeline
from config import (
    APP_VERSION,
    ASR_PRESETS,
    CATEGORIES,
    LLM_PRESETS,
    LOCAL_MODELS,
    config_path,
    env_key_for_asr,
    env_key_for_llm,
    get_app_dir,
    load_config,
    save_config,
)
from server import LocalServiceManager

BG = "#F4F6FA"
CARD = "#FFFFFF"
BORDER = "#E5E7EB"
TEXT = "#1F2937"
MUTED = "#6B7280"
BLUE = "#2563EB"
BLUE_DARK = "#1D4ED8"
BLUE_SOFT = "#EEF2FF"
GREEN = "#16A34A"
RED = "#DC2626"
FONT = "Microsoft YaHei UI"

ASR_MODE_LABELS = {
    "local": "本地离线转写（免费推荐，无需额外Key）",
    "cloud": "云端转写接口（速度快，按量计费）",
    "caption": "仅用视频标题/配文（不下载视频不转写，最快）",
}
LABEL_TO_ASR_MODE = {v: k for k, v in ASR_MODE_LABELS.items()}


def _font(size=10, bold=False):
    return (FONT, size, "bold") if bold else (FONT, size)


def make_label(parent, text="", size=10, bold=False, color=TEXT, bg=CARD, **kw):
    return tk.Label(parent, text=text, font=_font(size, bold), fg=color, bg=bg, anchor="w", justify="left", **kw)


def make_entry(parent, var, width=30, show=None):
    return tk.Entry(
        parent, textvariable=var, width=width, font=_font(10), show=show,
        bg="white", fg=TEXT, insertbackground=TEXT, relief="solid", bd=1,
        highlightthickness=1, highlightbackground="#D1D5DB", highlightcolor=BLUE,
    )


def make_btn(parent, text, command, primary=False, danger=False, padx=12, pady=5, size=9):
    if primary:
        bg, fg, abg = BLUE, "white", BLUE_DARK
    elif danger:
        bg, fg, abg = "#FEE2E2", "#B91C1C", "#FECACA"
    else:
        bg, fg, abg = BLUE_SOFT, BLUE_DARK, "#DBEAFE"
    return tk.Button(
        parent, text=text, command=command, bg=bg, fg=fg,
        activebackground=abg, activeforeground=fg,
        font=_font(size, primary), relief="flat", cursor="hand2", padx=padx, pady=pady,
    )


def make_card(parent, title="", **pack_kw):
    outer = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1, bd=0)
    if pack_kw:
        outer.pack(**pack_kw)
    if title:
        make_label(outer, title, size=11, bold=True, color=BLUE_DARK, bg=CARD).pack(anchor="w", padx=14, pady=(12, 6))
    body = tk.Frame(outer, bg=CARD)
    body.pack(fill="both", expand=True, padx=14, pady=(0, 12))
    return outer, body


class ScrollArea:
    """可滚动的容器，返回 inner frame 供放置控件"""
    def __init__(self, parent, bg=BG):
        self.canvas = tk.Canvas(parent, bg=bg, highlightthickness=0)
        self.vsb = ttk.Scrollbar(parent, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.vsb.pack(side="right", fill="y")

        self.inner = tk.Frame(self.canvas, bg=bg)
        self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._on_inner_cfg)
        self.canvas.bind("<Configure>", self._on_canvas_cfg)
        self.canvas.bind("<Enter>", lambda e: self._bind_wheel(True))
        self.canvas.bind("<Leave>", lambda e: self._bind_wheel(False))

    def _on_inner_cfg(self, event):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_cfg(self, event):
        self.canvas.itemconfigure(self.win, width=event.width)

    def _bind_wheel(self, on):
        if on:
            self.canvas.bind_all("<MouseWheel>", self._on_wheel)
        else:
            self.canvas.unbind_all("<MouseWheel>")

    def _on_wheel(self, event):
        self.canvas.yview_scroll(int(-event.delta / 120), "units")


def _open_with_os(target: str):
    import sys
    if sys.platform == "win32":
        os.startfile(target)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", target])
    else:
        subprocess.Popen(["xdg-open", target])


def open_in_explorer(path: str):
    if os.path.isdir(path):
        _open_with_os(path)
    elif os.path.isfile(path):
        _open_with_os(os.path.dirname(path))


def open_file(path: str):
    if path and os.path.isfile(path):
        _open_with_os(path)


class SkillKBApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.cfg = load_config()
        self.ui_q = queue.Queue()
        self.cancel_event = threading.Event()
        self.worker = None
        self.svc = LocalServiceManager(lambda: self.cfg.get("kb_root", ""))
        self.last_results = []
        self.last_md_path = ""
        self.file_list = []
        self.kb_map = {}

        self.root.title("技炼 Clip2Skill · 抖音技能知识库")
        self.root.geometry("1140x800")
        self.root.minsize(1020, 700)
        self.root.configure(bg=BG)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self._setup_styles()

        # 顶部标题栏
        header = tk.Frame(root, bg=BG)
        header.pack(fill="x", padx=18, pady=(14, 8))
        make_label(header, "技炼 Clip2Skill", size=18, bold=True, color=TEXT, bg=BG).pack(side="left")
        make_label(header, "   抖音技能知识库：粘贴分享链接 → 自动转写与 AI 提炼 → 技能文档 → 供所有 AI 调用", size=10, color=MUTED, bg=BG).pack(side="left", pady=(6, 0))

        self.nb = ttk.Notebook(root)
        self.nb.pack(fill="both", expand=True, padx=16, pady=(0, 12))

        self.tab_gen = tk.Frame(self.nb, bg=BG)
        self.tab_kb = tk.Frame(self.nb, bg=BG)
        self.tab_int = tk.Frame(self.nb, bg=BG)
        self.tab_set = tk.Frame(self.nb, bg=BG)

        self.nb.add(self.tab_gen, text="  一键生成  ")
        self.nb.add(self.tab_kb, text="  知识库管理  ")
        self.nb.add(self.tab_int, text="  AI 调用接入  ")
        self.nb.add(self.tab_set, text="  设置  ")
        self.nb.bind("<<NotebookTabChanged>>", self._on_tab_change)

        self._build_tab_generate()
        self._build_tab_kb()
        self._build_tab_int()
        self._build_tab_set()

        self.root.after(100, self._poll_queue)

        # 首次启动时确保知识库目录与接入说明就绪
        try:
            kb.ensure_kb_structure(self.cfg["kb_root"])
            kb.write_support_files(self.cfg["kb_root"], self.get_active_port())
        except Exception:
            pass

        if self.cfg.get("auto_start_server", True):
            self.start_local_service(silent=True)

    def _setup_styles(self):
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure("TNotebook", background=BG, borderwidth=0)
        st.configure("TNotebook.Tab", font=_font(10, True), padding=(18, 8), background="#E8ECF4", foreground=MUTED)
        st.map("TNotebook.Tab", background=[("selected", CARD)], foreground=[("selected", BLUE_DARK)])
        st.configure("TProgressbar", thickness=10, troughcolor="#E5E7EB", background=BLUE, bordercolor="#E5E7EB", lightcolor=BLUE, darkcolor=BLUE)
        st.configure("TCombobox", font=_font(10), padding=4)
        st.configure("TCheckbutton", background=CARD, font=_font(9), foreground=TEXT)
        st.map("TCheckbutton", background=[("active", CARD)])
        st.configure("Treeview", font=_font(9), rowheight=28, background="white", fieldbackground="white", foreground=TEXT)
        st.configure("Treeview.Heading", font=_font(9, True), background="#F1F5F9", foreground=TEXT, relief="flat")
        st.map("Treeview", background=[("selected", BLUE_SOFT)], foreground=[("selected", BLUE_DARK)])

    def get_active_port(self) -> int:
        return int(self.svc.port if self.svc.is_running() else (self.cfg.get("mcp_port") or 8765))

    # ---------------- 一键生成页 ----------------
    def _build_tab_generate(self):
        t = self.tab_gen
        top_wrap = tk.Frame(t, bg=BG)
        top_wrap.pack(fill="x", padx=10, pady=(8, 6))

        _, body = make_card(top_wrap, "", fill="x")

        mode_row = tk.Frame(body, bg=CARD)
        mode_row.pack(fill="x", pady=(8, 6))
        self.input_mode = tk.StringVar(value="link")
        for val, txt in [("link", "抖音分享链接/复制文案"), ("file", "本地视频或音频文件"), ("text", "直接粘贴已有文案/字幕")]:
            rb = tk.Radiobutton(mode_row, text=txt, variable=self.input_mode, value=val, command=self._switch_input_mode,
                               font=_font(10, True), bg=CARD, fg=TEXT, selectcolor=CARD, activebackground=CARD, cursor="hand2")
            rb.pack(side="left", padx=(0, 18))

        self.input_sub = tk.Frame(body, bg=CARD)
        self.input_sub.pack(fill="x", pady=(0, 6))

        # 模式 1：链接
        self.f_link = tk.Frame(self.input_sub, bg=CARD)
        make_label(self.f_link, "直接粘贴抖音 App 里「分享 → 复制链接」得到的整段文字即可，支持一次粘贴多条（也可只粘贴链接）：", size=9, color=MUTED).pack(anchor="w", pady=(0, 4))
        self.link_text = scrolledtext.ScrolledText(self.f_link, height=5, font=_font(10), wrap="word", relief="solid", bd=1)
        self.link_text.pack(fill="x", expand=True)
        self.link_text.bind("<KeyRelease>", lambda e: self._schedule_link_count())
        lr = tk.Frame(self.f_link, bg=CARD)
        lr.pack(fill="x", pady=(6, 0))
        make_btn(lr, "从剪贴板粘贴", self.paste_clipboard).pack(side="left")
        make_btn(lr, "清空输入", lambda: self.link_text.delete("1.0", "end")).pack(side="left", padx=8)
        self.link_count_lbl = make_label(lr, "已识别到 0 条链接", size=9, color=BLUE_DARK)
        self.link_count_lbl.pack(side="left", padx=10)

        # 模式 2：本地文件
        self.f_file = tk.Frame(self.input_sub, bg=CARD)
        make_label(self.f_file, "选择电脑里的视频或音频文件（支持 mp4 / mov / mkv / mp3 / wav / m4a 等），自动提取音轨转写并总结：", size=9, color=MUTED).pack(anchor="w", pady=(0, 4))
        fl_row = tk.Frame(self.f_file, bg=CARD)
        fl_row.pack(fill="x")
        self.file_listbox = tk.Listbox(fl_row, height=4, font=_font(10), selectmode="extended", relief="solid", bd=1)
        self.file_listbox.pack(side="left", fill="x", expand=True)
        fb_col = tk.Frame(fl_row, bg=CARD)
        fb_col.pack(side="left", padx=(8, 0), anchor="n")
        make_btn(fb_col, "选择文件（可多选）", self.pick_files, primary=True).pack(fill="x")
        make_btn(fb_col, "移除选中", self.remove_selected_files).pack(fill="x", pady=4)
        make_btn(fb_col, "清空列表", self.clear_files).pack(fill="x")

        # 模式 3：纯文本
        self.f_text = tk.Frame(self.input_sub, bg=CARD)
        r1 = tk.Frame(self.f_text, bg=CARD)
        r1.pack(fill="x", pady=(0, 4))
        make_label(r1, "文档标题（可选）：", size=9).pack(side="left")
        self.manual_title_var = tk.StringVar()
        make_entry(r1, self.manual_title_var, width=50).pack(side="left", padx=6)
        self.text_input = scrolledtext.ScrolledText(self.f_text, height=5, font=_font(10), wrap="word", relief="solid", bd=1)
        self.text_input.pack(fill="x")

        for f in (self.f_link, self.f_file, self.f_text):
            f.grid(row=0, column=0, sticky="nsew")
        self.f_link.tkraise()

        # 选项与操作按钮
        opt_row = tk.Frame(body, bg=CARD)
        opt_row.pack(fill="x", pady=(6, 4))
        make_label(opt_row, "技能分类：", size=9).pack(side="left")
        init_cat = self.cfg.get("category_hint") or "自动分类"
        self.category_var = tk.StringVar(value=init_cat if init_cat in (["自动分类"] + CATEGORIES) else "自动分类")
        ttk.Combobox(opt_row, textvariable=self.category_var, values=["自动分类"] + CATEGORIES, state="readonly", width=15).pack(side="left", padx=(2, 14))

        self.filter_ads_var = tk.BooleanVar(value=bool(self.cfg.get("filter_ads", True)))
        ttk.Checkbutton(opt_row, text="自动过滤广告/低价值内容（不写入技能库）", variable=self.filter_ads_var).pack(side="left", padx=(0, 14))
        self.force_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt_row, text="忽略去重记录强制重新生成", variable=self.force_var).pack(side="left")

        act_row = tk.Frame(body, bg=CARD)
        act_row.pack(fill="x", pady=(6, 4))
        self.btn_start = make_btn(act_row, "一键提取并生成技能文档", self.start_generation, primary=True, padx=22, pady=8, size=11)
        self.btn_start.pack(side="left")
        self.btn_stop = make_btn(act_row, "停止任务", self.stop_generation, danger=True, padx=14, pady=8, size=10)
        self.btn_stop.pack(side="left", padx=10)
        self.btn_stop.configure(state="disabled")
        self.status_var = tk.StringVar(value="就绪")
        self.status_label = tk.Label(act_row, textvariable=self.status_var, font=_font(10, True), fg=BLUE_DARK, bg=CARD, anchor="w")
        self.status_label.pack(side="left", padx=8, fill="x", expand=True)

        self.progress_bar = ttk.Progressbar(body, mode="determinate", maximum=100)
        self.progress_bar.pack(fill="x", pady=(4, 10))

        # 下方日志与预览
        bottom = tk.Frame(t, bg=BG)
        bottom.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        left_box, lb_body = make_card(bottom, "运行日志")
        left_box.pack(side="left", fill="both", expand=True, padx=(0, 5))
        self.log_text = scrolledtext.ScrolledText(lb_body, font=_font(9), wrap="word", state="disabled", bg="#FCFCFD")
        self.log_text.pack(fill="both", expand=True)

        right_box, rb_body = make_card(bottom, "最新生成技能文档预览")
        right_box.pack(side="left", fill="both", expand=True, padx=(5, 0))
        self.preview_text = scrolledtext.ScrolledText(rb_body, font=_font(9), wrap="word", state="disabled", bg="#FCFCFD")
        self.preview_text.pack(fill="both", expand=True)

        pr = tk.Frame(rb_body, bg=CARD)
        pr.pack(fill="x", pady=(8, 0))
        make_btn(pr, "用默认编辑器打开文档", self.open_last_doc, primary=True).pack(side="left")
        make_btn(pr, "打开知识库文件夹", lambda: open_in_explorer(self.cfg["kb_root"])).pack(side="left", padx=8)

    def _switch_input_mode(self):
        m = self.input_mode.get()
        {"link": self.f_link, "file": self.f_file, "text": self.f_text}[m].tkraise()

    def paste_clipboard(self):
        try:
            txt = self.root.clipboard_get()
            self.link_text.delete("1.0", "end")
            self.link_text.insert("1.0", txt)
            self._update_link_count()
        except Exception:
            messagebox.showinfo("提示", "剪贴板里当前没有可粘贴的文字。")

    def _schedule_link_count(self):
        if hasattr(self, "_lc_after"):
            try:
                self.root.after_cancel(self._lc_after)
            except Exception:
                pass
        self._lc_after = self.root.after(300, self._update_link_count)

    def _update_link_count(self):
        txt = self.link_text.get("1.0", "end")
        n = len(douyin.extract_douyin_targets(txt))
        self.link_count_lbl.configure(text=f"已识别到 {n} 条抖音链接", fg=BLUE_DARK if n else MUTED)

    def pick_files(self):
        paths = filedialog.askopenfilenames(
            title="选择要转写的视频或音频文件",
            filetypes=[("音视频文件", "*.mp4 *.mov *.mkv *.avi *.webm *.flv *.mp3 *.wav *.m4a *.ogg *.aac"), ("所有文件", "*.*")],
        )
        for p in paths:
            if p not in self.file_list:
                self.file_list.append(p)
                self.file_listbox.insert("end", p)

    def remove_selected_files(self):
        for idx in reversed(list(self.file_listbox.curselection())):
            self.file_listbox.delete(idx)
            self.file_list.pop(idx)

    def clear_files(self):
        self.file_listbox.delete(0, "end")
        self.file_list.clear()

    def log(self, text: str):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", text + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def set_preview(self, text: str):
        self.preview_text.configure(state="normal")
        self.preview_text.delete("1.0", "end")
        self.preview_text.insert("1.0", text or "")
        self.preview_text.configure(state="disabled")

    def start_generation(self):
        # 先同步设置页数据
        self._collect_settings()
        try:
            save_config(self.cfg)
        except Exception:
            pass

        if not env_key_for_llm(self.cfg):
            if messagebox.askyesno("尚未配置大模型 API Key", "生成技能文档需要一个 OpenAI 兼容的大模型 API Key（如 DeepSeek / 火山方舟 / 通义千问）。\n\n是否现在跳转到「设置」页填写？"):
                self.nb.select(self.tab_set)
            return

        mode = self.input_mode.get()
        if mode == "link":
            payload = self.link_text.get("1.0", "end").strip()
            if not douyin.extract_douyin_targets(payload):
                messagebox.showwarning("未识别到链接", "请粘贴包含抖音链接的分享文字，或检查链接是否完整。")
                return
        elif mode == "file":
            payload = list(self.file_list)
            if not payload:
                messagebox.showwarning("未选择文件", "请点击「选择文件」添加本地视频或音频。")
                return
        else:
            payload = self.text_input.get("1.0", "end").strip()
            if len(payload) < 20:
                messagebox.showwarning("文案太短", "请粘贴至少 20 个字以上的视频文案或字幕。")
                return

        kb_root = (self.cfg.get("kb_root") or "").strip()
        if not kb_root:
            messagebox.showwarning("知识库目录为空", "请在「设置」页选择知识库保存目录。")
            return
        try:
            os.makedirs(kb_root, exist_ok=True)
        except Exception as e:
            messagebox.showerror("无法创建知识库目录", str(e))
            return

        self.cancel_event.clear()
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.progress_bar.configure(value=0)
        self.status_var.set("正在初始化任务…")
        self.log("=" * 60)
        self.log("开始新一轮处理任务…")

        cat = self.category_var.get()
        filter_ads = self.filter_ads_var.get()
        force = self.force_var.get()
        m_title = self.manual_title_var.get()

        def cb_progress(pct, text):
            self.ui_q.put(("progress", pct, text))

        def cb_log(text):
            self.ui_q.put(("log", text))

        def run():
            try:
                if mode == "link":
                    res = pipeline.process_douyin_text(self.cfg, payload, cat, filter_ads, force, cb_progress, cb_log, self.cancel_event)
                elif mode == "file":
                    res = pipeline.process_local_files(self.cfg, payload, cat, filter_ads, force, cb_progress, cb_log, self.cancel_event)
                else:
                    res = pipeline.process_manual_text(self.cfg, payload, m_title, cat, filter_ads, force, cb_progress, cb_log, self.cancel_event)
                self.ui_q.put(("done", res))
            except Exception as e:
                self.ui_q.put(("error", str(e)))

        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()

    def stop_generation(self):
        self.cancel_event.set()
        self.status_var.set("正在请求停止…（当前网络步骤结束后停止）")
        self.log("已发送停止请求…")

    def _poll_queue(self):
        try:
            while True:
                item = self.ui_q.get_nowait()
                kind = item[0]
                if kind == "log":
                    self.log(item[1])
                elif kind == "progress":
                    pct, text = item[1], item[2]
                    if pct is not None:
                        self.progress_bar.configure(value=max(0, min(100, pct)))
                    self.status_var.set(text)
                elif kind == "done":
                    self._on_done(item[1])
                elif kind == "error":
                    self.btn_start.configure(state="normal")
                    self.btn_stop.configure(state="disabled")
                    self.status_var.set("任务出错")
                    self.log("【错误】" + item[1])
                    messagebox.showerror("任务执行出错", item[1])
                elif kind == "model_done":
                    self.btn_dl_model.configure(state="normal")
                    self._refresh_model_status()
                    messagebox.showinfo("本地模型就绪", "本地离线转写模型已下载并校验完成，现在可以完全免费离线转写了！")
                elif kind == "model_error":
                    self.btn_dl_model.configure(state="normal")
                    self.model_status_lbl.configure(text="模型下载失败：" + item[1][:100], fg=RED)
                    messagebox.showerror("本地模型下载失败", item[1])
                elif kind == "llm_test_done":
                    ok, msg = item[1], item[2]
                    self.llm_test_lbl.configure(text=msg, fg=GREEN if ok else RED)
                    self.btn_test_llm.configure(state="normal")
                elif kind == "asr_test_done":
                    ok, msg = item[1], item[2]
                    self.asr_test_lbl.configure(text=msg, fg=GREEN if ok else RED)
                    self.btn_test_asr.configure(state="normal")
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    def _on_done(self, results):
        self.btn_start.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        self.last_results = results or []
        ok = [r for r in results if r.get("status") == "success"]
        skip = [r for r in results if r.get("status") == "skipped"]
        err = [r for r in results if r.get("status") == "error"]
        stopped = any(r.get("status") == "stopped" for r in results)

        summary = f"处理完成：成功入库 {len(ok)} 篇，跳过 {len(skip)} 篇，失败 {len(err)} 条" + ("（含中途停止）" if stopped else "")
        self.status_var.set(summary)
        self.log("\n" + summary)
        self.progress_bar.configure(value=100 if not stopped else self.progress_bar["value"])

        for r in ok:
            if r.get("md_path") and os.path.isfile(r["md_path"]):
                self.last_md_path = r["md_path"]
                try:
                    with open(r["md_path"], "r", encoding="utf-8") as f:
                        self.set_preview(f.read())
                except Exception:
                    pass
                break

        if ok and self.nb.tab(self.nb.select(), "text") is not None:
            # 停留在当前页显示预览即可，同时给出轻量弹窗
            messagebox.showinfo("处理完成", f"{summary}\n\n知识库位置：\n{self.cfg['kb_root']}\n\n可点击右侧「用默认编辑器打开文档」查看。")
        elif not ok:
            msg = "本次没有新的技能文档入库。\n\n"
            for r in results:
                msg += f"- [{r.get('status')}] {r.get('message', '')}\n"
            messagebox.showinfo("处理结果", msg)

    def open_last_doc(self):
        if self.last_md_path and os.path.isfile(self.last_md_path):
            open_file(self.last_md_path)
        elif self.last_results:
            for r in self.last_results:
                p = r.get("md_path")
                if p and os.path.isfile(p):
                    open_file(p)
                    return
            messagebox.showinfo("提示", "本次任务没有新生成的技能文档。")
        else:
            messagebox.showinfo("提示", "还没有生成过文档，请先执行「一键提取并生成技能文档」。")

    # ---------------- 知识库管理页 ----------------
    def _build_tab_kb(self):
        t = self.tab_kb
        bar, bbody = make_card(t, "", fill="x")
        bar.pack(fill="x", padx=10, pady=(8, 6))
        make_label(bbody, "搜索：", size=10, bold=True).pack(side="left")
        self.search_var = tk.StringVar()
        e = make_entry(bbody, self.search_var, width=36)
        e.pack(side="left", padx=6)
        e.bind("<Return>", lambda ev: self.refresh_kb_list(search=True))
        self.kb_cat_var = tk.StringVar(value="全部")
        ttk.Combobox(bbody, textvariable=self.kb_cat_var, values=["全部"] + CATEGORIES, state="readonly", width=14).pack(side="left", padx=6)
        make_btn(bbody, "检索匹配", lambda: self.refresh_kb_list(search=True), primary=True).pack(side="left", padx=6)
        make_btn(bbody, "显示全部", self._show_all_kb).pack(side="left", padx=4)
        self.kb_count_lbl = make_label(bbody, "共 0 篇", size=10, color=MUTED)
        self.kb_count_lbl.pack(side="right")

        mid = tk.Frame(t, bg=BG)
        mid.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        lb, lbody = make_card(mid, "")
        lb.pack(side="left", fill="both", expand=False)
        lb.configure(width=460)
        lbody.pack_propagate(False)

        cols = ("title", "category", "score")
        self.tree = ttk.Treeview(lbody, columns=cols, show="headings", selectmode="browse")
        self.tree.heading("title", text="技能标题")
        self.tree.heading("category", text="分类")
        self.tree.heading("score", text="评分")
        self.tree.column("title", width=260, anchor="w")
        self.tree.column("category", width=105, anchor="w")
        self.tree.column("score", width=50, anchor="center")
        vsb = ttk.Scrollbar(lbody, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<Double-1>", lambda e: self._open_selected_kb())

        rb, rbody = make_card(mid, "技能文档内容")
        rb.pack(side="left", fill="both", expand=True, padx=(8, 0))
        self.kb_detail = scrolledtext.ScrolledText(rbody, font=_font(9), wrap="word", state="disabled", bg="#FCFCFD")
        self.kb_detail.pack(fill="both", expand=True)

        bottom_row = tk.Frame(rbody, bg=CARD)
        bottom_row.pack(fill="x", pady=(8, 0))
        make_btn(bottom_row, "默认编辑器打开", self._open_selected_kb, primary=True).pack(side="left")
        make_btn(bottom_row, "打开所在文件夹", self._open_selected_kb_dir).pack(side="left", padx=6)
        make_btn(bottom_row, "删除选中文档", self._delete_selected_kb, danger=True).pack(side="left", padx=6)
        make_btn(bottom_row, "打开知识库根目录", lambda: open_in_explorer(self.cfg["kb_root"])).pack(side="left", padx=6)

        self._current_items = []
        self.refresh_kb_list()

    def _show_all_kb(self):
        self.search_var.set("")
        self.kb_cat_var.set("全部")
        self.refresh_kb_list()

    def refresh_kb_list(self, search=False):
        kb_root = self.cfg.get("kb_root") or ""
        cat = self.kb_cat_var.get()
        cat_filter = None if cat == "全部" else cat
        if search and self.search_var.get().strip():
            items = kb.search_skills(kb_root, self.search_var.get().strip(), limit=200, category=cat_filter)
        else:
            items = kb.list_skills(kb_root, category=cat_filter, limit=2000)
        self._current_items = items

        for iid in self.tree.get_children():
            self.tree.delete(iid)
        self.kb_map = {}
        for idx, it in enumerate(items):
            iid = f"kb_{idx}"
            self.kb_map[iid] = it
            self.tree.insert("", "end", iid=iid, values=(it["title"], it["category"], f"{it['value_score']}/10"))
        self.kb_count_lbl.configure(text=f"共 {len(items)} 篇")
        if items:
            first = list(self.kb_map.keys())[0]
            self.tree.selection_set(first)
            self._show_kb_record(self.kb_map[first])
        else:
            self._set_kb_detail("（暂无技能文档）\n\n去「一键生成」页粘贴抖音分享链接，提炼出的技能文档会出现在这里。\n也可以直接把已有的 .md 技能文档放进知识库目录下的 skills 文件夹中。")

    def _set_kb_detail(self, text):
        self.kb_detail.configure(state="normal")
        self.kb_detail.delete("1.0", "end")
        self.kb_detail.insert("1.0", text)
        self.kb_detail.configure(state="disabled")

    def _show_kb_record(self, rec):
        self._set_kb_detail(rec.get("raw") or "")

    def _selected_kb(self):
        sel = self.tree.selection()
        if sel and sel[0] in self.kb_map:
            return self.kb_map[sel[0]]
        return None

    def _on_tree_select(self, event=None):
        r = self._selected_kb()
        if r:
            self._show_kb_record(r)

    def _open_selected_kb(self):
        r = self._selected_kb()
        if r:
            open_file(r["path"])

    def _open_selected_kb_dir(self):
        r = self._selected_kb()
        if r:
            open_in_explorer(r["path"])
        else:
            open_in_explorer(self.cfg["kb_root"])

    def _delete_selected_kb(self):
        r = self._selected_kb()
        if not r:
            return
        if messagebox.askyesno("确认删除", f"确定删除技能文档《{r['title']}》吗？\n（对应的原始转写文本仍会保留在 raw 文件夹中）"):
            try:
                kb.delete_skill(self.cfg["kb_root"], r["path"])
                self.refresh_kb_list()
            except Exception as e:
                messagebox.showerror("删除失败", str(e))

    # ---------------- AI 调用接入页 ----------------
    def _build_tab_int(self):
        sa = ScrollArea(self.tab_int, BG)
        parent = sa.inner

        top, tb = make_card(parent, "本地检索与 MCP 服务状态", fill="x")
        top.pack(fill="x", padx=12, pady=(10, 6))
        self.svc_status_lbl = make_label(tb, "未启动", size=11, bold=True, color=MUTED)
        self.svc_status_lbl.pack(anchor="w", pady=(0, 6))
        srow = tk.Frame(tb, bg=CARD)
        srow.pack(fill="x")
        make_btn(srow, "启动本地服务", self.start_local_service, primary=True).pack(side="left")
        make_btn(srow, "停止本地服务", self.stop_local_service, danger=True).pack(side="left", padx=8)
        make_btn(srow, "刷新接入配置", self._refresh_integration_texts).pack(side="left", padx=4)
        make_btn(srow, "打开知识库接入说明.md", self._open_guide_md).pack(side="left", padx=8)
        make_label(tb, "安全说明：本地服务只监听 127.0.0.1（仅你这台电脑上的 AI 能访问），外部网络无法连入；已拦截非本机网页来源请求。", size=9, color=MUTED).pack(anchor="w", pady=(8, 0))

        self.int_blocks = []
        specs = [
            ("① MCP · HTTP 模式（软件保持打开时推荐）", "适合 Claude Code、Cursor、Cherry Studio、Cline 等支持 HTTP / Streamable HTTP MCP 的客户端。"),
            ("② MCP · stdio 模式（软件不打开也能用）", "只需本机有 Python 3，AI 客户端会在需要时自动运行检索脚本，不依赖本软件是否正在运行。"),
            ("③ 通用规则提示词 + 本地命令 / HTTP API（适合任何 AI）", "把规则粘贴到任意 AI 的「自定义指令 / 系统提示词 / 项目 AGENTS.md」里即可。任何会运行终端命令的 AI 都能直接查知识库。"),
        ]
        for title, desc in specs:
            card, body = make_card(parent, title, fill="x")
            card.pack(fill="x", padx=12, pady=6)
            make_label(body, desc, size=9, color=MUTED).pack(anchor="w", pady=(0, 6))
            txt = scrolledtext.ScrolledText(body, height=9, font=("Consolas", 9), wrap="none", relief="solid", bd=1)
            txt.pack(fill="x")
            txt.configure(state="disabled")
            row = tk.Frame(body, bg=CARD)
            row.pack(fill="x", pady=(6, 0))
            self.int_blocks.append((txt, row))
        self._refresh_integration_texts()

    def _make_copy_btn(self, row_widget, get_text_fn, label="一键复制这段配置"):
        btn = make_btn(row_widget, label, lambda: self._copy_text(get_text_fn(), label), primary=True)
        btn.pack(side="left")

    def _copy_text(self, text, label=""):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        messagebox.showinfo("已复制", f"{label or '内容'}已复制到剪贴板，可直接粘贴到目标位置。")

    def _open_guide_md(self):
        p = os.path.join(self.cfg["kb_root"], "AI接入说明.md")
        if os.path.isfile(p):
            open_file(p)

    def _refresh_integration_texts(self):
        kb_root = self.cfg.get("kb_root") or ""
        port = self.get_active_port()
        try:
            kb.write_support_files(kb_root, port)
        except Exception:
            pass
        stdio_py = os.path.join(kb_root, "kb_mcp_stdio.py")

        mcp_http_obj = {"mcpServers": {"clip2skill": {"type": "http", "url": f"http://127.0.0.1:{port}/mcp"}}}
        import json
        import sys
        text1 = (
            f"MCP 服务地址（Streamable HTTP）：http://127.0.0.1:{port}/mcp\n\n"
            f"【Cursor / Cherry Studio 等 JSON 配置】（「type」按客户端要求也可写 streamableHttp，或直接只保留 url 字段）：\n"
            + json.dumps(mcp_http_obj, ensure_ascii=False, indent=2)
            + f"\n\n【Claude Code 一键添加命令】（在终端运行一次即可）：\n"
            f"claude mcp add --transport http clip2skill http://127.0.0.1:{port}/mcp\n\n"
            "【HTTP 接口】（供支持 HTTP 请求的智能体调用）：\n"
            f"搜索：GET http://127.0.0.1:{port}/api/search?q=关键词&limit=5\n"
            f"全文：GET http://127.0.0.1:{port}/api/doc?id=文档ID或标题"
        )

        if getattr(sys, "frozen", False):
            # 打包成 exe 后直接用自身作为 stdio 服务，不要求用户本机安装 Python
            mcp_stdio_obj = {"mcpServers": {"clip2skill": {"command": sys.executable, "args": ["--mcp-stdio", "--kb-root", kb_root]}}}
            stdio_cmd_display = f'"{sys.executable}" --mcp-stdio --kb-root "{kb_root}"'
        else:
            mcp_stdio_obj = {"mcpServers": {"clip2skill": {"command": "python", "args": [stdio_py]}}}
            stdio_cmd_display = f'python "{stdio_py}"'
        text2 = json.dumps(mcp_stdio_obj, ensure_ascii=False, indent=2)
        text2 += (
            f"\n\n【Claude Code 命令行添加方式】：\n"
            f"claude mcp add clip2skill -- {stdio_cmd_display}\n\n"
            "说明：stdio 模式无需打开桌面软件即可独立检索（exe 模式甚至不需要本机安装 Python）。把上面 JSON 合并到 MCP 客户端的 mcpServers 配置文件中，保存后重启客户端即可。"
        )

        rule_path = os.path.join(kb_root, "给AI的规则提示词.txt")
        rule_txt = ""
        if os.path.isfile(rule_path):
            with open(rule_path, "r", encoding="utf-8") as f:
                rule_txt = f.read()
        text3 = rule_txt.strip() + "\n\n也可以让支持联网/HTTP 的 Agent 直接请求：\n" + (
            f"GET http://127.0.0.1:{port}/api/search?q=任务关键词&limit=3&full=1\n"
            "（full=1 会直接返回匹配技能的完整 Markdown 正文，免去二次请求）"
        )

        for (txt, row), content in zip(self.int_blocks, (text1, text2, text3)):
            txt.configure(state="normal")
            txt.delete("1.0", "end")
            txt.insert("1.0", content)
            txt.configure(state="disabled")
            if not row.winfo_children():
                self._make_copy_btn(row, lambda t=txt: t.get("1.0", "end").strip())

        if self.svc.is_running():
            self.svc_status_lbl.configure(text=f"● 运行中   MCP 地址：http://127.0.0.1:{self.svc.port}/mcp   知识库：{kb_root}", fg=GREEN)
        else:
            self.svc_status_lbl.configure(text="● 未启动（选择 stdio 模式仍可离线使用知识库，或点击「启动本地服务」开启 HTTP/MCP）", fg=MUTED)

    def start_local_service(self, silent=False):
        try:
            port = self.svc.start(int(self.cfg.get("mcp_port") or 8765))
            kb.write_support_files(self.cfg["kb_root"], port)
            self._refresh_integration_texts()
            if not silent:
                messagebox.showinfo("本地服务已启动", f"本地检索与 MCP 服务已启动：\nhttp://127.0.0.1:{port}/mcp")
        except Exception as e:
            if not silent:
                messagebox.showerror("启动失败", str(e))

    def stop_local_service(self):
        self.svc.stop()
        self._refresh_integration_texts()

    # ---------------- 设置页 ----------------
    def _build_tab_set(self):
        sa = ScrollArea(self.tab_set, BG)
        parent = sa.inner

        row_cards = tk.Frame(parent, bg=BG)
        row_cards.pack(fill="x", padx=12, pady=(10, 6))
        row_cards.columnconfigure(0, weight=1)
        row_cards.columnconfigure(1, weight=1)

        # 左：LLM
        card_l, b_l = make_card(row_cards, "大模型 API（用于提炼技能文档，必填）")
        card_l.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        make_label(b_l, "服务商预设：", size=9).pack(anchor="w")
        self.llm_provider_var = tk.StringVar(value=self.cfg.get("llm_provider") if self.cfg.get("llm_provider") in LLM_PRESETS else "自定义（OpenAI 兼容接口）")
        cb = ttk.Combobox(b_l, textvariable=self.llm_provider_var, values=list(LLM_PRESETS.keys()), state="readonly")
        cb.pack(fill="x", pady=(2, 8))
        cb.bind("<<ComboboxSelected>>", self._on_llm_preset)

        make_label(b_l, "API Key（保密存储在本机配置文件中）：", size=9).pack(anchor="w")
        self.llm_key_var = tk.StringVar(value=self.cfg.get("llm_api_key") or "")
        self.llm_key_entry = make_entry(b_l, self.llm_key_var, show="*")
        self.llm_key_entry.pack(fill="x", pady=(2, 4))
        kr = tk.Frame(b_l, bg=CARD)
        kr.pack(fill="x", pady=(0, 8))
        make_btn(kr, "显示/隐藏 Key", self._toggle_llm_key).pack(side="left")
        make_btn(kr, "从环境变量导入", self._import_llm_env_key).pack(side="left", padx=6)

        make_label(b_l, "Base URL（OpenAI 兼容接口地址）：", size=9).pack(anchor="w")
        self.llm_base_var = tk.StringVar(value=self.cfg.get("llm_base_url") or "")
        make_entry(b_l, self.llm_base_var).pack(fill="x", pady=(2, 8))

        make_label(b_l, "模型名称 Model（火山方舟可填模型 ID 或 ep-xxx 接入点）：", size=9).pack(anchor="w")
        self.llm_model_var = tk.StringVar(value=self.cfg.get("llm_model") or "")
        make_entry(b_l, self.llm_model_var).pack(fill="x", pady=(2, 8))

        tr = tk.Frame(b_l, bg=CARD)
        tr.pack(fill="x", pady=(2, 0))
        self.btn_test_llm = make_btn(tr, "测试 LLM 连接", self.test_llm_conn, primary=True)
        self.btn_test_llm.pack(side="left")
        self.llm_test_lbl = make_label(b_l, "未测试", size=9, color=MUTED)
        self.llm_test_lbl.pack(anchor="w", pady=(6, 0))
        self.llm_test_lbl.configure(wraplength=430, justify="left")

        # 右：ASR
        card_r, b_r = make_card(row_cards, "语音转文字（把视频口播变成文字）")
        card_r.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        make_label(b_r, "转写方式：", size=9).pack(anchor="w")
        mode_lbl = ASR_MODE_LABELS.get(self.cfg.get("asr_mode", "local"), ASR_MODE_LABELS["local"])
        self.asr_mode_var = tk.StringVar(value=mode_lbl)
        cbm = ttk.Combobox(b_r, textvariable=self.asr_mode_var, values=list(LABEL_TO_ASR_MODE.keys()), state="readonly")
        cbm.pack(fill="x", pady=(2, 8))
        cbm.bind("<<ComboboxSelected>>", lambda e: self._toggle_asr_fields())

        make_label(b_r, "本地离线模型（内置引擎，模型从国内 ModelScope 高速下载，仅首次下载一次）：", size=9).pack(anchor="w")
        cur_ml = "ggml-small.bin"
        for lbl, val in LOCAL_MODELS.items():
            if val == self.cfg.get("local_model"):
                cur_ml = lbl
                break
        self.local_model_lbl_var = tk.StringVar(value=cur_ml)
        cbl = ttk.Combobox(b_r, textvariable=self.local_model_lbl_var, values=list(LOCAL_MODELS.keys()), state="readonly")
        cbl.pack(fill="x", pady=(2, 4))
        cbl.bind("<<ComboboxSelected>>", lambda e: self._refresh_model_status())

        mr = tk.Frame(b_r, bg=CARD)
        mr.pack(fill="x", pady=(0, 6))
        self.btn_dl_model = make_btn(mr, "预下载/更新本地模型", self.download_local_model)
        self.btn_dl_model.pack(side="left")
        self.model_status_lbl = make_label(mr, "", size=9, color=MUTED)
        self.model_status_lbl.pack(side="left", padx=8, fill="x", expand=True)
        self._refresh_model_status()

        # 云端 ASR 配置区
        self.cloud_asr_frame = tk.Frame(b_r, bg=CARD)
        self.cloud_asr_frame.pack(fill="x", pady=(4, 0))
        make_label(self.cloud_asr_frame, "云端转写接口预设：", size=9, color=MUTED).pack(anchor="w")
        self.asr_preset_var = tk.StringVar(value="硅基流动 SenseVoiceSmall（中文推荐）")
        for lbl, info in ASR_PRESETS.items():
            if info["base_url"] and info["base_url"] == (self.cfg.get("asr_base_url") or "").rstrip("/"):
                self.asr_preset_var.set(lbl)
                break
        cb_asr = ttk.Combobox(self.cloud_asr_frame, textvariable=self.asr_preset_var, values=list(ASR_PRESETS.keys()), state="readonly")
        cb_asr.pack(fill="x", pady=(2, 6))
        cb_asr.bind("<<ComboboxSelected>>", self._on_asr_preset)

        make_label(self.cloud_asr_frame, "云端 Base URL / 模型名：", size=9, color=MUTED).pack(anchor="w")
        self.asr_base_var = tk.StringVar(value=self.cfg.get("asr_base_url") or "")
        make_entry(self.cloud_asr_frame, self.asr_base_var).pack(fill="x", pady=(2, 4))
        self.asr_model_var = tk.StringVar(value=self.cfg.get("asr_model") or "")
        make_entry(self.cloud_asr_frame, self.asr_model_var).pack(fill="x", pady=(2, 6))

        self.asr_use_llm_var = tk.BooleanVar(value=bool(self.cfg.get("asr_use_llm_key")))
        self.asr_key_var = tk.StringVar(value=self.cfg.get("asr_api_key") or "")
        make_label(self.cloud_asr_frame, "云端转写 API Key（可与上方 LLM 共用）：", size=9, color=MUTED).pack(anchor="w")
        self.asr_key_entry = make_entry(self.cloud_asr_frame, self.asr_key_var, show="*")
        self.asr_key_entry.pack(fill="x", pady=(2, 4))
        ttk.Checkbutton(self.cloud_asr_frame, text="与上方大模型共用 API Key", variable=self.asr_use_llm_var, command=self._toggle_asr_fields).pack(anchor="w")

        ar = tk.Frame(self.cloud_asr_frame, bg=CARD)
        ar.pack(fill="x", pady=(6, 0))
        self.btn_test_asr = make_btn(ar, "测试云端转写接口", self.test_asr_conn)
        self.btn_test_asr.pack(side="left")
        self.asr_test_lbl = make_label(self.cloud_asr_frame, "", size=9, color=MUTED)
        self.asr_test_lbl.pack(anchor="w", pady=(4, 0))

        # 底部：目录与端口
        card_b, b_b = make_card(parent, "知识库目录与本地服务", fill="x")
        card_b.pack(fill="x", padx=12, pady=(8, 16))
        make_label(b_b, "知识库根目录（技能文档保存在其下的 skills 子文件夹，原始转写存于 raw 子文件夹）：", size=9).pack(anchor="w")
        kr_row = tk.Frame(b_b, bg=CARD)
        kr_row.pack(fill="x", pady=(2, 8))
        self.kb_root_var = tk.StringVar(value=self.cfg.get("kb_root") or "")
        make_entry(kr_row, self.kb_root_var).pack(side="left", fill="x", expand=True)
        make_btn(kr_row, "浏览选择", self.browse_kb_root).pack(side="left", padx=6)
        make_btn(kr_row, "打开目录", lambda: open_in_explorer(self.kb_root_var.get())).pack(side="left")

        p_row = tk.Frame(b_b, bg=CARD)
        p_row.pack(fill="x", pady=(0, 8))
        make_label(p_row, "本地检索服务端口：", size=9).pack(side="left")
        self.port_var = tk.StringVar(value=str(self.cfg.get("mcp_port") or 8765))
        make_entry(p_row, self.port_var, width=8).pack(side="left", padx=6)
        self.auto_start_var = tk.BooleanVar(value=bool(self.cfg.get("auto_start_server", True)))
        ttk.Checkbutton(p_row, text="打开软件时自动启动本地检索与 MCP 服务", variable=self.auto_start_var).pack(side="left", padx=16)

        s_row = tk.Frame(b_b, bg=CARD)
        s_row.pack(fill="x")
        make_btn(s_row, "保存全部设置", self.save_settings, primary=True, padx=20, pady=7, size=10).pack(side="left")
        make_btn(s_row, "打开软件配置目录", lambda: open_in_explorer(get_app_dir())).pack(side="left", padx=10)
        make_label(s_row, f"配置文件位置：{config_path()}", size=8, color=MUTED).pack(side="left", padx=10)

        self._toggle_asr_fields()

    def _on_llm_preset(self, event=None):
        info = LLM_PRESETS.get(self.llm_provider_var.get(), {})
        self.llm_base_var.set(info.get("base_url", ""))
        self.llm_model_var.set(info.get("model", ""))
        self.llm_test_lbl.configure(text="已填入预设地址和模型，请确认 API Key 后点击测试。", fg=MUTED)

    def _toggle_llm_key(self):
        cur = self.llm_key_entry.cget("show")
        self.llm_key_entry.configure(show="" if cur == "*" else "*")

    def _import_llm_env_key(self):
        info = LLM_PRESETS.get(self.llm_provider_var.get(), {})
        found_key, found_name = "", ""
        for name in info.get("env_keys", []) + ["DEEPSEEK_API_KEY", "ARK_API_KEY", "DASHSCOPE_API_KEY", "OPENAI_API_KEY"]:
            v = os.environ.get(name, "").strip()
            if v:
                found_key, found_name = v, name
                break
        if found_key:
            self.llm_key_var.set(found_key)
            self.llm_test_lbl.configure(text=f"已导入环境变量 {found_name}（若测试提示 401，说明该环境变量里的 Key 已过期，请手动填入新 Key）", fg=MUTED)
        else:
            messagebox.showinfo("未找到环境变量", "没有检测到对应的大模型 API Key 环境变量，请直接粘贴 API Key。")

    def _on_asr_preset(self, event=None):
        info = ASR_PRESETS.get(self.asr_preset_var.get(), {})
        self.asr_base_var.set(info.get("base_url", ""))
        self.asr_model_var.set(info.get("model", ""))

    def _toggle_asr_fields(self):
        use_llm = self.asr_use_llm_var.get()
        self.asr_key_entry.configure(state="disabled" if use_llm else "normal")
        mode = LABEL_TO_ASR_MODE.get(self.asr_mode_var.get(), "local")
        # 本地模式下禁用云端 Key 输入框以免混淆；云端接口连通性仍可单独测试
        self.btn_test_asr.configure(state="normal")

    def _refresh_model_status(self):
        mname = LOCAL_MODELS.get(self.local_model_lbl_var.get(), "ggml-small.bin")
        if asr.is_model_ready(mname):
            self.model_status_lbl.configure(text=f"✔ {mname} 已就绪", fg=GREEN)
        else:
            self.model_status_lbl.configure(text=f"未下载（首次转写会自动下载 {mname}）", fg=MUTED)

    def download_local_model(self):
        self._collect_settings()
        self.btn_dl_model.configure(state="disabled")
        self.model_status_lbl.configure(text="准备下载模型…", fg=BLUE_DARK)

        def run():
            try:
                mname = self.cfg.get("local_model") or "ggml-small.bin"

                def prog(pct, text):
                    if text.startswith("下载本地模型") or "完成" in text or "解压" in text:
                        self.ui_q.put(("progress", pct, text))

                asr.ensure_engine(progress_cb=prog)
                asr.ensure_model(mname, progress_cb=prog, force=False)
                self.ui_q.put(("model_done", mname))
            except Exception as e:
                self.ui_q.put(("model_error", str(e)))

        threading.Thread(target=run, daemon=True).start()

    def test_llm_conn(self):
        self._collect_settings()
        self.btn_test_llm.configure(state="disabled")
        self.llm_test_lbl.configure(text="正在请求大模型接口…", fg=BLUE_DARK)
        cfg = dict(self.cfg)

        def run():
            try:
                txt = llm.chat_completion(
                    cfg["llm_base_url"], env_key_for_llm(cfg), cfg["llm_model"],
                    [{"role": "user", "content": "连通测试，请只回复两个字：成功"}],
                    temperature=0, timeout=45, json_mode=False,
                )
                self.ui_q.put(("llm_test_done", True, f"连接成功！模型回复：{txt.strip()[:80]}"))
            except Exception as e:
                self.ui_q.put(("llm_test_done", False, f"连接失败：{str(e)[:280]}"))

        threading.Thread(target=run, daemon=True).start()

    def test_asr_conn(self):
        self._collect_settings()
        self.btn_test_asr.configure(state="disabled")
        self.asr_test_lbl.configure(text="正在测试云端转写接口…", fg=BLUE_DARK)
        cfg = dict(self.cfg)

        def run():
            try:
                msg = asr.test_cloud_asr(cfg["asr_base_url"], env_key_for_asr(cfg), cfg["asr_model"])
                self.ui_q.put(("asr_test_done", True, msg))
            except Exception as e:
                self.ui_q.put(("asr_test_done", False, str(e)[:280]))

        threading.Thread(target=run, daemon=True).start()

    def browse_kb_root(self):
        d = filedialog.askdirectory(title="选择知识库保存根目录", initialdir=self.kb_root_var.get() or None)
        if d:
            self.kb_root_var.set(d)

    def _collect_settings(self):
        self.cfg["llm_provider"] = self.llm_provider_var.get()
        self.cfg["llm_base_url"] = self.llm_base_var.get().strip()
        self.cfg["llm_api_key"] = self.llm_key_var.get().strip()
        self.cfg["llm_model"] = self.llm_model_var.get().strip()

        self.cfg["asr_mode"] = LABEL_TO_ASR_MODE.get(self.asr_mode_var.get(), "local")
        self.cfg["local_model"] = LOCAL_MODELS.get(self.local_model_lbl_var.get(), "ggml-small.bin")
        self.cfg["asr_base_url"] = self.asr_base_var.get().strip()
        self.cfg["asr_model"] = self.asr_model_var.get().strip()
        self.cfg["asr_api_key"] = self.asr_key_var.get().strip()
        self.cfg["asr_use_llm_key"] = bool(self.asr_use_llm_var.get())

        self.cfg["kb_root"] = self.kb_root_var.get().strip()
        try:
            p = int(self.port_var.get().strip())
            if 1024 <= p <= 65535:
                self.cfg["mcp_port"] = p
        except Exception:
            pass
        self.cfg["auto_start_server"] = bool(self.auto_start_var.get())
        self.cfg["filter_ads"] = bool(self.filter_ads_var.get())
        self.cfg["category_hint"] = self.category_var.get()

    def save_settings(self):
        self._collect_settings()
        try:
            save_config(self.cfg)
            kb.write_support_files(self.cfg["kb_root"], self.get_active_port())
            self._refresh_integration_texts()
            messagebox.showinfo("已保存", "全部设置已保存到本机配置。\n\n如需让新的端口号生效，请重启本地服务或重启本软件。")
        except Exception as e:
            messagebox.showerror("保存失败", str(e))

    # ---------------- 通用事件 ----------------
    def _on_tab_change(self, event=None):
        try:
            sel = self.nb.tab(self.nb.select(), "text").strip()
            if sel == "知识库管理":
                self.refresh_kb_list()
            elif sel == "AI 调用接入":
                self._refresh_integration_texts()
            elif sel == "设置":
                self._refresh_model_status()
        except Exception:
            pass

    def on_close(self):
        try:
            self.cancel_event.set()
        except Exception:
            pass
        try:
            self._collect_settings()
            save_config(self.cfg)
        except Exception:
            pass
        try:
            self.svc.stop()
        except Exception:
            pass
        self.root.destroy()
