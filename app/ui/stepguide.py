"""从零开始的步骤列表：三列两行的六格步骤，点哪格走哪。

只负责画格子与状态，不含窗口外壳——主界面右上角的按钮弹出 `GuideDialog`，
这个列表放在弹窗里；状态不靠用户手动打勾，由调用方传入「已完成」的 key 集合：
当前该做的一步标蓝，已完成标绿 ✓，其余保持灰。
"""
from __future__ import annotations

import math
import tkinter as tk
import tkinter.font as tkfont
from typing import Callable, Iterable

from app.ui import theme
from app.ui.roundcard import scale_factor

COLUMNS = 3


class StepList(tk.Frame):
    def __init__(self, master: tk.Misc, fonts: dict, steps: Iterable[dict],
                 on_jump: Callable[[dict], None], bg: str = theme.CARD) -> None:
        super().__init__(master, bg=bg)
        self._fonts = fonts
        self._steps = list(steps)
        self._on_jump = on_jump
        self._bg = bg
        self._rows: dict[str, dict] = {}
        self._done: set[str] = set()
        self._current = ""
        self._k = scale_factor(self)
        self._title_chars = self._measure_titles()

        for col in range(COLUMNS):
            self.columnconfigure(col, weight=1, uniform="step")
        for index, step in enumerate(self._steps, 1):
            self._add_cell(index, step)
        self.set_state(set())

    # ------------------------------------------------------------ 尺寸

    def _measure_titles(self) -> int:
        """标题按最长的一条折算字符宽度，保证同列各格说明文字左边缘对齐。"""
        try:
            font = tkfont.Font(root=self, family=self._fonts["family"], size=10)
            widest = max((font.measure(str(s.get("title", ""))) for s in self._steps),
                         default=60)
            unit = max(1, font.measure("0"))
        except Exception:
            return 8
        return max(4, math.ceil(widest / unit) + 1)

    def _badge_px(self) -> int:
        return int(round(20 * self._k))

    # ------------------------------------------------------------ 格

    def _add_cell(self, index: int, step: dict) -> None:
        key = str(step.get("key") or index)
        row, col = divmod(index - 1, COLUMNS)
        cell = tk.Frame(self, bg=self._bg, cursor="hand2")
        cell.grid(row=row, column=col, sticky="nsew",
                  padx=(0, 12) if col == 0 else (12, 0) if col == COLUMNS - 1 else (12, 12),
                  pady=(0, 6))

        line = tk.Frame(cell, bg=self._bg, cursor="hand2")
        line.pack(fill="x")
        badge = tk.Canvas(line, bg=self._bg, highlightthickness=0, bd=0,
                          width=self._badge_px(), height=self._badge_px(), cursor="hand2")
        badge.pack(side="left", padx=(0, 6))

        title = tk.Label(line, text=str(step.get("title", "")), bg=self._bg, fg=theme.TEXT,
                         font=(self._fonts["family"], 10), anchor="w",
                         width=self._title_chars, cursor="hand2")
        title.pack(side="left")

        tag = str(step.get("tag") or "")
        tag_label = tk.Label(line, text=(tag + " →") if tag else "", bg=self._bg,
                             fg=theme.ACCENT, font=self._fonts["small"], anchor="e",
                             cursor="hand2")
        tag_label.pack(side="right")

        desc = tk.Label(cell, text=str(step.get("desc", "")), bg=self._bg, fg=theme.MUTED,
                        font=self._fonts["small"], anchor="w", justify="left",
                        wraplength=300, cursor="hand2")
        desc.pack(fill="x", padx=(self._badge_px() + 6, 0))
        cell.bind("<Configure>", lambda event, d=desc, pad=self._badge_px() + 6:
                  d.configure(wraplength=max(140, event.width - pad)))

        for widget in (cell, line, badge, title, tag_label, desc):
            widget.bind("<Button-1>", lambda _e, s=step: self._click(s))
            widget.bind("<Enter>", lambda _e, k=key: self._hover(k, True))
            widget.bind("<Leave>", lambda _e, k=key: self._hover(k, False))

        self._rows[key] = {"cell": cell, "badge": badge, "title": title,
                           "desc": desc, "tag": tag_label, "num": index, "step": step}

    def _draw_badge(self, key: str) -> None:
        row = self._rows[key]
        canvas: tk.Canvas = row["badge"]
        canvas.delete("all")
        k = self._k
        side = 17 * k
        x0 = (20 * k - side) / 2
        y0 = (20 * k - side) / 2
        num = row["num"]
        if key in self._done:
            fill, outline, text, fg = "#e7f6ec", theme.GREEN, "✓", theme.GREEN
        elif key == self._current:
            fill, outline, text, fg = theme.ACCENT, "", str(num), "#ffffff"
        else:
            fill, outline, text, fg = "#eef2f8", "#dfe6f1", str(num), theme.MUTED
        canvas.create_oval(x0, y0, x0 + side, y0 + side, fill=fill, outline=outline,
                           width=1)
        canvas.create_text(x0 + side / 2, y0 + side / 2, text=text,
                           font=(self._fonts["family"], 8, "bold"), fill=fg)

    # ------------------------------------------------------------ 状态

    @property
    def steps(self) -> list[dict]:
        return self._steps

    @property
    def current(self) -> str:
        return self._current

    def set_state(self, done: Iterable[str], current: str | None = None) -> None:
        self._done = {str(key) for key in done}
        if current is None:
            current = next((str(s.get("key")) for s in self._steps
                            if str(s.get("key")) not in self._done), "")
        self._current = current
        for key, row in self._rows.items():
            self._draw_badge(key)
            row["title"].configure(fg=theme.ACCENT if key == self._current else theme.TEXT)

    # ------------------------------------------------------------ 交互

    def _hover(self, key: str, inside: bool) -> None:
        row = self._rows.get(key)
        if not row:
            return
        if inside:
            color = theme.ACCENT_DARK
        else:
            color = theme.ACCENT if key == self._current else theme.TEXT
        row["title"].configure(fg=color)

    def _click(self, step: dict) -> None:
        if callable(self._on_jump):
            self._on_jump(step)
