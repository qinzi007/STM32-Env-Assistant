"""圆角卡片容器：Canvas 画圆角底 + 内嵌 Frame 放内容。

tk 的 Frame 只能是直角矩形；想要圆角就得自己画。这里用 Canvas 画底，
把真正的容器 Frame 以 window item 的方式放进去，外部用法和 Frame 完全一致。
"""
from __future__ import annotations

import tkinter as tk

from app.ui import theme


def scale_factor(master: tk.Misc) -> float:
    """1x 设计稿 → 当前 DPI 的像素系数（150% 缩放时 tk scaling 约 1.5）。"""
    try:
        scaling = float(master.tk.call("tk", "scaling"))
    except Exception:
        scaling = 1.5
    return max(1.0, scaling / 1.5)


def draw_round_rect(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float,
                    radius: float, fill: str, outline: str = "", width: int = 1,
                    tags: tuple[str, ...] = ()) -> None:
    """画一个圆角矩形：先铺填充，再描边，避免拼接处出现缝。"""
    r = max(0, int(min(radius, (x2 - x1) // 2, (y2 - y1) // 2)))
    if r <= 0:
        canvas.create_rectangle(x1, y1, x2, y2, fill=fill, outline=outline,
                                width=width, tags=tags)
        return

    canvas.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline="",
                            width=0, tags=tags)
    canvas.create_rectangle(x1, y1 + r, x2, y2 - r, fill=fill, outline="",
                            width=0, tags=tags)
    corners = ((x1, y1, 90), (x2 - 2 * r, y1, 0),
               (x1, y2 - 2 * r, 180), (x2 - 2 * r, y2 - 2 * r, 270))
    for cx, cy, start in corners:
        canvas.create_arc(cx, cy, cx + 2 * r, cy + 2 * r, start=start, extent=90,
                          style="pieslice", fill=fill, outline=fill, width=0, tags=tags)

    if not outline:
        return
    canvas.create_line(x1 + r, y1, x2 - r, y1, fill=outline, width=width, tags=tags)
    canvas.create_line(x1 + r, y2, x2 - r, y2, fill=outline, width=width, tags=tags)
    canvas.create_line(x1, y1 + r, x1, y2 - r, fill=outline, width=width, tags=tags)
    canvas.create_line(x2, y1 + r, x2, y2 - r, fill=outline, width=width, tags=tags)
    for cx, cy, start in corners:
        canvas.create_arc(cx, cy, cx + 2 * r, cy + 2 * r, start=start, extent=90,
                          style="arc", outline=outline, width=width, tags=tags)


class RoundCard(tk.Canvas):
    """圆角卡片。内容放在 `inner`（Frame）里，卡片高度跟随 inner 的请求高度。

    inner 被 canvas 的 window item 固定了尺寸，所以 inner 自己的 <Configure>
    不能反映"内容变高"这件事；这里用一次轻量轮询（250ms）兜底，内容变化后
    自动重算卡片高度，调用方也可以主动 `sync()`。
    """

    POLL_MS = 250

    def __init__(self, master: tk.Misc, radius: int = 12, fill: str = theme.CARD,
                 border: str = theme.BORDER, bg: str | None = None,
                 inset: int = 1) -> None:
        self._r = int(round(radius * scale_factor(master)))
        self._inset = inset
        self._fill = fill
        self._border = border
        self._want = 0
        super().__init__(master, bg=bg or _bg_of(master), highlightthickness=0,
                         bd=0, width=1, height=1)
        self.inner = tk.Frame(self, bg=fill)
        self._win = self.create_window((inset, inset), window=self.inner, anchor="nw")
        self.bind("<Configure>", self._on_resize)
        self.inner.bind("<Configure>", lambda _e: self.sync())
        self.after_idle(self.sync)
        self.after(self.POLL_MS, self._tick)

    # ------------------------------------------------------------ 尺寸

    def sync(self) -> None:
        """按 inner 的请求高度重算卡片高度（内容增删后调用）。"""
        try:
            want = self.inner.winfo_reqheight() + 2 * self._inset
        except tk.TclError:
            return
        self._want = want
        if want != self.winfo_reqheight():
            self.configure(height=want)
        self._layout()

    def _tick(self) -> None:
        try:
            want = self.inner.winfo_reqheight() + 2 * self._inset
        except tk.TclError:
            return
        if want != self._want:
            self.sync()
        try:
            self.after(self.POLL_MS, self._tick)
        except tk.TclError:
            pass

    def _on_resize(self, _event: tk.Event | None = None) -> None:
        self._layout()

    def _layout(self) -> None:
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 2 or h <= 2:
            return
        self.itemconfigure(self._win, width=w - 2 * self._inset,
                           height=max(h - 2 * self._inset, 1))
        self.delete("bg")
        draw_round_rect(self, 0, 0, w - 1, h - 1, self._r, self._fill,
                        self._border, 1, tags=("bg",))
        self.tag_lower("bg")

    def restyle(self, fill: str | None = None, border: str | None = None) -> None:
        if fill:
            self._fill = fill
            self.inner.configure(bg=fill)
        if border is not None:
            self._border = border
        self._layout()


def _bg_of(master: tk.Misc) -> str:
    try:
        return str(master.cget("bg"))
    except Exception:
        return theme.BG
