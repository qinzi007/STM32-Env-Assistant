"""串口助手页专用控件：chip、图标按钮、分段页签、搜索框、下拉、日志区、快捷输入面板与弹窗。

所有尺寸按 1x 设计稿数值 × scale_factor() 折算；颜色全部取自 theme。
"""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import font as tkfont
from tkinter import ttk
from typing import Callable

from app.core import quick_commands as qc
from app.ui import theme
from app.ui.icons import draw_icon
from app.ui.roundbutton import RoundButton
from app.ui.roundcard import draw_round_rect, scale_factor
from app.ui.window import apply_app_icon, center_on_parent


def _make_font(master: tk.Misc, spec, default_size: int = 9) -> tkfont.Font:
    if isinstance(spec, tuple):
        fam = spec[0]
        size = spec[1] if len(spec) > 1 else default_size
        weight = "bold" if len(spec) > 2 and "bold" in str(spec[2]) else "normal"
        return tkfont.Font(root=master, family=fam, size=size, weight=weight)
    if isinstance(spec, str) and spec:
        return tkfont.Font(root=master, font=spec)
    return tkfont.Font(root=master, family="Microsoft YaHei UI", size=default_size)


def _round_rect_bg(cv: tk.Canvas, w: int, h: int, radius: float,
                   fill: str, border: str = "", width: int = 0,
                   tags: tuple[str, ...] = ()) -> None:
    draw_round_rect(cv, 0, 0, max(1, w - 1), max(1, h - 1), radius,
                    fill, border, width, tags=tags)


# ====================================================================== chip

_CHIP_VARIANTS = {
    "dark": dict(fill=theme.DARK, hover=theme.ACCENT_DARK, press="#1e40af",
                 fg="#ffffff", border=theme.DARK),
    "light": dict(fill=theme.CARD, hover="#eff4ff", press="#d9e3f5",
                  fg=theme.TEXT, border="#dfe6f1"),
    "ghost": dict(fill=None, hover=theme.SOFT, press="#d9e3f5",
                  fg="#33415c", border=None),
    "card": dict(fill=theme.CARD, hover="#eff4ff", press="#d9e3f5",
                 fg=theme.TEXT, border="#dbe2ee"),
}
_TOGGLE_ON = dict(fill=theme.CYAN_SOFT, hover="#dbeafe", press="#bfdbfe",
                  fg=theme.CYAN, border=theme.CYAN_LINE)
_TOGGLE_OFF = dict(fill=theme.CARD, hover="#f0f4fb", press="#dbe4f3",
                   fg="#4b5563", border=theme.CHIP_OFF_BORDER)


class ChipButton(tk.Canvas):
    """圆角胶囊按钮：支持图标 + 文字、dark/light/ghost/card/toggle 变体与禁用态。"""

    def __init__(self, master: tk.Misc, text: str = "", icon: str | None = None,
                 variant: str = "light", active: bool = False, command=None,
                 font=None, bg: str | None = None, height: int = 28,
                 radius: int = 8, padx: int = 10, gap: int = 6,
                 icon_size: int = 13, enabled: bool = True) -> None:
        self._k = scale_factor(master)
        self._bg = bg or theme.CARD
        super().__init__(master, bg=self._bg, highlightthickness=0, bd=0,
                         width=1, height=1, cursor="hand2")
        self._text = text
        self._icon = icon
        self._variant = variant if (variant in _CHIP_VARIANTS or variant == "toggle") else "light"
        self._active = bool(active)
        self._command = command
        self._font = _make_font(self, font)
        self._h = int(round(height * self._k))
        self._radius = radius
        self._padx = padx
        self._gap = gap
        self._icon_size = icon_size
        self._enabled = bool(enabled)
        self._compact = False
        self._hover = False
        self._pressed = False

        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._resize()

    # ---- geometry
    def _measure(self, compact: bool | None = None) -> int:
        k = self._k
        compact = self._compact if compact is None else compact
        padx = 6 if compact else self._padx
        gap = 4 if compact else self._gap
        text_w = self._font.measure(self._text)
        icon_w = int(round(self._icon_size * k)) + int(round(gap * k)) if self._icon else 0
        return int(round(padx * k)) * 2 + text_w + icon_w

    def normal_width(self) -> int:
        return max(2, self._measure(compact=False))

    def set_compact(self, flag: bool) -> None:
        flag = bool(flag)
        if flag == self._compact:
            return
        self._compact = flag
        self._resize()

    def _resize(self) -> None:
        self.configure(width=max(2, self._measure()), height=self._h)
        self._draw()

    def _colors(self) -> dict:
        if not self._enabled:
            return dict(fill=theme.CARD, hover=theme.CARD, press=theme.CARD,
                        fg=theme.FAINT, border="#dfe6f1")
        if self._variant == "toggle":
            base = _TOGGLE_ON if self._active else _TOGGLE_OFF
        else:
            base = _CHIP_VARIANTS[self._variant]
        if self._pressed:
            return dict(base, fill=base["press"])
        if self._hover:
            return dict(base, fill=base["hover"])
        return base

    def _draw(self) -> None:
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 2:
            w = int(self.cget("width"))
        if h <= 2:
            h = self._h
        c = self._colors()
        self.delete("all")
        radius = min(self._radius * self._k, h / 2.0)
        if c["fill"] is not None or c["border"] is not None:
            _round_rect_bg(self, w, h, radius, c["fill"] or "", c["border"] or "",
                           1 if c["border"] else 0)
        padx = 6 if self._compact else self._padx
        gap = 4 if self._compact else self._gap
        x = int(round(padx * self._k))
        cy = h / 2.0
        if self._icon:
            isz = int(round(self._icon_size * self._k))
            draw_icon(self, self._icon, x, cy - isz / 2.0, isz, c["fg"])
            x += isz + int(round(gap * self._k))
        self.create_text(x, cy, text=self._text, anchor="w", fill=c["fg"],
                         font=self._font)

    # ---- events
    def _on_enter(self, _e=None) -> None:
        self._hover = True
        self._draw()

    def _on_leave(self, _e=None) -> None:
        self._hover = False
        self._pressed = False
        self._draw()

    def _on_press(self, _e=None) -> None:
        if self._enabled:
            self._pressed = True
            self._draw()

    def _on_release(self, event=None) -> None:
        was = self._pressed
        self._pressed = False
        self._draw()
        if not was or not self._enabled:
            return
        if event is not None:
            if not (0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height()):
                return
        if self._command is not None:
            self._command()

    # ---- API
    def set_active(self, flag: bool) -> None:
        flag = bool(flag)
        if flag != self._active:
            self._active = flag
            self._draw()

    def set_variant(self, name: str) -> None:
        if name in _CHIP_VARIANTS or name == "toggle":
            self._variant = name
            self._draw()

    def set_enabled(self, flag: bool) -> None:
        flag = bool(flag)
        if flag == self._enabled:
            return
        self._enabled = flag
        self.configure(cursor="hand2" if flag else "arrow")
        self._draw()

    def set_bg(self, color: str) -> None:
        self._bg = color
        self.configure(bg=color)
        self._draw()

    def set_text(self, text: str) -> None:
        self._text = str(text)
        self._resize()

    def set_icon(self, name: str | None) -> None:
        self._icon = name
        self._resize()

    def set_command(self, command) -> None:
        self._command = command

    def invoke(self) -> None:
        if self._enabled and self._command is not None:
            self._command()

    def configure(self, **kwargs) -> None:
        changed = False
        if "text" in kwargs:
            self._text = str(kwargs.pop("text"))
            changed = True
        if "active" in kwargs:
            self._active = bool(kwargs.pop("active"))
            changed = True
        if "variant" in kwargs:
            name = kwargs.pop("variant")
            if name in _CHIP_VARIANTS or name == "toggle":
                self._variant = name
            changed = True
        if "enabled" in kwargs:
            flag = bool(kwargs.pop("enabled"))
            self._enabled = flag
            self.configure(cursor="hand2" if flag else "arrow")
            changed = True
        if "command" in kwargs:
            self._command = kwargs.pop("command")
        if kwargs:
            super().configure(**kwargs)
        if changed:
            self._resize()

    config = configure

    def cget(self, key: str):
        if key == "text":
            return self._text
        if key == "active":
            return self._active
        if key == "variant":
            return self._variant
        if key == "enabled":
            return self._enabled
        return super().cget(key)


# ====================================================================== icon button

