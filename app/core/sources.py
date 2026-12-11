"""自定义源文件收录：扫描非 CubeMX 生成的 .c/.cpp/.h，补进顶层 CMakeLists。

在 CubeMX 的 CMake 工程里，`cmake/stm32cubemx/CMakeLists.txt` 每次点 Generate
都会被重写，所以自己加的 .c/.h 不能挂在那份文件里，只能挂到**顶层**
`CMakeLists.txt`（只生成一次）的 `target_sources` 与
`target_include_directories` 里 —— 这就是 CubeIDE 里「添加文件链接」的等价物。

本模块只做纯文本处理，不依赖界面：
    plan(project)            -> Plan     只检测，不改文件
    apply(project, prune)    -> (ok, msg) 写入（幂等，重复跑不会重复加）

判定「已登记」用**完整相对路径**而不是文件名：工程里两个不同目录下都叫
util.c 时，只按文件名比对会漏掉一个（旧实现就是这样）。
"""
from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import detect

SOURCE_EXTS = {".c", ".cpp", ".cc", ".cxx", ".s", ".S"}
HEADER_EXTS = {".h", ".hpp", ".hh", ".hxx"}

# CubeMX 自己管理、或不该被当成用户源码的目录（名字匹配即整棵跳过）
SKIP_DIRS = {
    "build", "out", "cmake", "drivers", "middlewares", "cmsis",
    ".git", ".vscode", ".idea", ".cache", ".stm32-env-backups",
    "__pycache__", "build_py", "cmakefiles", "debug", "release",
}

SRC_HINT = "# Add user sources here"
INC_HINT = "# Add user defined include paths"

SRC_CALL = "target_sources"
INC_CALL = "target_include_directories"

_VARS = ("${CMAKE_CURRENT_SOURCE_DIR}", "${CMAKE_SOURCE_DIR}",
         "${PROJECT_SOURCE_DIR}", "${CMAKE_HOME_DIRECTORY}")

# target_* 里的作用域关键字，不是文件也不是目录，别当路径解析
KEYWORDS = {"PRIVATE", "PUBLIC", "INTERFACE", "SYSTEM", "BEFORE", "AFTER"}


@dataclass
class IncludeIssue:
    """某条 `#include "..."` 在现有 include 路径里找不到对应文件。"""

    source: str          # 哪个文件写的这条 include（相对路径）
    token: str           # include 的内容，如 sub/deep.h
    root: str = ""       # 自动补上的 include 根目录；空 = 工程里也找不到这个文件

    def text(self) -> str:
        if self.root:
            return f"{self.source} → #include \"{self.token}\"（已补 {self.root}）"
        return f"{self.source} → #include \"{self.token}\"（工程里找不到该头文件）"


@dataclass
class Plan:
    """一次检测的结论：要加什么、CMake 里已经有什么、哪些登记已失效。"""

    project: Path
    sources: list[str] = field(default_factory=list)          # 待收录的源文件（相对路径）
    includes: list[str] = field(default_factory=list)         # 待收录的头文件目录
    stale_sources: list[str] = field(default_factory=list)    # 顶层 CMake 登记但文件已不在
    stale_includes: list[str] = field(default_factory=list)
    registered_sources: list[str] = field(default_factory=list)
    registered_includes: list[str] = field(default_factory=list)
    unresolved: list[IncludeIssue] = field(default_factory=list)  # 解析不到的 #include
    error: str = ""

    @property
    def empty(self) -> bool:
        return not (self.sources or self.includes)

    @property
    def stale(self) -> list[str]:
        return self.stale_sources + self.stale_includes

    def summary(self) -> str:
        parts: list[str] = []
        if self.sources:
            parts.append(f"{len(self.sources)} 个源文件")
        if self.includes:
            parts.append(f"{len(self.includes)} 个头文件目录")
        text = "、".join(parts) if parts else "无需收录"
        if self.unresolved:
            text += f"；{len(self.unresolved)} 条 include 解析不到"
        if self.stale:
            text += f"；另有 {len(self.stale)} 条登记已失效"
        return text


