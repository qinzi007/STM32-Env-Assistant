"""开发自检：只抓主窗口底部（日志标题栏 + 页脚），用于排版核对。"""
from __future__ import annotations

import ctypes
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.wincap import capture as win_capture  # noqa: E402

from app.ui.app import App  # noqa: E402
from main import _enable_dpi_awareness  # noqa: E402

_enable_dpi_awareness()


def top_window(hwnd: int) -> int:
    return ctypes.windll.user32.GetAncestor(hwnd, 2)


def main() -> int:
    app = App()
    app.update()
    app.lift()
    app.attributes("-topmost", True)

    def capture() -> None:
        app.update()
        hwnd = top_window(app.winfo_id())
        img = win_capture(hwnd, ROOT / "tools" / "shot_full.png")
        w, h = img.size
        img.crop((0, h - 170, w, h)).save(ROOT / "tools" / "shot_logbar.png")
        print("saved", w, h)
        app.destroy()

    app.after(1200, capture)
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