class IconBtn(tk.Canvas):
    """方形图标按钮：box（浅灰底） / ghost（透明 hover） / plain。"""

    def __init__(self, master: tk.Misc, icon: str, command=None, size: int = 30,
                 variant: str = "box", bg: str | None = None, icon_size: int = 16,
                 active: bool = False, enabled: bool = True,
                 icon_color: str | None = None) -> None:
        self._k = scale_factor(master)
        self._bg = bg or theme.BG
        self._px = int(round(size * self._k))
        super().__init__(master, width=self._px, height=self._px, bg=self._bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._icon = icon
        self._command = command
        self._variant = variant
        self._icon_size = icon_size
        self._active = bool(active)
        self._enabled = bool(enabled)
        self._icon_color = icon_color
        self._hover = False
        self._pressed = False
        self._radius = 7 if variant == "box" else 6

        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._draw()

    def _palette(self) -> tuple[str | None, str, str]:
        """返回 (底填充, hover 填充, 图标色)。"""
        if self._variant == "box":
            base = theme.SOFT
            hover = "#dde7f7"
            icon = self._icon_color or theme.TEXT
        elif self._variant == "plain":
            base = None
            hover = "#eaf1fc"
            icon = self._icon_color or theme.TEXT
        else:
            base = None
            hover = "#e9f0fb"
            icon = self._icon_color or theme.TEXT
        if not self._enabled:
            return base, base or "", theme.FAINT
        if self._active and self._variant == "box":
            base = theme.SOFT
        return base, hover, icon

    def _draw(self) -> None:
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 2 or h <= 2:
            w = h = self._px
        self.delete("all")
        base, hover, icon = self._palette()
        bgc = base
        if self._enabled and self._pressed:
            bgc = "#cfdcf0" if self._variant == "box" else "#d6e2f4"
        elif self._enabled and self._hover:
            bgc = hover
        if bgc:
            _round_rect_bg(self, w, h, self._radius * self._k, bgc)
        isz = int(round(self._icon_size * self._k))
        draw_icon(self, self._icon, (w - isz) / 2.0, (h - isz) / 2.0, isz, icon)

    def _on_enter(self, _e=None) -> None:
        self._hover = True
        self._draw()

    def _on_leave(self, _e=None) -> None:
        self._hover = False
        self._pressed = False
        self._draw()

    def _on_press(self, _e=None) -> None:
        if self._enabled:
            self._pressed = True
            self._draw()

    def _on_release(self, event=None) -> None:
        was = self._pressed
        self._pressed = False
        self._draw()
        if not was or not self._enabled:
            return
        if event is not None and not (0 <= event.x <= self.winfo_width()
                                      and 0 <= event.y <= self.winfo_height()):
            return
        if self._command is not None:
            self._command()

    def set_icon(self, name: str) -> None:
        self._icon = name
        self._draw()

    def set_active(self, flag: bool) -> None:
        self._active = bool(flag)
        self._draw()

    def set_enabled(self, flag: bool) -> None:
        self._enabled = bool(flag)
        self.configure(cursor="hand2" if self._enabled else "arrow")
        self._draw()

    def set_bg(self, color: str) -> None:
        self._bg = color
        self.configure(bg=color)
        self._draw()

    def invoke(self) -> None:
        if self._enabled and self._command is not None:
            self._command()


# ====================================================================== segmented tabs

class SegTabs(tk.Canvas):
    """分段切换：pill（浅灰胶囊 + 选中白底，左栏 / 视图切换）与 underline（下划线，快捷输入分组）。"""

    def __init__(self, master: tk.Misc, items: list[dict] | None = None,
                 command: Callable[[int], None] | None = None,
                 on_disabled: Callable[[int], None] | None = None,
                 variant: str = "pill", value: int = 0, font=None,
                 bg: str = theme.BG, height: int | None = None,
                 stretch: bool = False, gap: int = 24,
                 icon_size: int = 13) -> None:
        self._k = scale_factor(master)
        self._variant = variant
        self._font_spec = font or ("Microsoft YaHei UI", 9)
        self._bg = bg
        self._stretch = stretch
        self._gap_units = gap
        self._icon_size = icon_size
        self._items: list[dict] = []
        self._value = value
        self._command = command
        self._on_disabled = on_disabled
        self._rects: list[tuple[float, float, int]] = []
        self._hover_idx = -1
        default_h = 31 if variant == "pill" else 46
        self._h = int(round((height or default_h) * self._k))
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, height=self._h)
        self._font = _make_font(self, self._font_spec)
        self._bold = tkfont.Font(root=self, family=self._font.actual("family"),
                                 size=self._font.actual("size"), weight="bold")
        self._tiny = tkfont.Font(root=self, family=self._font.actual("family"),
                                 size=max(8, int(self._font.actual("size")) - 2))
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Button-1>", self._on_click)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.set_items(items or [], value)

    # ---- data
    def set_items(self, items: list[dict], value: int | None = None) -> None:
        self._items = [dict(i) for i in items]
        if value is not None:
            self._value = value
        if not self._items:
            self._value = -1
        else:
            self._value = max(0, min(self._value, len(self._items) - 1))
        self._hover_idx = -1
        if self._stretch:
            self.configure(width=1)
        else:
            self.configure(width=max(2, self._natural_width()))
        self._draw()

    def _item_parts(self, item: dict) -> tuple[str, str | None, int | None, bool]:
        text = str(item.get("text", ""))
        icon = item.get("icon")
        count = item.get("count")
        enabled = item.get("enabled", True) is not False
        return text, icon, count, enabled

    def _item_width(self, item: dict) -> float:
        k = self._k
        text, icon, count, _ = self._item_parts(item)
        w = self._font.measure(text)
        if icon:
            w += int(round(self._icon_size * k)) + int(round(5 * k))
        if count is not None:
            w += int(round(6 * k)) + self._tiny.measure(str(count))
        if self._variant == "pill":
            w += int(round(18 * k))
            if icon:
                w += 0
        return w

    def _natural_width(self) -> int:
        k = self._k
        if self._variant == "pill":
            total = int(round(6 * k))
            for it in self._items:
                total += int(round(self._item_width(it)))
            return total
        total = 0
        for i, it in enumerate(self._items):
            total += int(round(self._item_width(it)))
            if i:
                total += int(round(self._gap_units * k))
        return total

    def get(self) -> int:
        return self._value

    def select(self, index: int, notify: bool = False) -> None:
        if not self._items or not (0 <= index < len(self._items)):
            return
        if self._value == index:
            return
        self._value = index
        self._draw()
        if notify and self._command is not None:
            self._command(index)

    # ---- drawing
    def _layout(self, w: int, h: int) -> None:
        k = self._k
        self._rects = []
        n = len(self._items)
        if not n:
            return
        if self._variant == "pill":
            pad = int(round(3 * k))
            inner = max(2, w - 2 * pad)
            if self._stretch:
                gap = max(1, int(round(2 * k)))
                item_w = (inner - gap * (n - 1)) / n
                x = pad
                for i in range(n):
                    self._rects.append((x, x + item_w, i))
                    x += item_w + gap
            else:
                widths = [self._item_width(it) for it in self._items]
                total = sum(widths)
                x = max(pad, (w - total) / 2.0)
                for i, iw in enumerate(widths):
                    self._rects.append((x, x + iw, i))
                    x += iw
        else:
            gap = int(round(self._gap_units * k))
            x = 0.0
            for i, it in enumerate(self._items):
                iw = self._item_width(it)
                self._rects.append((x, x + iw, i))
                x += iw + gap

    def _draw(self) -> None:
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 2 or h <= 2:
            w = max(2, int(self.cget("width")))
            h = self._h
        k = self._k
        self.delete("all")
        self._layout(w, h)
        if self._variant == "pill":
            self._draw_pill(w, h, k)
        else:
            self._draw_underline(w, h, k)

    def _draw_pill(self, w: int, h: int, k: float) -> None:
        pad = int(round(3 * k))
        _round_rect_bg(self, w, h, 8 * k, theme.SOFT)
        for x0, x1, i in self._rects:
            item = self._items[i]
            text, icon, _, enabled = self._item_parts(item)
            active = i == self._value
            if active:
                draw_round_rect(self, x0, pad, x1, h - pad, 6 * k, theme.CARD,
                                "#dbe2ee", 1)
            elif self._hover_idx == i and enabled:
                draw_round_rect(self, x0, pad, x1, h - pad, 6 * k, "#dde7f7",
                                "", 0)
            if not enabled:
                fg = theme.FAINT
            elif active:
                fg = theme.ACCENT
            else:
                fg = "#33415c"
            font = self._bold if active else self._font
            text_w = self._font.measure(text)
            isz = int(round(self._icon_size * k)) if icon else 0
            gap = int(round(5 * k)) if icon else 0
            content = isz + gap + text_w
            cx = x0 + (x1 - x0 - content) / 2.0
            cy = h / 2.0
            if icon:
                draw_icon(self, icon, cx, cy - isz / 2.0, isz, fg)
                cx += isz + gap
            self.create_text(cx, cy, text=text, anchor="w", fill=fg, font=font)

    def _draw_underline(self, w: int, h: int, k: float) -> None:
        for x0, x1, i in self._rects:
            item = self._items[i]
            text, _, count, enabled = self._item_parts(item)
            active = i == self._value
            if not enabled:
                fg = theme.FAINT
            elif active:
                fg = theme.ACCENT
            else:
                fg = theme.TEXT if self._hover_idx == i else theme.MUTED
            font = self._bold if active else self._font
            cy = h / 2.0
            self.create_text(x0, cy, text=text, anchor="w", fill=fg, font=font)
            tw = self._font.measure(text)
            cw = tw
            if count is not None:
                cw += int(round(6 * k)) + self._tiny.measure(str(count))
                self.create_text(x0 + tw + int(round(6 * k)), cy + int(round(1 * k)),
                                 text=str(count), anchor="w", fill=theme.FAINT,
                                 font=self._tiny)
            if active:
                th = max(2, int(round(2 * k)))
                self.create_rectangle(x0, h - th, x0 + cw, h, fill=theme.ACCENT,
                                      outline="")

    # ---- events
    def _hit(self, x: float) -> int:
        for x0, x1, i in self._rects:
            if x0 - 2 <= x <= x1 + 2:
                return i
        return -1

    def _on_click(self, event) -> None:
        idx = self._hit(event.x)
        if idx < 0:
            return
        item = self._items[idx]
        if item.get("enabled", True) is False:
            if self._on_disabled is not None:
                self._on_disabled(idx)
            return
        if idx == self._value:
            return
        self._value = idx
        self._draw()
        if self._command is not None:
            self._command(idx)

    def _on_motion(self, event) -> None:
        idx = self._hit(event.x)
        if idx != self._hover_idx:
            self._hover_idx = idx
            self.configure(cursor="hand2" if idx >= 0 and
                           self._items[idx].get("enabled", True) is not False else "arrow")
            self._draw()

    def _on_leave(self, _e=None) -> None:
        if self._hover_idx != -1:
            self._hover_idx = -1
            self._draw()


