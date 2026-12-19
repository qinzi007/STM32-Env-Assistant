"""开发自检：用假串口给串口页灌几条消息，截图检查气泡排版（不参与打包）。"""
from __future__ import annotations

import ctypes
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.wincap import capture as win_capture  # noqa: E402

from app.ui.app import App  # noqa: E402
from main import _enable_dpi_awareness  # noqa: E402
from tests.test_serial import install_fake_serial  # noqa: E402

_enable_dpi_awareness()


def top_window(hwnd: int) -> int:
    return ctypes.windll.user32.GetAncestor(hwnd, 2)


def main() -> int:
    install_fake_serial()
    app = App()
    app.update()
    app.lift()
    app.attributes("-topmost", True)

    def go() -> None:
        app.nb.select(3)
        if app._log_expanded:      # 截图用收纳态，页面更完整
            app._toggle_log()
        panel = app.page_serial
        panel.port_var.set("COM9")
        panel.toggle_port()
        for text in ("Hello World", "温度 26.5℃", "R0"):
            panel._on_rx((text + "\r\n").encode("utf-8"))
            app.update()
            time.sleep(0.05)
        panel.send_text.insert("1.0", "AT+VERSION?")
        panel.send_once()
        for _ in range(6):
            app.update()
            time.sleep(0.05)
        hwnd = top_window(app.winfo_id())
        win_capture(hwnd, ROOT / "tools" / "shot_serial_chat.png")
        print("saved")
        app.destroy()

    app.after(1200, go)
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
