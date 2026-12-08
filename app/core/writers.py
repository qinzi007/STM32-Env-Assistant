"""配置写入：备份、JSONC 合并、tasks/settings/clang-format、CMakeLists 托管块。"""
from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import detect

BEGIN = "# >>> stm32-env-tool 托管块（自动生成，请勿手工修改本块内容）>>>"
END = "# <<< stm32-env-tool 托管块结束 <<<"

# 备份目录里的清单：记录这次会动哪些文件、哪些是本次新建的，
# 撤销时靠它判断「恢复」还是「删除」，比猜文件是否存在可靠。
MANIFEST = ".manifest.json"

CXX_STANDARDS = ["C++11", "C++14", "C++17", "C++20", "C++23"]

CLANG_STYLES = {
    "skip": None,
    "full": (
        "BasedOnStyle: LLVM\n"
        "BreakBeforeBraces: Allman\n"
        "IndentWidth: 2\n"
        "UseTab: Never\n"
        "AllowShortBlocksOnASingleLine: Never\n"
        "AllowShortFunctionsOnASingleLine: None\n"
        "IndentCaseLabels: true\n"
        "ColumnLimit: 0\n"
    ),
    "short": "BasedOnStyle: LLVM\nBreakBeforeBraces: Allman\nIndentWidth: 2\n",
}

BUILD_MODES = ("keep", "backup_delete", "delete")
CPP_MODES = ("c", "cpp_bare", "cpp_app")

# 这些设置项可能是用户自己调过的，只在缺失时补默认值，不覆盖
SOFT_SETTINGS_KEYS = (
    "cmake.configureArgs",
    "cmake.preferredGenerators",
    "stm32cube-ide-clangd.arguments",
)


@dataclass
class Config:
    project: Path
    openocd_exe: str = ""
    scripts_dir: str = ""
    interface_cfg: str = "interface/cmsis-dap.cfg"
    transport: str = "swd"
    adapter_speed: int = 2000
    target_cfg: str = "target/stm32f1x.cfg"
    elf_name: str = ""
    cmake_path: str = ""
    gcc_bin: str = ""
    ninja_bin: str = ""
    device_name: str = "DAPLink"
    build_mode: str = "keep"
    clang_style: str = "full"
    format_on_save: bool = False
    cpp_mode: str = "c"
    cpp_std: str = "C++17"
    backup: bool = True
    fix_name: bool = True
    fix_sources: bool = True
    has_presets: bool = False

    @property
    def elf_abs(self) -> Path:
        return self.project / "build" / "Debug" / self.elf_name

    @property
    def task_suffix(self) -> str:
        return f" ({self.device_name})" if self.device_name else ""


# ---------------------------------------------------------------- JSONC


def _strip_comments(text: str) -> str:
    out: list[str] = []
    i, n = 0, len(text)
    in_str = False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] not in "\r\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def parse_jsonc(text: str) -> dict:
    cleaned = _strip_comments(text)
    cleaned = re.sub(r",(\s*[}\]])", r"\1", cleaned)
    if not cleaned.strip():
        return {}
    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise ValueError("顶层不是对象")
    return data


# ---------------------------------------------------------------- 备份


def backup_dir(project: Path, stamp: str | None = None) -> Path:
    stamp = stamp or datetime.now().strftime("%Y%m%d_%H%M%S")
    return project / ".stm32-env-backups" / stamp


def prune_backups(project: Path, keep: int = 10) -> int:
    """只保留最近 keep 份备份，避免反复调试时备份目录无限膨胀。"""
    root = project / ".stm32-env-backups"
    if not root.is_dir():
        return 0
    try:
        dirs = sorted((d for d in root.iterdir() if d.is_dir()), key=lambda d: d.name)
    except OSError:
        return 0
    removed = 0
    for old in dirs[:-keep] if keep > 0 else dirs:
        try:
            shutil.rmtree(old)
            removed += 1
        except OSError:
            continue
    return removed