# ====================================================================== search box

class SearchBox(tk.Canvas):
    """圆角搜索框：放大镜 + 占位文案；输入变化回调，Enter 提交，Esc 清空。"""

    def __init__(self, master: tk.Misc, placeholder: str = "搜索记录",
                 font=None, bg: str = theme.TOP_BAR, width: int = 194,
                 height: int = 30, on_change: Callable[[str], None] | None = None,
                 on_submit: Callable[[str], None] | None = None,
                 on_escape: Callable[[], None] | None = None) -> None:
        self._k = scale_factor(master)
        self._w_px = int(round(width * self._k))
        self._h_px = int(round(height * self._k))
        super().__init__(master, width=self._w_px, height=self._h_px, bg=bg,
                         highlightthickness=0, bd=0)
        self._placeholder = placeholder
        self._font_spec = font or ("Microsoft YaHei UI", 9)
        self._on_change = on_change
        self._on_submit = on_submit
        self._on_escape = on_escape
        self._focused = False
        self._ph_active = True
        self._updating = False
        self._font = _make_font(self, self._font_spec)
        self.var = tk.StringVar(master=self, value=placeholder)
        self.entry = tk.Entry(self, textvariable=self.var, relief="flat", bd=0,
                              highlightthickness=0, bg=theme.HOVER, fg="#8a94a6",
                              font=self._font, insertbackground=theme.TEXT)
        self._win = self.create_window(0, 0, window=self.entry, anchor="w")
        self.var.trace_add("write", self._on_var)
        self.entry.bind("<FocusIn>", self._on_focus_in)
        self.entry.bind("<FocusOut>", self._on_focus_out)
        self.entry.bind("<Return>", self._on_return)
        self.entry.bind("<Escape>", self._on_escape_key)
        self.bind("<Configure>", lambda _e: self._redraw())
        self._redraw()

    def _fill(self) -> str:
        return theme.CARD if self._focused else theme.HOVER

    def _redraw(self) -> None:
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 2:
            w = self._w_px
        if h <= 2:
            h = self._h_px
        k = self._k
        self.delete("bg")
        border = "#93b4f5" if self._focused else ""
        draw_round_rect(self, 0, 0, w - 1, h - 1, 8 * k, self._fill(), border,
                        1 if border else 0, tags=("bg",))
        isz = int(round(14 * k))
        draw_icon(self, "search", int(round(10 * k)), (h - isz) / 2.0, isz,
                  "#8a94a6", tags=("bg",))
        x = int(round(27 * k))
        self.coords(self._win, x, h / 2.0)
        self.itemconfigure(self._win, width=max(10, w - x - int(round(10 * k))),
                           height=max(10, h - int(round(6 * k))))
        self.entry.configure(bg=self._fill())

    def _on_var(self, *_a) -> None:
        if self._updating or self._ph_active:
            return
        if self._on_change is not None:
            self._on_change(self.var.get())

    def _on_focus_in(self, _e=None) -> None:
        self._focused = True
        if self._ph_active:
            self._updating = True
            self._ph_active = False
            self.var.set("")
            self._updating = False
            self.entry.configure(fg=theme.TEXT)
        self._redraw()

    def _on_focus_out(self, _e=None) -> None:
        self._focused = False
        if not self._ph_active and not self.var.get().strip():
            self._show_placeholder()
        self._redraw()

    def _show_placeholder(self) -> None:
        self._updating = True
        self._ph_active = True
        self.var.set(self._placeholder)
        self._updating = False
        self.entry.configure(fg="#8a94a6")

    def _on_return(self, _e=None) -> str:
        if self._on_submit is not None:
            self._on_submit(self.get())
        return "break"

    def _on_escape_key(self, _e=None) -> str:
        self.clear()
        return "break"

    def get(self) -> str:
        if self._ph_active:
            return ""
        return self.var.get().strip()

    def clear(self) -> None:
        self._updating = True
        self._ph_active = False
        self.var.set("")
        self._updating = False
        if self._focused:
            self.entry.configure(fg=theme.TEXT)
        else:
            self._show_placeholder()
        if self._on_change is not None:
            self._on_change("")
        if self._on_escape is not None:
            self._on_escape()

    def focus_input(self) -> None:
        try:
            self.entry.focus_set()
        except tk.TclError:
            pass


# ====================================================================== dropdown field

