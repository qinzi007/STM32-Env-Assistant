"""弹窗定位工具：让 Toplevel 相对主窗口居中，越界时夹回屏幕内。

注意：Tk 的 geometry 坐标与"客户区"之间隔着标题栏和边框（不同 DPI 下厚度不同），
所以这里先隐藏窗口量一次装饰偏移，再按客户区中心反推位置，避免手动写死偏差。
"""
from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path


def apply_app_icon(window: tk.Misc) -> None:
    """给弹窗套上主窗口的图标，任务栏里不会出现默认的 Tk 羽毛。"""
    bases: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        bases.append(Path(meipass))
    try:
        bases.append(Path(__file__).resolve().parent.parent.parent)
    except Exception:
        pass
    for base in bases:
        ico = base / "assets" / "app.ico"
        try:
            if ico.is_file():
                window.iconbitmap(str(ico))
                return
        except Exception:
            continue


def center_on_parent(dialog: tk.Toplevel, parent: tk.Misc,
                     width: int, height: int, margin: int = 24) -> None:
    try:
        parent.update_idletasks()
        sw, sh = dialog.winfo_screenwidth(), dialog.winfo_screenheight()
    except tk.TclError:
        sw, sh = 1920, 1080

    w = max(320, min(width, sw - margin * 2))
    h = max(240, min(height, sh - margin * 2))

    # 第一段：隐藏状态下量出"窗口装饰"占的偏移
    dialog.withdraw()
    dialog.geometry(f"{w}x{h}+0+0")
    try:
        dialog.update_idletasks()
        frame_dx = dialog.winfo_rootx()
        frame_dy = dialog.winfo_rooty()
    except tk.TclError:
        frame_dx, frame_dy = 8, 31
    if frame_dx < 0 or frame_dx > 80:
        frame_dx = 8
    if frame_dy < 0 or frame_dy > 120:
        frame_dy = 31

    # 目标：客户区中心对齐主窗口客户区中心
    px, py = parent.winfo_rootx(), parent.winfo_rooty()
    pw, ph = parent.winfo_width(), parent.winfo_height()
    if pw <= 1 or ph <= 1:
        pw, ph = parent.winfo_reqwidth(), parent.winfo_reqheight()

    target_x = px + (pw - w) // 2
    target_y = py + (ph - h) // 2

    x = target_x - frame_dx
    y = target_y - frame_dy

    # 夹回屏幕可见区域（按外框算）
    x = max(0, min(x, sw - w - frame_dx))
    y = max(0, min(y, sh - h - frame_dy))

    dialog.geometry(f"{w}x{h}+{x}+{y}")
    dialog.deiconify()