def backup_files(project: Path, files: list[Path], stamp: str | None = None) -> tuple[Path, int]:
    """把待修改文件按相对路径复制进备份目录，返回 (目录, 数量)。

    同时写一份 `.manifest.json`：列出本次涉及的文件，以及哪些原本并不存在
    （撤销时直接删掉）。数量仍只统计真正复制过去的文件。
    """
    target = backup_dir(project, stamp)
    copied = 0
    touched: list[str] = []
    created: list[str] = []
    for f in files:
        try:
            rel = f.relative_to(project)
        except ValueError:
            rel = Path(f.name)
        key = rel.as_posix()
        if key not in touched:
            touched.append(key)
        if not f.is_file():
            if key not in created:
                created.append(key)
            continue
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dest)
        copied += 1

    target.mkdir(parents=True, exist_ok=True)
    manifest = {
        "tool": "stm32-env",
        "stamp": target.name,
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "files": touched,
        "created": created,
    }
    (target / MANIFEST).write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8", newline="")
    return target, copied


def _backup_build_artifacts(project: Path, stamp: str) -> int:
    build = project / "build"
    if not build.is_dir():
        return 0
    target = backup_dir(project, stamp) / "build"
    count = 0
    for pattern in ("*.elf", "*.bin", "*.hex", "*.map"):
        for f in build.rglob(pattern):
            if not f.is_file():
                continue
            dest = target / f.relative_to(build)
            if dest.exists():
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dest)
            count += 1
    return count


def _rmtree_safe(path: Path) -> None:
    """只允许删除工程下的 build / build 子目录。"""
    resolved = path.resolve()
    name = resolved.name.lower()
    if not resolved.is_dir() or not (name.startswith("build") or "build" in resolved.parts):
        raise RuntimeError(f"拒绝删除非构建目录: {resolved}")
    shutil.rmtree(resolved)


# ---------------------------------------------------------------- CMakeLists


def _strip_managed_block(text: str) -> tuple[str, str]:
    """移除托管块，返回 (新文本, 错误信息)。

    标记必须**成对且各出现一次**：过去只判断 BEGIN 存在，一旦用户手工删掉
    结束标记，后面的整个文件都会被当成块内容删掉。现在宁可拒绝执行也不删。
    空行只在块原来的位置合并，不碰文件其它地方。
    """
    begin_count = text.count(BEGIN)
    end_count = text.count(END)
    if begin_count == 0 and end_count == 0:
        return text, ""
    if begin_count != 1 or end_count != 1:
        return text, (f"托管块标记不完整（开始 {begin_count} 个 / 结束 {end_count} 个），"
                      "可能是手工编辑过，请恢复标记后重试")
    if text.index(END) < text.index(BEGIN):
        return text, "托管块结束标记在开始标记之前，请检查标记顺序"

    out: list[str] = []
    skipping = False
    anchor = 0
    for line in text.splitlines(keepends=True):
        if not skipping and BEGIN in line:
            skipping = True
            # 若块前原本就有一行空行，从那一行开始合并，避免每次切换多留一行
            anchor = len(out) - 1 if out and not out[-1].strip() else len(out)
            continue
        if skipping:
            if END in line:
                skipping = False
            continue
        out.append(line)

    idx = anchor
    blanks = 0
    while idx < len(out) and not out[idx].strip():
        blanks += 1
        if blanks > 1:
            del out[idx]
        else:
            idx += 1
    return "".join(out), ""


def _managed_block(mode: str, std: str) -> str:
    nl = "\n"
    body: list[str] = [BEGIN]
    if mode == "cpp_bare":
        body += [
            "# 保留 CubeMX 生成的 main.c 文件名，但按 C++ 编译",
            "set_source_files_properties(",
            '    "${CMAKE_SOURCE_DIR}/Core/Src/main.c"',
            "    PROPERTIES LANGUAGE CXX",
            ")",
            "",
        ]
    if mode in ("cpp_bare", "cpp_app"):
        std_num = std.replace("C++", "")
        body += [
            "set_target_properties(${CMAKE_PROJECT_NAME} PROPERTIES",
            f"    CXX_STANDARD {std_num}",
            "    CXX_STANDARD_REQUIRED ON",
            "    CXX_EXTENSIONS ON",
            ")",
        ]
    body.append(END)
    return nl.join(body)


