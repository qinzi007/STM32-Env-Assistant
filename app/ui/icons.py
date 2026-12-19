"""线性图标：全部用 Canvas 图元绘制，24 视窗、圆头描边，随 DPI 缩放。

用法：
    draw_icon(canvas, "search", x, y, size, color)
x/y 为图标左上角，size 为边长（已是物理像素，调用方自行 × scale_factor）。
"""
from __future__ import annotations

import math
import tkinter as tk

from app.ui.roundcard import draw_round_rect


def draw_icon(canvas: tk.Canvas, name: str, x: float, y: float, size: float,
              color: str, width: int | None = None,
              tags: tuple[str, ...] = ()) -> None:
    fn = _ICONS.get(name)
    if fn is None:
        fn = _ICONS["more"]
    s = float(size) / 24.0
    w = width if width is not None else max(1, int(round(size / 11.0)))
    fn(canvas, x, y, s, color, w, tags)


def _coords(x: float, y: float, s: float, pts) -> list[float]:
    out: list[float] = []
    for i, v in enumerate(pts):
        out.append(x + v * s if i % 2 == 0 else y + v * s)
    return out


def _line(cv, x, y, s, color, w, tags, pts, cap="round"):
    cv.create_line(*_coords(x, y, s, pts), fill=color, width=w,
                   capstyle=cap, joinstyle="round", tags=tags)


def _poly(cv, x, y, s, color, w, tags, pts, fill=""):
    cv.create_polygon(*_coords(x, y, s, pts), fill=fill, outline=color,
                      width=w, joinstyle="round", tags=tags)


def _oval(cv, x, y, s, color, w, tags, cx, cy, r, fill=""):
    cv.create_oval(x + (cx - r) * s, y + (cy - r) * s, x + (cx + r) * s,
                   y + (cy + r) * s, outline="" if fill else color, fill=fill,
                   width=w, tags=tags)


def _dot(cv, x, y, s, color, w, tags, cx, cy, r):
    cv.create_oval(x + (cx - r) * s, y + (cy - r) * s, x + (cx + r) * s,
                   y + (cy + r) * s, outline="", fill=color, tags=tags)


def _rrect(cv, x, y, s, color, w, tags, x1, y1, x2, y2, r, fill=""):
    draw_round_rect(cv, x + x1 * s, y + y1 * s, x + x2 * s, y + y2 * s,
                    r * s, fill, color, w, tags=tags)


def _arc(cv, x, y, s, color, w, tags, cx, cy, r, start, extent):
    cv.create_arc(x + (cx - r) * s, y + (cy - r) * s, x + (cx + r) * s,
                  y + (cy + r) * s, start=start, extent=extent, style="arc",
                  outline=color, width=w, tags=tags)


def _wifi(cv, x, y, s, color, w, tags):
    for r in (4.2, 8.2, 12.2):
        _arc(cv, x, y, s, color, w, tags, 12, 19, r, 40, 100)
    _dot(cv, x, y, s, color, w, tags, 12, 18.8, 1.3)


def _history(cv, x, y, s, color, w, tags):
    _arc(cv, x, y, s, color, w, tags, 12, 12, 8, 55, 305)
    _line(cv, x, y, s, color, w, tags, (12, 7.6, 12, 12, 15, 14))
    _line(cv, x, y, s, color, w, tags, (4.4, 6.0, 4.6, 9.8, 8.2, 9.4))


def _sun(cv, x, y, s, color, w, tags):
    _oval(cv, x, y, s, color, w, tags, 12, 12, 3.3)
    for i in range(8):
        a = i * math.pi / 4
        _line(cv, x, y, s, color, w, tags,
              (12 + 5.3 * math.cos(a), 12 + 5.3 * math.sin(a),
               12 + 7.5 * math.cos(a), 12 + 7.5 * math.sin(a)))


def _menu(cv, x, y, s, color, w, tags):
    for yy in (7, 12, 17):
        _line(cv, x, y, s, color, w, tags, (4.5, yy, 19.5, yy))


def _gear(cv, x, y, s, color, w, tags):
    _oval(cv, x, y, s, color, w, tags, 12, 12, 3.1)
    for i in range(8):
        a = i * math.pi / 4
        _line(cv, x, y, s, color, w, tags,
              (12 + 5.4 * math.cos(a), 12 + 5.4 * math.sin(a),
               12 + 7.6 * math.cos(a), 12 + 7.6 * math.sin(a)))


