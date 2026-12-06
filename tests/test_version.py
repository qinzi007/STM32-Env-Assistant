"""版本号一致性测试：单一数据源、更新记录、exe 版本资源。"""
from __future__ import annotations

import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build_exe  # noqa: E402
from app import __version__  # noqa: E402
from app.core import changelog  # noqa: E402

PASS = 0
FAIL = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  {detail}")


def main() -> int:
    print("\n[1] 版本号格式与单点来源")
    check("版本号形如 1.3 / 1.3.1", bool(re.fullmatch(r"\d+\.\d+(\.\d+)?", __version__)),
          __version__)
    check("构建脚本读到同一版本", build_exe.read_version() == __version__,
          f"{build_exe.read_version()} vs {__version__}")

    print("\n[2] 更新记录")
    versions = [e["version"] for e in changelog.CHANGELOG]
    check("首条即当前版本", versions[0] == __version__, f"{versions[0]} vs {__version__}")
    check("版本号不重复", len(versions) == len(set(versions)))
    check("每条都有日期与条目",
          all(e.get("date") and e.get("items") for e in changelog.CHANGELOG))
    check("版本号递减排列",
          [tuple(int(x) for x in v.split(".")) for v in versions]
          == sorted([tuple(int(x) for x in v.split(".")) for v in versions], reverse=True),
          str(versions))

    print("\n[3] 文本输出")
    text = changelog.plain_text()
    check("含当前版本", f"v{__version__}" in text)
    check("含全部版本", all(f"{v}  " in text for v in versions))
    check("含运行环境", "Python" in changelog.runtime_line())
    check("构建日期非空", changelog.build_stamp() != "")

    print("\n[4] exe 版本资源文件")
    tmp = Path(tempfile.mkdtemp(prefix="stm32ver-"))
    try:
        vfile = build_exe.write_version_file(__version__, tmp)
        content = vfile.read_text(encoding="utf-8")
        check("资源文件已生成", vfile.is_file())
        check("含 FileVersion", f"StringStruct('FileVersion', '{__version__}')" in content)
        check("含 ProductName", "STM32 环境配置助手" in content)
        nums = [int(x) if x.isdigit() else 0 for x in __version__.split(".")]
        nums += [0] * (4 - len(nums))
        check("filevers 四段齐全", f"filevers=({nums[0]}, {nums[1]}, {nums[2]}, {nums[3]})"
              in content, content.splitlines()[3] if content else "")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\n结果：{PASS} 通过 / {FAIL} 失败")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
