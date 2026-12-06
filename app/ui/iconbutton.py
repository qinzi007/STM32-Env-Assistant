"""统一的收纳 / 展开图标按钮：圆角方框 + 中间短横，和界面里的小图标一致。"""
from __future__ import annotations

import tkinter as tk
from typing import Callable

from app.ui import theme


class IconButton(tk.Canvas):
    """圆形方框图标按钮；expanded=True 时用强调色并改内部图标。

    尺寸随系统 DPI 走：22 是 1x 设计稿的边长，缩放后按比例放大，
    否则在高 DPI 下会比旁边的按钮小一圈、线条也糊。
    """

    def __init__(self, master: tk.Misc, command: Callable[[], None],
                 expanded: bool = False, tip: str = "", size: int | None = None) -> None:
        self._size = size or self._default_size(master)
        super().__init__(master, width=self._size, height=self._size, bg=theme.CARD,
                         highlightthickness=0, cursor="hand2")
        self._command = command
        self._expanded = False
        self._tip = tip
        self.bind("<Button-1>", self._on_click)
        self.bind("<Enter>", lambda _e: self.configure(bg="#eef2f8"))
        self.bind("<Leave>", lambda _e: self.configure(bg=theme.CARD))
        self.set_expanded(expanded)

    @staticmethod
    def _default_size(master: tk.Misc) -> int:
        """22 在 1x 下的视觉大小；按 tk scaling 折算成当前 DPI 的像素。"""
        try:
            scaling = float(master.tk.call("tk", "scaling"))
        except Exception:
            scaling = 1.33
        return max(18, int(round(22 * scaling / 1.5)))

    def _on_click(self, _event: tk.Event | None = None) -> None:
        self._command()

    def set_expanded(self, value: bool) -> None:
        self._expanded = bool(value)
        self._draw()

    @property
    def expanded(self) -> bool:
        return self._expanded

    def _draw(self) -> None:
        self.delete("all")
        color = theme.ACCENT if self._expanded else "#4b5563"
        k = self._size / 22.0

        def s(v: float) -> int:
            return int(round(v * k))

        w = max(2, int(round(self._size / 11)))
        r = max(3, s(4))
        x1, y1, x2, y2 = s(3), s(3), s(19), s(19)

        # 圆角外框：四条直边 + 四段圆弧
        self.create_line(x1 + r, y1, x2 - r, y1, fill=color, width=w)
        self.create_line(x1 + r, y2, x2 - r, y2, fill=color, width=w)
        self.create_line(x1, y1 + r, x1, y2 - r, fill=color, width=w)
        self.create_line(x2, y1 + r, x2, y2 - r, fill=color, width=w)
        for sx, sy, a0 in ((x1, y1, 90), (x2 - 2 * r, y1, 0),
                           (x1, y2 - 2 * r, 180), (x2 - 2 * r, y2 - 2 * r, 270)):
            self.create_arc(sx, sy, sx + 2 * r, sy + 2 * r,
                            start=a0, extent=90, style="arc", outline=color, width=w)

        if self._expanded:
            # 展开态：方框内加一个小方块，表示"已展开"
            self.create_rectangle(s(8), s(8), s(14), s(14), outline=color, width=w)
        else:
            # 收起态：中间一条短横
            self.create_line(s(8), s(11), s(14), s(11), fill=color, width=w)
