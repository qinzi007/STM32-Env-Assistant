"""构建缓存体检：工程复制 / 改名后，构建前识别 build 内的旧缓存并安全清理。

纯函数模块（不依赖 tkinter），方便被 runner 构建前调用、被 tools/check_cache.py
单独使用，也方便单测。核心原则：

- 旧路径：CMakeCache.txt 的 CMAKE_HOME_DIRECTORY / *_SOURCE_DIR、compile_commands.json
  的 directory、cmake_install.cmake 的安装目录等与当前工程不一致；
- 旧工程名：CMAKE_PROJECT_NAME / 生成文件里的 <旧名>.elf、*_SOURCE_DIR 前缀等与当前
  CMakeLists.txt 的 CMAKE_PROJECT_NAME 不一致；
- 旧产物：build/<配置>/ 下残留的旧工程 *.elf / *.map / *.bin / *.hex；
- 清理范围严格限制在 build 目录内的生成物（白名单 + 路径归属校验），
  源码、未知文件、当前固件一律不碰。
"""
from __future__ import annotations

import json
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from . import detect

# 可以整份重建的缓存 / 生成文件（位于 build/<配置>/ 顶层）
CACHE_FILES = (
    "CMakeCache.txt",
    "compile_commands.json",
    "cmake_install.cmake",
    "build.ninja",
    "rules.ninja",
    ".ninja_deps",
    ".ninja_log",
    "CTestTestfile.cmake",
    "install_manifest.txt",
)
# 由 CMake / Ninja 生成、可整目录删除的子目录（只允许 build/<配置>/ 直接的这些名字）
CACHE_DIRS = ("CMakeFiles", "cmake", ".cmake")
ARTIFACT_SUFFIXES = (".elf", ".map", ".bin", ".hex")

# 扫描旧引用时只读文本类文件，避免读 .o/.idx 等二进制
_TEXT_SUFFIXES = (".txt", ".json", ".cmake", ".ninja", ".log", ".yaml", ".yml")
_ALWAYS_TEXT = {"CMakeCache.txt", "compile_commands.json", "cmake_install.cmake",
                "build.ninja", "rules.ninja", ".ninja_log"}
_SKIP_DIRS = {".cache", ".cmake", "CMakeFiles"}
_MAX_SCAN_BYTES = 1_500_000
_NAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{2,}$")


@dataclass
class Finding:
    """一条体检发现。kind: missing_cache / old_path / old_name / stale_reference / stale_artifact"""

    kind: str
    detail: str
    path: Path | None = None
    token: str = ""


@dataclass
class Audit:
    project: Path
    build_root: Path
    project_name: str
    elf_name: str
    config_dirs: list[Path] = field(default_factory=list)
    cache_home: str | None = None
    cache_project: str | None = None
    old_paths: list[str] = field(default_factory=list)
    old_names: list[str] = field(default_factory=list)
    stale_artifacts: list[Path] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)

    @property
    def dirty(self) -> bool:
        return bool(self.findings)

    @property
    def needs_configure(self) -> bool:
        """是否必须重新生成构建配置（旧产物本身不需要重配）。"""
        return any(f.kind != "stale_artifact" for f in self.findings)

    def reason(self) -> str:
        """一行原因，供 needs_configure 返回与日志使用。"""
        details: list[str] = []
        seen: set[str] = set()
        for f in self.findings:
            if f.detail not in seen:
                seen.add(f.detail)
                details.append(f.detail)
        if not details:
            return ""
        if len(details) > 3:
            return "；".join(details[:3]) + f" 等 {len(details)} 项"
        return "；".join(details)

    def summary_lines(self) -> list[str]:
        """给人看的摘要：旧路径/旧工程名/旧产物逐条，旧引用按文件合并。"""
        lines: list[str] = []
        refs: dict[Path, list[str]] = {}
        for f in self.findings:
            if f.kind == "stale_reference" and f.path is not None:
                refs.setdefault(f.path, []).append(f.token)
            else:
                lines.append(f.detail)
        shown = 0
        for path, tokens in refs.items():
            if shown >= 6:
                break
            try:
                rel = path.relative_to(self.project).as_posix()
            except ValueError:
                rel = str(path)
            uniq = list(dict.fromkeys(t for t in tokens if t))
            suffix = " 等" if len(uniq) > 3 else ""
            lines.append(f"{rel} 仍引用旧路径/工程名：{'、'.join(uniq[:3])}{suffix}")
            shown += 1
        if len(refs) > shown:
            lines.append(f"另有 {len(refs) - shown} 个生成文件仍含旧引用")
        return lines


