"""开发探针：打印各区域实际尺寸，用于判断是否需要压缩布局。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from main import _enable_dpi_awareness  # noqa: E402

_enable_dpi_awareness()

from app.ui.app import App  # noqa: E402


def main() -> int:
    app = App()
    app.update()
    app.update_idletasks()

    print("screen      ", app.winfo_screenwidth(), app.winfo_screenheight())
    print("window      ", app.winfo_width(), app.winfo_height(), "geom", app.geometry())
    print("header      ", app.winfo_children()[0].winfo_height())
    print("notebook    ", app.nb.winfo_width(), app.nb.winfo_height())
    for name, page in (("env", app.page_env), ("write", app.page_write), ("run", app.page_run)):
        print(f"page[{name}] inner reqheight", page.inner.winfo_reqheight(),
              "canvas height", page.canvas.winfo_height())
    print("log         ", app.log_text.winfo_width(), app.log_text.winfo_height())
    app.destroy()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
