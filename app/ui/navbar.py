"""左侧导航栏：图标 + 文字，选中项左侧 3px 主色条。

替代顶部页签（方案 B）：五个入口竖排，主区横向空间全部留给内容；
图标用 Canvas 画，尺寸随 DPI 折算，和 IconButton 用同一套缩放规则。
"""
from __future__ import annotations

import tkinter as tk
from typing import Callable

from app.ui import theme
from app.ui.roundcard import scale_factor

ITEMS: list[tuple[str, str]] = [
    ("环境检测", "scan"),
    ("写入选项", "sliders"),
    ("源文件收录", "files"),
    ("编译烧录", "chip"),
    ("串口助手", "terminal"),
    ("资源下载", "download"),
]


class NavIcon(tk.Canvas):
    """18px 设计稿的线性图标，颜色随选中态切换。"""

    def __init__(self, master: tk.Misc, name: str, color: str, bg: str) -> None:
        size = self._default_size(master)
        super().__init__(master, width=size, height=size, bg=bg,
                         highlightthickness=0, bd=0)
        self._name = name
        self._color = color
        self._bg = bg
        self._size = size
        self._draw()

    @staticmethod
    def _default_size(master: tk.Misc) -> int:
        return max(16, int(round(18 * scale_factor(master))))

    def set_color(self, color: str) -> None:
        if color != self._color:
            self._color = color
            self._draw()

    def set_bg(self, bg: str) -> None:
        if bg != self._bg:
            self._bg = bg
            self.configure(bg=bg)

    def _draw(self) -> None:
        self.delete("all")
        k = self._size / 18.0
        c = self._color
        w = max(1.4, 1.6 * k)

        def s(v: float) -> float:
            return v * k

        name = self._name
        if name == "scan":
            self.create_oval(s(2.5), s(2.5), s(12), s(12), outline=c, width=w)
            self.create_line(s(13), s(13), s(16), s(16), fill=c, width=w,
                             capstyle="round")
        elif name == "sliders":
            for y in (5, 9, 13):
                self.create_line(s(2.5), s(y), s(15.5), s(y), fill=c, width=w,
                                 capstyle="round")
            self.create_oval(s(4.5), s(2.6), s(8), s(7.4), fill=c, outline=c)
            self.create_oval(s(10), s(10.6), s(13.5), s(15.4), fill=c, outline=c)
        elif name == "files":
            # 文档 + 折角 + 两条正文线
            self.create_line(s(4.5), s(2.5), s(10.5), s(2.5), s(14), s(6),
                             s(14), s(15.5), s(4.5), s(15.5), s(4.5), s(2.5),
                             fill=c, width=w, joinstyle="round")
            self.create_line(s(10.5), s(2.5), s(10.5), s(6), s(14), s(6),
                             fill=c, width=w, joinstyle="round")
            for y in (9.2, 12.2):
                self.create_line(s(6.8), s(y), s(11.8), s(y), fill=c, width=w,
                                 capstyle="round")
        elif name == "chip":
            self.create_rectangle(s(3.5), s(3.5), s(14.5), s(14.5), outline=c, width=w)
            self.create_rectangle(s(6.5), s(6.5), s(11.5), s(11.5), outline=c, width=w)
            for p in (6.5, 11.5):
                self.create_line(s(p), s(1.2), s(p), s(3.5), fill=c, width=w)
                self.create_line(s(p), s(14.5), s(p), s(16.8), fill=c, width=w)
                self.create_line(s(1.2), s(p), s(3.5), s(p), fill=c, width=w)
                self.create_line(s(14.5), s(p), s(16.8), s(p), fill=c, width=w)
        elif name == "terminal":
            self.create_rectangle(s(2), s(3), s(16), s(15), outline=c, width=w)
            self.create_line(s(5), s(6.8), s(7.6), s(9), s(5), s(11.2),
                             fill=c, width=w, joinstyle="round", capstyle="round")
            self.create_line(s(9.6), s(11.2), s(13), s(11.2), fill=c, width=w,
                             capstyle="round")
        elif name == "download":
            self.create_line(s(9), s(2.4), s(9), s(11.2), fill=c, width=w,
                             capstyle="round")
            self.create_line(s(5.2), s(7.6), s(9), s(11.4), s(12.8), s(7.6),
                             fill=c, width=w, joinstyle="round", capstyle="round")
            self.create_line(s(3.2), s(14.8), s(14.8), s(14.8), fill=c, width=w,
                             capstyle="round")