class FieldSelect(tk.Canvas):
    """圆角下拉字段：点击弹出菜单选择，样式与设计稿一致（不依赖 ttk.Combobox 外观）。"""

    def __init__(self, master: tk.Misc, textvariable: tk.StringVar,
                 values: list[str], font=None, bg: str = theme.CARD,
                 height: int = 40, radius: int = 9, padx: int = 12,
                 command: Callable[[str], None] | None = None) -> None:
        self._k = scale_factor(master)
        self._h = int(round(height * self._k))
        super().__init__(master, height=self._h, width=int(round(120 * self._k)),
                         bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self._var = textvariable
        self._values = list(values)
        self._font_spec = font or ("Microsoft YaHei UI", 10)
        self._font = _make_font(self, self._font_spec)
        self._command = command
        self._radius = radius
        self._padx = padx
        self._hover = False
        self._disabled = False
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self._var.trace_add("write", lambda *_: self._draw())
        self._draw()

    def _draw(self) -> None:
        w = self.winfo_width()
        if w <= 2:
            w = int(self.cget("width"))
        h = self._h
        k = self._k
        self.delete("all")
        fill = "#eef2f8" if self._disabled else (theme.CARD if self._hover else theme.FIELD_BG)
        border = "#b9c8e0" if self._hover and not self._disabled else theme.BORDER
        draw_round_rect(self, 0, 0, w - 1, h - 1, self._radius * k, fill, border, 1)
        fg = theme.DISABLED_FG if self._disabled else theme.TEXT
        self.create_text(int(round(self._padx * k)), h / 2.0,
                         text=self._var.get(), anchor="w", fill=fg, font=self._font)
        isz = int(round(14 * k))
        draw_icon(self, "chevron_down", w - int(round(self._padx * k)) - isz,
                  (h - isz) / 2.0, isz, "#8a94a6" if not self._disabled else "#b6c0cf")

    def _on_enter(self, _e=None) -> None:
        self._hover = True
        self._draw()

    def _on_leave(self, _e=None) -> None:
        self._hover = False
        self._draw()

    def _on_click(self, _e=None) -> None:
        if self._disabled or not self._values:
            return
        menu = tk.Menu(self, tearoff=0, bg=theme.CARD, fg=theme.TEXT,
                       activebackground=theme.SOFT, activeforeground=theme.TEXT,
                       bd=0, relief="flat", activeborderwidth=0,
                       font=self._font_spec)
        for value in self._values:
            menu.add_command(label=value, command=lambda v=value: self._select(v))
        x = self.winfo_rootx()
        y = self.winfo_rooty() + self._h + int(round(2 * self._k))
        try:
            menu.tk_popup(x, y)
        finally:
            try:
                menu.grab_release()
            except tk.TclError:
                pass

    def _select(self, value: str) -> None:
        if self._var.get() != value:
            self._var.set(value)
            if self._command is not None:
                self._command(value)

    def set_values(self, values: list[str]) -> None:
        self._values = list(values)
        self._draw()

    def set_enabled(self, flag: bool) -> None:
        self._disabled = not flag
        self.configure(cursor="arrow" if self._disabled else "hand2")
        self._draw()


# ====================================================================== action buttons

class _ActionButton(tk.Canvas):
    """实心主按钮基类：dark（打开设备）/ send（发送）。"""

    _STYLES = {
        "dark": dict(fill=theme.ACCENT, hover=theme.ACCENT_DARK, press="#1e40af",
                     fg="#ffffff"),
        "send": dict(fill=theme.SEND_BG, hover=theme.SEND_BG_HOVER,
                     press=theme.SEND_BG_PRESS, fg="#ffffff"),
    }

    def __init__(self, master: tk.Misc, text: str = "", command=None, font=None,
                 bg: str = theme.BG, height: int = 43, radius: int = 9,
                 padding: int = 18, min_width: int = 0, auto_width: bool = False,
                 style: str = "dark", enabled: bool = True) -> None:
        self._k = scale_factor(master)
        self._h = int(round(height * self._k))
        super().__init__(master, height=self._h, width=int(round(80 * self._k)),
                         bg=bg, highlightthickness=0, bd=0,
                         cursor="hand2" if enabled else "arrow")
        self._text = text
        self._command = command
        self._font_spec = font or ("Microsoft YaHei UI", 10)
        self._font = _make_font(self, self._font_spec)
        self._radius = radius
        self._padding = padding
        self._min_width = min_width
        self._auto_width = auto_width
        self._style = style if style in self._STYLES else "dark"
        self._enabled = bool(enabled)
        self._hover = False
        self._pressed = False
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._sync_width()
        self._draw()

    def _sync_width(self) -> None:
        if not self._auto_width:
            return
        k = self._k
        w = max(int(round(self._min_width * k)),
                self._font.measure(self._text) + 2 * int(round(self._padding * k)))
        self.configure(width=max(2, w))

    def _colors(self) -> tuple[str, str]:
        if not self._enabled:
            return theme.DISABLED_BG, "#ffffff"
        s = self._STYLES[self._style]
        if self._pressed:
            return s["press"], s["fg"]
        if self._hover:
            return s["hover"], s["fg"]
        return s["fill"], s["fg"]

    def _draw(self) -> None:
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 2:
            w = int(self.cget("width"))
        if h <= 2:
            h = self._h
        fill, fg = self._colors()
        self.delete("all")
        draw_round_rect(self, 0, 0, w - 1, h - 1, self._radius * self._k, fill, "", 0)
        self.create_text(w / 2.0, h / 2.0, text=self._text, fill=fg, font=self._font)

    def _on_enter(self, _e=None) -> None:
        self._hover = True
        self._draw()

    def _on_leave(self, _e=None) -> None:
        self._hover = False
        self._pressed = False
        self._draw()

    def _on_press(self, _e=None) -> None:
        if self._enabled:
            self._pressed = True
            self._draw()

    def _on_release(self, event=None) -> None:
        was = self._pressed
        self._pressed = False
        self._draw()
        if not was or not self._enabled:
            return
        if event is not None and not (0 <= event.x <= self.winfo_width()
                                      and 0 <= event.y <= self.winfo_height()):
            return
        if self._command is not None:
            self._command()

    def set_text(self, text: str) -> None:
        self._text = str(text)
        self._sync_width()
        self._draw()

    def set_enabled(self, flag: bool) -> None:
        flag = bool(flag)
        if flag == self._enabled:
            return
        self._enabled = flag
        self.configure(cursor="hand2" if flag else "arrow")
        self._draw()

    def invoke(self) -> None:
        if self._enabled and self._command is not None:
            self._command()

    def configure(self, **kwargs) -> None:
        changed = False
        if "text" in kwargs:
            self._text = str(kwargs.pop("text"))
            changed = True
        if "enabled" in kwargs:
            self._enabled = bool(kwargs.pop("enabled"))
            self.configure(cursor="hand2" if self._enabled else "arrow")
            changed = True
        if kwargs:
            super().configure(**kwargs)
        if changed:
            self._sync_width()
            self._draw()

    config = configure

    def cget(self, key: str):
        if key == "text":
            return self._text
        if key == "enabled":
            return self._enabled
        return super().cget(key)


class PrimaryButton(_ActionButton):
    """左栏深色主按钮：铺满宽度，高 43。"""

    def __init__(self, master: tk.Misc, text: str = "", command=None, **kwargs) -> None:
        super().__init__(master, text=text, command=command, height=43,
                         radius=9, padding=18, style="dark", **kwargs)


class SendButton(_ActionButton):
    """发送按钮：默认禁用灰，可用绿；宽随文字自适应（最小 60）。"""

    def __init__(self, master: tk.Misc, text: str = "发送", command=None,
                 enabled: bool = False, **kwargs) -> None:
        super().__init__(master, text=text, command=command, height=36,
                         radius=9, padding=16, min_width=60, auto_width=True,
                         style="send", enabled=enabled, **kwargs)


# ====================================================================== divider

class DividerHandle(tk.Frame):
    """收发区分隔线 + 居中拖拽把手（拖动回调 dy；双击还原）。"""

    def __init__(self, master: tk.Misc, on_drag=None, on_reset=None,
                 bg: str = theme.CARD) -> None:
        k = scale_factor(master)
        self._k = k
        super().__init__(master, bg=bg, height=int(round(12 * k)))
        self.pack_propagate(False)
        self.grid_propagate(False)
        self._on_drag = on_drag
        self._on_reset = on_reset
        h = int(round(12 * k))
        self.configure(height=h)
        line = tk.Frame(self, bg=theme.HAIRLINE, height=1)
        line.place(x=0, y=h // 2, relwidth=1)
        hw = int(round(20 * k))
        self.handle = tk.Canvas(self, width=hw, height=h, bg=bg,
                                highlightthickness=0, bd=0, cursor="sb_v_double_arrow")
        self.handle.place(relx=0.5, rely=0.5, anchor="center")
        self._hw, self._hh = hw, h
        self._start_y = None
        self._hover = False
        self._draw()
        self.handle.bind("<ButtonPress-1>", self._press)
        self.handle.bind("<B1-Motion>", self._motion)
        self.handle.bind("<ButtonRelease-1>", self._release)
        self.handle.bind("<Double-Button-1>", self._double)
        self.handle.bind("<Enter>", lambda _e: self._set_hover(True))
        self.handle.bind("<Leave>", lambda _e: self._set_hover(False))

    def _draw(self) -> None:
        w, h, k = self._hw, self._hh, self._k
        self.handle.delete("all")
        draw_round_rect(self.handle, 0, 0, w - 1, h - 1, 4 * k,
                        "#b9c8e0" if self._hover else "#dfe6f1", "", 0)
        r = max(1.0, 0.95 * k)
        xs = (w / 2.0 - 5.5 * k, w / 2.0, w / 2.0 + 5.5 * k)
        for x in xs:
            for y in (h / 2.0 - 2.6 * k, h / 2.0, h / 2.0 + 2.6 * k):
                self.handle.create_oval(x - r, y - r, x + r, y + r,
                                        fill="#8fa0b8", outline="")

    def _set_hover(self, on: bool) -> None:
        self._hover = bool(on)
        self._draw()

    def _press(self, event) -> None:
        self._start_y = event.y_root
        if self._on_drag is not None:
            self._on_drag(0)

    def _motion(self, event) -> None:
        if self._start_y is None or self._on_drag is None:
            return
        self._on_drag(event.y_root - self._start_y)

    def _release(self, _event) -> None:
        self._start_y = None

    def _double(self, _event) -> None:
        if self._on_reset is not None:
            self._on_reset()


# ====================================================================== empty state + log view

class EmptyState(tk.Frame):
    """空态：圆角图标块 + 主文案 + 副提示；高度不足时切紧凑模式（缩小图标块、隐藏副提示）。"""

    def __init__(self, master: tk.Misc, fonts: dict, bg: str = theme.CARD,
                 title: str = "暂无接收记录",
                 sub: str = "打开串口后，接收到的数据会显示在这里") -> None:
        super().__init__(master, bg=bg)
        k = scale_factor(self)
        self._k = k
        self._bg = bg
        self._compact = False
        self._title_text = title
        self._sub_text = sub
        self.tile = tk.Canvas(self, width=1, height=1, bg=bg,
                              highlightthickness=0, bd=0)
        self.tile.pack()
        self.title = tk.Label(self, text=title, bg=bg, fg="#64748b",
                              font=fonts["body"])
        self.title.pack(pady=(int(round(12 * k)), 0))
        self.sub = tk.Label(self, text=sub, bg=bg, fg=theme.FAINT,
                            font=fonts["tiny"])
        self.sub.pack(pady=(int(round(4 * k)), 0))
        self._draw_tile(46)

    def _draw_tile(self, units: int) -> None:
        k = self._k
        px = max(16, int(round(units * k)))
        self.tile.configure(width=px, height=px)
        self.tile.delete("all")
        draw_round_rect(self.tile, 0, 0, px - 1, px - 1, 12 * k, "#e8eef8", "", 0)
        isz = max(12, int(round((26 * units / 46.0) * k)))
        draw_icon(self.tile, "empty", (px - isz) / 2.0, (px - isz) / 2.0,
                  isz, "#8fa0b8")

    def set_compact(self, flag: bool) -> None:
        flag = bool(flag)
        if flag == self._compact:
            return
        self._compact = flag
        k = self._k
        if flag:
            self._draw_tile(36)
            self.title.pack_configure(pady=(int(round(6 * k)), 0))
            self.sub.pack_forget()
        else:
            self._draw_tile(46)
            self.title.pack_configure(pady=(int(round(12 * k)), 0))
            self.sub.pack(pady=(int(round(4 * k)), 0))

    def set_text(self, title: str | None = None, sub: str | None = None) -> None:
        if title is not None:
            self._title_text = title
            self.title.configure(text=title)
        if sub is not None:
            self._sub_text = sub
            self.sub.configure(text=sub)


class LogView(tk.Frame):
    """终端式接收/发送记录：只读 Text + 可选时间戳、自动滚动、搜索高亮与导出。"""

    MAX_RECORDS = 4000
    KEEP_RECORDS = 3000

    def __init__(self, master: tk.Misc, fonts: dict,
                 on_change: Callable[[], None] | None = None,
                 bg: str = theme.CARD) -> None:
        super().__init__(master, bg=bg)
        self._k = scale_factor(self)
        self._fonts = fonts
        self._on_change = on_change
        self.records: list[dict] = []
        self._show_ts = True
        self._autoscroll = True
        self._term = ""
        self._hits: list[tuple[str, str]] = []
        self._hit_idx = -1
        self._sb_on = False
        k = self._k
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.text = tk.Text(
            self, height=1, wrap="char", state="disabled", relief="flat", bd=0,
            highlightthickness=0, bg=bg, fg=theme.TEXT,
            padx=int(round(22 * k)), pady=int(round(14 * k)),
            spacing1=2, spacing3=2, font=fonts["log"], insertwidth=0,
            cursor="arrow", selectbackground="#cfe8ff",
            inactiveselectbackground="#e8eef8")
        self.text.grid(row=0, column=0, sticky="nsew")
        self.sb = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=self._on_yscroll)

        self.text.tag_configure("rx", foreground=theme.TEXT)
        self.text.tag_configure("tx", foreground="#1d4ed8")
        self.text.tag_configure("sys", foreground=theme.MUTED)
        self.text.tag_configure("ts", foreground=theme.FAINT)
        self.text.tag_configure("hit", background="#dbeafe")
        self.text.tag_configure("cur", background="#93c5fd")

        self.empty = EmptyState(self, fonts, bg=bg)
        self.empty.place(relx=0.5, rely=0.5, anchor="center")

        self.bind("<Configure>", self._on_resize)
        self.text.bind("<Enter>", self._bind_wheel)
        self.text.bind("<Leave>", self._unbind_wheel)
        self.text.bind("<Control-c>", self._copy_selection)
        self.text.bind("<MouseWheel>", self._wheel)
        self.text.bind("<Button-4>", lambda _e: self.text.yview_scroll(-3, "units"))
        self.text.bind("<Button-5>", lambda _e: self.text.yview_scroll(3, "units"))

    def _on_resize(self, event) -> None:
        if event.widget is not self:
            return
        self.empty.set_compact(event.height < int(round(130 * self._k)))

    # ---- scrollbar helpers
    def _on_yscroll(self, first: str, last: str) -> None:
        self.sb.set(first, last)
        need = bool(self.records) and not (float(first) <= 0.0 and float(last) >= 1.0)
        if need and not self._sb_on:
            self.sb.grid(row=0, column=1, sticky="ns")
            self._sb_on = True
        elif not need and self._sb_on:
            self.sb.grid_remove()
            self._sb_on = False

    def _bind_wheel(self, _e=None) -> None:
        self.text.bind_all("<MouseWheel>", self._wheel)

    def _unbind_wheel(self, _e=None) -> None:
        self.text.unbind_all("<MouseWheel>")

    def _wheel(self, event) -> None:
        self.text.yview_scroll(-3 if event.delta > 0 else 3, "units")

    def _copy_selection(self, _e=None) -> str:
        try:
            content = self.text.get("sel.first", "sel.last")
        except tk.TclError:
            content = ""
        if content:
            self.clipboard_clear()
            self.clipboard_append(content)
        return "break"

    # ---- records
    @staticmethod
    def _stamp() -> str:
        now = datetime.now()
        return now.strftime("%H:%M:%S.") + f"{now.microsecond // 1000:03d}"

    def _write(self, rec: dict) -> None:
        kind = rec["kind"]
        tag = kind if kind in ("rx", "tx", "sys") else "rx"
        prefix = "→ " if tag == "tx" else ("· " if tag == "sys" else "")
        self.text.configure(state="normal")
        if self._show_ts:
            self.text.insert("end", rec["stamp"] + "  ", "ts")
        self.text.insert("end", prefix + rec["text"] + "\n", (tag,))
        self.text.configure(state="disabled")

    def _rebuild(self) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")
        for rec in self.records:
            self._write(rec)

    def _after_change(self) -> None:
        if self.records:
            self.empty.place_forget()
            self._on_yscroll(*self.text.yview())
        else:
            self.sb.grid_remove()
            self._sb_on = False
            self.empty.place(relx=0.5, rely=0.5, anchor="center")
        if self._autoscroll:
            self.text.see("end")
        if self._term:
            self.search(self._term, keep_scroll=True)
        if self._on_change is not None:
            self._on_change()

    def append(self, kind: str, text: str) -> None:
        text = str(text).rstrip("\r\n")
        if not text.strip():
            return
        rec = {"kind": kind, "text": text, "stamp": self._stamp()}
        self.records.append(rec)
        if len(self.records) > self.MAX_RECORDS:
            self.records = self.records[-self.KEEP_RECORDS:]
            self._rebuild()
        else:
            self._write(rec)
        self._after_change()

    def append_sys(self, text: str) -> None:
        self.append("sys", text)

    def clear(self) -> None:
        self.records.clear()
        self._term = ""
        self._hits = []
        self._hit_idx = -1
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")
        self._after_change()

    def is_empty(self) -> bool:
        return not self.records

    def export_text(self) -> str:
        lines = []
        for rec in self.records:
            kind = {"rx": "RX", "tx": "TX"}.get(rec["kind"], "SYS")
            lines.append(f"[{rec['stamp']}] {kind}  {rec['text']}")
        return "\n".join(lines)

    def set_timestamp(self, flag: bool) -> None:
        flag = bool(flag)
        if flag == self._show_ts:
            return
        self._show_ts = flag
        self._rebuild()
        if self._autoscroll:
            self.text.see("end")
        if self._term:
            self.search(self._term, keep_scroll=True)

    def set_autoscroll(self, flag: bool) -> None:
        self._autoscroll = bool(flag)

    def set_empty_hint(self, sub: str) -> None:
        self.empty.set_text(sub=sub)

    # ---- search
    def search(self, term: str, keep_scroll: bool = False) -> int:
        term = (term or "").strip()
        self._term = term
        self.text.tag_remove("hit", "1.0", "end")
        self.text.tag_remove("cur", "1.0", "end")
        self._hits = []
        self._hit_idx = -1
        if not term or not self.records:
            return 0
        start = "1.0"
        while True:
            pos = self.text.search(term, start, stopindex="end", nocase=True)
            if not pos:
                break
            end = f"{pos}+{len(term)}c"
            self.text.tag_add("hit", pos, end)
            self._hits.append((pos, end))
            start = end
        if self._hits:
            self._hit_idx = 0
            self.text.tag_add("cur", *self._hits[0])
            if not keep_scroll or self._autoscroll:
                self.text.see(self._hits[0][0])
        return len(self._hits)

    def next_hit(self) -> int:
        if not self._hits:
            return -1
        self.text.tag_remove("cur", "1.0", "end")
        self._hit_idx = (self._hit_idx + 1) % len(self._hits)
        pos, end = self._hits[self._hit_idx]
        self.text.tag_add("cur", pos, end)
        self.text.see(pos)
        return self._hit_idx

    @property
    def hit_count(self) -> int:
        return len(self._hits)


# ====================================================================== composer

class Composer(tk.Frame):
    """发送输入区：多行文本 + 占位文案；Enter 发送 / Shift+Enter 换行。"""

    def __init__(self, master: tk.Misc, fonts: dict,
                 on_change: Callable[[bool], None] | None = None,
                 on_send: Callable[[], None] | None = None,
                 placeholder: str = "输入要发送的内容…",
                 bg: str = theme.CARD) -> None:
        super().__init__(master, bg=bg)
        self._k = scale_factor(self)
        self._fonts = fonts
        self._on_change = on_change
        self._on_send = on_send
        self._placeholder = placeholder
        self._showing_ph = False
        self._loading = False
        k = self._k
        self.text = tk.Text(self, height=1, wrap="word", relief="flat", bd=0,
                            highlightthickness=0, bg=bg, fg=theme.TEXT,
                            font=fonts["body"], insertbackground=theme.TEXT,
                            padx=int(round(22 * k)), pady=int(round(16 * k)),
                            spacing1=2, spacing3=2, undo=True)
        self.text.pack(fill="both", expand=True)
        self.ph = tk.Label(self, text=placeholder, bg=bg, fg="#9aa4b5",
                           font=fonts["body"], cursor="xterm")
        self.ph.place(x=int(round(24 * k)), y=int(round(17 * k)))
        self.ph.bind("<Button-1>", lambda _e: self.focus_end())
        self.text.bind("<Return>", self._on_return)
        self.text.bind("<KP_Enter>", self._on_return)
        self.text.bind("<<Modified>>", self._on_modified)
        self.text.bind("<FocusIn>", lambda _e: self._sync_placeholder())
        self.text.bind("<FocusOut>", lambda _e: self._sync_placeholder())
        self._sync_placeholder()

    def _real_text(self) -> str:
        if self._showing_ph:
            return ""
        return self.text.get("1.0", "end-1c")

    def _sync_placeholder(self) -> None:
        empty = not self._real_text().strip() if not self._showing_ph else True
        if empty:
            self.ph.place(x=int(round(24 * self._k)), y=int(round(17 * self._k)))
        else:
            self.ph.place_forget()

    def set_placeholder(self, text: str) -> None:
        self._placeholder = text
        self.ph.configure(text=text)
        self._sync_placeholder()

    def _on_modified(self, _e=None) -> None:
        if self._loading:
            return
        self._sync_placeholder()
        if self._on_change is not None:
            self._on_change(bool(self._real_text().strip()))
        try:
            self.text.edit_modified(False)
        except tk.TclError:
            pass

    def _on_return(self, event) -> str | None:
        if event is not None and (event.state & 0x0001):     # Shift -> 换行
            return None
        if self._on_send is not None:
            self._on_send()
        return "break"

    def get_text(self) -> str:
        return "" if self._showing_ph else self.text.get("1.0", "end-1c")

    def set_text(self, value: str) -> None:
        self._loading = True
        try:
            self.text.delete("1.0", "end")
            if value:
                self.text.insert("1.0", value)
            self.text.edit_modified(False)
        finally:
            self._loading = False
        self._showing_ph = False
        self._sync_placeholder()
        if self._on_change is not None:
            self._on_change(bool(self.get_text().strip()))

    def clear(self) -> None:
        self.set_text("")

    def focus_end(self) -> None:
        try:
            self.text.focus_set()
            self.text.mark_set("insert", "end-1c")
            self.text.see("insert")
        except tk.TclError:
            pass


# ====================================================================== status bar

class StatusBar(tk.Frame):
    """页内状态栏：蓝底标签 + 灰色提示文案。"""

    def __init__(self, master: tk.Misc, fonts: dict, bg: str = theme.BG) -> None:
        super().__init__(master, bg=bg)
        k = scale_factor(self)
        self._k = k
        self._bg = bg
        tk.Frame(self, bg=theme.BORDER, height=1).pack(fill="x")
        h = int(round(24 * k))
        row = tk.Frame(self, bg=bg, height=h)
        row.pack(fill="x")
        row.pack_propagate(False)
        self.tag_lbl = tk.Label(row, text="等待连接", bg=theme.BLUE, fg="#ffffff",
                                font=fonts["small"], padx=int(round(12 * k)))
        self.tag_lbl.pack(side="left", fill="y")
        self.msg_lbl = tk.Label(row, text="", bg=bg, fg="#5f7389",
                                font=fonts["small"], anchor="w")
        self.msg_lbl.pack(side="left", fill="x", expand=True,
                          padx=(int(round(12 * k)), int(round(12 * k))))

    def set_tag(self, text: str, color: str | None = None) -> None:
        self.tag_lbl.configure(text=text, bg=color or theme.BLUE)

    def set_message(self, text: str, color: str | None = None) -> None:
        self.msg_lbl.configure(text=text, fg=color or "#5f7389")


# ====================================================================== command card + quick panel

class CommandCard(tk.Canvas):
    """快捷指令卡片：390×76，标题 + 标签/内容 + 填入/发送/更多。"""

    def __init__(self, master: tk.Misc, command: dict, fonts: dict,
                 bg: str = theme.BG, on_fill=None, on_send=None, on_more=None,
                 k: float | None = None) -> None:
        self._k = k or scale_factor(master)
        kk = self._k
        super().__init__(master, height=int(round(76 * kk)), bg=bg,
                         highlightthickness=0, bd=0)
        self.command = command
        self._fonts = fonts
        self._bg = bg
        self._on_fill = on_fill
        self._on_send = on_send
        self._on_more = on_more
        self._hover = False
        self._leave_job = None
        self._payload_full = command.get("payload", "")

        self._inner = tk.Frame(self, bg=theme.CARD_SOFT)
        self._win = self.create_window(0, 0, window=self._inner, anchor="nw")

        self.title_lbl = tk.Label(self._inner, text=command.get("title", ""),
                                  bg=theme.CARD_SOFT, fg=theme.TEXT,
                                  font=fonts["h3"], anchor="w")
        self.title_lbl.pack(fill="x")
        self.row = tk.Frame(self._inner, bg=theme.CARD_SOFT)
        self.row.pack(fill="x", pady=(int(round(5 * kk)), 0))

        tag_text = "HEX" if command.get("mode") == qc.MODE_HEX else "文本"
        self.tag = tk.Label(self.row, text=tag_text, bg=theme.SOFT, fg=theme.MUTED,
                            font=fonts["tiny"], padx=int(round(5 * kk)),
                            pady=int(round(1 * kk)))
        self.tag.pack(side="left")

        self._actions = tk.Frame(self.row, bg=theme.CARD_SOFT)
        self._actions.pack(side="right")
        self._code_font = _make_font(self, (fonts["mono"], 8))
        code_font = self._code_font
        self.code_lbl = tk.Label(self.row, text=self._payload_full,
                                 bg=theme.CARD_SOFT, fg="#33415c",
                                 font=code_font, anchor="w")
        self.code_lbl.pack(side="left", fill="x", expand=True,
                           padx=(int(round(8 * kk)), int(round(8 * kk))))

        self.fill_btn = ChipButton(
            self._actions, text="填入发送框", icon="download", variant="ghost",
            font=fonts["tiny"], bg=theme.CARD_SOFT, height=26, radius=6,
            padx=5, gap=4, icon_size=13,
            command=lambda: self._fire(self._on_fill))
        self.fill_btn.pack(side="left", padx=(0, int(round(4 * kk))))
        self.send_btn = ChipButton(
            self._actions, text="发送", icon="send", variant="card",
            font=fonts["tiny"], bg=theme.CARD_SOFT, height=26, radius=7,
            padx=9, gap=4, icon_size=13,
            command=lambda: self._fire(self._on_send))
        self.send_btn.pack(side="left", padx=(0, int(round(2 * kk))))
        self.more_btn = IconBtn(self._actions, icon="more", variant="ghost",
                                size=24, icon_size=16, bg=theme.CARD_SOFT,
                                command=lambda: self._fire(self._on_more, self.more_btn))
        self.more_btn.pack(side="left")

        self.bind("<Configure>", self._on_configure)
        self.bind("<Destroy>", self._on_destroy, add="+")
        self.row.bind("<Configure>", lambda _e: self._fit_code())
        for w in self._hover_widgets():
            w.bind("<Enter>", self._on_enter, add="+")
            w.bind("<Leave>", self._on_leave, add="+")

    def _hover_widgets(self) -> list[tk.Misc]:
        return [self, self._inner, self.title_lbl, self.row, self.tag,
                self.code_lbl, self._actions, self.fill_btn, self.send_btn,
                self.more_btn]

    def _fire(self, cb, *extra) -> None:
        if cb is not None:
            cb(self.command, *extra)

    def _on_destroy(self, event) -> None:
        if event.widget is not self:
            return
        if self._leave_job is not None:
            try:
                self.after_cancel(self._leave_job)
            except tk.TclError:
                pass
            self._leave_job = None

    def _on_configure(self, event) -> None:
        w, h = event.width, event.height
        k = self._k
        self.delete("bg")
        fill = theme.CARD if self._hover else theme.CARD_SOFT
        border = "#c7d7f2" if self._hover else "#e4ebf6"
        draw_round_rect(self, 0, 0, w - 1, h - 1, 10 * k, fill, border, 1,
                        tags=("bg",))
        left = int(round(13 * k))
        top = int(round(10 * k))
        iw = max(10, w - left - int(round(10 * k)))
        ih = max(10, h - top - int(round(9 * k)))
        self.coords(self._win, left, top)
        self.itemconfigure(self._win, width=iw, height=ih)
        self.tag_lower("bg")
        self._fit_code()

    def _fit_code(self) -> None:
        k = self._k
        avail = (self.row.winfo_width() - self.tag.winfo_reqwidth()
                 - self._actions.winfo_reqwidth() - int(round(16 * k)))
        if avail <= 8:
            return
        text = self._payload_full
        f = self._code_font
        if f.measure(text) <= avail:
            self.code_lbl.configure(text=text)
            return
        ell = "…"
        cut = text
        while cut and f.measure(cut + ell) > avail:
            cut = cut[:-1]
        self.code_lbl.configure(text=(cut + ell) if cut else ell)

    def _set_hover(self, on: bool) -> None:
        on = bool(on)
        if on == self._hover:
            return
        self._hover = on
        k = self._k
        fill = theme.CARD if on else theme.CARD_SOFT
        w, h = self.winfo_width(), self.winfo_height()
        self.delete("bg")
        draw_round_rect(self, 0, 0, max(1, w - 1), max(1, h - 1), 10 * k, fill,
                        "#c7d7f2" if on else "#e4ebf6", 1, tags=("bg",))
        self.tag_lower("bg")
        for widget in (self._inner, self.title_lbl, self.row, self.code_lbl,
                       self._actions):
            widget.configure(bg=fill)
        self.fill_btn.set_bg(fill)
        self.send_btn.set_bg(fill)
        self.more_btn.set_bg(fill)

    def _on_enter(self, _e=None) -> None:
        if self._leave_job is not None:
            try:
                self.after_cancel(self._leave_job)
            except tk.TclError:
                pass
            self._leave_job = None
        self._set_hover(True)

    def _on_leave(self, _e=None) -> None:
        if self._leave_job is not None:
            return
        self._leave_job = self.after(35, self._check_leave)

    def _check_leave(self) -> None:
        self._leave_job = None
        try:
            px, py = self.winfo_pointerxy()
            x0, y0 = self.winfo_rootx(), self.winfo_rooty()
            inside = (x0 <= px < x0 + self.winfo_width()
                      and y0 <= py < y0 + self.winfo_height())
        except tk.TclError:
            inside = False
        self._set_hover(inside)

    def set_send_enabled(self, flag: bool) -> None:
        self.send_btn.set_enabled(bool(flag))


class AddCommandButton(tk.Canvas):
    """「+ 新增命令」整行按钮。"""

    def __init__(self, master: tk.Misc, fonts: dict, bg: str = theme.BG,
                 command=None, k: float | None = None) -> None:
        self._k = k or scale_factor(master)
        super().__init__(master, height=int(round(38 * self._k)), bg=bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._fonts = fonts
        self._bg = bg
        self._command = command
        self._hover = False
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", self._click)

    def _draw(self) -> None:
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 2 or h <= 2:
            return
        k = self._k
        self.delete("all")
        fill = "#eef4ff" if self._hover else ""
        border = "#93b4f5" if self._hover else "#c7d5ea"
        draw_round_rect(self, 0, 0, w - 1, h - 1, 9 * k, fill, border, 1)
        fg = theme.ACCENT if self._hover else theme.MUTED
        f = _make_font(self, self._fonts["small"])
        tw = f.measure("新增命令")
        isz = int(round(14 * k))
        gap = int(round(6 * k))
        total = isz + gap + tw
        cx = (w - total) / 2.0
        cy = h / 2.0
        draw_icon(self, "plus", cx, cy - isz / 2.0, isz, fg)
        self.create_text(cx + isz + gap, cy, text="新增命令", anchor="w",
                         fill=fg, font=f)

    def _set_hover(self, on: bool) -> None:
        self._hover = bool(on)
        self._draw()

    def _click(self, event) -> None:
        if self._command and 0 <= event.x <= self.winfo_width() and \
                0 <= event.y <= self.winfo_height():
            self._command()


class QuickPanel(tk.Frame):
    """右侧快捷输入面板：分组页签 + 指令卡片列表 + 新增按钮 + 底部提示。"""

    def __init__(self, master: tk.Misc, fonts: dict, bg: str = theme.BG) -> None:
        super().__init__(master, bg=bg)
        self._k = scale_factor(self)
        self._fonts = fonts
        self._bg = bg
        self.data: dict | None = None
        self.active_group: str | None = None
        self.cards: list[CommandCard] = []
        self._connected = False
        self.callbacks: dict = {}
        k = self._k

        self.header = tk.Frame(self, bg=bg, height=int(round(46 * k)))
        self.header.pack(fill="x")
        self.header.pack_propagate(False)
        self.tabs = SegTabs(self.header, [], variant="underline", bg=bg,
                            font=fonts["body"], command=self._on_tab, gap=24)
        self.tabs.pack(side="left", fill="y", padx=(int(round(22 * k)), 0))
        self.plus_btn = IconBtn(self.header, icon="plus", variant="ghost",
                                size=26, icon_size=16, bg=bg,
                                command=self._on_add_group)
        self.plus_btn.pack(side="right", padx=(0, int(round(14 * k))))
        tk.Frame(self, bg=theme.HAIRLINE, height=1).pack(fill="x")

        self.list_frame = tk.Frame(self, bg=bg)
        self.list_frame.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(self.list_frame, bg=bg, highlightthickness=0, bd=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self._sb = ttk.Scrollbar(self.list_frame, orient="vertical",
                                 command=self.canvas.yview)
        self._sb_on = False
        self.canvas.configure(yscrollcommand=self._on_yscroll)
        self.inner.bind("<Configure>", self._on_inner)
        self.canvas.bind("<Configure>", self._on_canvas)
        self._bind_wheel(self)
        self._bind_wheel(self.canvas)
        self._bind_wheel(self.inner)

        self.hint = tk.Frame(self, bg=bg)
        self.hint.pack(fill="x", padx=(int(round(22 * k)), 0),
                       pady=(int(round(2 * k)), int(round(14 * k))))
        dot = tk.Label(self.hint, text="●", bg=bg, fg="#b9c6db",
                       font=fonts["tiny"])
        dot.pack(side="left")
        self.hint_lbl = tk.Label(self.hint, text="连接设备后即可发送", bg=bg,
                                 fg=theme.MUTED, font=fonts["small"])
        self.hint_lbl.pack(side="left", padx=(int(round(6 * k)), 0))

    # ---- data
    def set_callbacks(self, **callbacks) -> None:
        self.callbacks = callbacks

    def load(self, data: dict) -> None:
        self.data = data
        groups = data.get("groups", []) if data else []
        ids = [g["id"] for g in groups]
        if self.active_group not in ids:
            active = data.get("active_group") if data else None
            self.active_group = active if active in ids else (ids[0] if ids else None)
        self.reload()

    def reload(self) -> None:
        if self.data is None:
            return
        groups = self.data.get("groups", [])
        ids = [g["id"] for g in groups]
        if self.active_group not in ids:
            self.active_group = ids[0] if ids else None
        items = [{"text": g["name"], "count": len(g.get("commands", []))}
                 for g in groups]
        idx = ids.index(self.active_group) if self.active_group in ids else 0
        self.tabs.set_items(items, idx)

        for child in self.inner.winfo_children():
            child.destroy()
        self.cards = []
        k = self._k
        group = next((g for g in groups if g["id"] == self.active_group), None)
        cmds = group.get("commands", []) if group else []
        if not cmds:
            tk.Label(self.inner, text="暂无命令 · 点击下方「新增命令」添加",
                     bg=self._bg, fg=theme.MUTED, font=self._fonts["small"]).pack(
                pady=int(round(30 * k)))
        else:
            for i, cmd in enumerate(cmds):
                card = CommandCard(
                    self.inner, cmd, self._fonts, bg=self._bg,
                    on_fill=lambda c: self.callbacks.get("on_fill", lambda *_: None)(c),
                    on_send=lambda c: self.callbacks.get("on_send", lambda *_: None)(c),
                    on_more=lambda c, w: self.callbacks.get("on_more", lambda *_: None)(c, w),
                    k=k)
                top = int(round(10 * k)) if i == 0 else 0
                card.pack(fill="x", padx=(int(round(16 * k)), int(round(15 * k))),
                          pady=(top, int(round(9 * k))))
                card.set_send_enabled(self._connected)
                self.cards.append(card)
                self._bind_wheel(card)
                for w in card._hover_widgets():
                    self._bind_wheel(w)
        add_top = int(round(10 * k)) if not cmds else int(round(1 * k))
        self.add_btn = AddCommandButton(
            self.inner, self._fonts, bg=self._bg,
            command=lambda: self.callbacks.get("on_add_cmd", lambda: None)(), k=k)
        self.add_btn.pack(fill="x", padx=(int(round(16 * k)), int(round(15 * k))),
                          pady=(add_top, int(round(8 * k))))
        self._bind_wheel(self.add_btn)
        self.inner.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._sync_sb()

    def set_connected(self, flag: bool) -> None:
        self._connected = bool(flag)
        for card in self.cards:
            card.set_send_enabled(self._connected)
        self.hint_lbl.configure(
            text="已连接，可直接发送" if self._connected else "连接设备后即可发送")

    # ---- scroll
    def _bind_wheel(self, widget: tk.Misc) -> None:
        widget.bind("<MouseWheel>", self._wheel, add="+")
        widget.bind("<Button-4>", lambda _e: self.canvas.yview_scroll(-3, "units"), add="+")
        widget.bind("<Button-5>", lambda _e: self.canvas.yview_scroll(3, "units"), add="+")

    def _wheel(self, event) -> None:
        self.canvas.yview_scroll(-3 if event.delta > 0 else 3, "units")

    def _on_inner(self, _e=None) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._sync_sb()

    def _on_canvas(self, event) -> None:
        self.canvas.itemconfigure(self._win, width=event.width)
        self._sync_sb()

    def _on_yscroll(self, first: str, last: str) -> None:
        self._sb.set(first, last)

    def _sync_sb(self) -> None:
        try:
            need = self.inner.winfo_reqheight() > self.canvas.winfo_height() + 2
        except tk.TclError:
            need = False
        if need and not self._sb_on:
            self._sb.pack(side="right", fill="y")
            self._sb_on = True
        elif not need and self._sb_on:
            self._sb.pack_forget()
            self._sb_on = False
            self.canvas.yview_moveto(0)

    # ---- events
    def _on_tab(self, index: int) -> None:
        if not self.data:
            return
        groups = self.data.get("groups", [])
        if not (0 <= index < len(groups)):
            return
        gid = groups[index]["id"]
        if gid == self.active_group:
            return
        self.active_group = gid
        self.data["active_group"] = gid
        self.reload()
        cb = self.callbacks.get("on_group_change")
        if cb:
            cb(gid)

    def _on_add_group(self) -> None:
        cb = self.callbacks.get("on_add_group")
        if cb:
            cb()

    def _on_add_cmd(self) -> None:
        cb = self.callbacks.get("on_add_cmd")
        if cb:
            cb()


# ====================================================================== dialogs

class NameDialog(tk.Toplevel):
    """单行输入弹窗（新建分组等）；result 为字符串或 None。"""

    def __init__(self, parent: tk.Misc, fonts: dict, title: str, prompt: str,
                 initial: str = "") -> None:
        super().__init__(parent)
        self.result: str | None = None
        self._fonts = fonts
        self._k = scale_factor(parent)
        self.title(title)
        self.configure(bg=theme.CARD)
        apply_app_icon(self)
        self.resizable(False, False)
        k = self._k
        wrap = tk.Frame(self, bg=theme.CARD)
        wrap.pack(fill="both", expand=True, padx=int(round(20 * k)),
                  pady=int(round(16 * k)))
        tk.Label(wrap, text=prompt, bg=theme.CARD, fg=theme.TEXT,
                 font=fonts["small"], anchor="w").pack(fill="x")
        self.var = tk.StringVar(master=self, value=initial)
        self.entry = ttk.Entry(wrap, textvariable=self.var)
        self.entry.pack(fill="x", pady=(int(round(6 * k)), int(round(4 * k))))
        self.err = tk.Label(wrap, text="", bg=theme.CARD, fg=theme.RED,
                            font=fonts["tiny"], anchor="w")
        self.err.pack(fill="x")
        row = tk.Frame(wrap, bg=theme.CARD)
        row.pack(fill="x", pady=(int(round(8 * k)), 0))
        RoundButton(row, text="取消", style="Secondary.TButton",
                    command=self._cancel).pack(side="right")
        RoundButton(row, text="确定", style="Primary.TButton",
                    command=self._ok).pack(side="right", padx=(0, int(round(8 * k))))
        self.bind("<Return>", lambda _e: self._ok())
        self.bind("<Escape>", lambda _e: self._cancel())
        self.transient(parent.winfo_toplevel())
        center_on_parent(self, parent.winfo_toplevel(),
                         int(round(360 * k)), int(round(150 * k)))
        self.grab_set()
        self.entry.focus_set()
        self.entry.select_range(0, "end")
        self.wait_window(self)

    def _ok(self) -> None:
        text = self.var.get().strip()
        if not text:
            self.err.configure(text="名称不能为空")
            return
        self.result = text
        self.destroy()

    def _cancel(self) -> None:
        self.result = None
        self.destroy()


class CommandDialog(tk.Toplevel):
    """新增 / 编辑快捷命令；result 为 {title, mode, payload} 或 None。"""

    def __init__(self, parent: tk.Misc, fonts: dict, title: str = "新增命令",
                 initial: dict | None = None) -> None:
        super().__init__(parent)
        self.result: dict | None = None
        self._fonts = fonts
        self._k = scale_factor(parent)
        self.title(title)
        self.configure(bg=theme.CARD)
        apply_app_icon(self)
        self.resizable(False, False)
        k = self._k
        wrap = tk.Frame(self, bg=theme.CARD)
        wrap.pack(fill="both", expand=True, padx=int(round(20 * k)),
                  pady=int(round(14 * k)))
        initial = initial or {}

        tk.Label(wrap, text="标题", bg=theme.CARD, fg=theme.TEXT_SOFT,
                 font=fonts["small"], anchor="w").pack(fill="x")
        self.title_var = tk.StringVar(master=self, value=initial.get("title", ""))
        self.title_entry = ttk.Entry(wrap, textvariable=self.title_var)
        self.title_entry.pack(fill="x", pady=(int(round(5 * k)), int(round(10 * k))))

        tk.Label(wrap, text="数据格式", bg=theme.CARD, fg=theme.TEXT_SOFT,
                 font=fonts["small"], anchor="w").pack(fill="x")
        mode = initial.get("mode", qc.MODE_TEXT)
        self.mode_tabs = SegTabs(
            wrap, [{"text": "文本"}, {"text": "HEX"}], variant="pill",
            value=1 if mode == qc.MODE_HEX else 0, bg=theme.CARD,
            font=fonts["small"], height=31, stretch=True)
        self.mode_tabs.pack(fill="x", pady=(int(round(5 * k)), int(round(4 * k))))
        self.hint = tk.Label(
            wrap, text="文本按 UTF-8 发送；HEX 用空格分隔，如 01 02 AB",
            bg=theme.CARD, fg="#8a94a6", font=fonts["tiny"], anchor="w",
            wraplength=int(round(396 * k)), justify="left")
        self.hint.pack(fill="x", pady=(0, int(round(8 * k))))

        tk.Label(wrap, text="发送内容", bg=theme.CARD, fg=theme.TEXT_SOFT,
                 font=fonts["small"], anchor="w").pack(fill="x")
        box = tk.Frame(wrap, bg=theme.FIELD_BG, highlightbackground=theme.BORDER,
                       highlightthickness=1)
        box.pack(fill="x", pady=(int(round(5 * k)), 0))
        self.content = tk.Text(box, height=3, wrap="char", relief="flat", bd=0,
                               highlightthickness=0, bg=theme.FIELD_BG, fg=theme.TEXT,
                               font=fonts["log"], padx=int(round(8 * k)),
                               pady=int(round(6 * k)), insertbackground=theme.TEXT)
        self.content.pack(fill="both", expand=True)
        if initial.get("payload"):
            self.content.insert("1.0", initial["payload"])

        self.err = tk.Label(wrap, text="", bg=theme.CARD, fg=theme.RED,
                            font=fonts["tiny"], anchor="w")
        self.err.pack(fill="x", pady=(int(round(4 * k)), 0))
        row = tk.Frame(wrap, bg=theme.CARD)
        row.pack(fill="x", pady=(int(round(6 * k)), 0))
        RoundButton(row, text="取消", style="Secondary.TButton",
                    command=self._cancel).pack(side="right")
        RoundButton(row, text="保存", style="Primary.TButton",
                    command=self._ok).pack(side="right", padx=(0, int(round(8 * k))))
        self.bind("<Escape>", lambda _e: self._cancel())
        self.transient(parent.winfo_toplevel())
        center_on_parent(self, parent.winfo_toplevel(),
                         int(round(440 * k)), int(round(392 * k)))
        self.grab_set()
        self.title_entry.focus_set()
        self.wait_window(self)

    def _ok(self) -> None:
        title = self.title_var.get().strip() or "未命名命令"
        mode = qc.MODE_HEX if self.mode_tabs.get() == 1 else qc.MODE_TEXT
        payload = self.content.get("1.0", "end-1c").strip()
        ok, msg = qc.validate(mode, payload)
        if not ok:
            self.err.configure(text=msg)
            return
        self.result = {"title": title, "mode": mode, "payload": payload}
        self.destroy()

    def _cancel(self) -> None:
        self.result = None
        self.destroy()


class DevicePickerDialog(tk.Toplevel):
    """选择串口设备：设备列表 + 刷新 + 确定/取消。result 为端口名或 None。"""

    def __init__(self, parent: tk.Misc, fonts: dict, ports: list[tuple[str, str]],
                 current: str = "", on_refresh=None) -> None:
        super().__init__(parent)
        self.result: str | None = None
        self._fonts = fonts
        self._k = scale_factor(parent)
        self._on_refresh = on_refresh
        self._ports: list[tuple[str, str]] = list(ports)
        self.title("选择串口设备")
        self.configure(bg=theme.CARD)
        apply_app_icon(self)
        self.resizable(False, False)
        k = self._k
        wrap = tk.Frame(self, bg=theme.CARD)
        wrap.pack(fill="both", expand=True, padx=int(round(20 * k)),
                  pady=int(round(14 * k)))
        tk.Label(wrap, text="串口设置", bg=theme.CARD, fg=theme.TEXT,
                 font=fonts["h3"], anchor="w").pack(fill="x")
        tk.Label(wrap, text="选择要连接的串口设备；插拔设备后可点「刷新」重新扫描",
                 bg=theme.CARD, fg=theme.MUTED, font=fonts["small"],
                 anchor="w").pack(fill="x", pady=(int(round(3 * k)), int(round(8 * k))))

        box = tk.Frame(wrap, bg=theme.FIELD_BG, highlightbackground=theme.BORDER,
                       highlightthickness=1)
        box.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(box, height=7, activestyle="none", relief="flat",
                                  bd=0, highlightthickness=0, bg=theme.CARD,
                                  fg=theme.TEXT, font=fonts["body"],
                                  selectbackground=theme.SOFT,
                                  selectforeground=theme.TEXT,
                                  exportselection=False)
        self.listbox.pack(side="left", fill="both", expand=True,
                          padx=int(round(6 * k)), pady=int(round(6 * k)))
        sb = ttk.Scrollbar(box, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=sb.set)
        self.empty_lbl = tk.Label(wrap, text="", bg=theme.CARD, fg=theme.AMBER,
                                  font=fonts["small"], anchor="w")

        row = tk.Frame(wrap, bg=theme.CARD)
        row.pack(fill="x", pady=(int(round(8 * k)), 0))
        RoundButton(row, text="取消", style="Secondary.TButton",
                    command=self._cancel).pack(side="right")
        RoundButton(row, text="确定", style="Primary.TButton",
                    command=self._ok).pack(side="right", padx=(0, int(round(8 * k))))
        RoundButton(row, text="刷新", style="Secondary.TButton",
                    command=self._refresh).pack(side="left")

        self.listbox.bind("<Double-Button-1>", lambda _e: self._ok())
        self.bind("<Return>", lambda _e: self._ok())
        self.bind("<Escape>", lambda _e: self._cancel())
        self._fill(current)
        self.transient(parent.winfo_toplevel())
        center_on_parent(self, parent.winfo_toplevel(),
                         int(round(440 * k)), int(round(330 * k)))
        self.grab_set()
        self.listbox.focus_set()
        self.wait_window(self)

    def _fill(self, current: str = "") -> None:
        self.listbox.delete(0, "end")
        for dev, desc in self._ports:
            self.listbox.insert("end", f"{dev}    {desc}")
        if self._ports:
            sel = 0
            for i, (dev, _d) in enumerate(self._ports):
                if dev == current:
                    sel = i
                    break
            self.listbox.selection_set(sel)
            self.listbox.see(sel)
            self.empty_lbl.configure(text="")
        else:
            self.empty_lbl.configure(text="未发现串口设备，插入设备后点「刷新」")
        if self.empty_lbl.cget("text"):
            self.empty_lbl.pack(fill="x", pady=(int(round(4 * self._k)), 0))

    def _refresh(self) -> None:
        if self._on_refresh is not None:
            try:
                self._ports = list(self._on_refresh())
            except Exception:
                self._ports = []
        cur = self.result or ""
        self._fill(cur)

    def _ok(self) -> None:
        sel = self.listbox.curselection()
        if not sel or not self._ports:
            self.empty_lbl.configure(text="请先选择一个串口设备")
            self.empty_lbl.pack(fill="x", pady=(int(round(4 * self._k)), 0))
            return
        self.result = self._ports[int(sel[0])][0]
        self.destroy()

    def _cancel(self) -> None:
        self.result = None
        self.destroy()
