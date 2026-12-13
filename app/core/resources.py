"""资源清单 + 本机安装状态检测（OpenOCD / VS Code / 插件 / 工具链）。"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

from . import detect

CREATE_NO_WINDOW = 0x08000000

@dataclass
class Resource:
    key: str
    name: str
    category: str
    desc: str
    kind: str              # download | browser | netdisk | ext | tool
    url: str = ""
    filename: str = ""
    ext_id: str = ""
    password: str = ""
    page: str = ""          # 介绍/下载页（与直链 url 分开）

    @property
    def web_url(self) -> str:
        """浏览器里该打开哪个页面。"""
        return self.page or self.url

    @property
    def can_download(self) -> bool:
        return self.kind == "download" and bool(self.url)


DOWNLOADS: list[Resource] = [
    Resource(
        key="openocd",
        name="OpenOCD v0.12.0 (Windows)",
        category="官方安装包",
        desc="下载后自动解压，把解压目录填进「环境检测」页",
        kind="download",
        url="https://github.com/openocd-org/openocd/releases/download/v0.12.0/"
            "openocd-v0.12.0-i686-w64-mingw32.tar.gz",
        filename="openocd-v0.12.0-i686-w64-mingw32.tar.gz",
        page="https://github.com/openocd-org/openocd/releases/tag/v0.12.0",
    ),
    Resource(
        key="vscode",
        name="Visual Studio Code (用户版 x64)",
        category="官方安装包",
        desc="官方直链，装完再装 3 个插件",
        kind="download",
        url="https://code.visualstudio.com/sha/download?build=stable&os=win32-x64-user",
        filename="VSCodeUserSetup-x64.exe",
        page="https://code.visualstudio.com/",
    ),
    Resource(
        key="cubemx",
        name="STM32CubeMX",
        category="官方安装包",
        desc="需登录并同意协议，用浏览器打开",
        kind="browser",
        url="https://www.st.com/en/development-tools/stm32cubemx.html",
    ),
    Resource(
        key="ext-zh",
        name="中文语言包 (Chinese Simplified)",
        category="VS Code 插件",
        desc="界面汉化",
        kind="ext",
        ext_id="ms-ceintl.vscode-language-pack-zh-hans",
        url="https://marketplace.visualstudio.com/items?itemName="
            "ms-ceintl.vscode-language-pack-zh-hans",
    ),
    Resource(
        key="ext-stm32",
        name="STM32CubeIDE for VS Code",
        category="VS Code 插件",
        desc="代码补全、CMake 预设、烧录",
        kind="ext",
        ext_id="stmicroelectronics.stm32-vscode-extension",
        url="https://marketplace.visualstudio.com/items?itemName="
            "stmicroelectronics.stm32-vscode-extension",
    ),
    Resource(
        key="ext-buttons",
        name="Task Buttons",
        category="VS Code 插件",
        desc="把编译/烧录任务做成状态栏按钮",
        kind="ext",
        ext_id="spencerwmiles.vscode-task-buttons",
        url="https://marketplace.visualstudio.com/items?itemName="
            "spencerwmiles.vscode-task-buttons",
    ),
    Resource(
        key="tool-ledfont",
        name="LED 字模助手（波特律动）",
        category="在线工具",
        desc="在线取模：汉字/图形一键转 C 数组，免安装",
        kind="browser",
        url="https://led.baud-dance.com/",
    ),
]


TOOLS: list[Resource] = [
    Resource(
        key="tool-cmake",
        name="CMake",
        category="工具链",
        desc="STM32Cube 套装自带，也可单独安装",
        kind="tool",
        url="https://cmake.org/download/",
    ),
    Resource(
        key="tool-ninja",
        name="Ninja",
        category="工具链",
        desc="CMake 的构建器，STM32Cube 套装自带",
        kind="tool",
        url="https://github.com/ninja-build/ninja/releases",
    ),
    Resource(
        key="tool-gcc",
        name="GNU Arm Toolchain",
        category="工具链",
        desc="arm-none-eabi-gcc / g++，编译必需",
        kind="tool",
        url="https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads",
    ),
]

CATALOG: list[Resource] = DOWNLOADS + TOOLS


def vscode_exe() -> str | None:
    """优先 PATH 上的 code.cmd，其次默认安装目录。"""
    for name in ("code.cmd", "code"):
        hit = shutil.which(name)
        if hit:
            return hit
    local = os.environ.get("LOCALAPPDATA") or ""
    program_files = os.environ.get("ProgramFiles", "C:/Program Files")
    candidates = [
        Path(local) / "Programs" / "Microsoft VS Code" / "bin" / "code.cmd",
        Path(program_files) / "Microsoft VS Code" / "bin" / "code.cmd",
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    return None


def extension_dirs() -> list[Path]:
    """所有可能存放扩展的目录（默认用户目录 + 便携/自定义安装的 data 目录）。"""
    dirs: list[Path] = []
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    dirs.append(home / ".vscode" / "extensions")

    code = vscode_exe()
    if code:
        install_root = Path(code).resolve().parent.parent
        dirs.append(install_root / "data" / "extensions")

    seen: set[str] = set()
    unique: list[Path] = []
    for d in dirs:
        key = str(d).lower()
        if key in seen or not d.is_dir():
            continue
        seen.add(key)
        unique.append(d)
    return unique


def scan_extension_dirs() -> set[str]:
    """从扩展目录名解析扩展 id：publisher.name-1.2.3 → publisher.name。"""
    found: set[str] = set()
    for folder in extension_dirs():
        try:
            for entry in folder.iterdir():
                if not entry.is_dir() or entry.name.startswith("."):
                    continue
                match = re.match(r"^(.+?)-(\d+\.\d+.*)$", entry.name)
                ext_id = match.group(1) if match else entry.name
                found.add(ext_id.lower())
        except OSError:
            continue
    return found


def _cli_list(code: str) -> set[str] | None:
    try:
        out = subprocess.run(
            [code, "--list-extensions"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=25, creationflags=CREATE_NO_WINDOW,
        )
    except Exception:
        return None
    if out.returncode != 0:
        return None
    return {line.strip().lower() for line in (out.stdout or "").splitlines() if line.strip()}


def list_extensions(code: str | None) -> set[str] | None:
    """目录扫描 + CLI 取并集。

    只用 `code --list-extensions` 会漏：多安装位/多配置档时它可能只列出当前档的扩展，
    而扩展文件实际都在 ~/.vscode/extensions 里。
    """
    found = scan_extension_dirs()
    if code:
        cli = _cli_list(code)
        if cli:
            found |= cli
    return found if found else None


_install_lock = threading.Lock()
_install_proc: subprocess.Popen | None = None
_install_cancelled = False


def install_extension(code: str, ext_id: str, timeout: int = 180) -> tuple[bool, str]:
    """安装插件（可被 cancel_install 中止）。

    注意：安装是外部命令的一次性动作，**没有"暂停再续"**的概念——
    中止之后只能重新装，所以界面上给的是"取消"而不是"暂停"。
    """
    global _install_proc, _install_cancelled
    with _install_lock:
        if _install_proc is not None and _install_proc.poll() is None:
            return False, "已有安装任务在进行"
        _install_cancelled = False
        try:
            proc = subprocess.Popen(
                [code, "--install-extension", ext_id, "--force"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace",
                creationflags=CREATE_NO_WINDOW,
            )
        except Exception as exc:
            return False, str(exc)
        _install_proc = proc

    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        cancel_install()
        return False, f"安装超时（{timeout}s）"
    finally:
        with _install_lock:
            _install_proc = None

    text = ((out or "") + (err or "")).strip()
    if _install_cancelled:
        return False, "已取消安装" + (f"；{text.splitlines()[-1]}" if text else "")
    return proc.returncode == 0, text or f"退出码 {proc.returncode}"


def cancel_install() -> bool:
    """中止正在进行的插件安装（连子进程一起结束）。"""
    global _install_proc, _install_cancelled
    with _install_lock:
        proc = _install_proc
        if proc is None or proc.poll() is not None:
            return False
        _install_cancelled = True
    try:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True, creationflags=CREATE_NO_WINDOW, timeout=10)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    return True


def is_installing() -> bool:
    with _install_lock:
        return _install_proc is not None and _install_proc.poll() is None


class LocalState:
    """本机安装状态，refresh() 时统一检测一次（find_openocd 会扫盘，注意放线程里跑）。"""

    def __init__(self) -> None:
        self.openocd: dict | None = None
        self.cmake = ""
        self.ninja = ""
        self.gcc = ""
        self.code: str | None = None
        self.extensions: set[str] | None = None

    def refresh(self) -> None:
        self.openocd = detect.find_openocd()
        self.cmake = detect.find_cmake() or ""
        self.ninja = detect.find_ninja() or ""
        self.gcc = detect.find_gcc() or ""
        self.code = vscode_exe()
        self.extensions = list_extensions(self.code)

    # ---------------------------------------------------------- 状态文本

    def status_for(self, res: Resource) -> tuple[str, str]:
        """返回 (状态文本, 颜色级别 ok/miss/na)。"""
        if res.kind == "tool":
            hit = {"tool-cmake": self.cmake, "tool-ninja": self.ninja,
                   "tool-gcc": self.gcc}.get(res.key, "")
            if hit:
                return ("已安装", "ok") if res.key == "tool-cmake" else ("已检测到", "ok")
            return "未检测到", "miss"

        if res.kind == "ext":
            if self.code is None:
                return "未装 VS Code", "miss"
            if self.extensions is None:
                return "无法查询", "na"
            return ("已安装", "ok") if res.ext_id.lower() in self.extensions else ("未安装", "miss")

        if res.key == "openocd":
            return ("已安装", "ok") if self.openocd else ("未安装", "miss")
        if res.key == "vscode":
            return ("已安装", "ok") if self.code else ("未安装", "miss")
        if res.kind == "download":
            return "可下载", "na"
        if res.kind in ("netdisk", "browser"):
            return "浏览器打开", "na"
        return "官网打开", "na"

    def tool_dir(self, key: str) -> str:
        mapping = {"tool-cmake": self.cmake, "tool-ninja": self.ninja, "tool-gcc": self.gcc}
        path = mapping.get(key, "")
        if not path:
            return ""
        p = Path(path)
        return str(p if p.is_dir() else p.parent)


def default_download_dir() -> Path:
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    downloads = home / "Downloads"
    return downloads if downloads.is_dir() else home