class NavItem(tk.Frame):
    """一行导航：左侧指示条 + 图标 + 文字，整行可点。"""

    def __init__(self, master: tk.Misc, text: str, icon: str,
                 command: Callable[[], None], family: str) -> None:
        super().__init__(master, bg=theme.CARD, cursor="hand2",
                         height=max(36, int(round(44 * scale_factor(master)))))
        self.pack_propagate(False)
        self._command = command
        self._family = family
        self._active = False
        self._hover = False
        k = scale_factor(self)

        self.bar = tk.Frame(self, bg=theme.CARD, width=max(2, int(round(3 * k))))
        self.bar.pack(side="left", fill="y")

        self.icon = NavIcon(self, icon, theme.MUTED, theme.CARD)
        self.icon.pack(side="left", padx=(int(round(11 * k)), int(round(10 * k))))

        self.label = tk.Label(self, text=text, bg=theme.CARD, fg=theme.MUTED,
                              font=(family, 10), anchor="w")
        self.label.pack(side="left", fill="both", expand=True)

        for widget in (self, self.icon, self.label, self.bar):
            widget.bind("<Button-1>", self._on_click)
            widget.bind("<Enter>", self._on_enter)
            widget.bind("<Leave>", self._on_leave)

    def set_active(self, flag: bool) -> None:
        if flag != self._active:
            self._active = flag
            self._paint()

    def _paint(self) -> None:
        if self._active:
            bg, fg, weight = theme.ACCENT_SOFT, theme.ACCENT, "bold"
        elif self._hover:
            bg, fg, weight = theme.HOVER, theme.TEXT, "normal"
        else:
            bg, fg, weight = theme.CARD, theme.MUTED, "normal"
        self.configure(bg=bg)
        self.bar.configure(bg=theme.ACCENT if self._active else bg)
        self.label.configure(bg=bg, fg=fg, font=(self._family, 10, weight))
        self.icon.set_bg(bg)
        self.icon.set_color(fg)

    def _on_click(self, _event: tk.Event | None = None) -> None:
        self._command()

    def _on_enter(self, _event: tk.Event | None = None) -> None:
        if not self._hover:
            self._hover = True
            self._paint()

    def _on_leave(self, event: tk.Event | None = None) -> None:
        """鼠标在图标和文字之间移动时也会触发 Leave，先确认真的离开了整行。"""
        if event is not None:
            under = self.winfo_containing(event.x_root, event.y_root)
            if under is not None and str(under).startswith(str(self)):
                return
        if self._hover:
            self._hover = False
            self._paint()


class NavBar(tk.Frame):
    def __init__(self, master: tk.Misc, family: str,
                 command: Callable[[int], None],
                 items: list[tuple[str, str]] | None = None) -> None:
        super().__init__(master, bg=theme.CARD)
        self.items: list[NavItem] = []
        k = scale_factor(self)
        for index, (text, icon) in enumerate(items or ITEMS):
            item = NavItem(self, text, icon, lambda i=index: command(i), family)
            item.pack(fill="x", pady=(int(round((10 if index == 0 else 2) * k)), 0),
                      padx=(0, int(round(8 * k))))
            self.items.append(item)

    def set_active(self, index: int) -> None:
        for i, item in enumerate(self.items):
            item.set_active(i == index)

    def count(self) -> int:
        return len(self.items)