def _search(cv, x, y, s, color, w, tags):
    _oval(cv, x, y, s, color, w, tags, 11, 11, 6.2)
    _line(cv, x, y, s, color, w, tags, (15.6, 15.6, 19.6, 19.6))


def _list_icon(cv, x, y, s, color, w, tags):
    for yy in (7, 12, 17):
        _dot(cv, x, y, s, color, w, tags, 5, yy, 1.05)
        _line(cv, x, y, s, color, w, tags, (8.8, yy, 19.2, yy))


def _chart(cv, x, y, s, color, w, tags):
    _rrect(cv, x, y, s, color, w, tags, 4, 5, 20, 19, 2.4)
    _line(cv, x, y, s, color, w, tags, (7.4, 14.8, 10.8, 11.2, 13.4, 13.6, 17, 9.2))


def _terminal(cv, x, y, s, color, w, tags):
    _line(cv, x, y, s, color, w, tags, (5, 7.2, 10, 12, 5, 16.8))
    _line(cv, x, y, s, color, w, tags, (12.6, 17, 19, 17))


def _panel_left(cv, x, y, s, color, w, tags):
    _rrect(cv, x, y, s, color, w, tags, 4, 5, 20, 19, 2.4)
    _line(cv, x, y, s, color, w, tags, (14.8, 5, 14.8, 19))


def _split_h(cv, x, y, s, color, w, tags):
    _rrect(cv, x, y, s, color, w, tags, 4, 5, 20, 19, 2.4)
    _line(cv, x, y, s, color, w, tags, (4, 14.4, 20, 14.4))


def _split_v(cv, x, y, s, color, w, tags):
    _rrect(cv, x, y, s, color, w, tags, 4, 5, 20, 19, 2.4)
    _line(cv, x, y, s, color, w, tags, (9.6, 5, 9.6, 19))


def _expand(cv, x, y, s, color, w, tags):
    _line(cv, x, y, s, color, w, tags, (9, 4.8, 4.8, 4.8, 4.8, 9))
    _line(cv, x, y, s, color, w, tags, (15, 19.2, 19.2, 19.2, 19.2, 15))
    _line(cv, x, y, s, color, w, tags, (4.8, 15, 4.8, 19.2, 9, 19.2))
    _line(cv, x, y, s, color, w, tags, (19.2, 9, 19.2, 4.8, 15, 4.8))


def _more(cv, x, y, s, color, w, tags):
    for cx in (6, 12, 18):
        _dot(cv, x, y, s, color, w, tags, cx, 12, 1.4)


def _collapse_right(cv, x, y, s, color, w, tags):
    _rrect(cv, x, y, s, color, w, tags, 4, 5, 20, 19, 2.4)
    _line(cv, x, y, s, color, w, tags, (14.2, 5, 14.2, 19))
    _line(cv, x, y, s, color, w, tags, (11.2, 9.4, 8.8, 12, 11.2, 14.6))


def _plug(cv, x, y, s, color, w, tags):
    _line(cv, x, y, s, color, w, tags, (9, 4, 9, 8.4))
    _line(cv, x, y, s, color, w, tags, (15, 4, 15, 8.4))
    _line(cv, x, y, s, color, w, tags, (7, 8.4, 17, 8.4, 17, 11.4))
    _line(cv, x, y, s, color, w, tags,
          (17, 11.4, 16.1, 14.4, 14, 16.3, 12, 17, 10, 16.3, 7.9, 14.4, 7, 11.4))
    _line(cv, x, y, s, color, w, tags, (12, 17, 12, 21))


def _bluetooth(cv, x, y, s, color, w, tags):
    _line(cv, x, y, s, color, w, tags, (7.5, 7.6, 16.5, 16.4, 12, 20.5, 12, 3.5, 16.5, 7.6, 7.5, 16.4))


def _chevron_down(cv, x, y, s, color, w, tags):
    _line(cv, x, y, s, color, w, tags, (6, 9.5, 12, 15.5, 18, 9.5))


