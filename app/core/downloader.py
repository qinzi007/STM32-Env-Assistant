"""带进度、暂停/继续（HTTP Range 断点续传）与取消的下载器，纯标准库。"""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app import __version__

CHUNK = 64 * 1024
USER_AGENT = f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) STM32EnvTool/{__version__}"


def human_size(num: float) -> str:
    if num <= 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB"]
    idx = 0
    while num >= 1024 and idx < len(units) - 1:
        num /= 1024
        idx += 1
    return f"{num:.1f} {units[idx]}" if idx else f"{int(num)} B"


class Downloader:
    """单任务下载器。

    状态：idle / running / pausing / paused / done / error / cancelled
    暂停 = 断开连接但保留 .part；继续 = 带 Range 头从断点续传，
    所以暂停多久都不丢进度，网络中断后再点继续也能接着下。
    """

    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._pause = threading.Event()
        self.status = "idle"
        self.received = 0
        self.total = 0
        self.speed = 0.0
        self.error = ""
        self.dest: Path | None = None
        self.url = ""
        self.resumed_from = 0

    @property
    def running(self) -> bool:
        return self.status in ("running", "pausing")

    @property
    def active(self) -> bool:
        """正在占用任务槽（运行中或已暂停）。"""
        return self.status in ("running", "pausing", "paused")

    @property
    def part_path(self) -> Path | None:
        if self.dest is None:
            return None
        return self.dest.with_suffix(self.dest.suffix + ".part")

    @property
    def ratio(self) -> float:
        if self.total <= 0:
            return 0.0
        return min(1.0, self.received / self.total)

    # ---------------------------------------------------------- 控制

    def start(self, url: str, dest: Path, resume: bool = False) -> bool:
        # resume 是从 paused 状态重启，此时自己也算 active，不能拦
        if self.active and not resume:
            return False
        self._stop.clear()
        self._pause.clear()
        self.status = "running"
        self.error = ""
        self.dest = dest
        self.url = url
        self.speed = 0.0
        self.resumed_from = 0

        part = dest.with_suffix(dest.suffix + ".part")
        existing = part.stat().st_size if (resume and part.is_file()) else 0
        if not resume:
            self.received = 0
            self.total = 0
            try:
                part.unlink(missing_ok=True)
            except OSError:
                pass
        else:
            self.received = existing

        self._thread = threading.Thread(target=self._run, args=(url, dest, existing),
                                        daemon=True)
        self._thread.start()
        return True

    def pause(self) -> None:
        if self.status == "running":
            self._pause.set()
            self.status = "pausing"

    def resume(self) -> bool:
        if self.status != "paused" or self.dest is None:
            return False
        return self.start(self.url, self.dest, resume=True)

    def cancel(self) -> None:
        if not self.active:
            return
        self._stop.set()
        if self.status == "paused":  # 暂停时没有读线程，直接收尾
            part = self.part_path
            if part is not None:
                try:
                    part.unlink(missing_ok=True)
                except OSError:
                    pass
            self.status = "cancelled"
            self.received = 0
            self.total = 0
            self.speed = 0.0

    # ---------------------------------------------------------- 下载主体

    def _run(self, url: str, dest: Path, existing: int) -> None:
        part = dest.with_suffix(dest.suffix + ".part")
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            headers = {"User-Agent": USER_AGENT}
            if existing > 0:
                headers["Range"] = f"bytes={existing}-"

            with urlopen(Request(url, headers=headers), timeout=25) as resp:
                code = getattr(resp, "status", 200)
                length = resp.headers.get("Content-Length")
                length = int(length) if length and length.isdigit() else 0

                if existing > 0 and code == 206:
                    mode = "ab"
                    self.total = existing + length
                    self.resumed_from = existing
                    self.received = existing
                else:
                    # 服务端不支持续传（或本来就没断点），从头来
                    mode = "wb"
                    existing = 0
                    self.resumed_from = 0
                    self.received = 0
                    self.total = length

                start = time.time()
                last_report = start
                last_bytes = existing
                with open(part, mode) as fp:
                    while True:
                        if self._stop.is_set():
                            fp.close()
                            part.unlink(missing_ok=True)
                            self.status = "cancelled"
                            self.received = 0
                            self.total = 0
                            return
                        if self._pause.is_set():
                            # 保留 .part，断开连接，等用户点继续
                            self.status = "paused"
                            self.speed = 0.0
                            return

                        chunk = resp.read(CHUNK)
                        if not chunk:
                            break
                        fp.write(chunk)
                        self.received += len(chunk)

                        now = time.time()
                        if now - last_report >= 0.4:
                            self.speed = (self.received - last_bytes) / (now - last_report)
                            last_report = now
                            last_bytes = self.received

                elapsed = max(1e-6, time.time() - start)
                self.speed = max(1, self.received - existing) / elapsed

            expected = self.total
            if expected > 0 and self.received < expected:
                self.status = "error"
                self.error = (f"连接提前结束：已收 {human_size(self.received)}，"
                              f"应为 {human_size(expected)}（点继续可重试）")
                return

            os.replace(part, dest)
            self.status = "done"
        except HTTPError as exc:
            self.status = "error"
            self.error = f"HTTP {exc.code}：{exc.reason}"
        except URLError as exc:
            self.status = "error"
            self.error = f"网络错误：{exc.reason}"
        except Exception as exc:
            self.status = "error"
            self.error = str(exc)