# ---------------------------------------------------------------- 基础工具


def _norm(path: str | Path) -> str:
    """Windows 大小写 / 斜杠归一化后的比较键。"""
    try:
        raw = os.path.realpath(str(path))
    except OSError:
        raw = str(path)
    return os.path.normcase(raw).replace("\\", "/").rstrip("/")


def _same_path(a: str | Path, b: str | Path) -> bool:
    return _norm(a) == _norm(b)


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def read_project_name(project: Path) -> str:
    """当前工程名：优先 CMakeLists.txt 的 set(CMAKE_PROJECT_NAME ...)，否则目录名。"""
    top = project / "CMakeLists.txt"
    if top.is_file():
        text = detect.read_text(top)
        m = re.search(
            r"set\s*\(\s*CMAKE_PROJECT_NAME\s+([^\s\)]+)\s*\)", text, re.IGNORECASE
        )
        if m and "${" not in m.group(1):
            name = m.group(1).strip().strip('"')
            if name:
                return name
        m = re.search(r"project\s*\(\s*([A-Za-z0-9_.\-]+)", text, re.IGNORECASE)
        if m and "${" not in m.group(1):
            return m.group(1)
    return project.name


def _config_dirs(build_root: Path) -> list[Path]:
    """build 下真正生成过配置的目录（build/Debug 或 build 本身）。"""
    if not build_root.is_dir():
        return []
    candidates: list[Path] = [build_root]
    try:
        for d in sorted(build_root.iterdir(), key=lambda p: p.name.lower()):
            if d.is_dir() and not d.name.startswith(".") and d not in candidates:
                candidates.append(d)
    except OSError:
        pass
    marked: list[Path] = []
    for d in candidates:
        try:
            if ((d / "CMakeCache.txt").is_file()
                    or (d / "CMakeFiles").is_dir()
                    or (d / "build.ninja").is_file()):
                marked.append(d)
        except OSError:
            continue
    if not marked:
        dbg = build_root / "Debug"
        if dbg.is_dir():
            marked.append(dbg)
    return marked


