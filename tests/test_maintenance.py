"""自维护测试：启动时清掉打包时留下的旧副本。"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core.maintenance import cleanup_stale_copies  # noqa: E402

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
    tmp = Path(tempfile.mkdtemp(prefix="maint-"))
    try:
        exe = tmp / "STM32环境配置助手.exe"
        exe.write_bytes(b"new")
        stale1 = tmp / "STM32环境配置助手_运行中_174500.exe"
        stale2 = tmp / "STM32环境配置助手_运行中_关闭后可删.exe"
        other = tmp / "使用说明.md"
        for p in (stale1, stale2, other):
            p.write_bytes(b"old")

        removed = cleanup_stale_copies(exe)
        check("删掉两个旧副本", len(removed) == 2, str(removed))
        check("旧副本 1 已不存在", not stale1.exists())
        check("旧副本 2 已不存在", not stale2.exists())
        check("正式 exe 保留", exe.read_bytes() == b"new")
        check("无关文件不受影响", other.read_bytes() == b"old")

        again = cleanup_stale_copies(exe)
        check("重复调用幂等", again == [] and exe.exists(), str(again))

        # 传的路径不存在时不应抛错
        check("路径异常不崩溃", cleanup_stale_copies(tmp / "missing.exe") == [])
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\n结果：{PASS} 通过 / {FAIL} 失败")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
