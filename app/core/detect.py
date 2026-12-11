"""工程与环境检测：全部为纯函数，不依赖界面，便于测试。"""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

# CubeMX 自己生成、由 cmake/stm32cubemx/CMakeLists.txt 管理的源文件
CUBEMX_GENERATED = re.compile(
    r"^(main|gpio|syscalls|sysmem)\.c$|^stm32.*\.c$|^system_.*\.c$", re.IGNORECASE
)

STARTUP_FAMILY = re.compile(r"startup_stm32([a-z]\d)", re.IGNORECASE)
CMAKE_FAMILY = re.compile(r"STM32([A-Z]\d)", re.IGNORECASE)
IOC_FAMILY = re.compile(r"STM32([A-Z]\d\d)", re.IGNORECASE)

KNOWN_FAMILIES = [
    "c0", "f0", "f1", "f2", "f3", "f4", "f7",
    "g0", "g4", "h5", "h7", "l0", "l1", "l4", "l5",
    "u5", "wb", "wl",
]

DEVICE_INTERFACES = [
    ("DAPLink / CMSIS-DAP", "interface/cmsis-dap.cfg", "swd"),
    ("ST-Link", "interface/stlink.cfg", "hla_swd"),
    ("ST-Link (dapdirect)", "interface/stlink-dap.cfg", "dapdirect_swd"),
    ("J-Link", "interface/jlink.cfg", "swd"),
    ("自定义", "", ""),
]

# 传输协议候选（下拉框用）
TRANSPORTS = ["swd", "jtag", "hla_swd", "hla_jtag", "dapdirect_swd", "dapdirect_jtag"]

# OpenOCD 0.12 的 interface/stlink.cfg 挂的是 HLA 驱动：只认 hla_swd / hla_jtag，
# 写纯 "swd" 会报 "Debug adapter doesn't support 'swd' transport"。
# HLA 也不接受任意 adapter speed（离散档位），所以这两类传输不写时钟。
HLA_TRANSPORTS = ("hla_swd", "hla_jtag")

# interface 文件名 → 默认传输协议（从 tasks.json 回填时用）
INTERFACE_TRANSPORTS = {
    "cmsis-dap": "swd",
    "jlink": "swd",
    "stlink": "hla_swd",
    "stlink-v2": "hla_swd",
    "stlink-v2-1": "hla_swd",
    "stlink-dap": "dapdirect_swd",
}


def is_hla(transport: str) -> bool:
    """HLA 驱动（板载 ST-Link 常见）只认 hla_swd / hla_jtag。"""
    return (transport or "").strip().lower().startswith("hla_")


def default_transport(interface_cfg: str) -> str:
    """按 interface 配置文件名推断传输协议；认不出就按 swd 处理。"""
    name = Path(interface_cfg or "").stem.lower()
    return INTERFACE_TRANSPORTS.get(name, "swd")


def normalize_transport(interface_cfg: str, transport: str) -> str:
    """把「interface + 传输」纠正成当前 OpenOCD 真能接受的一对。

    - stlink.cfg / stlink-v2*.cfg → hla_swd / hla_jtag（HLA 驱动不认 swd）
    - stlink-dap.cfg → dapdirect_swd / dapdirect_jtag（dapdirect 也不认 swd）
    其余 interface 原样返回，空值补 swd。
    """
    t = (transport or "").strip().lower()
    name = Path(interface_cfg or "").stem.lower()
    if name in ("stlink", "stlink-v2", "stlink-v2-1"):
        if t in HLA_TRANSPORTS:
            return t
        return "hla_jtag" if t == "jtag" else "hla_swd"
    if name == "stlink-dap":
        if t in ("dapdirect_swd", "dapdirect_jtag"):
            return t
        return "dapdirect_jtag" if t == "jtag" else "dapdirect_swd"
    return t or "swd"


