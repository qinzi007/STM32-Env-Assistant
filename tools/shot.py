"""开发自检：启动界面并截图，用于检查布局（不参与打包）。"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.wincap import capture as win_capture  # noqa: E402

from app.ui.app import App  # noqa: E402
from main import _enable_dpi_awareness  # noqa: E402

_enable_dpi_awareness()

OUT = ROOT / "tools" / "shot.png"


def top_window(hwnd: int) -> int:
    return ctypes.windll.user32.GetAncestor(hwnd, 2)  # GA_ROOT


def rect_of(hwnd: int) -> tuple[int, int, int, int]:
    r = wt.RECT()
    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def main() -> int:
    app = App()
    app.update()
    app.lift()
    app.attributes("-topmost", True)

    step = {"i": 0}
    shots = [("tab1", 0), ("tab2", 1), ("tab_src", 2), ("tab3", 3), ("tab4", 4),
             ("tab5", 5, 0), ("tab5_health", 5, 1)]

    def capture() -> None:
        if step["i"] < len(shots):
            shot = shots[step["i"]]
            name, idx = shot[0], shot[1]
            app.nb.select(idx)
            if len(shot) > 2:
                app.page_res.nb.select(shot[2])
            app.update()
            hwnd = top_window(app.winfo_id())
            win_capture(hwnd, ROOT / "tools" / f"shot_{name}.png")
            step["i"] += 1
            app.after(400, capture)
        else:
            app.destroy()

    app.after(700, capture)
    app.mainloop()
    print("saved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