def apply_cmake_mode(project: Path, mode: str, std: str) -> tuple[bool, str]:
    top = project / "CMakeLists.txt"
    if not top.is_file():
        return False, "缺少顶层 CMakeLists.txt"
    original = detect.read_text(top)
    if not original:
        return False, "CMakeLists.txt 读取失败或为空"

    text, err = _strip_managed_block(original)
    if err:
        return False, err + "，已跳过（未改动文件）"
    if mode in ("cpp_bare", "cpp_app"):
        if "add_subdirectory(cmake/stm32cubemx)" not in text:
            return False, "未找到 add_subdirectory(cmake/stm32cubemx)，已跳过编译模式写入"
        block = _managed_block(mode, std)
        lines = text.splitlines(keepends=True)
        nl = detect.newline_of(text)
        insert_at = len(lines)
        for idx, line in enumerate(lines):
            if "add_subdirectory(cmake/stm32cubemx)" in line:
                insert_at = idx + 1
                break
        block = block.replace("\n", nl) + nl
        lines.insert(insert_at, nl + block)
        text = "".join(lines)

    if text == original:
        return True, "编译模式未变化"
    detect.write_text(top, text)
    return True, "已更新 CMakeLists.txt 编译模式"


def remove_cmake_mode(project: Path) -> tuple[bool, str]:
    """把托管块整段拿掉（撤销 / 移除配置用），文件其他内容一律不动。"""
    top = project / "CMakeLists.txt"
    if not top.is_file():
        return False, "没有 CMakeLists.txt"
    original = detect.read_text(top)
    text, err = _strip_managed_block(original)
    if err:
        return False, err
    if text == original:
        return False, "CMakeLists.txt 里没有托管块"
    detect.write_text(top, text)
    return True, "已移除 CMakeLists.txt 托管块"


def apply_project_name(project: Path, new_name: str) -> tuple[bool, str]:
    top = project / "CMakeLists.txt"
    if not top.is_file():
        return False, "缺少顶层 CMakeLists.txt"
    text = detect.read_text(top)
    m = re.search(
        r"set\s*\(\s*CMAKE_PROJECT_NAME\s+([^\s\)]+)\s*\)", text, re.IGNORECASE
    )
    if not m:
        return False, "未找到 CMAKE_PROJECT_NAME"
    if m.group(1) == new_name:
        return True, "工程名已一致"
    text = text[: m.start(1)] + new_name + text[m.end(1):]
    detect.write_text(top, text)
    return True, f"工程名 {m.group(1)} -> {new_name}"