# ---------------------------------------------------------------- CMake 解析


def _strip_comment(line: str) -> str:
    """去掉行内 `#` 注释（引号内的 # 不算）。"""
    out, quote = [], False
    for ch in line:
        if ch == '"':
            quote = not quote
        if ch == "#" and not quote:
            break
        out.append(ch)
    return "".join(out)


def _tokens(inner: str) -> list[str]:
    """把一段 CMake 参数拆成 token：按空白切，保留引号内的空格。"""
    tokens: list[str] = []
    for raw in inner.splitlines():
        for part in re.findall(r'"[^"]*"|[^\s]+', _strip_comment(raw)):
            tokens.append(part)
    return tokens


def _call_bodies(text: str, name: str) -> list[tuple[int, int]]:
    """返回 `name( ... )` 的 (左括号位置, 右括号位置)，做括号配平。"""
    spans: list[tuple[int, int]] = []
    for m in re.finditer(rf"(?<![\w.]){re.escape(name)}\s*\(", text):
        open_idx = text.index("(", m.start())
        depth = 0
        for i in range(open_idx, len(text)):
            if text[i] == "(":
                depth += 1
            elif text[i] == ")":
                depth -= 1
                if depth == 0:
                    spans.append((open_idx, i))
                    break
    return spans


def _rel(path: Path, project: Path) -> str:
    """转成相对工程根的 posix 路径；在工程外就保留绝对路径。"""
    p = Path(os.path.normpath(str(path)))
    root = Path(os.path.normpath(str(project)))
    try:
        return p.relative_to(root).as_posix()
    except ValueError:
        return p.as_posix()


def _key(rel: str) -> str:
    return os.path.normcase(rel)


def _resolve(token: str, base: Path, project: Path) -> str | None:
    """把一个 CMake token 解析成相对路径；不是路径就返回 None。"""
    tok = token.strip().strip('"')
    if not tok or tok.startswith("$<") or tok.upper() in KEYWORDS:
        return None
    for var in _VARS:
        tok = tok.replace(var, str(project if var != "${CMAKE_CURRENT_SOURCE_DIR}" else base))
    tok = tok.replace("\\", "/")
    if "${" in tok or tok.startswith("-"):
        return None
    p = Path(tok)
    if not p.is_absolute():
        p = base / tok
    return _rel(p, project)


def _entries(text: str, name: str, base: Path, project: Path,
             exts: set[str] | None = None) -> list[str]:
    """提取某个 target_* 调用里登记的路径（可按扩展名过滤）。"""
    out: list[str] = []
    for open_idx, close_idx in _call_bodies(text, name):
        for tok in _tokens(text[open_idx + 1:close_idx]):
            rel = _resolve(tok, base, project)
            if rel and (exts is None or Path(rel).suffix in exts):
                out.append(rel)
    return out


def _cubemx_lists(project: Path) -> tuple[set[str], set[str]]:
    """CubeMX 生成的源文件与 include 目录（相对路径）。"""
    mx = project / "cmake" / "stm32cubemx" / "CMakeLists.txt"
    if not mx.is_file():
        return set(), set()
    text = detect.read_text(mx)
    base = mx.parent
    sources: set[str] = set()
    for tok in _tokens(_strip_comments_only(text)):
        rel = _resolve(tok, base, project)
        if rel and Path(rel).suffix in SOURCE_EXTS:
            sources.add(_key(rel))
    includes: set[str] = set()
    for open_idx, close_idx in _call_bodies(text, "set"):
        inner = text[open_idx + 1:close_idx]
        if not re.match(r"\s*MX_Include_Dirs\b", inner):
            continue
        for tok in _tokens(inner):
            rel = _resolve(tok, base, project)
            if rel and Path(rel).suffix == "":
                includes.add(_key(rel))
    return sources, includes


def _strip_comments_only(text: str) -> str:
    return "\n".join(_strip_comment(line) for line in text.splitlines())


# ---------------------------------------------------------------- 工程扫描


