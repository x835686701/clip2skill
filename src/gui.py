# -*- coding: utf-8 -*-
"""桌面图形界面（Tkinter）"""
import math
import os
import queue
import subprocess
import sys
import threading
import datetime
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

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

# ---------------- 设计令牌（方案 A：石墨浅色 · Linear/Notion 克制风） ----------------
BG = "#F3F4F6"              # 页面背景（浅灰）
SIDEBAR_BG = "#FFFFFF"      # 侧边栏背景（纯白）
CARD = "#FFFFFF"            # 卡片纯白
BORDER = "#E7E9EE"          # 描边 / 分隔线 1px
BORDER_SOFT = "#E7E9EE"
TEXT = "#111827"            # 主文字
TEXT_SOFT = "#616975"       # 次要文字（白底/浅灰底对比度 ≥4.5:1）
MUTED = "#5F6672"           # 弱化文字（浅灰页面/浅底对比度 ≥4.5:1）
FAINT = "#5F6672"
BLUE = "#4F46E5"            # 强调靛蓝：主按钮填充 / 选中态
BLUE_DARK = "#4338CA"       # 悬停深态
BLUE_TEXT = "#4F46E5"      # 浅底上的蓝文字 / 链接 / 选中态文字
BLUE_SOFT = "#EEF2FF"       # 选中态浅蓝底
BLUE_BORDER = "#C7D2FE"
GREEN = "#15803D"           # 成功绿（浅底对比度 ≥4.5:1）
GREEN_SOFT = "#F0F7F2"
GREEN_BORDER = "#BBF7D0"
RED = "#DC2626"
RED_SOFT = "#FEF2F2"
RED_BORDER = "#FECACA"
INPUT_BG = "#F9FAFB"        # 输入框浅灰底（1px 边框）
CODE_BG = "#1E293B"         # 深色块
CODE_FG = "#E2E8F0"
FONT = "Microsoft YaHei UI"
MONO = "Consolas"
MINT = "#15803D"
PURPLE = "#4F46E5"
ORANGE = "#F59E0B"
PINK = "#EC4899"
NEU_DARK = "#E1E5EC"        # 柔和阴影
NEU_LIGHT = "#FFFFFF"
INSET_BASE = "#F9FAFB"      # 浅灰提示 / 凹槽底

GRAD_LEFT = "#4F46E5"
GRAD_MID = "#4F46E5"
GRAD_RIGHT = "#4F46E5"


ASR_MODE_LABELS = {
    "local": "本地离线转写（免费推荐，无需额外Key）",
    "cloud": "云端转写接口（速度快，按量计费）",
    "caption": "仅用视频标题/配文（不下载视频不转写，最快）",
}
LABEL_TO_ASR_MODE = {v: k for k, v in ASR_MODE_LABELS.items()}

FAV_SOURCE_LABELS = {
    "browser": "浏览器扫码登录（推荐，绕开接口签名）",
    "cookie": "手动粘贴网页版 Cookie",
}
LABEL_TO_FAV_SOURCE = {v: k for k, v in FAV_SOURCE_LABELS.items()}


def _font(size=10, bold=False):
    return (FONT, size, "bold") if bold else (FONT, size)


def _widget_bg(widget, fallback=CARD) -> str:
    try:
        v = widget.cget("bg")
        return str(v) if v else fallback
    except Exception:
        return fallback


def _hex_to_rgb(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _rgb_to_hex(rgb):
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(c)))) for c in rgb)


def _lerp_color(c1: str, c2: str, t: float) -> str:
    a, b = _hex_to_rgb(c1), _hex_to_rgb(c2)
    return _rgb_to_hex(tuple(a[i] + (b[i] - a[i]) * t for i in range(3)))


def _round_rect_points(x1, y1, x2, y2, r):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    return [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]


def draw_round_rect(canvas: tk.Canvas, x1, y1, x2, y2, r, **kw):
    pts = _round_rect_points(x1, y1, x2, y2, r)
    return canvas.create_polygon(pts, smooth=True, splinesteps=36, **kw)


def draw_gradient_round(canvas, x1, y1, x2, y2, r, c1, c2, c3):
    """圆角横向渐变填充：逐列画线模拟裁剪，返回所创建图元 id 列表。"""
    ids = []
    w = max(x2 - x1, 1)
    r = max(0, min(r, w / 2, (y2 - y1) / 2))
    for x in range(int(x1), int(x2) + 1):
        t = (x - x1) / w
        color = _lerp_color(c1, c2, t / 0.5) if t < 0.5 else _lerp_color(c2, c3, (t - 0.5) / 0.5)
        dy = 0
        if x < x1 + r:
            d = r - (x - x1)
            dy = r - math.sqrt(max(r * r - d * d, 0))
        elif x > x2 - r:
            d = x - (x2 - r)
            dy = r - math.sqrt(max(r * r - d * d, 0))
        ids.append(canvas.create_line(x, y1 + dy, x, y2 - dy, fill=color))
    return ids


def draw_icon(canvas, name, color, x=0, y=0):
    """在 18x18 的区域内绘制简洁线形图标。"""
    o = dict(outline=color, width=1.3)
    l = lambda *pts: canvas.create_line(*pts, fill=color, width=1.3)
    if name in ("spark", "bolt"):
        canvas.create_oval(x + 2, y + 2, x + 14, y + 14, **o)
        l(x + 8, y + 5, x + 8, y + 11)
        l(x + 5, y + 8, x + 11, y + 8)
    elif name == "layers":
        canvas.create_rectangle(x + 2, y + 2, x + 14, y + 14, **o)
        l(x + 5, y + 6, x + 11, y + 6)
        l(x + 5, y + 9, x + 11, y + 9)
        l(x + 5, y + 12, x + 9, y + 12)
    elif name == "link":
        canvas.create_rectangle(x + 2, y + 6, x + 9, y + 12, **o)
        canvas.create_rectangle(x + 9, y + 4, x + 16, y + 10, **o)
        l(x + 6, y + 9, x + 12, y + 7)
    elif name == "gear":
        canvas.create_oval(x + 4, y + 4, x + 14, y + 14, **o)
        canvas.create_oval(x + 7, y + 7, x + 11, y + 11, **o)
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            l(x + 9 + dx * 7, y + 9 + dy * 7, x + 9 + dx * 9, y + 9 + dy * 9)
    elif name == "folder":
        canvas.create_rectangle(x + 2, y + 5, x + 16, y + 15, **o)
        l(x + 2, y + 5, x + 5, y + 2, x + 10, y + 2)
    elif name == "book":
        canvas.create_rectangle(x + 3, y + 2, x + 15, y + 15, **o)
        l(x + 7, y + 2, x + 7, y + 15)
        l(x + 10, y + 6, x + 13, y + 6)
    elif name == "wave":
        for i in range(3):
            canvas.create_arc(x + 1, y + 3 + i * 4, x + 17, y + 11 + i * 4,
                              start=0, extent=180, style="arc", **o)
    elif name == "chart":
        for i, hh in enumerate((5, 9, 7)):
            canvas.create_rectangle(x + 3 + i * 4, y + 14 - hh, x + 6 + i * 4, y + 14, **o)
    elif name == "plus":
        canvas.create_oval(x + 2, y + 2, x + 16, y + 16, **o)
        l(x + 9, y + 5, x + 9, y + 13)
        l(x + 5, y + 9, x + 13, y + 9)
    else:
        canvas.create_rectangle(x + 3, y + 3, x + 15, y + 15, **o)


# ---------------- 新拟态绘制原语 ----------------
def _is_light(color: str) -> bool:
    try:
        r, g, b = _hex_to_rgb(color)
        return (r * 0.299 + g * 0.587 + b * 0.114) > 205
    except Exception:
        return True


def draw_neu_shadow(canvas, x1, y1, x2, y2, r, base=BG, offset=2, layers=1):
    """0 1px 3px rgba(0,0,0,.06) 的单层柔和下阴影，仅画阴影不画主体。"""
    return [draw_round_rect(
        canvas, x1 + 1, y1 + 2, x2 + 1, y2 + 3, r,
        fill=_lerp_color(BG, "#000000", 0.055), outline="")]


def draw_neu_raised(canvas, x1, y1, x2, y2, r, base=CARD, fill=None,
                    offset=2, layers=1, outline=None):
    """扁平白卡 / 白按钮：柔和下阴影 + 纯色面 + 1px 浅灰描边。"""
    ids = draw_neu_shadow(canvas, x1, y1, x2, y2, r, base, offset, layers)
    face = fill or base
    if outline is None:
        outline = BORDER if _is_light(face) else _lerp_color(face, "#000000", 0.12)
    ids.append(draw_round_rect(canvas, x1, y1, x2, y2, r,
                               fill=face, outline=outline, width=1))
    return ids


def draw_neu_inset(canvas, x1, y1, x2, y2, r, base=INSET_BASE, width=1,
                   dark=None, light=None):
    """扁平浅灰内槽：浅底 + 1px 描边（dark 可指定聚焦态强调色描边）。"""
    border = dark or BORDER
    return [draw_round_rect(canvas, x1, y1, x2, y2, r,
                            fill=base, outline=border, width=1)]


# ---------------- 通用控件 ----------------
def make_label(parent, text="", size=10, bold=False, color=TEXT, bg=CARD, **kw):
    return tk.Label(parent, text=text, font=_font(size, bold), fg=color, bg=bg, anchor="w", justify="left", **kw)


