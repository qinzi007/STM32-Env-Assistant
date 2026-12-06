"""自绘复选框：圆角方框 + 对勾，规避 Windows 上经典 tk 缺边框、ttk 显示 ✗ 的问题。"""
from __future__ import annotations

import tkinter as tk
from typing import Any

from app.ui import theme
from app.ui.roundcard import draw_round_rect, scale_factor


class FlatCheck(tk.Frame):
    """外观统一的复选框：未选圆角空框、选中实心蓝底 + 白色对勾，点击整行可切换。"""

    def __init__(self, master: tk.Misc, text: str, variable: tk.BooleanVar,
                 font: tuple[str, int] | str | None = None,
                 wraplength: int | None = None, bg: str = theme.CARD,
                 command=None) -> None:
        super().__init__(master, bg=bg)
        self.var = variable
        self._command = command
        self._enabled = True
        self._bg = bg
        f = font or ("Microsoft YaHei UI", 9)

        size = int(round(18 * scale_factor(master)))
        self._size = size
        self.box = tk.Canvas(self, width=size, height=size, bg=bg,
                             highlightthickness=0, bd=0, cursor="hand2")
        self.box.pack(side="left", padx=(0, 2))
        self.label = tk.Label(self, text=text, font=f, bg=bg, fg=theme.TEXT,
                              anchor="w", justify="left")
        self.label.pack(side="left", fill="x", expand=True)
        if wraplength:
            self.label.configure(wraplength=wraplength)

        for widget in (self, self.box, self.label):
            widget.bind("<Button-1>", self._toggle)
        self.var.trace_add("write", self._sync)
        self._sync()

    def _toggle(self, _event: tk.Event | None = None) -> None:
        if not self._enabled:
            return
        self.var.set(not self.var.get())
        if self._command is not None:
            self._command()

    def set_enabled(self, enabled: bool) -> None:
        """硬件流控等场景下需要临时禁用手动控制线。"""
        self._enabled = bool(enabled)
        self._sync()

    def _sync(self, *_args: Any) -> None:
        on = bool(self.var.get())
        s = self._size
        pad = max(1, s // 9)
        self.box.delete("all")
        if not self._enabled:
            draw_round_rect(self.box, pad, pad, s - pad, s - pad, s * 0.28,
                            self._bg if on else self._bg,
                            theme.BORDER if not on else "#d8dde6", 1)
            self.label.configure(fg="#c3c9d4")
            return

        if on:
            draw_round_rect(self.box, pad, pad, s - pad, s - pad, s * 0.28,
                            theme.ACCENT, theme.ACCENT, 1)
            w = max(2, int(round(s / 9)))
            self.box.create_line(s * 0.28, s * 0.52, s * 0.44, s * 0.68,
                                 fill="#ffffff", width=w, capstyle="round")
            self.box.create_line(s * 0.44, s * 0.68, s * 0.73, s * 0.34,
                                 fill="#ffffff", width=w, capstyle="round")
            self.label.configure(fg=theme.TEXT)
        else:
            draw_round_rect(self.box, pad, pad, s - pad, s - pad, s * 0.28,
                            self._bg, "#c3cad6", 1)
            self.label.configure(fg=theme.MUTED)