def _walk(project: Path):
    """遍历工程，跳过 build/Drivers/中间件等目录。"""
    for root, dirs, files in os.walk(project):
        dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS]
        yield Path(root), files


def _scan_all(project: Path) -> tuple[list[str], list[str], list[str]]:
    """返回 (源文件, 头文件, 头文件目录)，均已排序去重。"""
    sources: set[str] = set()
    header_files: set[str] = set()
    header_dirs: set[str] = set()
    for folder, files in _walk(project):
        for name in files:
            suffix = Path(name).suffix
            rel = _rel(folder / name, project)
            if suffix in SOURCE_EXTS:
                if name.lower().startswith("startup_") and suffix.lower() == ".s":
                    continue      # 启动文件由 CubeMX 生成并登记
                if rel.lower().startswith("core/src/") and detect.CUBEMX_GENERATED.match(name):
                    continue      # main.c / gpio.c / stm32f1xx_it.c ...
                sources.add(rel)
            elif suffix in HEADER_EXTS:
                header_files.add(rel)
                header_dirs.add(_rel(folder, project))
    return (sorted(sources, key=str.lower),
            sorted(header_files, key=str.lower),
            sorted(header_dirs, key=str.lower))


def scan(project: Path) -> tuple[list[str], list[str]]:
    """返回 (源文件相对路径列表, 头文件所在目录列表)。"""
    sources, _headers, dirs = _scan_all(project)
    return sources, dirs


# ---------------------------------------------------------------- include 解析

INCLUDE_RE = re.compile(r'^\s*#\s*include\s+"([^"]+)"')
_IF_RE = re.compile(r"^\s*#\s*if(n?def)?\b")
_ENDIF_RE = re.compile(r"^\s*#\s*endif\b")


def _includes_of(project: Path, rel: str) -> list[str]:
    """读一个文件里**无条件**的 `#include "..."`。

    `#ifdef HAL_XXX_MODULE_ENABLED` 里的 include 只在宏打开时才生效，
    像 stm32f1xx_hal_conf.h 会把所有外设头都写一遍，直接全算会报一堆假缺失。
    所以按预处理块深度过滤：只看最外层（depth 0）的 include。
    尖括号的系统头不算。
    """
    path = project / rel
    try:
        text = detect.read_text(path)
    except OSError:
        return []
    out: list[str] = []
    depth = 0
    for line in text.splitlines():
        if _IF_RE.match(line):
            depth += 1
            continue
        if _ENDIF_RE.match(line):
            depth = max(0, depth - 1)
            continue
        if depth:
            continue
        m = INCLUDE_RE.match(line)
        if m and m.group(1).strip():
            out.append(m.group(1).strip())
    return out


def _resolves(project: Path, from_rel: str, token: str, candidates: set[str]) -> bool:
    """这条 include 能不能被找到：先看同目录，再看各 include 目录。"""
    token = token.replace("\\", "/")
    while token.startswith("./"):
        token = token[2:]
    base = (project / from_rel).parent
    if (base / token).is_file():
        return True
    for folder in candidates:
        if (project / folder / token).is_file():
            return True
    return False


def _include_root(project: Path, token: str, header_files: list[str]) -> str:
    """按 `#include "sub/x.h"` 反推该加的 include 根目录。

    头文件在 `User/Inc/sub/x.h`、include 写 `"sub/x.h"` 时，需要的是
    `User/Inc` 而不是 `User/Inc/sub`——从完整路径里把 token 前缀削掉即可。
    """
    token = token.replace("\\", "/")
    while token.startswith("./"):
        token = token[2:]
    for rel in header_files:
        if rel.endswith("/" + token):
            return rel[: len(rel) - len(token)].rstrip("/")
    return ""


def _check_includes(project: Path, sources: list[str], headers: list[str],
                    candidates: set[str]) -> list[IncludeIssue]:
    issues: list[IncludeIssue] = []
    for rel in sources + headers:
        for token in _includes_of(project, rel):
            if _resolves(project, rel, token, candidates):
                continue
            issues.append(IncludeIssue(source=rel, token=token))
    return issues


