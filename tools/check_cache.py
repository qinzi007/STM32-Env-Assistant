"""独立脚本：检测并清理「复制 / 改名工程」后 build 目录里的旧 CMake 缓存。

背景：把 8.1.1ADC_Measure 复制成 8.1.2 后，build/Debug 里的 CMakeCache.txt、
compile_commands.json、cmake_install.cmake 等仍指向旧路径 / 旧工程名，
build 下还残留旧工程名的 .elf/.map，CMake 会报源目录不一致或链接到旧目标。

用法：
    py tools/check_cache.py <工程目录>                 # 只检测，不改任何文件
    py tools/check_cache.py <工程目录> --clean         # 只清理 build 内缓存与旧产物
    py tools/check_cache.py <工程目录> --rebuild       # 清理后按当前路径/工程名重新生成配置
    py tools/check_cache.py <工程目录> --rebuild --cmake <cmake.exe> --elf <固件名.elf>
    py tools/check_cache.py <工程目录> --json          # 机器可读输出

退出码：0 = 一致或已处理成功；1 = 发现旧缓存但未 --clean / --rebuild；2 = 参数或执行错误。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core import build_cache, detect  # noqa: E402


def _rel(project: Path, path: Path) -> str:
    try:
        return path.relative_to(project).as_posix()
    except ValueError:
        return str(path)


def _audit_json(project: Path, audit: build_cache.Audit) -> dict:
    return {
        "project": str(project),
        "project_name": audit.project_name,
        "elf_name": audit.elf_name,
        "dirty": audit.dirty,
        "needs_configure": audit.needs_configure,
        "cache_home": audit.cache_home,
        "cache_project": audit.cache_project,
        "old_paths": audit.old_paths,
        "old_names": audit.old_names,
        "stale_artifacts": [_rel(project, p) for p in audit.stale_artifacts],
        "findings": [{"kind": f.kind, "detail": f.detail,
                      "path": _rel(project, f.path) if f.path else None}
                     for f in audit.findings],
        "cleanup_plan": [_rel(project, p)
                         for p in build_cache.plan_cleanup(audit)],
    }


def _print_audit(project: Path, audit: build_cache.Audit) -> None:
    head = f"{project.name}（工程名 {audit.project_name}）"
    if not audit.dirty:
        if not audit.config_dirs:
            print(f"{head}: 未找到 build 配置，无需清理（构建时会生成）")
        else:
            print(f"{head}: 构建缓存正常，路径 / 工程名 / 产物均一致")
        return
    print(f"{head}: 发现旧构建缓存")
    for line in audit.summary_lines():
        print(f"  - {line}")
    plan = build_cache.plan_cleanup(audit)
    if plan:
        print(f"  待清理（仅 build 内）共 {len(plan)} 项：")
        for p in plan:
            print(f"    - {_rel(project, p)}")


def _run_configure(project: Path, cmake: str, has_presets: bool) -> int:
    args = build_cache.configure_args(project, has_presets)
    env = os.environ.copy()
    extra = [str(Path(cmake).parent)]
    for path in (detect.find_ninja(), detect.find_gcc()):
        if path:
            extra.append(path)
    parts = [p for p in extra if Path(p).exists()]
    if parts:
        env["PATH"] = os.pathsep.join(parts) + os.pathsep + env.get("PATH", "")
    print(f"  执行：{cmake} {' '.join(args)}")
    try:
        proc = subprocess.run([cmake, *args], cwd=str(project), env=env)
    except OSError as exc:
        print(f"  启动 cmake 失败：{exc}")
        return 2
    return proc.returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="检测并清理复制/改名工程后 build 目录中的旧 CMake 缓存与旧产物")
    parser.add_argument("project", help="工程目录（含 CMakeLists.txt）")
    parser.add_argument("--clean", action="store_true",
                        help="清理 build 内缓存/生成文件与旧工程产物（不重新配置）")
    parser.add_argument("--rebuild", action="store_true",
                        help="清理后按当前源码路径与工程名重新生成 CMake 配置")
    parser.add_argument("--cmake", metavar="EXE", help="cmake.exe 路径（默认自动查找）")
    parser.add_argument("--elf", metavar="NAME.elf",
                        help="当前固件名（自定义 ELF 名时避免误判当前固件为旧产物）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    project = Path(args.project).expanduser().resolve()
    if not (project / "CMakeLists.txt").is_file():
        print(f"不是工程目录（缺少 CMakeLists.txt）：{project}")
        return 2

    audit = build_cache.inspect(project, expected_elf=args.elf or None)
    payload: dict = {}
    if not args.json:
        _print_audit(project, audit)
    else:
        payload = _audit_json(project, audit)

    changed = False
    removed: list[Path] = []
    if args.clean or args.rebuild:
        force = bool(args.rebuild)
        if audit.dirty or force:
            try:
                removed = build_cache.clean(audit, force_generated=force)
            except ValueError as exc:
                print(f"清理被拒绝：{exc}")
                return 2
            changed = bool(removed)
            if not args.json:
                if removed:
                    print(f"已清理 {len(removed)} 项：")
                    for p in removed:
                        print(f"  - {_rel(project, p)}")
                else:
                    print("没有可清理的项（可能文件被占用或已不存在）")
        else:
            if not args.json:
                print("构建缓存已一致，无需清理")

    rc = 0
    if args.rebuild:
        cmake = args.cmake or detect.find_cmake() or shutil.which("cmake")
        if not cmake:
            print("找不到 cmake（可用 --cmake 指定 cmake.exe 路径）")
            return 2
        has_presets = ((project / "CMakePresets.json").is_file()
                       or (project / "CMakeUserPresets.json").is_file())
        rc = _run_configure(project, cmake, has_presets)
        after = build_cache.inspect(project, expected_elf=args.elf or None)
        if not args.json:
            if rc == 0 and not after.needs_configure:
                print("重新生成完成：缓存已对应当前工程路径与工程名")
            elif rc == 0:
                print(f"重新生成后仍检测到不一致：{after.reason()}")
        payload["removed"] = [_rel(project, p) for p in removed]
        payload["configure_exit"] = rc
        payload["after"] = _audit_json(project, after)
        if rc != 0 or after.needs_configure:
            rc = 2
    elif args.clean:
        after = build_cache.inspect(project, expected_elf=args.elf or None)
        if not args.json and after.dirty and removed:
            print("旧缓存已清理；下次构建前会自动重新生成配置（也可 --rebuild）")
        payload["removed"] = [_rel(project, p) for p in removed]
        payload["after"] = _audit_json(project, after)
        rc = 0 if (changed or not audit.dirty) else 2
    else:
        rc = 1 if audit.dirty else 0

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
