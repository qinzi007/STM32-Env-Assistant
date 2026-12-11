"""独立脚本：检测并收录 STM32 CubeMX(CMake) 工程里的自定义 .c/.h。

CubeMX 每次 Generate 都会重写 cmake/stm32cubemx/CMakeLists.txt，所以自己加的
源文件/头文件目录只能写到顶层 CMakeLists.txt 的 target_sources /
target_include_directories —— 等同于 CubeIDE 里的「添加文件链接」。

用法：
    py tools/add_sources.py <工程目录>                 # 只检测，不改文件
    py tools/add_sources.py <工程目录> --apply         # 写入（幂等）
    py tools/add_sources.py <工程目录> --apply --prune # 顺带清理已失效的登记
    py tools/add_sources.py --all <工程父目录>          # 批量检测所有子工程
    py tools/add_sources.py --all <父目录> --apply     # 批量写入

退出码：0 = 已一致或写入成功；1 = 有未收录项但没写入（便于 CI/批处理判断）。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core import sources  # noqa: E402


def _projects(target: Path) -> list[Path]:
    if (target / "CMakeLists.txt").is_file():
        return [target]
    found = sorted(p for p in target.iterdir()
                   if p.is_dir() and (p / "CMakeLists.txt").is_file())
    return found


def _print_plan(proj: Path, plan: sources.Plan) -> None:
    head = f"{proj.name}"
    if plan.error:
        print(f"{head:<44} {plan.error}")
        return
    if plan.empty and not plan.stale:
        print(f"{head:<44} 已一致")
        return
    bits = []
    if plan.sources:
        bits.append(f"+{len(plan.sources)} 源文件")
    if plan.includes:
        bits.append(f"+{len(plan.includes)} 头目录")
    if plan.unresolved:
        bits.append(f"{len(plan.unresolved)} 条 include 待确认")
    if plan.stale:
        bits.append(f"{len(plan.stale)} 条失效")
    print(f"{head:<44} {' / '.join(bits)}")
    for item in plan.sources:
        print(f"    src  {item}")
    for item in plan.includes:
        print(f"    inc  {item}")
    for issue in plan.unresolved:
        print(f"    inc  {issue.text()}")
    for item in plan.stale:
        print(f"    gone {item}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="检测并收录 CubeMX(CMake) 工程里的自定义源文件与头文件目录")
    parser.add_argument("project", nargs="?", help="工程目录（含 CMakeLists.txt）")
    parser.add_argument("--all", metavar="DIR", help="批量处理该目录下的所有子工程")
    parser.add_argument("--apply", action="store_true", help="写入 CMakeLists.txt")
    parser.add_argument("--prune", action="store_true",
                        help="同时清理登记了但文件已不存在的条目")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    target = Path(args.all or args.project or ".").expanduser()
    if not target.is_dir():
        print(f"目录不存在：{target}")
        return 2

    projects = _projects(target)
    if not projects:
        print(f"{target} 下没有找到 CMakeLists.txt")
        return 2

    pending = 0
    failed = 0
    payload = []
    for proj in projects:
        plan = sources.plan(proj)
        if plan.error:
            failed += 1
            if not args.json:
                _print_plan(proj, plan)
            continue
        if not plan.empty or plan.stale:
            pending += 1
        if args.apply and (not plan.empty or (args.prune and plan.stale)):
            ok, msg = sources.apply(proj, prune=args.prune)
            if not args.json:
                print(f"{proj.name:<44} {msg}")
            if not ok:
                failed += 1
        elif not args.json:
            _print_plan(proj, plan)

        payload.append({
            "project": str(proj),
            "sources": plan.sources,
            "includes": plan.includes,
            "unresolved": [{"source": i.source, "token": i.token, "root": i.root}
                           for i in plan.unresolved],
            "stale": plan.stale,
            "error": plan.error,
        })

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif args.apply:
        print(f"\n共 {len(projects)} 个工程，改动 {pending} 个，失败 {failed} 个")
    else:
        print(f"\n共 {len(projects)} 个工程，待收录 {pending} 个（加 --apply 写入）")

    if failed:
        return 2
    if args.apply:
        return 0
    return 1 if pending else 0


if __name__ == "__main__":
    raise SystemExit(main())