def plan(project: Path) -> Plan:
    """只检测：该加什么、已有什么、哪些登记失效。"""
    project = Path(project)
    top = project / "CMakeLists.txt"
    result = Plan(project=project)
    if not top.is_file():
        result.error = "缺少顶层 CMakeLists.txt"
        return result
    text = detect.read_text(top)
    if not text:
        result.error = "CMakeLists.txt 读取失败或为空"
        return result

    top_sources = _entries(text, SRC_CALL, top.parent, project, SOURCE_EXTS)
    top_includes = _entries(text, INC_CALL, top.parent, project)
    mx_sources, mx_includes = _cubemx_lists(project)

    registered_s = {_key(x) for x in top_sources} | mx_sources
    registered_i = {_key(x) for x in top_includes} | mx_includes
    result.registered_sources = sorted(set(top_sources), key=str.lower)
    result.registered_includes = sorted(set(top_includes), key=str.lower)

    all_sources, header_files, header_dirs = _scan_all(project)
    result.sources = [x for x in all_sources if _key(x) not in registered_s]
    result.includes = [x for x in header_dirs if _key(x) not in registered_i]

    # include 解析：先按“已登记 + 将要新增 + 文件同目录”判断能否找到，
    # 找不到的再按 #include 里的子路径反推该补的根目录（如 User/Inc）。
    candidates = {_key(x) for x in top_includes} | mx_includes | {_key(x) for x in header_dirs}
    issues = _check_includes(project, all_sources, header_files, candidates)
    if issues:
        known = {_key(x) for x in result.includes} | registered_i
        for issue in issues:
            root = _include_root(project, issue.token, header_files)
            if root and _key(root) not in known:
                issue.root = root
                result.includes.append(root)
                known.add(_key(root))
            elif root:
                issue.root = root
        result.unresolved = issues
        result.includes = sorted(set(result.includes), key=str.lower)

    # 只检查顶层托管区的失效登记（CubeMX 那份会被重新生成，轮不到我们管）
    for rel in top_sources:
        if not (project / rel).exists():
            result.stale_sources.append(rel)
    for rel in top_includes:
        if not (project / rel).is_dir():
            result.stale_includes.append(rel)
    return result


# ---------------------------------------------------------------- 写入


def _insert(text: str, name: str, entries: list[str], hint: str,
            project: Path, base: Path) -> str:
    """把 entries 插到 target_* 调用里：优先紧跟提示注释，否则放右括号前。"""
    spans = _call_bodies(text, name)
    if not spans:
        return text
    open_idx, close_idx = spans[0]
    inner = text[open_idx + 1:close_idx]
    nl = detect.newline_of(text)
    indent = "    "
    added = "".join(f"{indent}{_quote(rel)}{nl}" for rel in entries)

    m = re.search(re.escape(hint) + r"[^\r\n]*", inner)
    if m:
        at = open_idx + 1 + m.end()
        prefix = "" if text[:at].endswith(nl) else nl
        return text[:at] + prefix + added.rstrip("\r\n") + text[at:]

    at = close_idx
    prefix = "" if text[:at].endswith(nl) else nl
    return text[:at] + prefix + added.rstrip("\r\n") + nl + text[at:]


def _append_block(text: str, name: str, entries: list[str]) -> str:
    """顶层 CMakeLists 里根本没有这个 target_* 调用时，补一整块。"""
    nl = detect.newline_of(text)
    body = "".join(f"    {_quote(rel)}{nl}" for rel in entries)
    block = f"target_{name}(${{CMAKE_PROJECT_NAME}} PRIVATE{nl}{body})"
    head = "" if text.endswith(nl) else nl
    return text + head + nl + block + nl


def _quote(rel: str) -> str:
    return f'"{rel}"' if " " in rel else rel


