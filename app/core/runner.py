"""编译与烧录：子进程流式执行，输出回显到界面，绝不弹控制台窗口。

v2.0 起支持「停止」：Runner 记住当前子进程，界面按钮或关窗时用
taskkill /T 结束整棵进程树，避免 openocd 卡住后只能强杀主程序。
"""
from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path

from . import build_cache, detect
from .writers import Config, openocd_args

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
    """构建前判断是否必须重新生成缓存，返回 (需要, 原因)。

    复制 / 改名工程后，除了旧路径，还会检查旧工程名、旧生成文件引用与旧产物；
    判断细节在 app.core.build_cache.inspect()。
    """
    if rebuild:
        return True, "已勾选强制重新生成"
    audit = build_cache.inspect(cfg.project, expected_elf=cfg.elf_name or None)
    if audit.needs_configure:
        return True, audit.reason() or "构建缓存与当前工程不一致"
    return False, ""


def _clean_build_cache(cfg: Config, audit, log, force: bool = False) -> bool:
    """按体检结果清理 build 内旧缓存 / 旧产物；失败返回 False 并写日志。"""
    if not (audit.dirty or force):
        return True
    for line in audit.summary_lines():
        log("warn", f"构建缓存体检：{line}")
    try:
        removed = build_cache.clean(audit, force_generated=force)
    except ValueError as exc:
        log("err", f"构建缓存清理被拒绝：{exc}")
        return False
    if removed:
        log("ok", f"已清理 build 内 {len(removed)} 项旧缓存/旧产物")
        for p in removed:
            try:
                rel = p.relative_to(cfg.project)
            except ValueError:
                rel = p
            log("info", f"  - {rel.as_posix()}")
    else:
        log("info", "build 内没有需要清理的缓存文件")
    return True


def cmake_configure(cfg: Config, log, force: bool = False) -> bool:
    """清理旧缓存后按当前源码路径 / 工程名重新生成 CMake 配置。"""
    audit = build_cache.inspect(cfg.project, expected_elf=cfg.elf_name or None)
    if audit.dirty or force:
        if not _clean_build_cache(cfg, audit, log, force=force):
            return False
    args = build_cache.configure_args(cfg.project, cfg.has_presets)
    log("step", "重新生成 CMake 缓存")
    ok = Runner(log).run(cfg.cmake_path, args, cfg.project, _tool_paths(cfg)) == 0
    if ok:
        after = build_cache.inspect(cfg.project, expected_elf=cfg.elf_name or None)
        if after.needs_configure:
            log("warn", f"重新生成后仍检测到缓存不一致：{after.reason()}")
        else:
            log("ok", "CMake 缓存已对应当前工程路径与名称")
    return ok


def cmake_build(cfg: Config, rebuild: bool = False, log=None) -> bool:
    log = log or (lambda lvl, text: None)
    if not cfg.cmake_path:
        log("err", "未找到 cmake.exe，无法编译")
        return False
    audit = build_cache.inspect(cfg.project, expected_elf=cfg.elf_name or None)
    need, why = needs_configure(cfg, rebuild)
    if audit.dirty and not need:
        # 只有旧产物（缓存本身没问题）：清掉旧产物即可，不必重新配置
        if not _clean_build_cache(cfg, audit, log):
            return False
    if need:
        log("warn", f"需要重新生成 CMake 缓存：{why}")
        if not cmake_configure(cfg, log, force=rebuild):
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
    args = openocd_args(cfg, elf.as_posix())
    log("step", "烧录固件")
    return Runner(log).run(cfg.openocd_exe, args, cfg.project, _tool_paths(cfg)) == 0