def _chevron_up(cv, x, y, s, color, w, tags):
    _line(cv, x, y, s, color, w, tags, (6, 14.5, 12, 8.5, 18, 14.5))


def _scroll(cv, x, y, s, color, w, tags):
    _line(cv, x, y, s, color, w, tags, (8, 6, 12, 3, 16, 6))
    _line(cv, x, y, s, color, w, tags, (8, 18, 12, 21, 16, 18))
    _line(cv, x, y, s, color, w, tags, (12, 3, 12, 21))


def _download(cv, x, y, s, color, w, tags):
    _line(cv, x, y, s, color, w, tags, (12, 3.5, 12, 15))
    _line(cv, x, y, s, color, w, tags, (8, 11, 12, 15, 16, 11))
    _line(cv, x, y, s, color, w, tags, (5, 19.5, 19, 19.5))


def _file_send(cv, x, y, s, color, w, tags):
    _line(cv, x, y, s, color, w, tags,
          (14, 3.5, 7, 3.5, 5, 5.5, 5, 18.5, 7, 20.5, 17, 20.5, 19, 18.5, 19, 8.5, 14, 3.5))
    _line(cv, x, y, s, color, w, tags, (14, 3.5, 14, 8.5, 19, 8.5))
    _line(cv, x, y, s, color, w, tags, (9.5, 14.5, 14.5, 14.5))
    _line(cv, x, y, s, color, w, tags, (12.5, 12, 15, 14.5, 12.5, 17))


def _clear(cv, x, y, s, color, w, tags):
    _oval(cv, x, y, s, color, w, tags, 12, 12, 8)
    _line(cv, x, y, s, color, w, tags, (6.4, 17.6, 17.6, 6.4))


def _sliders(cv, x, y, s, color, w, tags):
    _line(cv, x, y, s, color, w, tags, (4, 7.5, 13, 7.5))
    _oval(cv, x, y, s, color, w, tags, 15.2, 7.5, 2.1)
    _line(cv, x, y, s, color, w, tags, (17.3, 7.5, 20, 7.5))
    _line(cv, x, y, s, color, w, tags, (4, 16.5, 6.5, 16.5))
    _oval(cv, x, y, s, color, w, tags, 8.6, 16.5, 2.1)
    _line(cv, x, y, s, color, w, tags, (10.7, 16.5, 20, 16.5))


def _check(cv, x, y, s, color, w, tags):
    _line(cv, x, y, s, color, w + 1, tags, (5, 12.5, 9.2, 16.5, 19, 7))


def _send(cv, x, y, s, color, w, tags):
    _poly(cv, x, y, s, color, w, tags, (21, 3, 3, 10.5, 10, 14, 14, 21))
    _line(cv, x, y, s, color, w, tags, (21, 3, 10, 14))


def _plus(cv, x, y, s, color, w, tags):
    _line(cv, x, y, s, color, w, tags, (12, 5, 12, 19))
    _line(cv, x, y, s, color, w, tags, (5, 12, 19, 12))


def _empty(cv, x, y, s, color, w, tags):
    _rrect(cv, x, y, s, color, w, tags, 2.8, 4.2, 21.2, 18.2, 3.4)
    _line(cv, x, y, s, color, w, tags, (7.2, 9.2, 12.6, 9.2))
    _line(cv, x, y, s, color, w, tags, (7.2, 12.4, 10.4, 12.4))
    _poly(cv, x, y, s, color, w, tags, (14, 12.9, 18, 14.9, 14, 16.9), fill=color)


_ICONS = {
    "wifi": _wifi,
    "history": _history,
    "sun": _sun,
    "menu": _menu,
    "gear": _gear,
    "search": _search,
    "list": _list_icon,
    "chart": _chart,
    "terminal": _terminal,
    "panel_left": _panel_left,
    "split_h": _split_h,
    "split_v": _split_v,
    "expand": _expand,
    "more": _more,
    "collapse_right": _collapse_right,
    "plug": _plug,
    "bluetooth": _bluetooth,
    "chevron_down": _chevron_down,
    "chevron_up": _chevron_up,
    "scroll": _scroll,
    "download": _download,
    "file_send": _file_send,
    "clear": _clear,
    "sliders": _sliders,
    "check": _check,
    "send": _send,
    "plus": _plus,
    "empty": _empty,
}
