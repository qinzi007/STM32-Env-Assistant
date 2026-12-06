"""验证打包后的 exe 能正常起界面（不依赖本机 Python），并截图存档。"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import subprocess
import sys
import time
from pathlib import Path

from PIL import ImageGrab

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from main import _enable_dpi_awareness  # noqa: E402

_enable_dpi_awareness()

ROOT = Path(__file__).resolve().parent.parent
EXE = ROOT / "STM32环境配置助手.exe"

user32 = ctypes.windll.user32


def find_window(substr: str) -> int:
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def cb(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length == 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        # 单文件 exe 的可见窗口属于子进程，按进程名过滤在部分系统上会漏判；
        # 标题带唯一版本号，按标题匹配更稳。
        if substr in buf.value:
            found.append(hwnd)
            return False
        return True

    user32.EnumWindows(cb, 0)
    return found[0] if found else 0


def main() -> int:
    if not EXE.is_file():
        print("找不到 exe:", EXE)
        return 1
    print(f"exe 大小 {EXE.stat().st_size / 1024 / 1024:.1f} MB")

    stale_pattern = f"{EXE.stem}_运行中_*.exe"
    stale_before = list(EXE.parent.glob(stale_pattern))
    print(f"启动前旧副本: {[x.name for x in stale_before]}")

    proc = subprocess.Popen([str(EXE)])
    hwnd = 0
    # 等到主窗口真正画出来（尺寸稳定接近 1200x1000），避免抓到启动瞬间的临时小窗
    for _ in range(40):
        time.sleep(0.5)
        found = find_window("STM32 环境配置助手")
        if found:
            rect = ctypes.wintypes.RECT()
            ctypes.windll.user32.GetWindowRect(found, ctypes.byref(rect))
            width, height = rect.right - rect.left, rect.bottom - rect.top
            if width >= 900 and height >= 700:
                hwnd = found
                break
    if not hwnd:
        print("窗口未出现，进程退出码:", proc.poll())
        proc.terminate()
        return 1

    print("窗口已出现，句柄", hwnd)
    time.sleep(1.5)
    stale_after = list(EXE.parent.glob(stale_pattern))
    ok_clean = not stale_after
    print(("  PASS  " if ok_clean else "  FAIL  ")
          + f"启动后自动清理旧副本（剩余 {[x.name for x in stale_after]}）")

    from tools.wincap import capture
    img = capture(hwnd, ROOT / "tools" / "exe_shot.png")
    print("已截图 tools/exe_shot.png", img.size)

    user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
    time.sleep(2.0)
    if find_window("STM32 环境配置助手"):
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True)
        time.sleep(0.8)
    alive = bool(find_window("STM32 环境配置助手"))
    print("已关闭" if not alive else "警告：窗口仍在")
    return 0 if not alive else 1


if __name__ == "__main__":
    raise SystemExit(main())
