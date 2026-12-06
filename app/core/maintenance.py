"""程序自维护：启动时清掉打包时因占用而改名的旧副本；崩溃日志落盘。"""
from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path

STALE_SUFFIX = "_运行中_"


def log_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    path = Path(base) / "Stm32EnvTool" / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def append_crash(text: str) -> str:
    """把未捕获的异常追加到日志文件，返回路径；--noconsole 打包后才查得到。"""
    try:
        path = log_dir() / "crash.log"
        if path.is_file() and path.stat().st_size > 1_500_000:
            path.write_text("", encoding="utf-8")
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(path, "a", encoding="utf-8") as fp:
            fp.write(f"\n===== {stamp} =====\n{text}\n")
        return str(path)
    except OSError:
        return ""


def cleanup_stale_copies(exe_path: Path | None = None) -> list[str]:
    """删除同目录下 `程序名_运行中_*.exe` 的旧副本，返回被删掉的文件名。

    打包时若旧 exe 正被占用，构建脚本先把它改名成 `_运行中_*` 再写新版；
    用户下次启动新版时这里自动收尾，不需要手动关窗后删文件。
    """
    if exe_path is None:
        if not getattr(sys, "frozen", False):
            return []  # 源码运行不碰磁盘上的 exe
        exe_path = Path(sys.executable)
    exe_path = Path(exe_path).resolve()
    folder = exe_path.parent
    pattern = f"{exe_path.stem}{STALE_SUFFIX}*.exe"
    removed: list[str] = []
    try:
        candidates = list(folder.glob(pattern))
    except OSError:
        return []
    for old in candidates:
        try:
            if old.resolve() == exe_path:
                continue
            old.unlink()
            removed.append(old.name)
        except OSError:
            # 仍被占用就留到下次，不打断启动
            continue
    return removed