class StyledEntry(tk.Entry):
    """扁平输入框：白底 + 1px 浅灰细边框，聚焦时边框变强调色。"""

    def __init__(self, parent, **kw):
        kw.setdefault("bg", INPUT_BG)
        kw.setdefault("fg", TEXT)
        kw.setdefault("relief", "flat")
        kw.setdefault("bd", 0)
        kw.setdefault("highlightthickness", 1)
        kw.setdefault("highlightbackground", BORDER)
        kw.setdefault("highlightcolor", BLUE)
        kw.setdefault("insertbackground", BLUE)
        kw.setdefault("selectbackground", BLUE_SOFT)
        kw.setdefault("selectforeground", TEXT)
        kw.setdefault("disabledbackground", INSET_BASE)
        super().__init__(parent, **kw)

    def pack(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = {**cnf, **kw}
            cnf = None
        kw.setdefault("ipady", 8)
        return super().pack(cnf or {}, **kw)

    def grid(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = {**cnf, **kw}
            cnf = None
        kw.setdefault("ipady", 8)
        return super().grid(cnf or {}, **kw)


def make_entry(parent, var, width=30, show=None):
    return StyledEntry(
        parent, textvariable=var, width=width, font=_font(10), show=show,
    )


BUTTON_STYLES = {
    "primary": dict(
        bg=BLUE, fg="#FFFFFF", hover=BLUE_DARK, border=BLUE, hover_border=BLUE_DARK,
        disabled_bg=INSET_BASE, disabled_fg=FAINT, bold=True, mode="solid",
    ),
    "gradient": dict(
        bg=BLUE, fg="#FFFFFF", hover=BLUE_DARK, border=BLUE, hover_border=BLUE_DARK,
        disabled_bg=INSET_BASE, disabled_fg=FAINT, bold=True, mode="solid",
    ),
    "secondary": dict(
        bg=CARD, fg=TEXT, hover="#F9FAFB", border=BORDER, hover_border="#D8DCE3",
        disabled_bg=INSET_BASE, disabled_fg=FAINT, bold=False, mode="outline",
    ),
    "outline": dict(
        bg=CARD, fg=TEXT_SOFT, hover="#F9FAFB", border=BORDER, hover_border="#D8DCE3",
        disabled_bg=INSET_BASE, disabled_fg=FAINT, bold=False, mode="outline",
    ),
    "danger": dict(
        bg=RED_SOFT, fg=RED, hover="#FEE2E2", border=RED_BORDER, hover_border=RED_BORDER,
        disabled_bg=INSET_BASE, disabled_fg=FAINT, bold=False, mode="outline",
    ),
    "nav_on": dict(
        bg=BLUE_SOFT, fg=BLUE_TEXT, hover=BLUE_SOFT, border=BLUE_SOFT, hover_border=BLUE_SOFT,
        disabled_bg=BLUE_SOFT, disabled_fg=BLUE_TEXT, bold=True, mode="solid",
    ),
    "nav_off": dict(
        bg=CARD, fg=TEXT_SOFT, hover="#F3F4F6", border=CARD, hover_border="#F3F4F6",
        disabled_bg=CARD, disabled_fg=FAINT, bold=False, mode="flat",
    ),
    "segment_on": dict(
        bg=BLUE_SOFT, fg=BLUE_TEXT, hover=BLUE_SOFT, border=BLUE_SOFT, hover_border=BLUE_SOFT,
        disabled_bg=BLUE_SOFT, disabled_fg=BLUE_TEXT, bold=True, mode="solid",
    ),
    "segment_off": dict(
        bg=CARD, fg=TEXT_SOFT, hover="#F9FAFB", border=BORDER, hover_border="#D8DCE3",
        disabled_bg=INSET_BASE, disabled_fg=FAINT, bold=False, mode="outline",
    ),
}


class RoundButton(tk.Canvas):
    """Canvas 绘制的圆角按钮，支持悬停、按下、禁用与填满父容器宽度。"""

    def __init__(self, parent, text, command=None, style="secondary", size=10,
                 bold=None, padx=14, pady=8, radius=10, parent_bg=None, fixed_width=None):
        self._style = style
        self._text = str(text)
        self._command = command
        self._size = size
        self._bold_override = bold
        self._padx = padx
        self._pady = pady
        self._radius = radius
        self._parent_bg = parent_bg or _widget_bg(parent)
        self._fixed_width = fixed_width
        self._enabled = True
        self._hover = False
        self._pressed = False
        self._font = tkfont.Font(family=FONT, size=size, weight="bold" if self._is_bold() else "normal")
        w, h = self._natural_size()
        super().__init__(
            parent, width=w, height=h, bg=self._parent_bg,
            highlightthickness=0, bd=0, cursor="hand2",
        )
        self._bw, self._bh = w, h
        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._draw()

    def _is_bold(self) -> bool:
        if self._bold_override is not None:
            return bool(self._bold_override)
        return bool(BUTTON_STYLES[self._style].get("bold"))

    def _natural_size(self):
        w = self._fixed_width or (self._font.measure(self._text) + self._padx * 2)
        h = self._font.metrics("linespace") + self._pady * 2
        return max(int(w), 10), max(int(h), 10)

    def _refresh_font(self):
        self._font = tkfont.Font(
            family=FONT, size=self._size,
            weight="bold" if self._is_bold() else "normal",
        )

    def _palette(self):
        s = BUTTON_STYLES[self._style]
        if not self._enabled:
            return s["disabled_bg"], s["disabled_fg"], s["border"]
        if self._hover or self._pressed:
            return s["hover"], s["fg"], s["hover_border"]
        return s["bg"], s["fg"], s["border"]

    def _draw(self):
        self.delete("all")
        w, h = max(self._bw, 1), max(self._bh, 1)
        fill, fg, border = self._palette()
        spec = BUTTON_STYLES[self._style]
        mode = spec.get("mode", "outline")
        x1, y1, x2, y2 = 1, 1, w - 2, h - 2
        r = min(self._radius, (y2 - y1) / 2)
        if mode == "flat" and not self._hover:
            pass
        else:
            draw_round_rect(self, x1, y1, x2, y2, r, fill=fill, outline=border, width=1)
        self.create_text(w / 2, h / 2, text=self._text, fill=fg, font=self._font)

    def _on_configure(self, event):
        if event.width != self._bw or event.height != self._bh:
            self._bw, self._bh = max(event.width, 1), max(event.height, 1)
            self._draw()

    def _on_enter(self, _e):
        if self._enabled and not self._hover:
            self._hover = True
            self._draw()

    def _on_leave(self, _e):
        if self._hover or self._pressed:
            self._hover = False
            self._pressed = False
            self._draw()

    def _on_press(self, _e):
        if self._enabled:
            self._pressed = True
            self._draw()

    def _on_release(self, event):
        was = self._pressed
        self._pressed = False
        if self._enabled:
            inside = 0 <= event.x <= self._bw and 0 <= event.y <= self._bh
            self._hover = inside
            self._draw()
            if was and inside and callable(self._command):
                self._command()
        else:
            self._draw()

    def invoke(self):
        if self._enabled and callable(self._command):
            self._command()

    def set_command(self, fn):
        self._command = fn

    def _set_enabled(self, enabled: bool):
        if self._enabled == enabled:
            return
        self._enabled = enabled
        super().configure(cursor="hand2" if enabled else "arrow")
        if not enabled:
            self._hover = False
            self._pressed = False
        self._draw()

    def set_style(self, style: str, bold=None):
        self._style = style
        self._bold_override = bold
        self._refresh_font()
        w, h = self._natural_size()
        if not self._fixed_width:
            super().configure(width=w, height=h)
            self._bw, self._bh = w, h
        self._draw()

    def configure(self, cnf=None, **kw):
        if isinstance(cnf, str):
            if cnf == "state":
                return "normal" if self._enabled else "disabled"
            if cnf == "text":
                return self._text
            return super().configure(cnf)
        if isinstance(cnf, dict):
            kw = {**cnf, **kw}
        changed = False
        if "state" in kw:
            self._set_enabled(str(kw.pop("state")) != "disabled")
            changed = True
        if "text" in kw:
            self._text = str(kw.pop("text"))
            changed = True
        if kw:
            super().configure(**kw)
        if changed:
            self._draw()

    config = configure


def make_btn(parent, text, command, primary=False, danger=False, padx=14, pady=8, size=10,
             variant=None, style=None):
    if style is None:
        if primary:
            style = "primary"
        elif danger:
            style = "danger"
        elif variant:
            style = variant
        else:
            style = "secondary"
    radius = 12 if style in ("primary", "gradient") else 10
    return RoundButton(parent, text, command, style=style, size=size, padx=padx, pady=pady,
                       radius=radius, parent_bg=_widget_bg(parent))


class CheckBox(tk.Frame):
    """自绘圆角复选框（使用 BooleanVar / IntVar，支持 command 回调）。"""

    def __init__(self, parent, text, variable, command=None, bg=None, size=10):
        bg = bg or _widget_bg(parent)
        super().__init__(parent, bg=bg)
        self.var = variable
        self.command = command
        self._bg = bg
        self._hover = False
        self._canvas = tk.Canvas(self, width=20, height=20, bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self._canvas.pack(side="left")
        self._label = tk.Label(self, text=text, font=_font(size), fg=TEXT_SOFT, bg=bg, cursor="hand2", anchor="w")
        self._label.pack(side="left", padx=(8, 0))
        for w in (self._canvas, self._label):
            w.bind("<Button-1>", self._toggle)
            w.bind("<Enter>", self._enter)
            w.bind("<Leave>", self._leave)
        self._trace_id = self.var.trace_add("write", lambda *a: self._draw())
        self.bind("<Destroy>", self._on_destroy, add="+")
        self._draw()

    def _on_destroy(self, _e):
        try:
            self.var.trace_remove("write", self._trace_id)
        except Exception:
            pass

    def _get(self) -> bool:
        try:
            return bool(self.var.get())
        except Exception:
            return False

    def _draw(self):
        c = self._canvas
        c.delete("all")
        checked = self._get()
        if checked:
            draw_round_rect(c, 2, 2, 18, 18, 5, fill=BLUE, outline=BLUE, width=1)
            c.create_line(6, 10, 8.5, 12.5, 13, 7, fill="#FFFFFF", width=1.8,
                          capstyle="round", joinstyle="round")
        else:
            draw_round_rect(c, 2, 2, 18, 18, 5, fill=CARD,
                            outline=BLUE if self._hover else BORDER, width=1)

    def _toggle(self, _e=None):
        self.var.set(not self._get())
        if callable(self.command):
            self.command()

    def _enter(self, _e=None):
        self._hover = True
        self._draw()

    def _leave(self, _e=None):
        self._hover = False
        self._draw()


class SegmentControl(tk.Frame):
    """胶囊式分段选择器，替代传统单选框。"""

    def __init__(self, parent, variable, options, command=None, bg=None, size=10, padx=16, pady=8):
        bg = bg or _widget_bg(parent)
        super().__init__(parent, bg=bg)
        self.var = variable
        self.command = command
        measure_font = tkfont.Font(family=FONT, size=size, weight="bold")
        fixed_w = max(measure_font.measure(t) for _, t in options) + padx * 2
        self._buttons = []
        for val, text in options:
            b = RoundButton(
                self, text, command=lambda v=val: self._select(v),
                style="segment_off", size=size, padx=padx, pady=pady,
                radius=12, parent_bg=bg, fixed_width=fixed_w, bold=False,
            )
            b.pack(side="left", padx=(0, 4))
            self._buttons.append((val, b))
        self._trace_id = self.var.trace_add("write", lambda *a: self._sync())
        self.bind("<Destroy>", self._on_destroy, add="+")
        self._sync()

    def _on_destroy(self, _e):
        try:
            self.var.trace_remove("write", self._trace_id)
        except Exception:
            pass

    def _select(self, val):
        if self.var.get() != val:
            self.var.set(val)
        if callable(self.command):
            self.command()

    def _sync(self):
        cur = self.var.get()
        for val, b in self._buttons:
            b.set_style("segment_on" if val == cur else "segment_off")


class TextBox(tk.Frame):
    """带细滚动条、扁平描边的多行文本框；多行文本方法代理到内部 Text。"""

    def __init__(self, parent, height=5, font=None, wrap="word", dark=False,
                 scrollbar="vertical", text_padx=12, text_pady=10, **text_kw):
        border = CODE_BG if dark else INSET_BASE
        bg = CODE_BG if dark else INPUT_BG
        fg = CODE_FG if dark else TEXT
        super().__init__(parent, bg=BG, highlightthickness=0, bd=0)
        self._cv = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        self._cv.place(x=0, y=0, relwidth=1, relheight=1)
        self._inner = tk.Frame(self, bg=bg)
        self._inner.pack(fill="both", expand=True, padx=9, pady=9)
        self._dark = dark
        self._border = border
        self._base = bg
        self._focus = False
        self._cv.bind("<Configure>", lambda _e: self._draw_frame())
        self._text = tk.Text(
            self._inner, height=height, font=font or _font(10), wrap=wrap,
            relief="flat", bd=0, highlightthickness=0, bg=bg, fg=fg,
            insertbackground=CODE_FG if dark else BLUE,
            selectbackground="#4A5773" if dark else BLUE_SOFT,
            selectforeground="#FFFFFF" if dark else TEXT,
            padx=text_padx, pady=text_pady, **text_kw,
        )
        self._inner.rowconfigure(0, weight=1)
        self._inner.columnconfigure(0, weight=1)
        self._text.grid(row=0, column=0, sticky="nsew")
        if scrollbar in ("vertical", "both"):
            style = "Dark.Vertical.TScrollbar" if dark else "Slim.Vertical.TScrollbar"
            vsb = ttk.Scrollbar(self._inner, orient="vertical", command=self._text.yview, style=style)
            vsb.grid(row=0, column=1, sticky="ns")
            self._text.configure(yscrollcommand=vsb.set)
        if scrollbar in ("horizontal", "both"):
            style = "Dark.Horizontal.TScrollbar" if dark else "Slim.Horizontal.TScrollbar"
            hsb = ttk.Scrollbar(self._inner, orient="horizontal", command=self._text.xview, style=style)
            hsb.grid(row=1, column=0, sticky="ew")
            self._text.configure(xscrollcommand=hsb.set)
        self._text.bind("<FocusIn>", self._on_focus_in)
        self._text.bind("<FocusOut>", self._on_focus_out)

    def _on_focus_in(self, _e):
        try:
            self.configure_border(BLUE if not self._dark else "#60A5FA")
        except Exception:
            pass

    def _on_focus_out(self, _e):
        try:
            self.configure_border(self._border)
        except Exception:
            pass

    def _draw_frame(self):
        cv = self._cv
        cv.delete("all")
        w, h = cv.winfo_width(), cv.winfo_height()
        if w < 8 or h < 8:
            return
        base = self._base
        border = _lerp_color(base, "#000000", .30) if self._dark else (BLUE if self._focus else BORDER)
        draw_round_rect(cv, 1, 1, w - 2, h - 2, 10, fill=base, outline=border, width=1)

    def configure_border(self, color):
        self._focus = (color != self._border)
        self._draw_frame()

    @property
    def text(self) -> tk.Text:
        return self._text

    # --- 代理常用 Text 方法 ---
    def get(self, *a):
        return self._text.get(*a)

    def insert(self, *a):
        return self._text.insert(*a)

    def delete(self, *a):
        return self._text.delete(*a)

    def see(self, *a):
        return self._text.see(*a)

    def index(self, *a):
        return self._text.index(*a)

    def bind(self, sequence=None, func=None, add=None):
        return self._text.bind(sequence, func, add)

    def focus_set(self):
        return self._text.focus_set()

    def configure(self, cnf=None, **kw):
        if cnf is None and not kw:
            return super().configure()
        if isinstance(cnf, dict):
            kw = {**cnf, **kw}
            cnf = None
        if cnf is not None and not isinstance(cnf, dict):
            return self._text.configure(cnf)
        if kw:
            self._text.configure(**kw)
        return None

    config = configure

    def __getattr__(self, name):
        # 兜底：其余未知属性转发给内部 Text
        text = self.__dict__.get("_text")
        if text is not None and hasattr(text, name):
            return getattr(text, name)
        raise AttributeError(name)


class SidebarStatus(tk.Canvas):
    """侧边栏内的服务状态胶囊：圆点 + 文字，随服务启停刷新。"""

    def __init__(self, parent, height=38):
        super().__init__(parent, height=height, bg=_widget_bg(parent, CARD),
                         highlightthickness=0, bd=0)
        self._h = height
        self._font = tkfont.Font(family=FONT, size=10)
        self._running = False
        self._port = 0
        self.bind("<Configure>", lambda _e: self._redraw())
        self._redraw()

    def set_service(self, running: bool, port: int = 0):
        running = bool(running)
        if self._running != running or self._port != int(port or 0):
            self._running = running
            self._port = int(port or 0)
            self._redraw()

    def _redraw(self):
        self.delete("all")
        w = max(self.winfo_width(), 2)
        h = self._h
        cy = h / 2
        if self._running:
            text = "运行中 · :%d" % self._port
            dot, fg, bg = GREEN, MUTED, "#F3F4F6"
        else:
            text = "本地服务未启动"
            dot, fg, bg = "#C9CDD4", MUTED, "#F3F4F6"
        padx, dot_w, gap = 12, 8, 8
        draw_round_rect(self, 1, 1, w - 2, h - 2, 12, fill=bg, outline="")
        self.create_oval(padx, cy - dot_w / 2, padx + dot_w, cy + dot_w / 2,
                         fill=dot, outline=dot)
        self.create_text(padx + dot_w + gap, cy, anchor="w", text=text,
                         fill=fg, font=self._font)



class SidebarItem(tk.Canvas):
    """侧边栏菜单项：图标 + 文字 + 选中态胶囊。"""

    def __init__(self, parent, text, icon, command=None, width=190, height=42):
        self._parent_bg = _widget_bg(parent, SIDEBAR_BG)
        super().__init__(parent, width=width, height=height, bg=self._parent_bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._text, self._icon, self._style = text, icon, "nav_off"
        self._command = command
        self._hover = False
        self._iw, self._ih = width, height
        self._font = tkfont.Font(family=FONT, size=10)
        self._bold = tkfont.Font(family=FONT, size=10, weight="bold")
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<ButtonPress-1>", lambda _e: None)
        self.bind("<ButtonRelease-1>", lambda _e: self.invoke())
        self._draw()

    def _set_hover(self, on):
        if self._hover != on:
            self._hover = on
            self._draw()

    def set_style(self, style, bold=None):
        self._style = style
        self._draw()

    def invoke(self):
        if callable(self._command):
            self._command()

    def _draw(self):
        self.delete("all")
        w, h = self._iw, self._ih
        active = self._style == "nav_on"
        box = (8, 3, w - 8, h - 3)
        if active:
            draw_round_rect(self, *box, 12, fill=BLUE_SOFT, outline="")
        elif self._hover:
            draw_round_rect(self, *box, 12, fill="#F3F4F6", outline="")
        col = BLUE_TEXT if active else TEXT_SOFT
        draw_icon(self, self._icon, col, x=16, y=(h - 18) // 2)
        self.create_text(46, h / 2, anchor="w", text=self._text, fill=col,
                         font=self._bold if active else self._font)


class StatChip(tk.Canvas):
    """工作台顶部的圆角统计小卡。"""

    def __init__(self, parent, icon, label, value, accent, soft, width=196, height=64):
        super().__init__(parent, width=width, height=height, bg=_widget_bg(parent, BG),
                         highlightthickness=0, bd=0)
        self._icon, self._label, self._value = icon, label, str(value)
        self._accent, self._soft = accent, soft
        self.bind("<Configure>", self._draw)
        self._draw()

    def set_value(self, value):
        self._value = str(value)
        self._draw()

    def _draw(self, _e=None):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 8 or h < 8:
            return
        draw_neu_raised(self, 2, 3, w - 3, h - 4, 12, fill=CARD, offset=2, layers=1)
        self.create_text(20, 23, anchor="w", text=self._label, fill=MUTED, font=_font(10))
        self.create_text(20, 44, anchor="w", text=self._value, fill=TEXT, font=_font(12, True))


class HeroArt(tk.Canvas):
    """薄荷色渐变纸飞机插画，呼应参考工作台的轻盈视觉。"""

    def __init__(self, parent, width=190, height=64):
        super().__init__(parent, width=width, height=height, bg=_widget_bg(parent, BG),
                         highlightthickness=0, bd=0)
        self.bind("<Configure>", self._draw)

    def _draw(self, _e=None):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 20 or h < 20:
            return
        draw_neu_raised(self, 2, 3, w - 3, h - 4, 13, fill=BG, offset=4)
        for i in range(5):
            self.create_arc(w * 0.12 + i * 7, h * 0.18 + i * 2,
                            w * 0.92 - i * 7, h * 1.55, start=195, extent=105,
                            outline=_lerp_color(BG, BLUE, .14 + i * .045), width=2)
        self.create_polygon(
            [w * 0.40, h * 0.20, w * 0.88, h * 0.30, w * 0.58, h * 0.82,
             w * 0.50, h * 0.52, w * 0.28, h * 0.66],
            fill=_lerp_color(BG, BLUE, .58), outline=_lerp_color(BG, BLUE, .72), smooth=True,
        )
        self.create_polygon(
            [w * 0.40, h * 0.20, w * 0.58, h * 0.82, w * 0.50, h * 0.52],
            fill=_lerp_color(BG, BLUE, .34), outline="", smooth=True,
        )
        self.create_oval(w * 0.10, h * 0.18, w * 0.10 + 24, h * 0.18 + 24,
                         outline=_lerp_color(BG, MINT, .42), width=2)
        self.create_oval(w * 0.10 + 8, h * 0.18 + 8, w * 0.10 + 13, h * 0.18 + 13,
                         fill=_lerp_color(BG, MINT, .6), outline="")


class ScrollArea:
    """可滚动的容器，返回 inner frame 供放置控件"""

    def __init__(self, parent, bg=BG):
        self.canvas = tk.Canvas(parent, bg=bg, highlightthickness=0, bd=0)
        self.vsb = ttk.Scrollbar(parent, orient="vertical", command=self.canvas.yview,
                                 style="Slim.Vertical.TScrollbar")
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.vsb.pack(side="right", fill="y", padx=(0, 2))

        self.inner = tk.Frame(self.canvas, bg=bg)
        self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._on_inner_cfg)
        self.canvas.bind("<Configure>", self._on_canvas_cfg)
        self.canvas.bind_all("<MouseWheel>", self._on_wheel, add="+")

    def _on_inner_cfg(self, event):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_cfg(self, event):
        self.canvas.itemconfigure(self.win, width=event.width)

    def _on_wheel(self, event):
        try:
            w = self.canvas.winfo_containing(event.x_root, event.y_root)
            if w is None or not str(w).startswith(str(self.canvas)):
                return
            if isinstance(w, tk.Text):
                # 可编辑文本框自行处理滚轮；只读文本（如代码块）仍滚动外层页面
                if str(w.cget("state")) != "disabled":
                    return
            steps = int(-event.delta / 120)
            if steps == 0:
                steps = -1 if event.delta > 0 else 1
            self.canvas.yview_scroll(steps * 2, "units")
        except Exception:
            pass


CARD_ACCENTS = [
    (BLUE, BLUE_SOFT),
    (BLUE_DARK, BLUE_SOFT),
    (_lerp_color(BG, BLUE, .55), BLUE_SOFT),
    (MUTED, BLUE_SOFT),
    (_lerp_color(BG, BLUE_DARK, .45), BLUE_SOFT),
]


def _card_accent(title):
    keys = [
        ("日志", 1), ("技能列表", 0), ("技能文档内容", 2), ("大模型", 0),
        ("语音转写", 3), ("语音转文字", 3), ("知识库目录", 1), ("服务状态", 1),
        ("HTTP", 0), ("stdio", 2), ("规则提示词", 3), ("提炼工作台", 1),
    ]
    for k, idx in keys:
        if k in (title or ""):
            return CARD_ACCENTS[idx]
    return CARD_ACCENTS[sum(ord(c) for c in (title or "x")) % len(CARD_ACCENTS)]


def make_card(parent, title="", accent=None, badge="", **pack_kw):
    """浅色 SaaS 卡片：纯白 + 1px 描边 + 柔和阴影 + 12px 圆角，返回 (外层, 内容区)。"""
    page_bg = _widget_bg(parent, BG)
    outer = tk.Frame(parent, bg=page_bg, highlightthickness=0, bd=0)
    if pack_kw:
        outer.pack(**pack_kw)

    cv = tk.Canvas(outer, bg=page_bg, highlightthickness=0, bd=0)
    cv.place(x=0, y=0, relwidth=1, relheight=1)

    def draw(_e=None):
        cv.delete("all")
        w, h = cv.winfo_width(), cv.winfo_height()
        if w < 8 or h < 8:
            return
        draw_neu_raised(cv, 3, 3, w - 4, h - 5, 12, fill=CARD, offset=2, layers=1)

    cv.bind("<Configure>", draw)

    body = tk.Frame(outer, bg=CARD)
    body.pack(fill="both", expand=True, padx=4, pady=(4, 5))
    if title:
        head = tk.Frame(body, bg=CARD)
        head.pack(fill="x", padx=20, pady=(12, 0))
        make_label(head, title, size=10, bold=True, color=TEXT, bg=CARD).pack(side="left")
        if badge:
            tk.Label(head, text=badge, font=_font(10), fg=FAINT, bg=CARD).pack(side="right")
    inner = tk.Frame(body, bg=CARD)
    inner.pack(fill="both", expand=True, padx=20, pady=(10, 12) if title else (4, 12))
    return outer, inner


def _open_with_os(target: str):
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


def render_markdown(widget: tk.Text, text: str) -> None:
    """把 Markdown 文本插入 Text 并按行打上轻量样式标签（标题、引用、代码块、frontmatter）。"""
    widget.configure(spacing1=1, spacing3=2)
    widget.tag_configure("md_front", foreground=FAINT, font=(FONT, 9))
    widget.tag_configure("md_h1", font=(FONT, 12, "bold"), foreground=TEXT, spacing1=8, spacing3=4)
    widget.tag_configure("md_h2", font=(FONT, 11, "bold"), foreground=BLUE_TEXT, spacing1=10, spacing3=3)
    widget.tag_configure("md_h3", font=(FONT, 10, "bold"), foreground=TEXT, spacing1=8, spacing3=2)
    widget.tag_configure("md_quote", foreground=TEXT_SOFT, background=INPUT_BG)
    widget.tag_configure("md_code", font=(MONO, 9), foreground=TEXT_SOFT, background=INSET_BASE)
    widget.tag_configure("md_fence", foreground=FAINT, font=(MONO, 9))
    widget.tag_configure("md_hr", foreground=BORDER_SOFT)

    lines = (text or "").splitlines(keepends=True)
    in_front = False
    in_code = False
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if idx == 0 and stripped == "---":
            in_front = True
            widget.insert("end", line, ("md_front",))
            continue
        if in_front:
            widget.insert("end", line, ("md_front",))
            if stripped == "---":
                in_front = False
            continue
        if stripped.startswith("```"):
            in_code = not in_code
            widget.insert("end", line, ("md_fence",))
            continue
        if in_code:
            widget.insert("end", line, ("md_code",))
            continue
        if stripped.startswith("### "):
            widget.insert("end", line, ("md_h3",))
        elif stripped.startswith("## "):
            widget.insert("end", line, ("md_h2",))
        elif stripped.startswith("# "):
            widget.insert("end", line, ("md_h1",))
        elif stripped in ("---", "***"):
            widget.insert("end", line, ("md_hr",))
        elif stripped.startswith(">"):
            widget.insert("end", line, ("md_quote",))
        else:
            widget.insert("end", line)


class TabHost(tk.Frame):
    """轻量页面容器：用 tkraise 切换页面，替代 ttk.Notebook（无需显示默认标签栏）。"""

    def __init__(self, parent, bg=BG):
        super().__init__(parent, bg=bg, bd=0, highlightthickness=0)
        self._pages = []
        self._current = None
        self._callbacks = []
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

    def _find(self, tab):
        if isinstance(tab, int):
            return self._pages[tab][0]
        for frame, _label in self._pages:
            if frame is tab or str(frame) == str(tab):
                return frame
        return None

    def add(self, frame, text=""):
        self._pages.append((frame, text))
        frame.grid(row=0, column=0, sticky="nsew")
        if self._current is None:
            self._current = str(frame)
        target = self._find(self._current)
        if target is not None:
            target.tkraise()

    def select(self, tab=None):
        if tab is None:
            return self._current
        frame = self._find(tab)
        if frame is None:
            return self._current
        changed = str(frame) != self._current
        self._current = str(frame)
        frame.tkraise()
        if changed:
            for cb in list(self._callbacks):
                try:
                    cb(None)
                except Exception:
                    pass
        return self._current

    def tab(self, tab, option=None):
        frame = self._find(tab)
        label = ""
        for f, lbl in self._pages:
            if f is frame:
                label = lbl
                break
        if option is None:
            return {"text": label}
        if option == "text":
            return label
        return ""

    def bind(self, sequence=None, func=None, add=None):
        if sequence == "<<NotebookTabChanged>>":
            if func is not None:
                self._callbacks.append(func)
            return None
        return super().bind(sequence, func, add)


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

        # 剪贴板自动解析状态
        self._clip_last_text = ""
        self._clip_seen = set()
        self._auto_pending = []
        self._auto_active = False
        self._clip_after_id = None

        # 收藏夹登录态自动拉取状态
        self._fav_after_id = None
        self._fav_worker = None
        self._fav_session = douyin.load_favorite_session()
        self._fav_collections = []

        self.root.title("技炼 Clip2Skill · 抖音技能知识库")
        self.root.geometry("1180x872")
        self.root.minsize(1060, 760)
        self.root.configure(bg=BG)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._set_window_icon()

        self._setup_styles()

        self.nb = TabHost(root)

        self.tab_gen = tk.Frame(self.nb, bg=BG)
        self.tab_kb = tk.Frame(self.nb, bg=BG)
        self.tab_int = tk.Frame(self.nb, bg=BG)
        self.tab_set = tk.Frame(self.nb, bg=BG)
        self.nb.add(self.tab_gen, text="一键生成")
        self.nb.add(self.tab_kb, text="知识库管理")
        self.nb.add(self.tab_int, text="AI 调用接入")
        self.nb.add(self.tab_set, text="设置")

        self._build_nav()
        self.nb.pack(side="left", fill="both", expand=True, padx=(8, 22), pady=(14, 14))

        self._build_tab_generate()
        self._build_tab_kb()
        self._build_tab_int()
        self._build_tab_set()
        self._sync_nav()
        self._refresh_stats()

        self.nb.bind("<<NotebookTabChanged>>", self._on_tab_change)

        self.root.after(100, self._poll_queue)
        if self.cfg.get("auto_parse_enabled", False):
            self.root.after(300, self._start_auto_watch)
        if self.cfg.get("favorite_poll_enabled", False):
            self.root.after(400, self._start_fav_poll)
        self.nav_status.set_service(False, int(self.cfg.get("mcp_port") or 8765))

        # 首次启动时确保知识库目录与接入说明就绪
        try:
            kb.ensure_kb_structure(self.cfg["kb_root"])
            kb.write_support_files(self.cfg["kb_root"], self.get_active_port())
        except Exception:
            pass

        if self.cfg.get("auto_start_server", True):
            self.start_local_service(silent=True)

    def _set_window_icon(self):
        try:
            here = os.path.dirname(os.path.abspath(__file__))
            candidates = [
                os.path.join(here, "assets", "icon.ico"),
                os.path.join(getattr(sys, "_MEIPASS", here), "assets", "icon.ico"),
            ]
            for p in candidates:
                if os.path.isfile(p):
                    try:
                        self.root.iconbitmap(p)
                        return
                    except Exception:
                        continue
        except Exception:
            pass

    def _build_nav(self):
        self._tab_hints = {
            str(self.tab_gen): "粘贴分享链接，一键完成转写、提炼与归档",
            str(self.tab_kb): "浏览、检索与管理已生成的技能文档",
            str(self.tab_int): "把知识库通过 MCP / HTTP / 规则接入任意 AI",
            str(self.tab_set): "配置大模型、语音转写与知识库位置",
        }
        side = tk.Frame(self.root, bg=SIDEBAR_BG, width=218, bd=0, highlightthickness=0)
        side.pack(side="left", fill="y", padx=(18, 0), pady=(14, 14))
        side.pack_propagate(False)
        self.sidebar = side

        panel = tk.Canvas(side, bg=SIDEBAR_BG, highlightthickness=0, bd=0)
        panel.place(x=0, y=0, relwidth=1, relheight=1)

        def draw_panel(_e=None):
            panel.delete("all")
            pw, ph = panel.winfo_width(), panel.winfo_height()
            if pw > 10 and ph > 10:
                draw_round_rect(panel, 1, 1, pw - 2, ph - 2, 12,
                                fill=CARD, outline="", width=1)

        panel.bind("<Configure>", draw_panel)

        brand = tk.Frame(side, bg=CARD, highlightthickness=0, bd=0)
        brand.pack(fill="x", padx=12, pady=(12, 10))
        bcv = tk.Canvas(brand, bg=CARD, highlightthickness=0, bd=0)
        bcv.place(x=0, y=0, relwidth=1, relheight=1)

        def draw_brand(_e=None):
            # 品牌区融入外层侧边栏白卡，不再单独绘制圆角边框
            bcv.delete("all")

        bcv.bind("<Configure>", draw_brand)
        logo = tk.Frame(brand, bg=CARD)
        logo.pack(fill="x", padx=12, pady=(12, 12))
        lc = tk.Canvas(logo, width=36, height=36, bg=CARD, highlightthickness=0, bd=0)
        lc.pack(side="left")
        draw_round_rect(lc, 1, 1, 35, 35, 12, fill=BLUE, outline=BLUE, width=1)
        lc.create_text(18, 18, text="技", fill="#FFFFFF", font=(FONT, 13, "bold"))
        tt = tk.Frame(logo, bg=CARD)
        tt.pack(side="left", padx=(11, 0))
        make_label(tt, "技炼 Clip2Skill", size=11, bold=True, color=TEXT, bg=CARD).pack(anchor="w")
        make_label(tt, "AI 技能工作台", size=10, color=FAINT, bg=CARD).pack(anchor="w")

        tk.Frame(side, bg=BORDER_SOFT, height=1, bd=0).pack(fill="x", padx=16, pady=(6, 16))
        make_label(side, "工作台", size=10, color=FAINT, bg=CARD).pack(anchor="w", padx=22, pady=(0, 8))

        self.nav_buttons = []
        specs = [
            ("一键生成", "spark", self.tab_gen),
            ("知识库管理", "layers", self.tab_kb),
            ("AI 调用接入", "link", self.tab_int),
            ("设置", "gear", self.tab_set),
        ]
        for label, icon, frame in specs:
            b = SidebarItem(side, label, icon, command=lambda f=frame: self.nb.select(f))
            b.pack(fill="x", padx=10, pady=4)
            self.nav_buttons.append((frame, b, label))

        tk.Frame(side, bg=BORDER_SOFT, height=1, bd=0).pack(fill="x", padx=16, pady=(18, 16))
        make_label(side, "快捷入口", size=10, color=FAINT, bg=CARD).pack(anchor="w", padx=22, pady=(0, 8))
        quick = [
            ("打开知识库目录", "folder", lambda: open_in_explorer(self.cfg["kb_root"])),
            ("接入说明.md", "book", self._open_guide_md),
            ("启动/停止服务", "bolt", self._toggle_service),
        ]
        for label, icon, cmd in quick:
            SidebarItem(side, label, icon, command=cmd).pack(fill="x", padx=10, pady=4)

        self.nav_status = SidebarStatus(side)
        self.nav_status.pack(fill="x", padx=10, pady=(8, 4))

        self.nav_hint = make_label(side, "", size=10, color=FAINT, bg=CARD, wraplength=170)
        self.nav_hint.pack(side="bottom", fill="x", padx=16, pady=(0, 10))
        user = tk.Frame(side, bg=INSET_BASE, bd=0, highlightthickness=0)
        user.pack(side="bottom", fill="x", padx=12, pady=(0, 8))
        ucv = tk.Canvas(user, bg=INSET_BASE, highlightthickness=0, bd=0)
        ucv.place(x=0, y=0, relwidth=1, relheight=1)

        def draw_user(_e=None):
            ucv.delete("all")
            uw, uh = ucv.winfo_width(), ucv.winfo_height()
            if uw > 10 and uh > 10:
                draw_round_rect(ucv, 1, 1, uw - 2, uh - 2, 12,
                                fill=INSET_BASE, outline="", width=1)

        ucv.bind("<Configure>", draw_user)
        av = tk.Canvas(user, width=30, height=30, bg=INSET_BASE, highlightthickness=0, bd=0)
        av.pack(side="left", padx=(10, 8), pady=8)
        av.create_oval(1, 1, 29, 29, fill=BLUE, outline=BLUE)
        av.create_text(15, 15, text="CS", fill="#FFFFFF", font=(FONT, 9, "bold"))
        ut = tk.Frame(user, bg=INSET_BASE)
        ut.pack(side="left", pady=8)
        make_label(ut, "csy", size=10, bold=True, color=TEXT, bg=INSET_BASE).pack(anchor="w")
        make_label(ut, "本地工作区", size=10, color=BLUE_TEXT, bg=INSET_BASE).pack(anchor="w")

    def _sync_nav(self):
        try:
            sel = str(self.nb.select())
        except Exception:
            sel = ""
        for frame, btn, label in self.nav_buttons:
            active = str(frame) == sel
            btn.set_style("nav_on" if active else "nav_off")
            if active:
                self.nav_hint.configure(text=self._tab_hints.get(str(frame), ""))

    def _setup_styles(self):
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except Exception:
            pass

        # 隐藏 Notebook 自带的标签栏，改用自定义胶囊导航

        # 下拉框
        st.configure(
            "TCombobox", font=_font(10), padding=(10, 10, 8, 10),
            fieldbackground=INPUT_BG, background=CARD, foreground=TEXT,
            arrowcolor=TEXT_SOFT, bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER,
            insertcolor=TEXT,
        )
        st.map(
            "TCombobox",
            fieldbackground=[("readonly", INPUT_BG), ("disabled", INSET_BASE)],
            foreground=[("readonly", "focus", TEXT), ("readonly", TEXT), ("disabled", FAINT)],
            selectbackground=[("readonly", "focus", INPUT_BG), ("readonly", INPUT_BG)],
            selectforeground=[("readonly", "focus", TEXT), ("readonly", TEXT)],
            background=[("readonly", "focus", CARD), ("readonly", CARD), ("active", "#F9FAFB"),
                        ("pressed", INSET_BASE), ("!active", CARD)],
            arrowcolor=[("active", BLUE), ("!active", TEXT_SOFT)],
            bordercolor=[("focus", BLUE), ("active", "#CBD5E1"), ("!focus", BORDER)],
            lightcolor=[("focus", BLUE), ("!focus", BORDER)],
            darkcolor=[("focus", BLUE), ("!focus", BORDER)],
        )
        list_font = tkfont.Font(family=FONT, size=10)
        self.root.option_add("*TCombobox*Listbox.font", str(list_font))
        self.root.option_add("*TCombobox*Listbox.background", CARD)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", BLUE_SOFT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", BLUE)
        self.root.option_add("*TCombobox*Listbox.relief", "flat")
        self.root.option_add("*TCombobox*Listbox.borderWidth", "0")
        self.root.option_add("*TCombobox*Listbox.highlightThickness", "1")

        # 细滚动条（无箭头）
        st.layout("Slim.Vertical.TScrollbar", [(
            "Vertical.Scrollbar.trough", {
                "sticky": "ns",
                "children": [("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})],
            },
        )])
        st.layout("Slim.Horizontal.TScrollbar", [(
            "Horizontal.Scrollbar.trough", {
                "sticky": "ew",
                "children": [("Horizontal.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})],
            },
        )])
        st.layout("Dark.Vertical.TScrollbar", [(
            "Vertical.Scrollbar.trough", {
                "sticky": "ns",
                "children": [("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})],
            },
        )])
        st.layout("Dark.Horizontal.TScrollbar", [(
            "Horizontal.Scrollbar.trough", {
                "sticky": "ew",
                "children": [("Horizontal.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})],
            },
        )])
        for style_name, trough, thumb, active in (
            ("Slim.Vertical.TScrollbar", BG, "#D8DCE3", "#B9C0CB"),
            ("Slim.Horizontal.TScrollbar", BG, "#D8DCE3", "#B9C0CB"),
            ("Dark.Vertical.TScrollbar", CODE_BG, "#465270", "#5A688A"),
            ("Dark.Horizontal.TScrollbar", CODE_BG, "#465270", "#5A688A"),
        ):
            st.configure(
                style_name, troughcolor=trough, background=thumb, bordercolor=trough,
                lightcolor=thumb, darkcolor=thumb, gripcount=0, relief="flat",
                borderwidth=0, arrowsize=1, width=8,
            )
            st.map(style_name, background=[("active", active), ("pressed", active)])

        # 进度条
        st.configure(
            "App.Horizontal.TProgressbar", thickness=4, troughcolor=BLUE_SOFT,
            background=BLUE, bordercolor=BLUE_SOFT, lightcolor=BLUE, darkcolor=BLUE,
            borderwidth=0,
        )

        # 树形列表
        st.configure(
            "Treeview", font=_font(10), rowheight=40, background=CARD, fieldbackground=CARD,
            foreground=TEXT, bordercolor=BORDER, borderwidth=1, relief="flat",
        )
        st.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        st.configure(
            "Treeview.Heading", font=_font(10), background=INSET_BASE, foreground=TEXT_SOFT,
            relief="flat", borderwidth=0, padding=(10, 10),
        )
        st.map(
            "Treeview.Heading", background=[("active", INSET_BASE)], foreground=[("active", TEXT)],
        )
        st.map(
            "Treeview",
            background=[("selected", BLUE_SOFT)],
            foreground=[("selected", BLUE)],
        )

    def get_active_port(self) -> int:
        return int(self.svc.port if self.svc.is_running() else (self.cfg.get("mcp_port") or 8765))

    def _refresh_stats(self):
        """让工作台统计小卡与当前状态保持一致。"""
        try:
            self.stat_chips["kb"].set_value("%d 篇" % len(getattr(self, "kb_map", {}) or {}))
            running = bool(self.svc.is_running())
            self.stat_chips["svc"].set_value("运行中 :%d" % self.svc.port if running else "未启动")
            mode = self.cfg.get("asr_mode", "local")
            self.stat_chips["asr"].set_value(
                {"local": "本地离线转写", "cloud": "云端转写接口", "caption": "仅用标题与配文"}.get(mode, "本地离线转写")
            )
        except Exception:
            pass

    def _adapt_stat_strip(self, event=None):
        """小窗口时收起统计条，避免挤压下方卡片。"""
        anchor = getattr(self, "stat_strip_anchor", None)
        strip = getattr(self, "stat_strip", None)
        if not anchor or not strip:
            return
        try:
            short = self.root.winfo_height() < 780
            mapped = bool(strip.winfo_ismapped())
            if short and mapped:
                strip.pack_forget()
            elif not short and not mapped:
                strip.pack(before=anchor, **self.stat_strip_kw)
        except Exception:
            pass

    def _quick_generate(self):
        try:
            self.nb.select(self.tab_gen)
        except Exception:
            pass
        self.start_generation()

    def _global_search(self, query):
        try:
            self.search_var.set(query)
            self.nb.select(self.tab_kb)
            self.refresh_kb_list(search=True)
        except Exception:
            pass

    def _toggle_service(self):
        if self.svc.is_running():
            self.stop_local_service()
        else:
            self.start_local_service()

    # ---------------- 一键生成页 ----------------
    def _build_tab_generate(self):
        t = self.tab_gen

        strip = tk.Frame(t, bg=BG)
        strip.pack(fill="x", padx=16, pady=(6, 4))
        self.stat_chips = {}
        chip_specs = [
            ("kb", "layers", "知识库技能", "0 篇", MINT, GREEN_SOFT),
            ("svc", "bolt", "本地服务", "未启动", BLUE, BLUE_SOFT),
            ("asr", "wave", "转写方式", "本地离线转写", ORANGE, "#FFF5E5"),
        ]
        for key, icon, label, val, ac, soft in chip_specs:
            c = StatChip(strip, icon, label, val, ac, soft)
            c.pack(side="left", padx=(0, 12))
            self.stat_chips[key] = c
        # 统计条右侧刻意留白（极简留白风格），不再放置插画卡片

        # 窗口较矮时自动收起统计条，保证日志/预览区完整可见
        self.stat_strip = strip
        self.stat_strip_kw = dict(fill="x", padx=16, pady=(6, 4))
        self.root.bind("<Configure>", self._adapt_stat_strip, add="+")

        top_wrap = tk.Frame(t, bg=BG)
        top_wrap.pack(fill="x", padx=16, pady=(4, 8))
        self.stat_strip_anchor = top_wrap

        _, body = make_card(top_wrap, "提炼工作台", fill="x")

        mode_row = tk.Frame(body, bg=CARD)
        mode_row.pack(fill="x", pady=(0, 12))
        self.input_mode = tk.StringVar(value="link")
        SegmentControl(
            mode_row, self.input_mode,
            [("link", "抖音分享链接/文案"), ("file", "本地视频或音频文件"), ("text", "直接粘贴已有文案/字幕")],
            command=self._switch_input_mode, bg=CARD, size=10, padx=16, pady=8,
        ).pack(side="left")

        self.input_sub = tk.Frame(body, bg=CARD)
        self.input_sub.pack(fill="x", pady=(0, 2))
        self.input_sub.columnconfigure(0, weight=1)
        self.input_sub.rowconfigure(0, weight=1)

        # 模式 1：链接
        self.f_link = tk.Frame(self.input_sub, bg=CARD)
        make_label(self.f_link, "粘贴抖音分享文字或链接，支持一次多条：",
                   size=10, color=MUTED).pack(anchor="w", pady=(0, 8))
        self.link_text = TextBox(self.f_link, height=4, font=_font(10), wrap="word", scrollbar="vertical")
        self.link_text.pack(fill="x", expand=True)
        self.link_text.bind("<KeyRelease>", lambda e: self._schedule_link_count())
        lr = tk.Frame(self.f_link, bg=CARD)
        lr.pack(fill="x", pady=(10, 0))
        make_btn(lr, "从剪贴板粘贴", self.paste_clipboard).pack(side="left")
        make_btn(lr, "清空输入", lambda: self.link_text.delete("1.0", "end"), variant="outline").pack(side="left", padx=8)
        self.link_count_lbl = make_label(lr, "已识别到 0 条链接", size=10, color=MUTED)
        self.link_count_lbl.pack(side="left", padx=10)

        # 模式 2：本地文件
        self.f_file = tk.Frame(self.input_sub, bg=CARD)
        make_label(self.f_file, "选择本地视频或音频文件，自动转写并提炼：",
                   size=10, color=MUTED).pack(anchor="w", pady=(0, 8))
        fl_row = tk.Frame(self.f_file, bg=CARD)
        fl_row.pack(fill="x")
        self.file_listbox = tk.Listbox(
            fl_row, height=4, font=_font(10), selectmode="extended",
            relief="flat", bd=0, highlightthickness=1, highlightbackground=BORDER, highlightcolor=BLUE,
            bg=INPUT_BG, fg=TEXT, selectbackground=BLUE_SOFT, selectforeground=BLUE_TEXT,
            activestyle="none",
        )
        self.file_listbox.pack(side="left", fill="x", expand=True)
        fb_col = tk.Frame(fl_row, bg=CARD)
        fb_col.pack(side="left", padx=(10, 0), anchor="n")
        make_btn(fb_col, "选择文件（可多选）", self.pick_files, primary=True).pack(fill="x")
        make_btn(fb_col, "移除选中", self.remove_selected_files, variant="outline").pack(fill="x", pady=6)
        make_btn(fb_col, "清空列表", self.clear_files, variant="outline").pack(fill="x")

        # 模式 3：纯文本
        self.f_text = tk.Frame(self.input_sub, bg=CARD)
        r1 = tk.Frame(self.f_text, bg=CARD)
        r1.pack(fill="x", pady=(0, 8))
        make_label(r1, "文档标题（可选）：", size=10, color=TEXT_SOFT).pack(side="left")
        self.manual_title_var = tk.StringVar()
        make_entry(r1, self.manual_title_var, width=50).pack(side="left", padx=(8, 0), fill="x", expand=True)
        self.text_input = TextBox(self.f_text, height=5, font=_font(10), wrap="word", scrollbar="vertical")
        self.text_input.pack(fill="x")

        for f in (self.f_link, self.f_file, self.f_text):
            f.grid(row=0, column=0, sticky="nsew")
        self.f_link.tkraise()

        # 分隔线
        tk.Frame(body, bg=BORDER_SOFT, height=1, bd=0).pack(fill="x", pady=(12, 12))

        # 选项与操作按钮
        opt_row = tk.Frame(body, bg=CARD)
        opt_row.pack(fill="x", pady=(0, 8))
        make_label(opt_row, "技能分类：", size=10, color=TEXT_SOFT).pack(side="left")
        init_cat = self.cfg.get("category_hint") or "自动分类"
        self.category_var = tk.StringVar(value=init_cat if init_cat in (["自动分类"] + CATEGORIES) else "自动分类")
        ttk.Combobox(opt_row, textvariable=self.category_var, values=["自动分类"] + CATEGORIES,
                     state="readonly", width=14).pack(side="left", padx=(2, 18))

        self.filter_ads_var = tk.BooleanVar(value=bool(self.cfg.get("filter_ads", True)))
        CheckBox(opt_row, "自动过滤广告/低价值内容（不写入技能库）", self.filter_ads_var).pack(side="left", padx=(0, 18))
        self.force_var = tk.BooleanVar(value=False)
        CheckBox(opt_row, "忽略去重记录强制重新生成", self.force_var).pack(side="left")

        act_row = tk.Frame(body, bg=CARD)
        act_row.pack(fill="x", pady=(4, 2))
        self.btn_start = make_btn(act_row, "一键提取并生成技能文档", self.start_generation,
                                  primary=True, padx=24, pady=10, size=11)
        self.btn_start.pack(side="left")
        self.btn_stop = make_btn(act_row, "停止任务", self.stop_generation,
                                 danger=True, padx=18, pady=10, size=10)
        self.btn_stop.pack(side="left", padx=10)
        self.btn_stop.configure(state="disabled")
        self.status_var = tk.StringVar(value="就绪")
        self.status_label = tk.Label(act_row, textvariable=self.status_var, font=_font(10, True),
                                     fg=BLUE_TEXT, bg=CARD, anchor="w")
        self.status_label.pack(side="left", padx=10, fill="x", expand=True)

        self.progress_bar = ttk.Progressbar(body, mode="determinate", maximum=100,
                                            style="App.Horizontal.TProgressbar")
        self.progress_bar.pack(fill="x", pady=(10, 2))

        # 下方日志与预览
        bottom = tk.Frame(t, bg=BG)
        bottom.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        # 两栏等宽（uniform 保证小窗口下也各占一半，避免右侧预览被挤压）
        bottom.columnconfigure(0, weight=1, uniform="gen_half")
        bottom.columnconfigure(1, weight=1, uniform="gen_half")
        bottom.rowconfigure(0, weight=1)

        left_box, lb_body = make_card(bottom, "运行日志")
        left_box.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.log_text = TextBox(lb_body, height=10, font=(FONT, 9), wrap="word",
                                dark=True, scrollbar="vertical", text_padx=14, text_pady=12)
        self.log_text.pack(fill="both", expand=True)

        right_box, rb_body = make_card(bottom, "最新生成技能文档预览")
        right_box.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        pr = tk.Frame(rb_body, bg=CARD)
        pr.pack(side="bottom", fill="x", pady=(10, 0))
        make_btn(pr, "打开文档", self.open_last_doc, primary=True,
                 size=10, padx=10, pady=8).pack(side="left")
        make_btn(pr, "打开目录", lambda: open_in_explorer(self.cfg["kb_root"]),
                 variant="outline", size=10, padx=10, pady=8).pack(side="left", padx=6)
        self.preview_text = TextBox(rb_body, height=6, font=_font(10), wrap="word",
                                    scrollbar="vertical", text_padx=14, text_pady=12)
        self.preview_text.pack(fill="both", expand=True)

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
        self.link_count_lbl.configure(text=f"已识别到 {n} 条抖音链接", fg=BLUE_TEXT if n else MUTED)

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
        render_markdown(self.preview_text.text, text or "")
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

        self._run_pipeline(mode, payload, auto=False)

    def _run_pipeline(self, mode: str, payload, auto: bool = False):
        """实际启动后台处理线程。auto=True 表示由剪贴板监听触发，静默入库、不弹完成窗。"""
        self.cancel_event.clear()
        self._auto_active = auto
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.progress_bar.configure(value=0)
        if auto:
            self.status_var.set("【自动解析】正在处理检测到的链接…")
            self.log("=" * 60)
            self.log("【自动解析】检测到新的抖音分享链接，开始处理…")
        else:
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
                self.ui_q.put(("done", res, auto))
            except Exception as e:
                self.ui_q.put(("error", str(e), auto))

        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()

    # ---------------- 剪贴板自动解析 ----------------
    def _start_auto_watch(self):
        if self._clip_after_id is None:
            self._schedule_clipboard_watch()

    def _stop_auto_watch(self):
        if self._clip_after_id is not None:
            try:
                self.root.after_cancel(self._clip_after_id)
            except Exception:
                pass
        self._clip_after_id = None
        self._auto_pending = []

    def _schedule_clipboard_watch(self):
        interval = max(1, int(self.cfg.get("auto_parse_interval") or 3))
        self._clip_after_id = self.root.after(interval * 1000, self._clipboard_watch)

    def _clipboard_watch(self):
        self._clip_after_id = None
        enabled = bool(self.cfg.get("auto_parse_enabled", False))
        try:
            if not enabled:
                return
            # 上一轮任务还在跑：本轮跳过，结束后由 _drain_auto_queue 接续排队链接
            if self.worker is not None and self.worker.is_alive():
                return
            txt = (self.root.clipboard_get() or "").strip()
            if not txt or txt == self._clip_last_text:
                return
            self._clip_last_text = txt
            if not douyin.extract_douyin_targets(txt):
                return
            if txt in self._clip_seen:
                return
            if not env_key_for_llm(self.cfg):
                self.log("【自动解析】未配置大模型 API Key，本次剪贴板链接暂不自动处理。")
                self._clip_seen.add(txt)
                return
            self._auto_pending.append(txt)
            self._clip_seen.add(txt)
            self._drain_auto_queue()
        except Exception:
            pass
        finally:
            if enabled:
                self._schedule_clipboard_watch()

    def _drain_auto_queue(self):
        if self.worker is not None and self.worker.is_alive():
            return
        if not self.cfg.get("auto_parse_enabled", False):
            return
        if not self._auto_pending:
            return
        if not env_key_for_llm(self.cfg):
            self._auto_pending.clear()
            return
        payload = self._auto_pending.pop(0)
        self._run_pipeline("link", payload, auto=True)

    def _on_auto_parse_toggle(self):
        self.cfg["auto_parse_enabled"] = bool(self.auto_parse_var.get())
        if self.cfg["auto_parse_enabled"]:
            self._clip_last_text = ""
            self._start_auto_watch()
            self.log("【自动解析】已开启：在抖音点「分享 → 复制链接」后，将自动提炼入库。")
        else:
            self._stop_auto_watch()
            self.log("【自动解析】已关闭。")

    # ---------------- 收藏夹自动拉取 ----------------
    def _current_fav_source(self) -> str:
        return LABEL_TO_FAV_SOURCE.get(self.fav_source_var.get(), "browser")

    def _toggle_fav_fields(self):
        if self._current_fav_source() == "cookie":
            self.fav_cookie_frame.pack(fill="x", pady=(0, 0))
        else:
            self.fav_cookie_frame.pack_forget()

    def _refresh_collection_options(self):
        names = [self._all_collection_label] + [c["name"] for c in self._fav_collections]
        self.cb_fav_collection["values"] = names
        if self.fav_collection_var.get() not in names:
            self.fav_collection_var.set(self._all_collection_label)

    def _on_fav_collection_change(self):
        label = self.fav_collection_var.get()
        if label == self._all_collection_label:
            self.cfg["favorite_collection_id"] = ""
            self.cfg["favorite_collection_name"] = ""
            return
        for c in self._fav_collections:
            if c["name"] == label:
                self.cfg["favorite_collection_id"] = c["collects_id"]
                self.cfg["favorite_collection_name"] = c["name"]
                return
        self.cfg["favorite_collection_id"] = ""
        self.cfg["favorite_collection_name"] = ""

    def _on_fav_refresh_collections(self):
        if not env_key_for_llm(self.cfg):
            messagebox.showwarning("尚未配置大模型 API Key", "提炼技能文档需要大模型 Key，请先在设置页填写。")
            return
        self._run_fav_task("collections")

    def _refresh_fav_status(self):
        if not hasattr(self, "fav_status_lbl"):
            return
        sess = self._fav_session
        if douyin.is_logged_in(sess):
            who = (sess.get("account") or "").strip() or FAV_SOURCE_LABELS.get(sess.get("source"), "浏览器")
            when = sess.get("login_time") or ""
            self.fav_status_lbl.configure(text=f"已登录：{who}" + (f" · {when}" if when else ""), fg=GREEN)
        else:
            self.fav_status_lbl.configure(text="未登录", fg=MUTED)

    def _start_fav_poll(self):
        if self._fav_after_id is None:
            self._schedule_fav_poll()

    def _stop_fav_poll(self):
        if self._fav_after_id is not None:
            try:
                self.root.after_cancel(self._fav_after_id)
            except Exception:
                pass
        self._fav_after_id = None

    def _schedule_fav_poll(self):
        interval = max(30, int(self.cfg.get("favorite_poll_interval") or 300))
        self._fav_after_id = self.root.after(interval * 1000, self._favorite_poll)

    def _on_fav_poll_toggle(self):
        self.cfg["favorite_poll_enabled"] = bool(self.fav_poll_var.get())
        if self.cfg["favorite_poll_enabled"]:
            self._start_fav_poll()
            self.log("【收藏拉取】后台定时拉取已开启。")
        else:
            self._stop_fav_poll()
            self.log("【收藏拉取】后台定时拉取已关闭。")

    def _on_fav_login(self):
        if not env_key_for_llm(self.cfg):
            messagebox.showwarning("尚未配置大模型 API Key", "提炼技能文档需要大模型 Key，请先在设置页填写。")
            return
        src = self._current_fav_source()
        if src == "cookie":
            cookie = self.fav_cookie_var.get().strip()
            if not cookie:
                messagebox.showwarning("未填写 Cookie", "请先粘贴网页版 Cookie，或切换为浏览器扫码登录。")
                return
            self._fav_session["source"] = "cookie"
            self._fav_session["cookie"] = cookie
            self._fav_session["login_time"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            douyin.save_favorite_session(self._fav_session)
            self.cfg["douyin_cookie"] = cookie
            self._refresh_fav_status()
            self.log("【收藏拉取】Cookie 已保存为登录态。")
            return
        self._run_fav_task("login")

    def _on_fav_pull_once(self):
        if not env_key_for_llm(self.cfg):
            messagebox.showwarning("尚未配置大模型 API Key", "提炼技能文档需要大模型 Key，请先在设置页填写。")
            return
        self._run_fav_task("pull")

    def _on_fav_logout(self):
        douyin.clear_favorite_session()
        self._fav_session = douyin.load_favorite_session()
        self.cfg["douyin_cookie"] = ""
        if hasattr(self, "fav_cookie_var"):
            self.fav_cookie_var.set("")
        self._refresh_fav_status()
        self.log("【收藏拉取】已退出登录并清除本机登录态。")

    def _run_fav_task(self, action: str):
        if self._fav_worker is not None and self._fav_worker.is_alive():
            return
        self.cfg["favorite_source"] = self._current_fav_source()
        self.cfg["douyin_cookie"] = self.fav_cookie_var.get().strip() if hasattr(self, "fav_cookie_var") else ""
        sess = dict(self._fav_session)
        sess["source"] = self.cfg["favorite_source"]
        if self.cfg["favorite_source"] == "cookie":
            sess["cookie"] = self.cfg["douyin_cookie"]

        def run():
            try:
                if action == "collections":
                    result = douyin.fetch_collections(self.cfg, sess)
                    self.ui_q.put(("fav_collections", action, result))
                else:
                    items = douyin.fetch_favorites(self.cfg, sess, max_pages=3)
                    self.ui_q.put(("fav_items", action, items))
            except Exception as e:
                self.ui_q.put(("fav_error", action, str(e)))

        self._fav_worker = threading.Thread(target=run, daemon=True)
        self._fav_worker.start()

    def _enqueue_favorite_items(self, items: list):
        """对拉取到的收藏做本地去重，新条目拼分享文本进入自动解析队列。"""
        if not items:
            return
        kb_root = (self.cfg.get("kb_root") or "").strip()
        sess_seen = set(self._fav_session.get("seen") or [])
        fresh_texts = []
        added = 0
        for it in items:
            aid = it.get("aweme_id")
            if not aid:
                continue
            source_key = f"aweme:{aid}"
            if aid in sess_seen:
                continue
            if kb_root and kb.check_duplicate(kb_root, source_key):
                sess_seen.add(aid)
                continue
            fresh_texts.append(it.get("share_url") or source_key)
            sess_seen.add(aid)
            added += 1
        self._fav_session["seen"] = list(sess_seen)
        douyin.save_favorite_session(self._fav_session)
        if fresh_texts:
            self._auto_pending.extend(fresh_texts)
            self.log(f"【收藏拉取】识别到 {added} 条新收藏，加入自动处理队列。")
            self._drain_auto_queue()
        else:
            self.log("【收藏拉取】没有新的收藏（均已入库或已处理过）。")

    def _favorite_poll(self):
        self._fav_after_id = None
        if not self.cfg.get("favorite_poll_enabled", False):
            return
        try:
            if self.worker is not None and self.worker.is_alive():
                return
            if not douyin.is_logged_in(self._fav_session):
                return
            self._run_fav_task("poll")
        finally:
            if self.cfg.get("favorite_poll_enabled", False):
                self._schedule_fav_poll()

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
                    self._on_done(item[1], item[2] if len(item) > 2 else False)
                elif kind == "error":
                    auto = item[2] if len(item) > 2 else False
                    self.btn_start.configure(state="normal")
                    self.btn_stop.configure(state="disabled")
                    if auto:
                        self.status_var.set("自动解析任务出错")
                        self.log("【自动解析·错误】" + item[1])
                        self._drain_auto_queue()
                    else:
                        self.status_var.set("任务出错")
                        self.log("【错误】" + item[1])
                        messagebox.showerror("任务执行出错", item[1])
                elif kind == "fav_collections":
                    colls = item[2]
                    self._fav_collections = colls or []
                    self._refresh_collection_options()
                    if self._fav_collections:
                        self.log(f"【收藏夹】获取到 {len(self._fav_collections)} 个收藏夹，可在下拉中选择。")
                    else:
                        self.log("【收藏夹】未获取到列表：浏览器路线暂不支持，可改用 Cookie 来源后刷新。")
                elif kind == "fav_items":
                    action, items = item[1], item[2]
                    if not douyin.is_logged_in(self._fav_session):
                        self._fav_session["source"] = self.cfg.get("favorite_source", "browser")
                        self._fav_session["login_time"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
                        douyin.save_favorite_session(self._fav_session)
                    self._refresh_fav_status()
                    self._enqueue_favorite_items(items)
                elif kind == "fav_error":
                    action, msg = item[1], item[2]
                    self.log("【收藏拉取·错误】" + msg)
                    self._refresh_fav_status()
                    if action != "poll":
                        messagebox.showwarning("收藏拉取失败", msg)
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

    def _on_done(self, results, auto: bool = False):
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

        if auto:
            # 自动触发：只写日志、更新预览，不弹窗打扰；继续处理排队链接
            self.log("【自动解析】本轮结束，继续监听剪贴板。")
            self._drain_auto_queue()
            return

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
        make_label(bbody, "搜索", size=10, bold=True).pack(side="left")
        self.search_var = tk.StringVar()
        e = make_entry(bbody, self.search_var, width=34)
        e.pack(side="left", padx=(8, 8))
        e.bind("<Return>", lambda ev: self.refresh_kb_list(search=True))
        self.kb_cat_var = tk.StringVar(value="全部")
        ttk.Combobox(bbody, textvariable=self.kb_cat_var, values=["全部"] + CATEGORIES,
                     state="readonly", width=13).pack(side="left", padx=(0, 8))
        make_btn(bbody, "检索匹配", lambda: self.refresh_kb_list(search=True), primary=True).pack(side="left")
        make_btn(bbody, "显示全部", self._show_all_kb, variant="outline").pack(side="left", padx=8)
        self.kb_count_lbl = tk.Label(bbody, text="共 0 篇", font=_font(10, True), fg=BLUE_TEXT,
                                     bg=INSET_BASE, padx=10, pady=4)
        self.kb_count_lbl.pack(side="right")

        mid = tk.Frame(t, bg=BG)
        mid.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        lb, lbody = make_card(mid, "技能列表")
        lb.pack(side="left", fill="both", expand=False)
        lb.configure(width=480)
        lb.pack_propagate(False)

        cols = ("title", "category", "score")
        self.tree = ttk.Treeview(lbody, columns=cols, show="headings", selectmode="browse")
        self.tree.heading("title", text="技能标题", anchor="w")
        self.tree.heading("category", text="分类", anchor="w")
        self.tree.heading("score", text="评分", anchor="center")
        self.tree.column("title", width=250, anchor="w")
        self.tree.column("category", width=105, anchor="w")
        self.tree.column("score", width=56, anchor="center", stretch=False)
        vsb = ttk.Scrollbar(lbody, orient="vertical", command=self.tree.yview,
                            style="Slim.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<Double-1>", lambda e: self._open_selected_kb())
        self.tree.tag_configure("odd", background=_lerp_color(BG, NEU_LIGHT, .10))

        rb, rbody = make_card(mid, "技能文档内容")
        rb.pack(side="left", fill="both", expand=True, padx=(10, 0))
        bottom_row = tk.Frame(rbody, bg=CARD)
        bottom_row.pack(side="bottom", fill="x", pady=(10, 0))
        make_btn(bottom_row, "打开文档", self._open_selected_kb, primary=True,
                 size=10, padx=10, pady=8).pack(side="left")
        make_btn(bottom_row, "所在目录", self._open_selected_kb_dir,
                 size=10, padx=10, pady=8).pack(side="left", padx=5)
        make_btn(bottom_row, "删除", self._delete_selected_kb, danger=True,
                 size=10, padx=10, pady=8).pack(side="left", padx=(0, 5))
        make_btn(bottom_row, "根目录", lambda: open_in_explorer(self.cfg["kb_root"]),
                 variant="outline", size=10, padx=10, pady=8).pack(side="left")
        self.kb_detail = TextBox(rbody, height=8, font=_font(10), wrap="word",
                                 scrollbar="vertical", text_padx=14, text_pady=12)
        self.kb_detail.pack(fill="both", expand=True)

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
            tags = ("odd",) if idx % 2 else ()
            self.tree.insert("", "end", iid=iid, values=(it["title"], it["category"], f"{it['value_score']}/10"), tags=tags)
        self.kb_count_lbl.configure(text=f"共 {len(items)} 篇")
        self._refresh_stats()
        if items:
            first = list(self.kb_map.keys())[0]
            self.tree.selection_set(first)
            self._show_kb_record(self.kb_map[first])
        else:
            self._set_kb_detail("（暂无技能文档）\n\n去「一键生成」页粘贴抖音分享链接，提炼出的技能文档会出现在这里。\n也可以直接把已有的 .md 技能文档放进知识库目录下的 skills 文件夹中。")

    def _set_kb_detail(self, text):
        self.kb_detail.configure(state="normal")
        self.kb_detail.delete("1.0", "end")
        render_markdown(self.kb_detail.text, text)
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

        top, tb = make_card(parent, "本地检索与 MCP 服务状态")
        top.pack(fill="x", padx=(16, 16), pady=(10, 10))
        self.svc_status_lbl = make_label(tb, "未启动", size=11, bold=True, color=MUTED)
        self.svc_status_lbl.pack(anchor="w", pady=(0, 10))
        srow = tk.Frame(tb, bg=CARD)
        srow.pack(fill="x")
        make_btn(srow, "启动本地服务", self.start_local_service, primary=True).pack(side="left")
        make_btn(srow, "停止本地服务", self.stop_local_service, danger=True).pack(side="left", padx=8)
        make_btn(srow, "刷新接入配置", self._refresh_integration_texts).pack(side="left", padx=(0, 8))
        make_btn(srow, "打开知识库接入说明.md", self._open_guide_md, variant="outline").pack(side="left")
        make_label(
            tb, "安全说明：本地服务只监听 127.0.0.1（仅你这台电脑上的 AI 能访问），外部网络无法连入；已拦截非本机网页来源请求。",
            size=10, color=MUTED, wraplength=900,
        ).pack(anchor="w", pady=(12, 0))

        self.int_blocks = []
        specs = [
            ("① MCP · HTTP 模式（软件保持打开时推荐）", "适合 Claude Code、Cursor、Cherry Studio、Cline 等支持 HTTP / Streamable HTTP MCP 的客户端。"),
            ("② MCP · stdio 模式（软件不打开也能用）", "只需本机有 Python 3，AI 客户端会在需要时自动运行检索脚本，不依赖本软件是否正在运行。"),
            ("③ 通用规则提示词 + 本地命令 / HTTP API（适合任何 AI）", "把规则粘贴到任意 AI 的「自定义指令 / 系统提示词 / 项目 AGENTS.md」里即可。任何会运行终端命令的 AI 都能直接查知识库。"),
        ]
        for title, desc in specs:
            card, body = make_card(parent, title)
            card.pack(fill="x", padx=(16, 16), pady=8)
            make_label(body, desc, size=10, color=MUTED, wraplength=920).pack(anchor="w", pady=(0, 10))
            txt = TextBox(body, height=10, font=(MONO, 9), wrap="none", dark=True,
                          scrollbar="both", text_padx=14, text_pady=12)
            txt.pack(fill="x")
            txt.configure(state="disabled")
            row = tk.Frame(body, bg=CARD)
            row.pack(fill="x", pady=(10, 0))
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
            self.nav_status.set_service(True, int(self.svc.port))
        else:
            self.svc_status_lbl.configure(text="● 未启动（选择 stdio 模式仍可离线使用知识库，或点击「启动本地服务」开启 HTTP/MCP）", fg=MUTED)
            self.nav_status.set_service(False, int(self.cfg.get("mcp_port") or port))

    def start_local_service(self, silent=False):
        try:
            port = self.svc.start(int(self.cfg.get("mcp_port") or 8765))
            kb.write_support_files(self.cfg["kb_root"], port)
            self._refresh_integration_texts()
            self._refresh_stats()
            if not silent:
                messagebox.showinfo("本地服务已启动", f"本地检索与 MCP 服务已启动：\nhttp://127.0.0.1:{port}/mcp")
        except Exception as e:
            if not silent:
                messagebox.showerror("启动失败", str(e))

    def stop_local_service(self):
        self.svc.stop()
        self._refresh_integration_texts()
        self._refresh_stats()

    # ---------------- 设置页 ----------------
    def _build_tab_set(self):
        sa = ScrollArea(self.tab_set, BG)
        parent = sa.inner

        row_cards = tk.Frame(parent, bg=BG)
        row_cards.pack(fill="x", padx=(6, 16), pady=(10, 10))
        row_cards.columnconfigure(0, weight=1, uniform="setcol")
        row_cards.columnconfigure(1, weight=1, uniform="setcol")

        # 左：LLM
        card_l, b_l = make_card(row_cards, "大模型 API（用于提炼技能文档，必填）")
        card_l.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        make_label(b_l, "服务商预设", size=10, color=TEXT_SOFT).pack(anchor="w")
        self.llm_provider_var = tk.StringVar(value=self.cfg.get("llm_provider") if self.cfg.get("llm_provider") in LLM_PRESETS else "自定义（OpenAI 兼容接口）")
        cb = ttk.Combobox(b_l, textvariable=self.llm_provider_var, values=list(LLM_PRESETS.keys()), state="readonly")
        cb.pack(fill="x", pady=(4, 12))
        cb.bind("<<ComboboxSelected>>", self._on_llm_preset)

        make_label(b_l, "API Key（保密存储在本机配置文件中）", size=10, color=TEXT_SOFT).pack(anchor="w")
        self.llm_key_var = tk.StringVar(value=self.cfg.get("llm_api_key") or "")
        self.llm_key_entry = make_entry(b_l, self.llm_key_var, show="*")
        self.llm_key_entry.pack(fill="x", pady=(4, 6))
        kr = tk.Frame(b_l, bg=CARD)
        kr.pack(fill="x", pady=(0, 12))
        make_btn(kr, "显示/隐藏 Key", self._toggle_llm_key).pack(side="left")
        make_btn(kr, "从环境变量导入", self._import_llm_env_key, variant="outline").pack(side="left", padx=8)

        make_label(b_l, "Base URL（OpenAI 兼容接口地址）", size=10, color=TEXT_SOFT).pack(anchor="w")
        self.llm_base_var = tk.StringVar(value=self.cfg.get("llm_base_url") or "")
        make_entry(b_l, self.llm_base_var).pack(fill="x", pady=(4, 12))

        make_label(b_l, "模型名称 Model（火山方舟可填模型 ID 或 ep-xxx 接入点）", size=10, color=TEXT_SOFT).pack(anchor="w")
        self.llm_model_var = tk.StringVar(value=self.cfg.get("llm_model") or "")
        make_entry(b_l, self.llm_model_var).pack(fill="x", pady=(4, 12))

        tr = tk.Frame(b_l, bg=CARD)
        tr.pack(fill="x", pady=(2, 0))
        self.btn_test_llm = make_btn(tr, "测试 LLM 连接", self.test_llm_conn, primary=True)
        self.btn_test_llm.pack(side="left")
        self.llm_test_lbl = make_label(b_l, "未测试", size=10, color=MUTED)
        self.llm_test_lbl.pack(anchor="w", pady=(8, 0))
        self.llm_test_lbl.configure(wraplength=430, justify="left")

        tip_cv = tk.Canvas(b_l, bg=CARD, highlightthickness=0, bd=0, height=86)
        tip_cv.pack(fill="x", pady=(18, 0))
        tip_text = "提示：API Key 只保存在本机配置文件中；提炼时文本会发送给你填写的大模型服务商，软件不会上传到其他位置。"

        def draw_tip(_e=None):
            tip_cv.delete("all")
            tw, th = tip_cv.winfo_width(), tip_cv.winfo_height()
            if tw < 8:
                return
            draw_round_rect(tip_cv, 1, 1, tw - 2, th - 2, 10,
                            fill=INSET_BASE, outline=BORDER, width=1)
            tip_cv.create_text(16, 14, anchor="nw", width=tw - 32, text=tip_text,
                               fill=TEXT_SOFT, font=_font(10))

        tip_cv.bind("<Configure>", draw_tip)

        # 右：ASR
        card_r, b_r = make_card(row_cards, "语音转文字（把视频口播变成文字）")
        card_r.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        make_label(b_r, "转写方式", size=10, color=TEXT_SOFT).pack(anchor="w")
        mode_lbl = ASR_MODE_LABELS.get(self.cfg.get("asr_mode", "local"), ASR_MODE_LABELS["local"])
        self.asr_mode_var = tk.StringVar(value=mode_lbl)
        cbm = ttk.Combobox(b_r, textvariable=self.asr_mode_var, values=list(LABEL_TO_ASR_MODE.keys()), state="readonly")
        cbm.pack(fill="x", pady=(4, 12))
        cbm.bind("<<ComboboxSelected>>", lambda e: self._toggle_asr_fields())

        make_label(b_r, "本地离线模型（内置引擎，首次从 ModelScope 高速下载）", size=10, color=TEXT_SOFT).pack(anchor="w")
        cur_ml = "ggml-small.bin"
        for lbl, val in LOCAL_MODELS.items():
            if val == self.cfg.get("local_model"):
                cur_ml = lbl
                break
        self.local_model_lbl_var = tk.StringVar(value=cur_ml)
        cbl = ttk.Combobox(b_r, textvariable=self.local_model_lbl_var, values=list(LOCAL_MODELS.keys()), state="readonly")
        cbl.pack(fill="x", pady=(4, 6))
        cbl.bind("<<ComboboxSelected>>", lambda e: self._refresh_model_status())

        mr = tk.Frame(b_r, bg=CARD)
        mr.pack(fill="x", pady=(0, 10))
        self.btn_dl_model = make_btn(mr, "预下载/更新本地模型", self.download_local_model)
        self.btn_dl_model.pack(side="left")
        self.model_status_lbl = make_label(mr, "", size=10, color=MUTED, wraplength=180)
        self.model_status_lbl.pack(side="left", padx=8, fill="x", expand=True)
        self._refresh_model_status()

        # 云端 ASR 配置区
        tk.Frame(b_r, bg=BORDER_SOFT, height=1, bd=0).pack(fill="x", pady=(4, 12))
        self.cloud_asr_frame = tk.Frame(b_r, bg=CARD)
        self.cloud_asr_frame.pack(fill="x", pady=(0, 0))
        make_label(self.cloud_asr_frame, "云端转写接口（选择「云端转写」时使用）", size=10, bold=True,
                   color=TEXT_SOFT).pack(anchor="w", pady=(0, 6))
        make_label(self.cloud_asr_frame, "云端转写接口预设", size=10, color=TEXT_SOFT).pack(anchor="w")
        self.asr_preset_var = tk.StringVar(value="硅基流动 SenseVoiceSmall（中文推荐）")
        for lbl, info in ASR_PRESETS.items():
            if info["base_url"] and info["base_url"] == (self.cfg.get("asr_base_url") or "").rstrip("/"):
                self.asr_preset_var.set(lbl)
                break
        cb_asr = ttk.Combobox(self.cloud_asr_frame, textvariable=self.asr_preset_var, values=list(ASR_PRESETS.keys()), state="readonly")
        cb_asr.pack(fill="x", pady=(4, 10))
        cb_asr.bind("<<ComboboxSelected>>", self._on_asr_preset)

        make_label(self.cloud_asr_frame, "云端 Base URL / 模型名", size=10, color=TEXT_SOFT).pack(anchor="w")
        self.asr_base_var = tk.StringVar(value=self.cfg.get("asr_base_url") or "")
        make_entry(self.cloud_asr_frame, self.asr_base_var).pack(fill="x", pady=(4, 6))
        self.asr_model_var = tk.StringVar(value=self.cfg.get("asr_model") or "")
        make_entry(self.cloud_asr_frame, self.asr_model_var).pack(fill="x", pady=(0, 10))

        self.asr_use_llm_var = tk.BooleanVar(value=bool(self.cfg.get("asr_use_llm_key")))
        self.asr_key_var = tk.StringVar(value=self.cfg.get("asr_api_key") or "")
        make_label(self.cloud_asr_frame, "云端转写 API Key（可与上方 LLM 共用）", size=10, color=TEXT_SOFT).pack(anchor="w")
        self.asr_key_entry = make_entry(self.cloud_asr_frame, self.asr_key_var, show="*")
        self.asr_key_entry.pack(fill="x", pady=(4, 8))
        CheckBox(self.cloud_asr_frame, "与上方大模型共用 API Key", self.asr_use_llm_var,
                 command=self._toggle_asr_fields, bg=CARD).pack(anchor="w")

        ar = tk.Frame(self.cloud_asr_frame, bg=CARD)
        ar.pack(fill="x", pady=(10, 0))
        self.btn_test_asr = make_btn(ar, "测试云端转写接口", self.test_asr_conn)
        self.btn_test_asr.pack(side="left")
        self.asr_test_lbl = make_label(self.cloud_asr_frame, "", size=10, color=MUTED)
        self.asr_test_lbl.pack(anchor="w", pady=(6, 0))
        self.asr_test_lbl.configure(wraplength=430, justify="left")

        # 自动解析（剪贴板监听）
        card_a, b_a = make_card(parent, "自动解析（收藏后自动提炼）")
        card_a.pack(fill="x", padx=(6, 16), pady=(10, 10))
        self.auto_parse_var = tk.BooleanVar(value=bool(self.cfg.get("auto_parse_enabled", False)))
        CheckBox(b_a, "开启后监听剪贴板，复制抖音分享链接即自动提炼入库", self.auto_parse_var,
                 command=self._on_auto_parse_toggle, bg=CARD).pack(anchor="w")
        make_label(b_a, "用法：在抖音收藏视频后点「分享 → 复制链接」，软件后台自动识别、转写并提炼；已入库内容自动去重跳过，无需回桌面手动粘贴。",
                   size=10, color=TEXT_SOFT).pack(anchor="w", pady=(8, 0))
        make_label(b_a, "说明：剪贴板监听不保存登录凭证；需要免手动复制时，可使用下方「收藏夹自动拉取」。",
                   size=10, color=MUTED).pack(anchor="w", pady=(6, 0))

        # 收藏夹登录态自动拉取
        card_f, b_f = make_card(parent, "收藏夹自动拉取（登录后自动提炼新收藏）")
        card_f.pack(fill="x", padx=(6, 16), pady=(10, 10))
        fav_src = self.cfg.get("favorite_source", "browser")
        if fav_src not in FAV_SOURCE_LABELS:
            fav_src = "browser"

        self.fav_status_lbl = make_label(b_f, "未登录", size=10, color=MUTED)
        self.fav_status_lbl.pack(anchor="w", pady=(0, 8))

        make_label(b_f, "拉取来源", size=10, color=TEXT_SOFT).pack(anchor="w")
        self.fav_source_var = tk.StringVar(value=FAV_SOURCE_LABELS[fav_src])
        cb_fav = ttk.Combobox(b_f, textvariable=self.fav_source_var, values=list(FAV_SOURCE_LABELS.values()), state="readonly")
        cb_fav.pack(fill="x", pady=(4, 10))
        cb_fav.bind("<<ComboboxSelected>>", lambda e: self._toggle_fav_fields())

        self.fav_cookie_frame = tk.Frame(b_f, bg=CARD)
        make_label(self.fav_cookie_frame, "网页版 Cookie（F12 → 网络 → 任一请求 → 复制 Cookie 请求头，仅存本机）",
                   size=10, color=TEXT_SOFT).pack(anchor="w")
        self.fav_cookie_var = tk.StringVar(value=self.cfg.get("douyin_cookie") or self._fav_session.get("cookie") or "")
        self.fav_cookie_entry = make_entry(self.fav_cookie_frame, self.fav_cookie_var, show="*")
        self.fav_cookie_entry.pack(fill="x", pady=(4, 10))

        make_label(b_f, "目标收藏夹（不选则解析全部收藏；只解析被收进该夹的作品）",
                   size=10, color=TEXT_SOFT).pack(anchor="w")
        coll_row = tk.Frame(b_f, bg=CARD)
        coll_row.pack(fill="x", pady=(4, 10))
        self._all_collection_label = "全部收藏（不指定）"
        init_coll_name = self.cfg.get("favorite_collection_name") or self._all_collection_label
        self.fav_collection_var = tk.StringVar(value=init_coll_name)
        self.cb_fav_collection = ttk.Combobox(coll_row, textvariable=self.fav_collection_var, state="readonly")
        self.cb_fav_collection.pack(side="left", fill="x", expand=True)
        self.btn_fav_refresh_coll = make_btn(coll_row, "刷新列表", self._on_fav_refresh_collections, variant="outline")
        self.btn_fav_refresh_coll.pack(side="left", padx=8)
        self.cb_fav_collection.bind("<<ComboboxSelected>>", lambda e: self._on_fav_collection_change())
        self._refresh_collection_options()

        btn_row = tk.Frame(b_f, bg=CARD)
        btn_row.pack(fill="x", pady=(6, 0))
        self.btn_fav_login = make_btn(btn_row, "打开浏览器扫码", self._on_fav_login)
        self.btn_fav_login.pack(side="left")
        self.btn_fav_pull = make_btn(btn_row, "拉取一次", self._on_fav_pull_once, variant="outline")
        self.btn_fav_pull.pack(side="left", padx=8)
        self.btn_fav_logout = make_btn(btn_row, "退出登录", self._on_fav_logout, danger=True)
        self.btn_fav_logout.pack(side="left")

        self.fav_poll_var = tk.BooleanVar(value=bool(self.cfg.get("favorite_poll_enabled", False)))
        CheckBox(b_f, "开启后后台定时拉取新收藏，自动去重并提炼入库", self.fav_poll_var,
                 command=self._on_fav_poll_toggle, bg=CARD).pack(anchor="w", pady=(10, 0))
        make_label(b_f, "说明：浏览器路线调用本机 Chrome 并保存独立会话；Cookie 路线受接口签名/风控影响，可能被拦截。登录凭证仅保存在本机。",
                   size=10, color=MUTED).pack(anchor="w", pady=(6, 0))

        self._toggle_fav_fields()
        self._refresh_fav_status()

        # 底部：目录与端口
        card_b, b_b = make_card(parent, "知识库目录与本地服务")
        card_b.pack(fill="x", padx=(6, 16), pady=(10, 16))
        make_label(b_b, "知识库根目录（技能文档保存在其下的 skills 子文件夹，原始转写存于 raw 子文件夹）", size=10, color=TEXT_SOFT).pack(anchor="w")
        kr_row = tk.Frame(b_b, bg=CARD)
        kr_row.pack(fill="x", pady=(6, 12))
        self.kb_root_var = tk.StringVar(value=self.cfg.get("kb_root") or "")
        make_entry(kr_row, self.kb_root_var).pack(side="left", fill="x", expand=True)
        make_btn(kr_row, "浏览选择", self.browse_kb_root).pack(side="left", padx=8)
        make_btn(kr_row, "打开目录", lambda: open_in_explorer(self.kb_root_var.get()), variant="outline").pack(side="left")

        p_row = tk.Frame(b_b, bg=CARD)
        p_row.pack(fill="x", pady=(0, 12))
        make_label(p_row, "本地检索服务端口", size=10, color=TEXT_SOFT).pack(side="left")
        self.port_var = tk.StringVar(value=str(self.cfg.get("mcp_port") or 8765))
        make_entry(p_row, self.port_var, width=8).pack(side="left", padx=(8, 16))
        self.auto_start_var = tk.BooleanVar(value=bool(self.cfg.get("auto_start_server", True)))
        CheckBox(p_row, "打开软件时自动启动本地检索与 MCP 服务", self.auto_start_var).pack(side="left")

        tk.Frame(b_b, bg=BORDER_SOFT, height=1, bd=0).pack(fill="x", pady=(0, 12))

        s_row = tk.Frame(b_b, bg=CARD)
        s_row.pack(fill="x")
        make_btn(s_row, "保存全部设置", self.save_settings, primary=True, padx=22, pady=9, size=10).pack(side="left")
        make_btn(s_row, "打开软件配置目录", lambda: open_in_explorer(get_app_dir()), variant="outline").pack(side="left", padx=10)
        make_label(s_row, f"配置文件位置：{config_path()}", size=10, color=MUTED).pack(side="left", padx=10)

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
        self.model_status_lbl.configure(text="准备下载模型…", fg=BLUE_TEXT)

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
        self.llm_test_lbl.configure(text="正在请求大模型接口…", fg=BLUE_TEXT)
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
        self.asr_test_lbl.configure(text="正在测试云端转写接口…", fg=BLUE_TEXT)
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
        self.cfg["auto_parse_enabled"] = bool(getattr(self, "auto_parse_var", None) and self.auto_parse_var.get())
        self.cfg["auto_parse_silent"] = True
        self.cfg["filter_ads"] = bool(self.filter_ads_var.get())
        self.cfg["category_hint"] = self.category_var.get()
        self.cfg["favorite_poll_enabled"] = bool(getattr(self, "fav_poll_var", None) and self.fav_poll_var.get())
        if getattr(self, "fav_source_var", None) is not None:
            self.cfg["favorite_source"] = LABEL_TO_FAV_SOURCE.get(self.fav_source_var.get(), "browser")
        if getattr(self, "fav_cookie_var", None) is not None:
            self.cfg["douyin_cookie"] = self.fav_cookie_var.get().strip()
        if getattr(self, "fav_collection_var", None) is not None:
            self._on_fav_collection_change()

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
        self._sync_nav()

    def on_close(self):
        try:
            self._stop_auto_watch()
        except Exception:
            pass
        try:
            self._stop_fav_poll()
        except Exception:
            pass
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