def read_text(path: Path) -> str:
    """按常见编码读取文本；保留原始换行（CRLF 不会被悄悄转成 LF）。

    一定要用 newline="" 读：Path.read_text() 默认开启 universal newlines，
    会把 \\r\\n 归一化成 \\n，随后 newline_of() 就永远只能得到 \\n，
    写回时整份 CMakeLists 的换行风格会被改掉。
    """
    for enc in ("utf-8-sig", "utf-8", "gbk"):
        try:
            with open(path, "r", encoding=enc, newline="") as fp:
                return fp.read()
        except (UnicodeDecodeError, LookupError):
            continue
        except OSError:
            return ""
    try:
        with open(path, "r", encoding="utf-8", errors="replace", newline="") as fp:
            return fp.read()
    except OSError:
        return ""


def write_text(path: Path, text: str) -> None:
    """原样写回（不做换行翻译），保证读写换行风格一致。"""
    with open(path, "w", encoding="utf-8", newline="") as fp:
        fp.write(text)


def newline_of(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


# ---------------------------------------------------------------- 工程识别


def is_stm32_project(directory: Path) -> bool:
    if not directory.is_dir():
        return False
    if (directory / "CMakeLists.txt").is_file():
        return True
    try:
        return any(directory.glob("*.ioc"))
    except OSError:
        return False


def project_info(directory: Path) -> dict:
    info = {
        "has_cmake": (directory / "CMakeLists.txt").is_file(),
        "has_ioc": False,
        "has_presets": (directory / "CMakePresets.json").is_file(),
        "has_build": (directory / "build").is_dir(),
    }
    try:
        info["has_ioc"] = any(directory.glob("*.ioc"))
    except OSError:
        pass
    return info


# ---------------------------------------------------------------- 工具链


def _on_path(name: str) -> str | None:
    found = shutil.which(name)
    return str(Path(found)) if found else None


def _cube_bundle(sub: str, exe: str) -> str | None:
    local = os.environ.get("LOCALAPPDATA") or ""
    if not local:
        return None
    root = Path(local) / "stm32cube" / "bundles" / sub
    if not root.is_dir():
        return None
    hits: list[Path] = []
    try:
        for child in root.iterdir():
            candidate = child / "bin" / exe
            if candidate.is_file():
                hits.append(candidate)
    except OSError:
        return None
    if not hits:
        return None
    hits.sort(key=lambda p: p.as_posix())
    return str(hits[-1])


def find_cmake() -> str | None:
    hit = _cube_bundle("cmake", "cmake.exe")
    return hit or _on_path("cmake.exe")


def find_ninja() -> str | None:
    hit = _cube_bundle("ninja", "ninja.exe")
    if hit:
        return str(Path(hit).parent)
    found = _on_path("ninja.exe")
    return str(Path(found).parent) if found else None


def find_gcc() -> str | None:
    hit = _cube_bundle("gnu-tools-for-stm32", "arm-none-eabi-gcc.exe")
    if hit:
        return str(Path(hit).parent)
    found = _on_path("arm-none-eabi-gcc.exe")
    return str(Path(found).parent) if found else None


# ---------------------------------------------------------------- OpenOCD


def resolve_scripts(root: Path) -> str | None:
    for rel in ("share/openocd/scripts", "scripts"):
        cand = root / rel
        if cand.is_dir():
            return str(cand)
    return None


def _valid_openocd(root: Path) -> dict | None:
    try:
        exe = root / "bin" / "openocd.exe"
        if not exe.is_file():
            return None
        scripts = resolve_scripts(root)
        if not scripts:
            return None
        return {"root": str(root), "exe": str(exe), "scripts": scripts}
    except OSError:
        return None


def find_openocd(extra_roots: list[str] | None = None) -> dict | None:
    """依次尝试：显式传入 → 环境变量 → PATH → 各盘符常见目录。"""
    candidates: list[Path] = []
    for raw in extra_roots or []:
        raw = (raw or "").strip().strip('"')
        if not raw:
            continue
        p = Path(raw)
        candidates.append(p)
        candidates.append(p.parent)

    env = (os.environ.get("OPENOCD_DIR") or "").strip().strip('"')
    if env:
        candidates.append(Path(env))

    on_path = _on_path("openocd.exe")
    if on_path:
        candidates.append(Path(on_path).parent.parent)

    for letter in "CDEFGHIJ":
        drive = Path(f"{letter}:/")
        if not drive.exists():
            continue
        for rel in (
            "openocd", "OpenOCD", "tool/openocd",
            "Program Files/openocd", "Program Files (x86)/openocd",
            "Program Files/OpenOCD", "Program Files (x86)/OpenOCD",
        ):
            candidates.append(drive / rel)

    seen: set[str] = set()
    for cand in candidates:
        try:
            key = str(cand.resolve()).lower()
        except OSError:
            continue
        if key in seen:
            continue
        seen.add(key)
        hit = _valid_openocd(cand)
        if hit:
            return hit
    return None


def list_targets(scripts: str | None) -> list[str]:
    if not scripts:
        return []
    folder = Path(scripts) / "target"
    if not folder.is_dir():
        return []
    try:
        names = sorted(p.name for p in folder.glob("stm32*.cfg"))
    except OSError:
        return []
    return names


def list_interfaces(scripts: str | None) -> list[str]:
    if not scripts:
        return []
    folder = Path(scripts) / "interface"
    if not folder.is_dir():
        return []
    try:
        return sorted(p.name for p in folder.glob("*.cfg"))
    except OSError:
        return []


# ---------------------------------------------------------------- 芯片与 ELF


def detect_family(directory: Path) -> str:
    try:
        for f in directory.rglob("startup_stm32*.s"):
            m = STARTUP_FAMILY.search(f.name)
            if m:
                return m.group(1).lower()
    except OSError:
        pass

    try:
        for f in directory.rglob("CMakeLists.txt"):
            m = CMAKE_FAMILY.search(read_text(f))
            if m:
                return m.group(1).lower()
    except OSError:
        pass

    try:
        for f in directory.rglob("*.ioc"):
            m = IOC_FAMILY.search(read_text(f))
            if m:
                return m.group(1)[:2].lower()
    except OSError:
        pass

    return "unknown"


# 系列全称（下拉框展示用）
SERIES_FULL = [
    "STM32C0", "STM32F0", "STM32F1", "STM32F2", "STM32F3", "STM32F4", "STM32F7",
    "STM32G0", "STM32G4", "STM32H5", "STM32H7", "STM32L0", "STM32L1", "STM32L4",
    "STM32L5", "STM32U5", "STM32WB", "STM32WL",
]


def family_from_text(text: str) -> str:
    """从 "STM32F103C8T6" / "STM32H7" / "f4" 这类文本里解析出系列代号（f1/h7/wb...）。"""
    if not text:
        return "unknown"
    t = text.strip()
    for special in ("WBA", "WLE", "WB", "WL"):
        if re.search(rf"STM32\s*{special}", t, re.IGNORECASE):
            return special[:2].lower()
    m = re.search(r"STM32\s*([A-Z])\s*(\d)", t, re.IGNORECASE)
    if m:
        return (m.group(1) + m.group(2)).lower()
    if re.fullmatch(r"[A-Za-z]\d", t):
        return t.lower()
    return "unknown"


def family_label(family: str) -> str:
    if not family or family == "unknown":
        return "STM32（未知）"
    return f"STM32{family.upper()}"


def detect_mcu(project: Path) -> tuple[str, str]:
    """返回 (芯片全称, 系列)。全称优先取 .ioc 里的 Mcu.UserName，其次 Mcu.Name。"""
    try:
        for ioc in project.glob("*.ioc"):
            text = read_text(ioc)
            user = re.search(r"^Mcu\.UserName=(.+)$", text, re.MULTILINE)
            name = re.search(r"^Mcu\.Name=(.+)$", text, re.MULTILINE)
            part = ""
            if user:
                part = user.group(1).strip()
            elif name:
                part = name.group(1).strip()
                if part.endswith("Tx"):
                    part = part[:-2] + "T"
            if part:
                fam = family_from_text(part)
                return part, (fam if fam != "unknown" else detect_family(project))
    except OSError:
        pass
    fam = detect_family(project)
    return "", fam


def family_to_target(family: str) -> str:
    if not family or family == "unknown":
        family = "f1"
    return f"stm32{family.lower()}x"


def match_target(family: str, available: list[str]) -> str:
    """在 scripts/target 实际存在的文件里挑最匹配的一个。"""
    want = family_to_target(family)
    for name in available:
        if name.lower() == want + ".cfg":
            return name[:-4]
    if available:
        for name in available:
            if family and family.lower() in name.lower():
                return name[:-4]
    return want


def detect_elf_name(directory: Path) -> str:
    top = directory / "CMakeLists.txt"
    if top.is_file():
        m = re.search(
            r"set\s*\(\s*CMAKE_PROJECT_NAME\s+([^\s\)]+)\s*\)",
            read_text(top),
            re.IGNORECASE,
        )
        if m:
            return m.group(1).strip() + ".elf"

    for build_name in ("build/Debug", "build"):
        build_dir = directory / build_name
        if not build_dir.is_dir():
            continue
        try:
            elves = [p for p in build_dir.glob("*.elf") if p.is_file()]
        except OSError:
            elves = []
        if elves:
            elves.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            return elves[0].name

    mx = directory / "cmake" / "stm32cubemx" / "CMakeLists.txt"
    if mx.is_file():
        m = re.search(r"project\s*\(\s*([A-Za-z0-9_.\-]+)", read_text(mx), re.IGNORECASE)
        if m and "${" not in m.group(1):
            return m.group(1) + ".elf"

    return directory.name + ".elf"


# ---------------------------------------------------------------- 工程修复点


def sanitize_target_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.\-]", "_", name).strip("_.")
    return cleaned or "stm32_project"


