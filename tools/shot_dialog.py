"""把主窗口与关于框拼成一张图，用于直观核对弹窗对齐。"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from main import _enable_dpi_awareness  # noqa: E402

_enable_dpi_awareness()

import tkinter as tk  # noqa: E402
from PIL import Image  # noqa: E402

from tools.wincap import capture  # noqa: E402
from app.ui.app import App  # noqa: E402

user32 = ctypes.windll.user32


def hwnd_of(win: tk.Misc) -> int:
    return user32.GetAncestor(win.winfo_id(), 2)


def rect_of(hwnd: int) -> tuple[int, int, int, int]:
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def main() -> int:
    app = App()
    app.update()
    time.sleep(0.5)
    app.update()
    app.on_about()
    app.update()
    time.sleep(0.5)
    app.update()

    dialogs = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]
    if not dialogs:
        print("关于框没打开")
        return 1
    dlg = dialogs[0]

    main_hwnd, dlg_hwnd = hwnd_of(app), hwnd_of(dlg)
    mx0, my0, _, _ = rect_of(main_hwnd)
    dx0, dy0, _, _ = rect_of(dlg_hwnd)

    main_img = capture(main_hwnd, ROOT / "tools" / "_main.png")
    dlg_img = capture(dlg_hwnd, ROOT / "tools" / "_dialog.png")

    # PrintWindow 会把窗口阴影区涂成黑色，裁掉一圈再拼，避免出现黑框
    shadow = 10
    if dlg_img.width > shadow * 2 and dlg_img.height > shadow * 2:
        dlg_img = dlg_img.crop((shadow, shadow, dlg_img.width - shadow,
                                dlg_img.height - shadow))

    canvas = main_img.copy()
    canvas.paste(dlg_img, (dx0 - mx0 + shadow, dy0 - my0 + shadow))
    out = ROOT / "tools" / "shot_dialog_aligned.png"
    canvas.save(out)

    for temp in ("_main.png", "_dialog.png"):
        (ROOT / "tools" / temp).unlink(missing_ok=True)

    print(f"已生成 {out}（{canvas.size[0]}x{canvas.size[1]}）")
    print(f"弹窗相对主窗口偏移：dx={dx0 - mx0}  dy={dy0 - my0}")
    app.destroy()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