def _read_cache(cache_path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        text = cache_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return values
    for line in text.splitlines():
        m = re.match(r"^([A-Za-z0-9_.\-]+)(?::[^=]*)?=(.*)$", line)
        if m:
            values[m.group(1)] = m.group(2).strip()
    return values


def _iter_text_files(config_dir: Path) -> list[tuple[Path, str]]:
    out: list[tuple[Path, str]] = []
    try:
        entries = sorted(config_dir.rglob("*"))
    except OSError:
        return out
    for p in entries:
        try:
            if not p.is_file():
                continue
            rel = p.relative_to(config_dir)
            if any(part in _SKIP_DIRS for part in rel.parts):
                continue
            name = p.name
            if name == ".ninja_deps" or p.suffix.lower() in (
                    ".o", ".obj", ".a", ".elf", ".bin", ".hex", ".map", ".idx",
                    ".dll", ".exe", ".pdb", ".binlog"):
                continue
            is_top = p.parent == config_dir and name in _ALWAYS_TEXT
            if not is_top and p.suffix.lower() not in _TEXT_SUFFIXES:
                continue
            if p.stat().st_size > _MAX_SCAN_BYTES:
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        out.append((p, text))
    return out


def _add_unique(items: list[str], value: str) -> None:
    if value and value not in items:
        items.append(value)


# ---------------------------------------------------------------- 体检


def inspect(project: Path, expected_elf: str | None = None) -> Audit:
    """扫描工程 build 目录，识别旧路径 / 旧工程名 / 旧产物。

    expected_elf: 可选的当前固件名（如配置里的自定义 ELF），用于避免把当前固件误判成旧产物。
    """
    project = Path(project)
    build_root = project / "build"
    current_name = read_project_name(project)
    allowed_stems = {current_name.lower()}
    if expected_elf:
        stem = Path(str(expected_elf)).stem.lower()
        if stem:
            allowed_stems.add(stem)
    audit = Audit(project=project, build_root=build_root, project_name=current_name,
                  elf_name=f"{current_name}.elf")
    audit.config_dirs = _config_dirs(build_root)
    if not audit.config_dirs:
        audit.findings.append(Finding("missing_cache", "缺少 CMake 缓存"))
        return audit

    old_paths: list[str] = []
    old_names: list[str] = []

    def add_old_path(value: str) -> None:
        if value and not _same_path(value, project):
            _add_unique(old_paths, value)

    cache_seen = False
    texts: list[tuple[Path, str]] = []
    for cfg_dir in audit.config_dirs:
        cache_file = cfg_dir / "CMakeCache.txt"
        if cache_file.is_file():
            cache_seen = True
            values = _read_cache(cache_file)
            home = values.get("CMAKE_HOME_DIRECTORY")
            proj = values.get("CMAKE_PROJECT_NAME")
            if home:
                audit.cache_home = audit.cache_home or home
                if not _same_path(home, project):
                    add_old_path(home)
                    audit.findings.append(Finding(
                        "old_path", f"缓存指向旧目录 {home}", cache_file, home))
            if proj:
                audit.cache_project = audit.cache_project or proj
                if proj.lower() != current_name.lower():
                    _add_unique(old_names, proj)
                    audit.findings.append(Finding(
                        "old_name",
                        f"缓存中的旧工程名为 {proj}（当前 {current_name}）",
                        cache_file, proj))
            for key, value in values.items():
                kl = key.lower()
                if kl.endswith("_source_dir") and value:
                    prefix = key[:-len("_source_dir")]
                    if prefix and prefix.lower() != current_name.lower() \
                            and _NAME_RE.match(prefix):
                        _add_unique(old_names, prefix)
                    if not _same_path(value, project):
                        add_old_path(value)
                elif kl.endswith("_binary_dir") and value:
                    if not _same_path(value, cfg_dir):
                        add_old_path(value)
        texts.extend(_iter_text_files(cfg_dir))

    if not cache_seen:
        audit.findings.append(Finding("missing_cache", "缺少 CMake 缓存"))

    # compile_commands.json 的 directory 应等于当前构建目录
    for cfg_dir in audit.config_dirs:
        cc = cfg_dir / "compile_commands.json"
        if not cc.is_file():
            continue
        try:
            entries = json.loads(cc.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            entries = []
        if isinstance(entries, list):
            for entry in entries:
                if isinstance(entry, dict):
                    directory = entry.get("directory")
                    if isinstance(directory, str) and directory:
                        if not _same_path(directory, cfg_dir):
                            add_old_path(directory)

    # cmake_install.cmake 首行安装目录应指向当前工程
    for cfg_dir in audit.config_dirs:
        inst = cfg_dir / "cmake_install.cmake"
        if not inst.is_file():
            continue
        m = re.search(r"^# Install script for directory:\s*(.+)$",
                      detect.read_text(inst), re.MULTILINE)
        if m:
            add_old_path(m.group(1).strip())

    # 旧产物：build/<配置>/ 顶层 *.elf/*.map/*.bin/*.hex 的文件名主干与当前工程不符
    for cfg_dir in audit.config_dirs:
        try:
            entries = sorted(cfg_dir.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        for p in entries:
            if not p.is_file() or p.suffix.lower() not in ARTIFACT_SUFFIXES:
                continue
            stem = p.stem
            if stem.lower() not in allowed_stems:
                audit.stale_artifacts.append(p)
                if _NAME_RE.match(stem):
                    _add_unique(old_names, stem)

    # 从生成文本里再找旧工程名（<旧名>.elf 引用、安装前缀等）
    for _p, text in texts:
        for m in re.finditer(r"([A-Za-z0-9_.\-]{2,})\.elf\b", text, re.IGNORECASE):
            stem = m.group(1)
            if stem.lower() not in allowed_stems and not stem.startswith("$"):
                _add_unique(old_names, stem)
        for m in re.finditer(r'CMAKE_INSTALL_PREFIX[^\n]*?/([A-Za-z0-9_.\-]+)["\s]', text):
            prefix = m.group(1)
            if prefix.lower() not in allowed_stems and _NAME_RE.match(prefix):
                _add_unique(old_names, prefix)

    audit.old_paths = old_paths
    audit.old_names = [n for n in old_names
                       if n.lower() not in allowed_stems
                       and n not in ("Program", "Files", "Debug", "Release", "build")]

    # 扫描旧路径 / 旧工程名的残留引用
    seen_ref: set[tuple[str, str]] = set()
    for p, text in texts:
        try:
            rel = p.relative_to(project)
        except ValueError:
            rel = p
        low_text = text.lower().replace("\\", "/")
        for old_path in old_paths:
            token = old_path.replace("\\", "/").rstrip("/").lower()
            if len(token) >= 3 and token in low_text:
                key = (str(p), old_path)
                if key not in seen_ref:
                    seen_ref.add(key)
                    audit.findings.append(Finding(
                        "stale_reference",
                        f"{rel} 仍引用旧路径 {old_path}", p, old_path))
        for old_name in audit.old_names:
            pattern = rf"(?<![A-Za-z0-9_]){re.escape(old_name)}(?![A-Za-z0-9_])"
            if re.search(pattern, text, re.IGNORECASE):
                key = (str(p), old_name)
                if key not in seen_ref:
                    seen_ref.add(key)
                    audit.findings.append(Finding(
                        "stale_reference",
                        f"{rel} 仍引用旧工程名 {old_name}", p, old_name))

    for p in audit.stale_artifacts:
        try:
            rel = p.relative_to(project)
        except ValueError:
            rel = p
        audit.findings.append(Finding(
            "stale_artifact", f"build 中残留旧产物 {rel.as_posix()}", p, p.name))

    return audit


# ---------------------------------------------------------------- 清理


def plan_cleanup(audit: Audit, force_generated: bool = False) -> list[Path]:
    """返回本次要清理的路径（只含 build 内白名单生成物与旧产物）。"""
    targets: list[Path] = []
    seen: set[Path] = set()

    def add(p: Path) -> None:
        try:
            key = p.resolve()
        except OSError:
            key = p
        if key not in seen:
            seen.add(key)
            targets.append(p)

    include_generated = force_generated or audit.needs_configure
    cfg_dirs = audit.config_dirs or ([audit.build_root / "Debug"]
                                    if audit.build_root.is_dir() else [])
    if include_generated:
        for cfg_dir in cfg_dirs:
            for name in CACHE_FILES + CACHE_DIRS:
                p = cfg_dir / name
                try:
                    if p.exists() or p.is_symlink():
                        add(p)
                except OSError:
                    continue
    for p in audit.stale_artifacts:
        add(p)
    return targets


def clean(audit: Audit, force_generated: bool = False) -> list[Path]:
    """按体检结果清理 build 内缓存与旧产物，返回实际删除的路径。

    先整体校验路径归属再动手：任何不在 build 目录内、或不在白名单内的目标都会
    直接抛 ValueError，且不会删除任何文件（保证不会误删源码）。
    """
    targets = plan_cleanup(audit, force_generated=force_generated)
    build_root = audit.build_root.resolve()
    cfg_dirs = [d.resolve() for d in (audit.config_dirs or [
        audit.build_root / "Debug"])]
    allowed_files = set(CACHE_FILES)
    allowed_dirs = set(CACHE_DIRS)
    stale_set: set[Path] = set()
    for p in audit.stale_artifacts:
        try:
            stale_set.add(p.resolve())
        except OSError:
            continue

    validated: list[tuple[Path, Path]] = []
    for p in targets:
        try:
            rp = p.resolve()
        except OSError as exc:
            raise ValueError(f"无法解析清理目标：{p}（{exc}）") from exc
        if not _is_within(rp, build_root):
            raise ValueError(f"拒绝清理 build 目录之外的路径：{p}")
        parent = rp.parent
        if parent not in cfg_dirs:
            raise ValueError(f"拒绝清理非构建配置目录内的路径：{p}")
        if rp.is_dir() and rp.name in allowed_dirs:
            validated.append((p, rp))
            continue
        if rp.is_file() or not rp.exists():
            if rp.name in allowed_files:
                validated.append((p, rp))
                continue
            if rp in stale_set and rp.suffix.lower() in ARTIFACT_SUFFIXES:
                validated.append((p, rp))
                continue
        raise ValueError(f"拒绝清理不在白名单内的路径：{p}")

    removed: list[Path] = []
    for original, rp in validated:
        try:
            if rp.is_dir() and not rp.is_symlink():
                shutil.rmtree(rp)
            else:
                rp.unlink()
            removed.append(original)
        except FileNotFoundError:
            continue
        except OSError:
            # 旧产物/缓存可能被占用（如正在调试），跳过但不中断其它项
            continue
    return removed


# ---------------------------------------------------------------- 重新生成配置


def configure_args(project: Path, has_presets: bool | None = None) -> list[str]:
    """按当前源码路径与 CMakePresets.json 生成 configure 参数。"""
    project = Path(project)
    if has_presets is None:
        has_presets = ((project / "CMakePresets.json").is_file()
                       or (project / "CMakeUserPresets.json").is_file())
    if has_presets:
        return ["--preset", "Debug"]
    return ["-S", ".", "-B", "build/Debug", "-G", "Ninja",
            "-DCMAKE_BUILD_TYPE=Debug"]


def prepare_text(project: Path, expected_elf: str | None = None) -> tuple[Audit, list[Path]]:
    """检测并清理（不执行 cmake），返回 (体检结果, 待清理路径)。供 CLI/测试复用。"""
    audit = inspect(project, expected_elf=expected_elf)
    return audit, plan_cleanup(audit)
