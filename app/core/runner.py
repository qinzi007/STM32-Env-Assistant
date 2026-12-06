"""编译与烧录：子进程流式执行，输出回显到界面，绝不弹控制台窗口。

v2.0 起支持「停止」：Runner 记住当前子进程，界面按钮或关窗时用
taskkill /T 结束整棵进程树，避免 openocd 卡住后只能强杀主程序。
"""
from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path

from . import detect
from .writers import Config

CREATE_NO_WINDOW = 0x08000000

_current_lock = threading.Lock()
_current: "Runner | None" = None


class Runner:
    def __init__(self, log):
        self.log = log
        self._proc: subprocess.Popen | None = None
        self._cancelled = False

    def _env(self, extra: list[str]) -> dict:
        env = os.environ.copy()
        parts = [p for p in extra if p and Path(p).exists()]
        if parts:
            env["PATH"] = os.pathsep.join(parts) + os.pathsep + env.get("PATH", "")
        env["PYTHONIOENCODING"] = "utf-8"
        return env

    def run(self, exe: str, args: list[str], cwd: Path, extra_paths: list[str] | None = None) -> int:
        global _current
        if not exe or not Path(exe).is_file():
            self.log("err", f"找不到可执行文件：{exe}")
            return -1

        self.log("cmd", f"{Path(exe).name} " + " ".join(args))
        try:
            proc = subprocess.Popen(
                [exe, *args],
                cwd=str(cwd),
                env=self._env(extra_paths or []),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=CREATE_NO_WINDOW,
            )
        except Exception as exc:
            self.log("err", f"启动失败：{exc}")
            return -1

        with _current_lock:
            self._proc = proc
            _current = self

        try:
            assert proc.stdout is not None
            try:
                for line in proc.stdout:
                    text = line.rstrip("\r\n")
                    if text.strip():
                        self.log("out", text)
            finally:
                proc.stdout.close()
                proc.wait()
        finally:
            with _current_lock:
                if _current is self:
                    _current = None
            self._proc = None

        if self._cancelled:
            self.log("warn", "已停止")
            return -2

        level = "ok" if proc.returncode == 0 else "err"
        self.log(level, f"退出码 {proc.returncode}")
        return proc.returncode

    def cancel(self) -> bool:
        """结束当前子进程及其子进程（openocd / cmake / ninja）。"""
        proc = self._proc
        if proc is None or proc.poll() is not None:
            return False
        self._cancelled = True
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True, creationflags=CREATE_NO_WINDOW, timeout=10,
            )
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        return True


def cancel_current() -> bool:
    with _current_lock:
        runner = _current
    return runner.cancel() if runner else False


def is_running() -> bool:
    with _current_lock:
        return _current is not None


def _tool_paths(cfg: Config) -> list[str]:
    extra: list[str] = []
    for p in (cfg.gcc_bin, cfg.ninja_bin):
        if p:
            extra.append(str(Path(p)))
    if cfg.cmake_path:
        extra.append(str(Path(cfg.cmake_path).parent))
    return extra


def _cache_missing(cfg: Config) -> bool:
    return not (cfg.project / "build" / "Debug" / "CMakeCache.txt").is_file()


def needs_configure(cfg: Config, rebuild: bool = False) -> tuple[bool, str]:
    """构建前判断是否必须重新生成缓存，返回 (需要, 原因)。"""
    if rebuild:
        return True, "已勾选强制重新生成"
    if _cache_missing(cfg):
        return True, "缺少 CMake 缓存"
    home = detect.read_cache_home(cfg.project)
    if detect.is_cache_stale(cfg.project, home):
        return True, f"缓存指向旧目录 {home}"
    return False, ""


def cmake_configure(cfg: Config, log) -> bool:
    runner = Runner(log)
    args = (
        ["--preset", "Debug", "--fresh"]
        if cfg.has_presets
        else ["-S", ".", "-B", "build/Debug", "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Debug"]
    )
    log("step", "重新生成 CMake 缓存")
    return runner.run(cfg.cmake_path, args, cfg.project, _tool_paths(cfg)) == 0


def cmake_build(cfg: Config, rebuild: bool = False, log=None) -> bool:
    log = log or (lambda lvl, text: None)
    if not cfg.cmake_path:
        log("err", "未找到 cmake.exe，无法编译")
        return False
    need, why = needs_configure(cfg, rebuild)
    if need:
        log("warn", f"需要重新生成 CMake 缓存：{why}")
        if not cmake_configure(cfg, log):
            return False
    log("step", "编译工程")
    args = ["--build", "--preset", "Debug"] if cfg.has_presets else ["--build", "build/Debug"]
    return runner_exit(cfg, args, log) == 0


def runner_exit(cfg: Config, args: list[str], log) -> int:
    return Runner(log).run(cfg.cmake_path, args, cfg.project, _tool_paths(cfg))


def openocd_flash(cfg: Config, log) -> bool:
    elf = cfg.elf_abs
    if not elf.is_file():
        log("err", f"找不到固件：{elf}（请先编译）")
        return False
    if not (cfg.openocd_exe and Path(cfg.openocd_exe).is_file()):
        log("err", "未找到 openocd.exe")
        return False
    args = [
        "-s", cfg.scripts_dir,
        "-f", cfg.interface_cfg,
        "-c", f"transport select {cfg.transport}",
        "-c", f"adapter speed {cfg.adapter_speed}",
        "-f", cfg.target_cfg,
        "-c", f"program {{{elf.as_posix()}}} verify reset exit",
    ]
    log("step", "烧录固件")
    return Runner(log).run(cfg.openocd_exe, args, cfg.project, _tool_paths(cfg)) == 0
