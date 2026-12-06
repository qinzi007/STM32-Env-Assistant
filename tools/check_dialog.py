"""校验弹窗是否居中于主窗口，并截图留证。"""
from __future__ import annotations

import ctypes
import sys
import time
import tkinter as tk
import ctypes.wintypes as wt
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from main import _enable_dpi_awareness  # noqa: E402

_enable_dpi_awareness()

from tools.wincap import capture  # noqa: E402
from app.ui.app import App, TextDialog  # noqa: E402

user32 = ctypes.windll.user32


def rect(win: tk.Misc) -> tuple[int, int, int, int]:
    hwnd = user32.GetAncestor(win.winfo_id(), 2)
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def main() -> int:
    app = App()
    app.update()
    time.sleep(0.4)
    app.update()

    mx0, my0, mx1, my1 = rect(app)
    print(f"主窗口  {mx0},{my0} → {mx1},{my1}  ({mx1 - mx0}x{my1 - my0})")

    app.on_about()
    app.update()
    time.sleep(0.5)
    app.update()

    dialogs = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]
    if not dialogs:
        print("FAIL 没有打开关于框")
        return 1
    dlg = dialogs[0]
    dx0, dy0, dx1, dy1 = rect(dlg)
    w, h = dx1 - dx0, dy1 - dy0
    print(f"关于框  {dx0},{dy0} → {dx1},{dy1}  ({w}x{h})")

    cx_main = (mx0 + mx1) / 2
    cy_main = (my0 + my1) / 2
    cx_dlg = (dx0 + dx1) / 2
    cy_dlg = (dy0 + dy1) / 2
    off_x, off_y = abs(cx_main - cx_dlg), abs(cy_main - cy_dlg)
    print(f"中心偏移  x={off_x:.0f}px  y={off_y:.0f}px")

    capture(user32.GetAncestor(dlg.winfo_id(), 2), ROOT / "tools" / "shot_about.png")

    # 主窗口 + 弹窗的相对位置也截一张，便于肉眼确认
    left, top = min(mx0, dx0) - 8, min(my0, dy0) - 8
    right, bottom = max(mx1, dx1) + 8, max(my1, dy1) + 8
    print(f"相对位置：弹窗左上角距主窗口  dx={dx0 - mx0}  dy={dy0 - my0}")

    ok = off_x <= 2 and off_y <= 2
    print("判定：" + ("居中正确" if ok else "居中偏差过大"))

    # 第二个弹窗：配置预览
    dlg.destroy()
    app.update()
    preview = TextDialog(app, "配置预览", "这是一段用于验证定位的示例文本。\n" * 12)
    app.update()
    time.sleep(0.4)
    app.update()
    px0, py0, px1, py1 = rect(preview)
    off2_x = abs((mx0 + mx1) / 2 - (px0 + px1) / 2)
    off2_y = abs((my0 + my1) / 2 - (py0 + py1) / 2)
    print(f"预览框  {px0},{py0} → {px1},{py1}  中心偏移 x={off2_x:.0f} y={off2_y:.0f}")
    ok = ok and off2_x <= 2 and off2_y <= 2

    app.destroy()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
