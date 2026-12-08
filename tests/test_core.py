"""核心逻辑回归测试：构造一个假 CubeMX 工程，验证检测与写入结果。

运行： py tests/test_core.py
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core import detect, writers, runner  # noqa: E402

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


def build_fixture(base: Path) -> Path:
    proj = base / "Demo_Project"
    (proj / "Core" / "Src").mkdir(parents=True)
    (proj / "Core" / "Inc").mkdir(parents=True)
    (proj / "cmake" / "stm32cubemx").mkdir(parents=True)
    (proj / "build" / "Debug").mkdir(parents=True)
    (proj / ".vscode").mkdir(parents=True)

    (proj / "CMakeLists.txt").write_text(
        "cmake_minimum_required(VERSION 3.22)\n"
        "set(CMAKE_PROJECT_NAME Template_Project)\n"
        "project(${CMAKE_PROJECT_NAME} C CXX ASM)\n"
        "\n"
        "add_subdirectory(cmake/stm32cubemx)\n"
        "\n"
        "target_sources(${CMAKE_PROJECT_NAME} PRIVATE\n"
        "    Core/Src/main.c\n"
        "    # Add user sources here\n"
        ")\n",
        encoding="utf-8", newline="",
    )
    (proj / "cmake" / "stm32cubemx" / "CMakeLists.txt").write_text(
        "project(demo C ASM)\nset(STM32H7 TRUE)\n", encoding="utf-8", newline="")

    for name in ("main.c", "user_app.c", "blink.c", "gpio.c"):
        (proj / "Core" / "Src" / name).write_text("/* code */\n", encoding="utf-8")
    (proj / "Core" / "Inc" / "main.h").write_text("/* h */\n", encoding="utf-8")

    (proj / "demo.ioc").write_text("Mcu.Name=STM32H723ZGTx\n", encoding="utf-8")

    (proj / "build" / "Debug" / "CMakeCache.txt").write_text(
        "CMAKE_HOME_DIRECTORY:INTERNAL=C:/old/place\n", encoding="utf-8")

    # 带注释和尾逗号的用户配置
    (proj / ".vscode" / "settings.json").write_text(
        '{\n'
        '  // 用户自己的设置\n'
        '  "files.associations": { "*.h": "c" },\n'
        '  "cmake.cmakePath": "old/path",\n'
        '}\n', encoding="utf-8")
    (proj / ".vscode" / "tasks.json").write_text(
        '{\n  "version": "2.0.0",\n  "tasks": [\n'
        '    { "label": "My Own Task", "type": "shell", "command": "echo hi" },\n'
        '    { "label": "STM32: CMake Build", "type": "shell", "command": "stale" }\n'
        '  ]\n}\n', encoding="utf-8")
    return proj


def build_fake_openocd(base: Path) -> Path:
    root = base / "openocd-fake"
    (root / "bin").mkdir(parents=True)
    (root / "bin" / "openocd.exe").write_bytes(b"")
    target = root / "share" / "openocd" / "scripts" / "target"
    target.mkdir(parents=True)
    for name in ("stm32h7x.cfg", "stm32f1x.cfg", "stm32f4x.cfg"):
        (target / name).write_text("# script\n", encoding="utf-8")
    return root


def main() -> int:
    base = Path(tempfile.mkdtemp(prefix="stm32tool-"))
    try:
        proj = build_fixture(base)
        ocd_root = build_fake_openocd(base)

        print("\n[1] 工程识别与检测")
        check("识别为 STM32 工程", detect.is_stm32_project(proj))
        info = detect.project_info(proj)
        check("识别 CMakeLists", info["has_cmake"])
        check("识别 .ioc", info["has_ioc"])
        family = detect.detect_family(proj)
        check("芯片系列 = h7", family == "h7", family)
        check("默认 target = stm32h7x", detect.family_to_target(family) == "stm32h7x")
        available = detect.list_targets(detect.resolve_scripts(ocd_root))
        check("扫描到 3 个 target", len(available) == 3, str(available))
        check("匹配到 stm32h7x", detect.match_target("h7", available) == "stm32h7x")
        hit = detect.find_openocd([str(ocd_root)])
        check("找到 OpenOCD", bool(hit) and hit["exe"].endswith("openocd.exe"), str(hit))
        check("ELF 名来自 CMAKE_PROJECT_NAME",
              detect.detect_elf_name(proj) == "Template_Project.elf",
              detect.detect_elf_name(proj))

        cur, want, needed = detect.check_project_name(proj)
        check("工程名需要修正", needed and cur == "Template_Project" and want == "Demo_Project",
              f"{cur}->{want}")
        missing = detect.find_missing_sources(proj)
        check("待收录源文件 = blink.c/user_app.c", missing == ["blink.c", "user_app.c"], str(missing))
        cache_home = detect.read_cache_home(proj)
        check("缓存被判为陈旧", detect.is_cache_stale(proj, cache_home), str(cache_home))

        print("\n[2] 写入配置（裸机 C++ / C++17）")
        cfg = writers.Config(
            project=proj,
            openocd_exe=str(ocd_root / "bin" / "openocd.exe"),
            scripts_dir=str(detect.resolve_scripts(ocd_root)),
            interface_cfg="interface/cmsis-dap.cfg",
            transport="swd",
            adapter_speed=2000,
            target_cfg="target/stm32h7x.cfg",
            elf_name="Demo_Project.elf",
            cmake_path="C:/cmake/bin/cmake.exe",
            gcc_bin="C:/gcc/bin",
            device_name="DAPLink",
            build_mode="keep",
            clang_style="full",
            cpp_mode="cpp_bare",
            cpp_std="C++17",
            backup=True,
            fix_name=True,
            fix_sources=True,
        )
        logs: list[str] = []
        ok = writers.apply_config(cfg, lambda lvl, text: logs.append(f"[{lvl}] {text}"))
        check("apply_config 返回成功", ok, " / ".join(logs))

        top = (proj / "CMakeLists.txt").read_text(encoding="utf-8")
        check("工程名已改为 Demo_Project", "set(CMAKE_PROJECT_NAME Demo_Project)" in top)
        check("源文件已收录", "Core/Src/blink.c" in top and "Core/Src/user_app.c" in top)
        check("托管块已插入", writers.BEGIN in top and writers.END in top)
        check("托管块含 CXX_STANDARD 17", "CXX_STANDARD 17" in top)
        check("托管块含 main.c 按 C++ 编译", "PROPERTIES LANGUAGE CXX" in top)
        check("托管块在 add_subdirectory 之后",
              top.index(writers.BEGIN) > top.index("add_subdirectory(cmake/stm32cubemx)"))

        settings = json.loads((proj / ".vscode" / "settings.json").read_text(encoding="utf-8"))
        check("settings 保留用户键", settings.get("files.associations") == {"*.h": "c"})
        check("settings 覆盖 cmakePath", settings.get("cmake.cmakePath") == "C:/cmake/bin/cmake.exe")
        check("settings 含三个按钮", len(settings.get("VsCodeTaskButtons.tasks", [])) == 3)

        tasks = json.loads((proj / ".vscode" / "tasks.json").read_text(encoding="utf-8"))
        labels = [t.get("label") for t in tasks["tasks"]]
        check("tasks 保留用户任务", "My Own Task" in labels, str(labels))
        check("tasks 无重复 STM32: CMake Build", labels.count("STM32: CMake Build") == 1, str(labels))
        check("tasks 含三个 STM32 任务",
              len([x for x in labels if str(x).startswith("STM32:")]) == 3, str(labels))

        fmt = (proj / ".clang-format").read_text(encoding="utf-8")
        check(".clang-format 已生成", "BreakBeforeBraces: Allman" in fmt and "ColumnLimit: 0" in fmt)

        backups = list((proj / ".stm32-env-backups").glob("*"))
        check("已创建备份目录", len(backups) == 1, str(backups))
        bak_top = backups[0] / "CMakeLists.txt"
        check("备份是改动前的原文", bak_top.is_file() and "Template_Project" in
              bak_top.read_text(encoding="utf-8"))

        print("\n[3] 编译模式反复切换（幂等）")
        for mode in ("cpp_app", "c", "cpp_bare", "cpp_app", "c"):
            writers.apply_cmake_mode(proj, mode, "C++20")
            text = (proj / "CMakeLists.txt").read_text(encoding="utf-8")
            count = text.count(writers.BEGIN)
            expected = 0 if mode == "c" else 1
            check(f"模式 {mode} 托管块数量 = {expected}", count == expected, f"count={count}")
        text = (proj / "CMakeLists.txt").read_text(encoding="utf-8")
        check("纯 C 模式下无 CXX_STANDARD 残留", "CXX_STANDARD" not in text)
        check("切换后源文件仍在", "Core/Src/blink.c" in text)

        print("\n[4] JSONC 解析容错")
        parsed = writers.parse_jsonc('{\n // c\n "a": [1,2,],\n /* b */ "b": "x//not-comment"\n}')
        check("去注释与尾逗号", parsed.get("a") == [1, 2] and parsed.get("b") == "x//not-comment",
              str(parsed))

        print("\n[5] 坏 JSON 不覆盖")
        bad = proj / ".vscode" / "settings.json"
        bad.write_text('{ "a": , }', encoding="utf-8")
        before = bad.read_text(encoding="utf-8")
        ok2, msg = writers.write_settings_json(cfg)
        check("解析失败时中止", not ok2 and "解析失败" in msg, msg)
        check("原文件未被覆盖", bad.read_text(encoding="utf-8") == before)

        print("\n[6] CMakeLists 换行与托管块安全")
        crlf_proj = base / "CRLF_Project"
        (crlf_proj / "cmake" / "stm32cubemx").mkdir(parents=True)
        crlf_body = (
            "set(CMAKE_PROJECT_NAME CRLF_Project)\r\n"
            "add_subdirectory(cmake/stm32cubemx)\r\n"
            "\r\n"
            "target_sources(${CMAKE_PROJECT_NAME} PRIVATE\r\n"
            "    Core/Src/main.c\r\n"
            ")\r\n"
        )
        (crlf_proj / "CMakeLists.txt").write_bytes(crlf_body.encode("utf-8"))
        check("读到原始换行",
              detect.newline_of(detect.read_text(crlf_proj / "CMakeLists.txt")) == "\r\n")
        writers.apply_cmake_mode(crlf_proj, "cpp_bare", "C++17")
        raw = (crlf_proj / "CMakeLists.txt").read_bytes()
        check("写回后仍是 CRLF",
              raw.count(b"\r\n") > 0 and raw.replace(b"\r\n", b"").count(b"\n") == 0)

        bad_proj = base / "Bad_Block"
        (bad_proj / "cmake" / "stm32cubemx").mkdir(parents=True)
        bad_top = bad_proj / "CMakeLists.txt"
        bad_top.write_text(
            "set(CMAKE_PROJECT_NAME Bad)\nadd_subdirectory(cmake/stm32cubemx)\n"
            + writers.BEGIN + "\nset(X 1)\nimportant_after_block()\n",
            encoding="utf-8", newline="")
        before_bytes = bad_top.read_bytes()
        ok_bad, msg_bad = writers.apply_cmake_mode(bad_proj, "c", "")
        check("标记不完整时拒绝执行", not ok_bad and "标记不完整" in msg_bad, msg_bad)
        check("拒绝时文件保持原样", bad_top.read_bytes() == before_bytes)

        print("\n[7] settings 不覆盖用户配置")
        soft_proj = base / "Soft_Project"
        (soft_proj / ".vscode").mkdir(parents=True)
        (soft_proj / "CMakeLists.txt").write_text(
            "set(CMAKE_PROJECT_NAME Soft)\n", encoding="utf-8")
        soft_cfg = writers.Config(project=soft_proj, cmake_path="C:/cmake/bin/cmake.exe")
        (soft_proj / ".vscode" / "settings.json").write_text(
            json.dumps({"cmake.configureArgs": ["-DBOARD=custom"]}), encoding="utf-8")
        writers.write_settings_json(soft_cfg)
        merged = json.loads(
            (soft_proj / ".vscode" / "settings.json").read_text(encoding="utf-8"))
        check("保留用户 configureArgs",
              merged.get("cmake.configureArgs") == ["-DBOARD=custom"])
        check("缺失项补默认值",
              merged.get("cmake.preferredGenerators") == ["Ninja"])

        print("\n[8] 工程改名后 ELF 名同步")
        rename_proj = base / "Renamed_Dir"
        (rename_proj / "cmake" / "stm32cubemx").mkdir(parents=True)
        (rename_proj / "CMakeLists.txt").write_text(
            "set(CMAKE_PROJECT_NAME Old_Name)\nadd_subdirectory(cmake/stm32cubemx)\n"
            "target_sources(${CMAKE_PROJECT_NAME} PRIVATE\n    Core/Src/main.c\n)\n",
            encoding="utf-8", newline="")
        rename_cfg = writers.Config(project=rename_proj, elf_name="Old_Name.elf",
                                    target_cfg="target/stm32f1x.cfg", fix_name=True)
        writers.apply_config(rename_cfg, lambda lvl, text: None)
        tasks_data = json.loads(
            (rename_proj / ".vscode" / "tasks.json").read_text(encoding="utf-8"))
        flash_task = [t for t in tasks_data["tasks"]
                      if "Flash" in str(t.get("label"))][0]
        flash_args = " ".join(str(a) for a in flash_task.get("args", []))
        check("烧录任务指向新 ELF", "Renamed_Dir.elf" in flash_args, flash_args)
        check("配置对象里的 ELF 同步", rename_cfg.elf_name == "Renamed_Dir.elf")

        print("\n[9] 缓存陈旧判定")
        need, why = runner.needs_configure(writers.Config(project=proj))
        check("缓存指向旧目录时要求重建", need and "旧目录" in why, why)
        fresh = base / "Fresh_Project"
        (fresh / "build").mkdir(parents=True)
        need_fresh, why_fresh = runner.needs_configure(writers.Config(project=fresh))
        check("无缓存也要求重建", need_fresh and "缺少" in why_fresh, why_fresh)

        print("\n[10] ST-Link 的 HLA 传输")
        hla_cfg = writers.Config(
            project=proj,
            openocd_exe=str(ocd_root / "bin" / "openocd.exe"),
            scripts_dir=str(detect.resolve_scripts(ocd_root)),
            interface_cfg="interface/stlink.cfg",
            transport="hla_swd",
            adapter_speed=2000,
            target_cfg="target/stm32f1x.cfg",
            elf_name="Demo_Project.elf",
            device_name="ST-Link",
        )
        hla_args = writers.openocd_args(hla_cfg, "build/Debug/Demo_Project.elf")
        check("HLA 传 hla_swd", "transport select hla_swd" in hla_args, str(hla_args))
        check("HLA 不写 adapter speed",
              not any(str(a).startswith("adapter speed") for a in hla_args), str(hla_args))
        check("HLA 仍带 program/verify/reset",
              any("program {" in str(a) and "verify reset exit" in str(a) for a in hla_args))

        swd_args = writers.openocd_args(cfg, "build/Debug/Demo_Project.elf")
        check("普通 SWD 仍写 adapter speed",
              "adapter speed 2000" in swd_args, str(swd_args))

        hla_tasks = writers.build_tasks(hla_cfg)
        task_args = " ".join(str(a) for a in hla_tasks[1]["args"])
        check("tasks.json 里 HLA 不带时钟", "adapter speed" not in task_args, task_args)
        check("tasks.json 里 HLA 用 hla_swd", "transport select hla_swd" in task_args, task_args)

        check("interface 推断传输：stlink → hla_swd",
              detect.default_transport("interface/stlink.cfg") == "hla_swd")
        check("interface 推断传输：stlink-dap → dapdirect_swd",
              detect.default_transport("interface/stlink-dap.cfg") == "dapdirect_swd")
        check("is_hla 判定", detect.is_hla("hla_jtag") and not detect.is_hla("swd"))
        check("纠正 stlink.cfg + swd → hla_swd",
              detect.normalize_transport("interface/stlink.cfg", "swd") == "hla_swd")
        check("纠正 stlink.cfg + jtag → hla_jtag",
              detect.normalize_transport("interface/stlink.cfg", "jtag") == "hla_jtag")
        check("纠正 stlink-dap + swd → dapdirect_swd",
              detect.normalize_transport("interface/stlink-dap.cfg", "swd") == "dapdirect_swd")
        check("cmsis-dap 的 swd 原样保留",
              detect.normalize_transport("interface/cmsis-dap.cfg", "swd") == "swd")
        bad = writers.build_tasks(writers.Config(
            project=proj, openocd_exe="openocd", scripts_dir="s",
            interface_cfg="interface/stlink.cfg", transport="swd", adapter_speed=2000,
            target_cfg="target/stm32f1x.cfg", elf_name="x.elf"))
        bad_args = " ".join(str(a) for a in bad[1]["args"])
        check("错误组合不会漏到 tasks.json（swd + 时钟都不该出现）",
              "transport select hla_swd" in bad_args and "adapter speed" not in bad_args,
              bad_args)

        print(f"\n结果：{PASS} 通过 / {FAIL} 失败")
        return 0 if FAIL == 0 else 1
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