def _prune(text: str, name: str, stale: set[str], project: Path, base: Path) -> str:
    """删掉 target_* 里登记了、但文件已经不存在的行。"""
    if not stale:
        return text
    spans = list(reversed(_call_bodies(text, name)))
    for open_idx, close_idx in spans:
        inner = text[open_idx + 1:close_idx]
        lines = inner.splitlines(keepends=True)
        kept: list[str] = []
        for line in lines:
            toks = _tokens(line)
            rels = [r for r in (_resolve(t, base, project) for t in toks) if r]
            if rels and all(_key(r) in stale for r in rels):
                continue
            kept.append(line)
        text = text[:open_idx + 1] + "".join(kept) + text[close_idx:]
    return text


def render(project: Path, p: Plan, prune: bool = False) -> str:
    """按 Plan 生成新的 CMakeLists 文本（不改文件，便于测试与预览）。"""
    top = project / "CMakeLists.txt"
    text = detect.read_text(top)
    if prune:
        text = _prune(text, SRC_CALL, {_key(x) for x in p.stale_sources}, project, top.parent)
        text = _prune(text, INC_CALL, {_key(x) for x in p.stale_includes}, project, top.parent)
    if p.sources:
        if _call_bodies(text, SRC_CALL):
            text = _insert(text, SRC_CALL, p.sources, SRC_HINT, project, top.parent)
        else:
            text = _append_block(text, "sources", p.sources)
    if p.includes:
        if _call_bodies(text, INC_CALL):
            text = _insert(text, INC_CALL, p.includes, INC_HINT, project, top.parent)
        else:
            text = _append_block(text, "include_directories", p.includes)
    return text


def backup(project: Path) -> Path | None:
    """写入前把 CMakeLists.txt 复制到 .stm32-env-backups/sources_<时间戳>/。"""
    top = project / "CMakeLists.txt"
    if not top.is_file():
        return None
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = project / ".stm32-env-backups" / f"sources_{stamp}"
    target.mkdir(parents=True, exist_ok=True)
    dest = target / "CMakeLists.txt"
    shutil.copy2(top, dest)
    return dest


def apply(project: Path, prune: bool = False, do_backup: bool = True) -> tuple[bool, str]:
    """执行收录，幂等：没有要改的就直接返回。"""
    project = Path(project)
    p = plan(project)
    if p.error:
        return False, p.error
    if p.empty and not (prune and p.stale):
        return True, "无需收录，构建列表与源码一致"
    new = render(project, p, prune)
    top = project / "CMakeLists.txt"
    if new == detect.read_text(top):
        return True, "无需收录，构建列表与源码一致"
    if do_backup:
        backup(project)
    detect.write_text(top, new)
    after = plan(project)
    if after.sources or after.includes:
        return False, "写入后仍有未收录项，请检查 CMakeLists：\n" + "\n".join(after.sources + after.includes)
    parts: list[str] = []
    if p.sources:
        parts.append(f"{len(p.sources)} 个源文件")
    if p.includes:
        parts.append(f"{len(p.includes)} 个头文件目录")
    if prune and p.stale:
        parts.append(f"清理 {len(p.stale)} 条失效登记")
    return True, "已收录 " + "、".join(parts)


# ---------------------------------------------------------------- 报告


def report(project: Path, prefix: str = "") -> list[str]:
    """给日志/预览用的人话版结论（prefix 用于对齐执行计划里的序号）。"""
    p = plan(project)
    if p.error:
        return [f"{prefix}源文件：{p.error}"]
    lines: list[str] = []
    if p.sources:
        lines.append(f"待收录源文件：{', '.join(p.sources)}")
    if p.includes:
        lines.append(f"待收录头文件目录：{', '.join(p.includes)}")
    if p.stale:
        lines.append(f"登记已失效：{', '.join(p.stale)}（用 --prune 清理）")
    if p.unresolved:
        lines.append(f"include 解析不到 {len(p.unresolved)} 条：")
        lines.extend(f"  {issue.text()}" for issue in p.unresolved)
    if not lines:
        return [f"{prefix}源文件：已全部收录"]
    out = [f"{prefix}{lines[0]}"]
    pad = " " * len(prefix)
    out += [f"{pad}{x}" for x in lines[1:]]
    return out
