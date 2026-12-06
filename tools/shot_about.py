"""截图「关于」对话框，用于检查版本信息展示。"""
from __future__ import annotations

import ctypes
import sys
import time
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from main import _enable_dpi_awareness  # noqa: E402

_enable_dpi_awareness()

from tools.wincap import capture  # noqa: E402
from app.ui.app import App  # noqa: E402


def main() -> int:
    app = App()
    app.update()
    app.on_about()
    app.update()

    dialogs = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]
    if not dialogs:
        print("没有打开关于框")
        return 1
    dlg = dialogs[0]
    dlg.update()
    time.sleep(0.4)
    dlg.update()

    hwnd = ctypes.windll.user32.GetAncestor(dlg.winfo_id(), 2)
    capture(hwnd, ROOT / "tools" / "shot_about.png")
    print("已截图 tools/shot_about.png")
    app.destroy()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