def check_project_name(directory: Path) -> tuple[str | None, str | None, bool]:
    top = directory / "CMakeLists.txt"
    if not top.is_file():
        return None, None, False
    m = re.search(
        r"set\s*\(\s*CMAKE_PROJECT_NAME\s+([^\s\)]+)\s*\)", read_text(top), re.IGNORECASE
    )
    if not m:
        return None, None, False
    current = m.group(1).strip()
    wanted = sanitize_target_name(directory.name)
    return current, wanted, current != wanted


def find_user_sources(directory: Path) -> list[str]:
    src = directory / "Core" / "Src"
    if not src.is_dir():
        return []
    try:
        names = [p.name for p in src.glob("*.c") if p.is_file()]
    except OSError:
        return []
    return sorted(
        (n for n in names if not CUBEMX_GENERATED.match(n)), key=str.lower
    )


def find_missing_sources(directory: Path) -> list[str]:
    """只扫 Core/Src 顶层 .c 的旧实现，保留给老脚本/测试。

    新代码请用 app.core.sources.plan()：支持子目录、.cpp 与头文件目录，
    并且按完整路径比对（同名文件不会互相顶掉）。
    """
    top = directory / "CMakeLists.txt"
    if not top.is_file():
        return []
    present: set[str] = set()
    for f in (top, directory / "cmake" / "stm32cubemx" / "CMakeLists.txt"):
        if f.is_file():
            present.update(
                m.lower() for m in re.findall(r"([A-Za-z0-9_.\-]+\.c)\b", read_text(f))
            )
    return [n for n in find_user_sources(directory) if n.lower() not in present]


def read_cache_home(directory: Path) -> str | None:
    cache = directory / "build" / "Debug" / "CMakeCache.txt"
    if not cache.is_file():
        return None
    m = re.search(
        r"^CMAKE_HOME_DIRECTORY:INTERNAL=(.+)$", read_text(cache), re.MULTILINE
    )
    return m.group(1).strip() if m else None


def is_cache_stale(directory: Path, cache_home: str | None) -> bool:
    if not cache_home:
        return False
    try:
        return os.path.normcase(os.path.realpath(cache_home)) != os.path.normcase(
            os.path.realpath(str(directory))
        )
    except OSError:
        return False
