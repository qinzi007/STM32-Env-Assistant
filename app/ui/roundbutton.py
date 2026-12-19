"""圆角按钮：Canvas 自绘，胶囊形，支持 ttk.Button 的常用接口。

ttk 在 clam 主题下画不出圆角，所以这里自己画。接口保持一致：
`text` / `textvariable` / `style` / `command` / `state` / `width`，
以及 `configure(...)`、`cget("text")`、`pack` / `grid` / `grid_remove`。
"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont

from app.ui import theme
from app.ui.roundcard import draw_round_rect, scale_factor

# 蓝白配色：浅蓝底次按钮 + 蓝色实心主按钮；统一圆角矩形（radius 为 1x 设计稿圆角）
# fill / hover / press / fg / border / disabled fill / disabled fg
STYLES: dict[str, dict] = {
    "Primary.TButton": dict(
        fill=theme.ACCENT, hover=theme.ACCENT_DARK, press="#1a44c0",
        fg="#ffffff", border="", off_fill="#b9c6e4", off_fg="#f4f6fb",
        padx=18, pady=7, size=10, bold=True, radius=9),
    "Secondary.TButton": dict(
        fill="#eef2f8", hover="#e3e9f4", press="#d7e0f0",
        fg="#33415c", border="#dfe6f1", off_fill="#f6f7fa", off_fg="#a5adba",
        padx=14, pady=6, size=10, bold=False, radius=9),
    "Mini.TButton": dict(
        fill="#eef2f8", hover="#e3e9f4", press="#d7e0f0",
        fg="#33415c", border="#dfe6f1", off_fill="#f6f7fa", off_fg="#a5adba",
        padx=10, pady=3, size=9, bold=False, radius=7),
    "Tiny.TButton": dict(
        fill="#eef2f8", hover="#e3e9f4", press="#d7e0f0",
        fg="#33415c", border="#dfe6f1", off_fill="#f6f7fa", off_fg="#a5adba",
        padx=6, pady=2, size=9, bold=False, radius=6),
    "Danger.TButton": dict(
        fill="#fff1f2", hover="#ffe4e6", press="#fecdd3",
        fg=theme.RED, border="#fecdd3", off_fill="#fdf5f6", off_fg="#e3a5ab",
        padx=14, pady=6, size=10, bold=False, radius=9),
    "DangerSolid.TButton": dict(
        fill=theme.RED, hover="#b91c1c", press="#991b1b",
        fg="#ffffff", border="", off_fill="#f0b4b4", off_fg="#fff5f5",
        padx=18, pady=6, size=10, bold=True, radius=9),
    "Wx.TButton": dict(
        fill=theme.ACCENT, hover=theme.ACCENT_DARK, press="#1e40af",
        fg="#ffffff", border="", off_fill="#b9c6e4", off_fg="#f4f6fb",
        padx=20, pady=6, size=10, bold=True, radius=9),
}

_FAMILY_CACHE: dict[int, str] = {}


def _family(master: tk.Misc) -> str:
    key = id(master)
    if key not in _FAMILY_CACHE:
        _FAMILY_CACHE[key] = theme.pick_family(master)
    return _FAMILY_CACHE[key]


class RoundButton(tk.Canvas):
    def __init__(self, master: tk.Misc, text: str = "", style: str = "Secondary.TButton",
                 command=None, width: int | None = None, textvariable=None,
                 state: str = "normal", bg: str | None = None, **kwargs) -> None:
        self._bg = bg or _bg_of(master)
        super().__init__(master, bg=self._bg, highlightthickness=0, bd=0,
                         width=1, height=1, **kwargs)
        self._k = scale_factor(master)
        self._style_name = style if style in STYLES else "Secondary.TButton"
        self._spec = STYLES[self._style_name]
        self._text = text
        self._textvariable = textvariable
        self._command = command
        self._state = state
        self._width_chars = width
        self._hover = False
        self._pressed = False
        self._font = self._make_font()

        if textvariable is not None:
            textvariable.trace_add("write", lambda *_: self._sync())
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._sync()

    # ------------------------------------------------------------ 外观

    def _make_font(self) -> tkfont.Font:
        spec = self._spec
        weight = "bold" if spec["bold"] else "normal"
        return tkfont.Font(root=self, family=_family(self), size=spec["size"],
                           weight=weight)

    def _label(self) -> str:
        if self._textvariable is not None:
            return str(self._textvariable.get())
        return self._text

    def _metrics(self) -> tuple[int, int]:
        pad_x = int(round(self._spec["padx"] * self._k))
        pad_y = int(round(self._spec["pady"] * self._k))
        linespace = self._font.metrics("linespace")
        text_w = self._font.measure(self._label())
        if self._width_chars:
            text_w = max(text_w, self._font.measure("0" * int(self._width_chars)))
        return text_w + 2 * pad_x, max(linespace + 2 * pad_y, int(round(28 * self._k)))

    def _colors(self) -> tuple[str, str, str]:
        spec = self._spec
        if self._state != "normal":
            return spec["off_fill"], spec["off_fg"], spec["border"] or spec["off_fill"]
        if self._pressed:
            return spec["press"], spec["fg"], spec["border"] or spec["press"]
        if self._hover:
            return spec["hover"], spec["fg"], spec["border"] or spec["hover"]
        return spec["fill"], spec["fg"], spec["border"] or spec["fill"]

    def _draw(self) -> None:
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 2 or h <= 2:
            return
        fill, fg, border = self._colors()
        self.delete("all")
        radius = min(self._spec.get("radius", 9) * self._k, h / 2)
        draw_round_rect(self, 0, 0, w - 1, h - 1, radius, fill, border, 1)
        self.create_text(w / 2, h / 2, text=self._label(), font=self._font,
                         fill=fg, anchor="center")

    def _sync(self) -> None:
        w, h = self._metrics()
        self.configure(width=w, height=h)
        self.configure(cursor="hand2" if self._state == "normal" else "arrow")
        self._draw()

    # ------------------------------------------------------------ 事件

    def _on_enter(self, _event: tk.Event | None = None) -> None:
        self._hover = True
        self._draw()

    def _on_leave(self, _event: tk.Event | None = None) -> None:
        self._hover = False
        self._pressed = False
        self._draw()

    def _on_press(self, _event: tk.Event | None = None) -> None:
        if self._state != "normal":
            return
        self._pressed = True
        self._draw()

    def _on_release(self, event: tk.Event | None = None) -> None:
        was = self._pressed
        self._pressed = False
        self._draw()
        if not was or self._state != "normal":
            return
        if event is not None:
            x, y = event.x, event.y
            if not (0 <= x <= self.winfo_width() and 0 <= y <= self.winfo_height()):
                return
        if self._command is not None:
            self._command()

    # ------------------------------------------------------------ 接口

    def configure(self, **kwargs) -> None:
        touched = False
        for key in ("text", "style", "command", "state", "textvariable"):
            if key not in kwargs:
                continue
            value = kwargs.pop(key)
            if key == "text":
                self._text = value
            elif key == "style":
                if value in STYLES and value != self._style_name:
                    self._style_name = value
                    self._spec = STYLES[value]
                    self._font = self._make_font()
            elif key == "command":
                self._command = value
            elif key == "state":
                self._state = value
            elif key == "textvariable":
                self._textvariable = value
                if value is not None:
                    value.trace_add("write", lambda *_: self._sync())
            touched = True
        if kwargs:
            super().configure(**kwargs)
        if touched:
            self._sync()

    config = configure

    def cget(self, key: str):
        if key == "text":
            return self._label()
        if key == "style":
            return self._style_name
        if key == "state":
            return self._state
        return super().cget(key)

    def invoke(self) -> None:
        if self._state == "normal" and self._command is not None:
            self._command()


def _bg_of(master: tk.Misc) -> str:
    try:
        return str(master.cget("bg"))
    except Exception:
        return theme.CARD
