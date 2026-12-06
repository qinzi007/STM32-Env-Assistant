"""STM32 环境配置助手 — 程序入口（双击运行或打包成 exe）。"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback


def _enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # type: ignore[attr-defined]
    except Exception:
        try:
            import ctypes
            ctypes.windll.user32.SetProcessDPIAware()  # type: ignore[attr-defined]
        except Exception:
            pass


def _run_selftest() -> int:
    """--selftest：把运行环境检查结果写到临时文件，便于排查（无控制台也能用）。"""
    info: dict = {
        "python": sys.version.split()[0],
        "frozen": bool(getattr(sys, "frozen", False)),
        "platform": sys.platform,
    }
    try:
        import tkinter
        info["tkinter"] = str(tkinter.TkVersion)
    except Exception as exc:
        info["tkinter"] = f"缺失：{exc}"

    try:
        from app.core import serial_port as sp
        info["pyserial"] = bool(sp.HAS_SERIAL)
        info["serial_error"] = sp.IMPORT_ERROR
        info["ports"] = [f"{dev} ({desc})" for dev, desc in sp.available_ports()]
        if sp.HAS_SERIAL:
            import serial
            info["serial_version"] = serial.__version__
    except Exception as exc:
        info["pyserial"] = False
        info["serial_error"] = str(exc)

    try:
        from app.core import detect
        info["openocd"] = detect.find_openocd() or {}
        info["cmake"] = detect.find_cmake() or ""
        info["gcc"] = detect.find_gcc() or ""
    except Exception as exc:
        info["detect_error"] = str(exc)

    path = os.path.join(tempfile.gettempdir(), "stm32_env_tool_selftest.json")
    with open(path, "w", encoding="utf-8") as fp:
        json.dump(info, fp, indent=2, ensure_ascii=False)
    return 0


def main() -> int:
    _enable_dpi_awareness()
    if "--selftest" in sys.argv:
        _run_selftest()
        return 0

    from app.core import maintenance
    from app.ui.app import App

    try:
        app = App()
        app.mainloop()
    except Exception:
        # 打包后没有控制台，启动失败必须落盘才查得到
        text = traceback.format_exc()
        path = maintenance.append_crash(text)
        if path:
            print(f"启动失败，详情见 {path}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
