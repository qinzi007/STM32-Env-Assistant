"""开发自检：用假串口连上并灌入几条收发记录，截图检查串口助手页新布局（不参与打包）。"""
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
        if app._log_expanded:          # 截图用收纳态，页面更完整
            app._toggle_log()
        app.update()
        panel = app.page_serial
        panel.port_var.set("COM9")
        panel.baud_var.set("115200")
        panel.toggle_port()
        app.update()

        for text in ("AT+GMR", "SDK version: 3.0.5", "OK"):
            panel._on_rx((text + "\r\n").encode("utf-8"))
            app.update()
            time.sleep(0.04)
        panel.composer.set_text("AT+RST")
        panel.send_once()
        fake = panel.link._ser
        if fake is not None and hasattr(fake, "_buf"):
            fake._buf.clear()          # 不回显本次发送，截图更干净
        for _ in range(8):
            app.update()
            time.sleep(0.05)
        hwnd = top_window(app.winfo_id())
        win_capture(hwnd, ROOT / "截图" / "串口助手.png")
        print("saved 截图/串口助手.png")
        app.destroy()

    app.after(1100, go)
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
