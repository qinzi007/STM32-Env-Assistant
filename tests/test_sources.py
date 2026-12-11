"""源文件收录测试：扫描、按完整路径比对、写入幂等、清理失效登记、换行保留。"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core import sources  # noqa: E402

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


TOP = (
    "set(CMAKE_PROJECT_NAME Demo)\n"
    "add_subdirectory(cmake/stm32cubemx)\n"
    "\n"
    "target_sources(${CMAKE_PROJECT_NAME} PRIVATE\n"
    "    # Add user sources here\n"
    ")\n"
    "\n"
    "target_include_directories(${CMAKE_PROJECT_NAME} PRIVATE\n"
    "    # Add user defined include paths\n"
    ")\n"
)

MX = (
    "set(MX_Include_Dirs\n"
    "    ${CMAKE_CURRENT_SOURCE_DIR}/../../Core/Inc\n"
    ")\n"
    "set(MX_Application_Src\n"
    "    ${CMAKE_CURRENT_SOURCE_DIR}/../../Core/Src/main.c\n"
    "    ${CMAKE_CURRENT_SOURCE_DIR}/../../Core/Src/gpio.c\n"
    "    ${CMAKE_CURRENT_SOURCE_DIR}/../../startup_stm32f103xb.s\n"
    ")\n"
)


def make_project(base: Path, name: str = "Demo", top: str = TOP,
                 newline: str = "\n") -> Path:
    proj = base / name
    (proj / "cmake" / "stm32cubemx").mkdir(parents=True)
    (proj / "Core" / "Src").mkdir(parents=True)
    (proj / "Core" / "Inc").mkdir(parents=True)
    (proj / "CMakeLists.txt").write_bytes(top.replace("\n", newline).encode("utf-8"))
    (proj / "cmake" / "stm32cubemx" / "CMakeLists.txt").write_bytes(
        MX.replace("\n", newline).encode("utf-8"))
    for rel in ("Core/Src/main.c", "Core/Src/gpio.c", "Core/Src/stm32f1xx_it.c",
                "Core/Src/sysmem.c", "startup_stm32f103xb.s", "Core/Inc/main.h"):
        (proj / rel).write_text("/* x */\n", encoding="utf-8")
    return proj


def main() -> int:
    base = Path(tempfile.mkdtemp(prefix="stm32-sources-"))
    try:
        print("[1] 只收录用户源码，不含 CubeMX 生成文件")
        proj = make_project(base)
        for rel in ("Core/Src/user_app.c", "Core/Src/blink.c", "Core/Src/Delay.c"):
            (proj / rel).write_text("/* x */\n", encoding="utf-8")
        p = sources.plan(proj)
        check("识别 3 个待收录源文件",
              p.sources == ["Core/Src/blink.c", "Core/Src/Delay.c", "Core/Src/user_app.c"],
              str(p.sources))
        check("main.c/gpio.c/启动文件不算用户源码",
              not any(x.endswith(("main.c", "gpio.c", ".s")) for x in p.sources))
        check("Core/Inc 已在 CubeMX include 里，不重复添加", p.includes == [], str(p.includes))

        print("\n[2] 写入并保持幂等")
        ok, msg = sources.apply(proj, do_backup=False)
        text = (proj / "CMakeLists.txt").read_text(encoding="utf-8")
        check("写入成功", ok, msg)
        check("三个文件都进了 target_sources",
              all(f"    {x}\n" in text for x in p.sources), text)
        check("提示注释仍在", "# Add user sources here" in text)
        check("空 include 块未被污染",
              "target_include_directories(${CMAKE_PROJECT_NAME} PRIVATE\n"
              "    # Add user defined include paths\n)\n" in text)
        ok2, msg2 = sources.apply(proj, do_backup=False)
        check("二次执行无改动", ok2 and "无需收录" in msg2, msg2)

        print("\n[3] 子目录、.cpp 与同名文件")
        sub = make_project(base, "Sub")
        for rel in ("User/Src/util.c", "Core/Src/util.c", "User/Src/bsp_led.c",
                    "Bsp/bsp_key.cpp"):
            (sub / rel).parent.mkdir(parents=True, exist_ok=True)
            (sub / rel).write_text("/* x */\n", encoding="utf-8")
        (sub / "User" / "Inc").mkdir(parents=True)
        (sub / "User" / "Inc" / "bsp_led.h").write_text("/* h */\n", encoding="utf-8")
        (sub / "Bsp" / "bsp_key.h").write_text("/* h */\n", encoding="utf-8")
        p2 = sources.plan(sub)
        check("同名文件按完整路径区分（两个 util.c 都收）",
              "Core/Src/util.c" in p2.sources and "User/Src/util.c" in p2.sources,
              str(p2.sources))
        check("识别 .cpp", "Bsp/bsp_key.cpp" in p2.sources, str(p2.sources))
        check("头文件目录待收录", p2.includes == ["Bsp", "User/Inc"], str(p2.includes))
        sources.apply(sub, do_backup=False)
        text2 = (sub / "CMakeLists.txt").read_text(encoding="utf-8")
        check("头目录写入 target_include_directories",
              "    Bsp\n" in text2 and "    User/Inc\n" in text2, text2)

        print("\n[4] 跳过 build / Drivers / 中间件")
        skip = make_project(base, "Skip")
        for rel in ("build/Debug/gen.c", "Drivers/STM32F1xx_HAL_Driver/Src/hal_x.c",
                    "Middlewares/Third_Party/foo.c"):
            (skip / rel).parent.mkdir(parents=True, exist_ok=True)
            (skip / rel).write_text("/* x */\n", encoding="utf-8")
        p3 = sources.plan(skip)
        check("build/Drivers/Middlewares 一律忽略", p3.empty and not p3.includes,
              str(p3.sources + p3.includes))

        print("\n[5] 清理失效登记")
        prj = make_project(base, "Prune")
        (prj / "CMakeLists.txt").write_text(
            TOP.replace("    # Add user sources here\n",
                        "    # Add user sources here\n    User/gone.c\n")
               .replace("    # Add user defined include paths\n",
                        "    # Add user defined include paths\n    User/oldinc\n"),
            encoding="utf-8", newline="")
        (prj / "User").mkdir()
        (prj / "User" / "new.c").write_text("/* x */\n", encoding="utf-8")
        p4 = sources.plan(prj)
        check("识别失效登记",
              p4.stale_sources == ["User/gone.c"] and p4.stale_includes == ["User/oldinc"],
              str(p4.stale))
        check("失效文件同时算作待收录前先被排除",
              p4.sources == ["User/new.c"], str(p4.sources))
        ok4, msg4 = sources.apply(prj, prune=True, do_backup=False)
        text4 = (prj / "CMakeLists.txt").read_text(encoding="utf-8")
        check("prune 执行成功", ok4, msg4)
        check("失效条目已删除",
              "User/gone.c" not in text4 and "User/oldinc" not in text4, text4)
        check("新文件已收录", "    User/new.c\n" in text4, text4)

        print("\n[6] 换行风格与无提示注释的工程")
        crlf = make_project(base, "CRLF", newline="\r\n")
        (crlf / "User").mkdir()
        (crlf / "User" / "a.c").write_text("/* x */\n", encoding="utf-8")
        sources.apply(crlf, do_backup=False)
        raw = (crlf / "CMakeLists.txt").read_bytes()
        check("写回仍是 CRLF",
              raw.count(b"\r\n") > 0 and raw.replace(b"\r\n", b"").count(b"\n") == 0)

        plain = make_project(base, "NoHint")
        (plain / "CMakeLists.txt").write_text(
            "set(CMAKE_PROJECT_NAME NoHint)\n"
            "target_sources(${CMAKE_PROJECT_NAME} PRIVATE\n    Core/Src/main.c\n)\n",
            encoding="utf-8", newline="")
        (plain / "Core" / "Src" / "zz.c").write_text("/* x */\n", encoding="utf-8")
        ok5, msg5 = sources.apply(plain, do_backup=False)
        text5 = (plain / "CMakeLists.txt").read_text(encoding="utf-8")
        check("没有提示注释也能插到右括号前",
              ok5 and "    Core/Src/zz.c\n)" in text5, f"{msg5}\n{text5}")

        print("\n[7] 备份")
        bak = make_project(base, "Bak")
        (bak / "Core" / "Src" / "b.c").write_text("/* x */\n", encoding="utf-8")
        ok6, _ = sources.apply(bak, do_backup=True)
        baks = list((bak / ".stm32-env-backups").glob("sources_*/CMakeLists.txt"))
        check("写入前生成备份", ok6 and len(baks) == 1, str(baks))
        check("备份内容与写入前一致",
              baks and "Core/Src/b.c" not in baks[0].read_text(encoding="utf-8"))

        print("\n[8] #include 解析")
        inc = make_project(base, "Includes")
        (inc / "App").mkdir()
        (inc / "Lib" / "Inc" / "deep").mkdir(parents=True)
        (inc / "App" / "app.c").write_text(
            '#include "app.h"\n#include "deep/deep.h"\n#include "nope.h"\n'
            '#include <stdio.h>\n', encoding="utf-8")
        (inc / "App" / "app.h").write_text("/* h */\n", encoding="utf-8")
        (inc / "Lib" / "Inc" / "deep" / "deep.h").write_text("/* h */\n", encoding="utf-8")
        p7 = sources.plan(inc)
        tokens = [i.token for i in p7.unresolved]
        check("同目录头文件不算缺失", "app.h" not in tokens, str(tokens))
        check("<stdio.h> 不当用户头", "stdio.h" not in tokens, str(tokens))
        deep = next((i for i in p7.unresolved if i.token == "deep/deep.h"), None)
        check("子路径 include 反推出根目录 Lib/Inc",
              deep is not None and deep.root == "Lib/Inc", str(p7.unresolved))
        check("根目录已加入待收录", "Lib/Inc" in p7.includes, str(p7.includes))
        nope = next((i for i in p7.unresolved if i.token == "nope.h"), None)
        check("工程里找不到的头文件如实报告",
              nope is not None and not nope.root, str(p7.unresolved))
        sources.apply(inc, do_backup=False)
        after = sources.plan(inc)
        check("补完根目录后只剩真正缺失的 include",
              [i.token for i in after.unresolved] == ["nope.h"],
              str([i.token for i in after.unresolved]))
    finally:
        shutil.rmtree(base, ignore_errors=True)

    print(f"\n结果：{PASS} 通过 / {FAIL} 失败")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
