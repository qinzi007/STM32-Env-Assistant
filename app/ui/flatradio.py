"""自绘单选：与 FlatCheck 同一套视觉（圆环 + 实心圆点），避免混用系统经典单选按钮。"""
from __future__ import annotations

import tkinter as tk
from typing import Any

from app.ui import theme
from app.ui.roundcard import scale_factor


class FlatRadio(tk.Frame):
    """蓝白配色单选：空心浅蓝圆环 / 蓝色圆环 + 蓝色实心圆点，点击整行选中。"""

    def __init__(self, master: tk.Misc, text: str, variable: tk.Variable, value: Any,
                 font: tuple[str, int] | str | None = None, width: int | None = None,
                 bg: str = theme.CARD, command=None) -> None:
        super().__init__(master, bg=bg)
        self.var = variable
        self.value = value
        self._command = command
        self._bg = bg
        f = font or ("Microsoft YaHei UI", 10)

        size = int(round(16 * scale_factor(master)))
        self._size = size
        self.dot = tk.Canvas(self, width=size, height=size, bg=bg,
                             highlightthickness=0, bd=0, cursor="hand2")
        self.dot.pack(side="left", padx=(0, 3))
        self.label = tk.Label(self, text=text, font=f, bg=bg, fg=theme.TEXT,
                              anchor="w", justify="left")
        if width:
            self.label.configure(width=width)
        self.label.pack(side="left", fill="x", expand=True)

        for widget in (self, self.dot, self.label):
            widget.bind("<Button-1>", self._select)
        self.dot.bind("<Enter>", lambda _e: self._hover(True))
        self.dot.bind("<Leave>", lambda _e: self._hover(False))
        self._hovering = False
        self.var.trace_add("write", self._sync)
        self._sync()

    def _hover(self, on: bool) -> None:
        self._hovering = bool(on)
        self._sync()

    def _select(self, _event: tk.Event | None = None) -> None:
        if self.var.get() != self.value:
            self.var.set(self.value)
        if self._command is not None:
            self._command()

    def _sync(self, *_args: Any) -> None:
        on = self.var.get() == self.value
        s = self._size
        pad = max(1, int(round(s * 0.10)))
        ring = max(1, int(round(s * 0.088)))
        self.dot.delete("all")
        if on:
            self.dot.create_oval(pad, pad, s - pad, s - pad, outline=theme.ACCENT,
                                 width=ring, fill=self._bg)
            inner = s * 0.30
            self.dot.create_oval(inner, inner, s - inner, s - inner,
                                 fill=theme.ACCENT, outline="")
        else:
            edge = "#9fb3d1" if self._hovering else "#c3cad6"
            self.dot.create_oval(pad, pad, s - pad, s - pad, outline=edge,
                                 width=ring, fill=self._bg)
        self.label.configure(fg=theme.TEXT)