def apply_user_sources(project: Path, names: list[str]) -> tuple[bool, str]:
    top = project / "CMakeLists.txt"
    if not top.is_file():
        return False, "缺少顶层 CMakeLists.txt"
    text = detect.read_text(top)
    m = re.search(r"target_sources\s*\(\s*\$\{CMAKE_PROJECT_NAME\}\s+PRIVATE", text)
    if not m:
        return False, "未找到 target_sources 块，需手工添加"

    open_idx = text.index("(", m.start())
    depth, close_idx = 0, -1
    for i in range(open_idx, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                close_idx = i
                break
    if close_idx < 0:
        return False, "target_sources 括号不匹配"

    nl = detect.newline_of(text)
    inner = text[open_idx:close_idx]
    already = {m.lower() for m in re.findall(r"([A-Za-z0-9_.\-]+\.c)\b", inner)}
    todo = [n for n in names if Path(n).name.lower() not in already]
    if not todo:
        return True, "源文件已在构建列表中"
    payload = "".join(f"    Core/Src/{n}{nl}" for n in todo)
    hint = re.search(r"#\s*Add user sources here", inner)
    insert_at = open_idx + hint.end() if hint else close_idx
    text = text[:insert_at] + nl + payload.rstrip("\r\n") + text[insert_at:]
    detect.write_text(top, text)
    return True, f"已收录 {len(todo)} 个源文件"


# ---------------------------------------------------------------- VS Code 配置


def openocd_args(cfg: Config, program: str) -> list[str]:
    """OpenOCD 烧录参数（tasks.json 与界面内烧录共用，避免两处写法漂移）。

    HLA 驱动（interface/stlink.cfg 在 OpenOCD 0.12 就是 HLA）只认
    hla_swd / hla_jtag，且 adapter speed 只接受离散档位，所以这类传输
    不写 transport select swd、也不写时钟，用驱动默认值。
    """
    transport = detect.normalize_transport(cfg.interface_cfg, cfg.transport)
    args = ["-s", cfg.scripts_dir,
            "-f", cfg.interface_cfg,
            "-c", f"transport select {transport}"]
    if not detect.is_hla(transport):
        args += ["-c", f"adapter speed {cfg.adapter_speed}"]
    args += ["-f", cfg.target_cfg,
             "-c", f"program {{{program}}} verify reset exit"]
    return args


def build_tasks(cfg: Config) -> list[dict]:
    cmake = cfg.cmake_path or "cmake"
    build_args = "--build --preset Debug" if cfg.has_presets else "--build build/Debug"
    suffix = cfg.task_suffix
    flash_label = f"STM32: OpenOCD: Flash project{suffix}"

    return [
        {
            "label": "STM32: CMake Build",
            "type": "shell",
            "command": f'"{cmake}" {build_args}',
            "options": {"cwd": "${workspaceFolder}"},
            "problemMatcher": ["$gcc"],
            "presentation": {
                "echo": True,
                "reveal": "always",
                "focus": False,
                "panel": "dedicated",
                "clear": False,
                "showReuseMessage": False,
            },
        },
        {
            "label": flash_label,
            "type": "process",
            "command": cfg.openocd_exe,
            "args": openocd_args(cfg, "${command:cmake.buildDirectory}/" + cfg.elf_name),
            "options": {"cwd": "${workspaceFolder}"},
            "problemMatcher": [],
            "presentation": {
                "echo": True,
                "reveal": "always",
                "focus": False,
                "panel": "dedicated",
                "clear": True,
                "showReuseMessage": True,
            },
        },
        {
            "label": "STM32: Build and Flash",
            "dependsOrder": "sequence",
            "dependsOn": ["STM32: CMake Build", flash_label],
            "problemMatcher": [],
            "presentation": {"reveal": "always", "panel": "dedicated", "clear": True},
        },
    ]


def build_settings(cfg: Config) -> dict:
    settings: dict = {}
    if cfg.cmake_path:
        settings["cmake.cmakePath"] = cfg.cmake_path.replace("\\", "/")
    settings["cmake.preferredGenerators"] = ["Ninja"]
    settings["cmake.configureArgs"] = []
    settings["stm32cube-ide-clangd.path"] = "cube"
    if cfg.gcc_bin:
        gcc = cfg.gcc_bin.replace("\\", "/")
        settings["stm32cube-ide-clangd.arguments"] = [
            "starm-clangd",
            f"--query-driver={gcc}/arm-none-eabi-gcc*",
            f"--query-driver={gcc}/arm-none-eabi-g++*",
        ]
    if cfg.format_on_save:
        settings["editor.formatOnSave"] = True
    settings["VsCodeTaskButtons.showCounter"] = False
    settings["VsCodeTaskButtons.tasks"] = [
        {
            "label": "$(gear) 编译",
            "task": "STM32: CMake Build",
            "alignment": "left",
            "tooltip": "编译当前工程（CMake + Ninja）",
        },
        {
            "label": f"$(cloud-download) {cfg.device_name or '烧录'} 烧录",
            "task": f"STM32: OpenOCD: Flash project{cfg.task_suffix}",
            "alignment": "left",
            "tooltip": "使用 OpenOCD 烧录当前工程固件并复位",
        },
        {
            "label": "$(zap) 编译+烧录",
            "task": "STM32: Build and Flash",
            "alignment": "left",
            "tooltip": "先编译再烧录，一步完成",
        },
    ]
    return settings


def write_tasks_json(cfg: Config) -> tuple[bool, str]:
    path = cfg.project / ".vscode" / "tasks.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    existing: list = []
    if path.is_file():
        try:
            data = parse_jsonc(detect.read_text(path))
            existing = data.get("tasks") or []
            if not isinstance(existing, list):
                existing = []
        except Exception as exc:
            return False, f"tasks.json 解析失败，已中止（未覆盖）：{exc}"

    kept = [
        t for t in existing
        if not (isinstance(t, dict) and str(t.get("label", "")).startswith("STM32:"))
    ]
    payload = {"version": "2.0.0", "tasks": kept + build_tasks(cfg)}
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8", newline="")
    return True, "已写入 .vscode/tasks.json"


def write_settings_json(cfg: Config) -> tuple[bool, str]:
    path = cfg.project / ".vscode" / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    merged: dict = {}
    if path.is_file():
        try:
            merged = parse_jsonc(detect.read_text(path))
        except Exception as exc:
            return False, f"settings.json 解析失败，已中止（未覆盖）：{exc}"
    for key, value in build_settings(cfg).items():
        if key in SOFT_SETTINGS_KEYS and key in merged:
            continue  # 用户已有自己的配置，保留
        merged[key] = value
    path.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8", newline="")
    return True, "已写入 .vscode/settings.json"


def write_clang_format(cfg: Config) -> tuple[bool, str]:
    path = cfg.project / ".clang-format"
    if cfg.clang_style == "skip":
        return True, "保留 .clang-format 现状"
    content = CLANG_STYLES.get(cfg.clang_style)
    if content is None:
        return True, "保留 .clang-format 现状"
    if path.is_file() and detect.read_text(path) == content:
        return True, ".clang-format 已是最新"
    detect.write_text(path, content)
    return True, "已写入 .clang-format"


# ---------------------------------------------------------------- 预览与执行


def files_to_touch(cfg: Config) -> list[Path]:
    project = cfg.project
    files = [project / ".vscode" / "tasks.json", project / ".vscode" / "settings.json"]
    if cfg.cpp_mode in ("cpp_bare", "cpp_app") or (project / "CMakeLists.txt").is_file():
        files.append(project / "CMakeLists.txt")
    if cfg.clang_style != "skip":
        files.append(project / ".clang-format")
    return files


def plan_actions(cfg: Config) -> list[str]:
    p = cfg.project
    elf_name = cfg.elf_name
    if cfg.fix_name:
        cur, want, needed = detect.check_project_name(p)
        if needed and elf_name == f"{cur}.elf":
            elf_name = f"{want}.elf"

    lines: list[str] = [f"工程目录：{p}"]
    if cfg.cmake_path:
        lines.append(f"CMake：{cfg.cmake_path}")
    if cfg.openocd_exe:
        lines.append(f"OpenOCD：{cfg.openocd_exe}")
        lines.append(f"scripts：{cfg.scripts_dir}")
    speed_text = "HLA 默认时钟" if detect.is_hla(cfg.transport) else f"{cfg.adapter_speed} kHz"
    lines.append(f"烧录器：{cfg.device_name} → {cfg.interface_cfg}（{cfg.transport} · {speed_text}）")
    lines.append(f"目标：{cfg.target_cfg}")
    lines.append(f"固件：build/Debug/{elf_name}")
    lines.append("")

    if cfg.backup:
        lines.append("① 备份将修改的文件到 .stm32-env-backups/<时间戳>/")
    if cfg.build_mode == "backup_delete":
        lines.append("② 备份 build 中的 ELF/HEX/BIN 后删除 build 目录")
    elif cfg.build_mode == "delete":
        lines.append("② 直接删除 build 目录（不可恢复）")
    else:
        lines.append("② 保留 build 目录")

    if cfg.fix_name:
        cur, want, needed = detect.check_project_name(p)
        lines.append(
            f"③ 工程名：{cur} → {want}" if needed else "③ 工程名：无需修正"
        )
    if cfg.fix_sources:
        missing = detect.find_missing_sources(p)
        lines.append(
            f"④ 收录源文件：{', '.join(missing)}" if missing else "④ 源文件：无需收录"
        )

    mode_text = {"c": "纯 C 环境", "cpp_bare": "裸机 C++ 环境", "cpp_app": "应用层 C++ 环境"}
    lines.append(f"⑤ CMakeLists 编译模式：{mode_text.get(cfg.cpp_mode, cfg.cpp_mode)}"
                 + (f"（{cfg.cpp_std}）" if cfg.cpp_mode != "c" else ""))
    lines.append("⑥ 写入 .vscode/tasks.json、.vscode/settings.json"
                 + ("、.clang-format" if cfg.clang_style != "skip" else ""))
    return lines


def apply_config(cfg: Config, log) -> bool:
    """执行全部写入。log(level, text) 由调用方提供，用于实时回显。"""
    project = cfg.project
    ok_all = True
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    if cfg.backup:
        files = files_to_touch(cfg)
        target, count = backup_files(project, files, stamp)
        log("ok" if count else "info",
            f"备份 {count} 个文件 → {target}" if count else "没有需要备份的文件")

    if cfg.build_mode in BUILD_MODES and cfg.build_mode != "keep":
        build = project / "build"
        if build.is_dir():
            if cfg.build_mode == "backup_delete":
                n = _backup_build_artifacts(project, stamp)
                log("info", f"已备份 build 中 {n} 个产物")
            try:
                _rmtree_safe(build)
                log("ok", "已删除 build 目录")
            except Exception as exc:
                log("err", f"删除 build 失败：{exc}")
                ok_all = False
        else:
            log("info", "build 目录不存在，跳过")

    if cfg.fix_name:
        cur, want, needed = detect.check_project_name(project)
        if needed:
            ok, msg = apply_project_name(project, want)
            log("ok" if ok else "err", msg)
            ok_all &= ok
            # 工程名改了，ELF 名字也会跟着变；同步给后面的 tasks.json 和烧录
            if ok and cfg.elf_name == f"{cur}.elf":
                cfg.elf_name = f"{want}.elf"
                log("info", f"固件名随工程名同步为 {cfg.elf_name}")

    if cfg.fix_sources:
        missing = detect.find_missing_sources(project)
        if missing:
            ok, msg = apply_user_sources(project, missing)
            log("ok" if ok else "err", msg)
            ok_all &= ok

    ok, msg = apply_cmake_mode(project, cfg.cpp_mode, cfg.cpp_std)
    log("ok" if ok else "err", msg)
    ok_all &= ok

    for fn in (write_tasks_json, write_settings_json, write_clang_format):
        ok, msg = fn(cfg)
        log("ok" if ok else "err", msg)
        ok_all &= ok

    if cfg.backup:
        removed = prune_backups(project)
        if removed:
            log("info", f"已清理 {removed} 份旧备份（只保留最近 10 份）")

    try:
        write_state(cfg, stamp)
    except OSError as exc:
        log("warn", f"状态记录写入失败（不影响配置，只是撤销时会退化成按特征识别）：{exc}")
    return ok_all


# ---------------------------------------------------------------- 写入痕迹

STATE = Path(".vscode") / ".stm32-env-state.json"


def state_path(project: Path) -> Path:
    return project / STATE


def write_state(cfg: Config, stamp: str) -> Path:
    """记下这次到底写了哪些键 / 任务 / 格式，撤销时按实际值比对，不误删用户改过的项。"""
    data = {
        "tool": "stm32-env",
        "schema": 1,
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "stamp": stamp,
        "settings": build_settings(cfg),
        "tasks": [str(t.get("label", "")) for t in build_tasks(cfg)],
        "clang_style": "" if cfg.clang_style == "skip" else cfg.clang_style,
    }
    path = state_path(cfg.project)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8", newline="")
    return path


def read_state(project: Path) -> dict:
    try:
        data = json.loads(state_path(project).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}
