"""构建缓存体检测试：复制 / 改名工程后的旧路径、旧工程名、旧产物识别与安全清理。

运行： py tests/test_build_cache.py
"""
from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core import build_cache, runner, writers  # noqa: E402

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


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")


def make_old_project(base: Path) -> Path:
    old = base / "8.1.1ADC_Measure"
    _write(old / "CMakeLists.txt",
           "cmake_minimum_required(VERSION 3.22)\n"
           "set(CMAKE_PROJECT_NAME 8.1.1ADC_Measure)\n"
           "project(${CMAKE_PROJECT_NAME})\n")
    _write(old / "CMakePresets.json", '{"version":3,"configurePresets":[]}\n')
    _write(old / "cmake/stm32cubemx/CMakeLists.txt", "project(x C)\n")
    _write(old / "Core/Src/main.c", "int main(void){return 0;}\n")
    _write(old / "Core/Inc/main.h", "/* h */\n")
    _write(old / "8.1.1ADC_Measure.ioc", "Mcu.Name=STM32F103C8Tx\n")

    old_build = old / "build" / "Debug"
    _write(old_build / "CMakeCache.txt",
           f"# For build in directory: {old_build}\n"
           f"CMAKE_HOME_DIRECTORY:INTERNAL={old}\n"
           "CMAKE_PROJECT_NAME:STATIC=8.1.1ADC_Measure\n"
           f"8.1.1ADC_Measure_SOURCE_DIR:STATIC={old}\n"
           f"8.1.1ADC_Measure_BINARY_DIR:STATIC={old_build}\n")
    _write(old_build / "compile_commands.json", json.dumps([
        {"directory": str(old_build).replace("\\", "/"),
         "command": "arm-none-eabi-gcc -o 8.1.1ADC_Measure.elf main.c",
         "file": str(old / "Core/Src/main.c").replace("\\", "/")},
    ], indent=2))
    _write(old_build / "cmake_install.cmake",
           f"# Install script for directory: {old}\n"
           f'set(CMAKE_INSTALL_PREFIX "C:/Program Files (x86)/8.1.1ADC_Measure")\n')
    _write(old_build / "build.ninja",
           "rule C_EXECUTABLE_LINKER\n"
           "build 8.1.1ADC_Measure.elf: C_EXECUTABLE_LINKER main.o\n"
           f"  INCLUDES = -I{old}/Core/Inc\n")
    _write(old_build / "CMakeFiles/TargetDirectories.txt",
           f"{old_build}/CMakeFiles/8.1.1ADC_Measure.dir\n")
    _write(old_build / "cmake/stm32cubemx/cmake_install.cmake",
           f"# Install script for directory: {old}\n")
    (old_build / "8.1.1ADC_Measure.elf").write_bytes(b"old-elf")
    (old_build / "8.1.1ADC_Measure.map").write_bytes(b"old-map")
    return old


def copy_renamed(base: Path, old: Path) -> Path:
    new = base / "8.1.2ADC_Measure"
    shutil.copytree(old, new)
    _write(new / "CMakeLists.txt",
           "cmake_minimum_required(VERSION 3.22)\n"
           "set(CMAKE_PROJECT_NAME 8.1.2ADC_Measure)\n"
           "project(${CMAKE_PROJECT_NAME})\n")
    _write(new / "8.1.2ADC_Measure.ioc", "Mcu.Name=STM32F103C8Tx\n")
    (new / "8.1.1ADC_Measure.ioc").unlink()
    # 复制后做过一次部分编译：新固件与旧固件并存，另外 build 内还有用户自己的说明文件
    _write(new / "build/Debug/8.1.2ADC_Measure.elf", "new-elf")
    _write(new / "build/Debug/8.1.2ADC_Measure.map", "new-map")
    _write(new / "build/Debug/keep_notes.txt", "user note\n")
    return new


def configure_clean_fixture(proj: Path) -> None:
    """把 build/Debug 改写成「已按当前路径与工程名重新生成过」的状态。"""
    name = build_cache.read_project_name(proj)
    build = proj / "build" / "Debug"
    cfg = build
    cache = build / "CMakeCache.txt"
    for p in (cache, build / "compile_commands.json", build / "cmake_install.cmake",
              build / "build.ninja"):
        if p.exists():
            p.unlink()
    cmake_files = build / "CMakeFiles"
    if cmake_files.exists():
        shutil.rmtree(cmake_files)
    _write(cache,
           f"# For build in directory: {cfg}\n"
           f"CMAKE_HOME_DIRECTORY:INTERNAL={proj}\n"
           f"CMAKE_PROJECT_NAME:STATIC={name}\n"
           f"{name}_SOURCE_DIR:STATIC={proj}\n"
           f"{name}_BINARY_DIR:STATIC={cfg}\n")
    _write(build / "compile_commands.json", json.dumps([
        {"directory": str(cfg).replace("\\", "/"),
         "command": f"arm-none-eabi-gcc -o {name}.elf main.c",
         "file": str(proj / "Core/Src/main.c").replace("\\", "/")},
    ], indent=2))
    _write(build / "cmake_install.cmake",
           f"# Install script for directory: {proj}\n"
           f'set(CMAKE_INSTALL_PREFIX "C:/Program Files (x86)/{name}")\n')
    _write(build / "build.ninja",
           "rule C_EXECUTABLE_LINKER\n"
           f"build {name}.elf: C_EXECUTABLE_LINKER main.o\n"
           f"  INCLUDES = -I{proj}/Core/Inc\n")
    _write(build / "CMakeFiles/TargetDirectories.txt",
           f"{cfg}/CMakeFiles/{name}.dir\n")
    for suffix in (".elf", ".map"):
        old = build / f"8.1.1ADC_Measure{suffix}"
        if old.exists():
            old.unlink()
    _write(build / f"{name}.elf", "new-elf")
    _write(build / f"{name}.map", "new-map")


def main() -> int:
    base = Path(tempfile.mkdtemp(prefix="stm32cache-"))
    try:
        old = make_old_project(base)
        proj = copy_renamed(base, old)

        print("\n[1] 复制 / 改名后的体检")
        audit = build_cache.inspect(proj)
        kinds = {f.kind for f in audit.findings}
        check("识别出构建缓存陈旧", audit.dirty)
        check("识别出旧路径", audit.cache_home == str(old), str(audit.cache_home))
        check("识别出旧工程名", audit.cache_project == "8.1.1ADC_Measure",
              str(audit.cache_project))
        check("旧工程名进入 old_names", "8.1.1ADC_Measure" in audit.old_names,
              str(audit.old_names))
        check("覆盖旧路径 / 旧工程名 / 旧引用 / 旧产物",
              {"old_path", "old_name", "stale_reference", "stale_artifact"} <= kinds,
              str(kinds))
        art_names = sorted(p.name for p in audit.stale_artifacts)
        check("旧产物 = 旧 elf + 旧 map",
              art_names == ["8.1.1ADC_Measure.elf", "8.1.1ADC_Measure.map"],
              str(art_names))
        check("当前固件不被当作旧产物",
              all(not p.name.startswith("8.1.2") for p in audit.stale_artifacts))
        check("原因包含旧目录与旧工程名",
              "旧目录" in audit.reason() and "旧工程名" in audit.reason(),
              audit.reason())
        check("需要重新生成配置", audit.needs_configure)
        ref_files = {f.path.name for f in audit.findings
                     if f.kind == "stale_reference" and f.path is not None}
        check("compile_commands / cmake_install / build.ninja 被检出",
              {"compile_commands.json", "cmake_install.cmake", "build.ninja"} <= ref_files,
              str(ref_files))

        print("\n[2] 清理范围（只限 build 内生成物与旧产物）")
        plan = build_cache.plan_cleanup(audit)
        plan_rel = {p.relative_to(proj).as_posix() for p in plan}
        check("计划包含主缓存文件",
              {"build/Debug/CMakeCache.txt", "build/Debug/compile_commands.json",
               "build/Debug/cmake_install.cmake", "build/Debug/build.ninja"}
              <= plan_rel, str(sorted(plan_rel)))
        check("计划包含 CMakeFiles 与旧产物",
              "build/Debug/CMakeFiles" in plan_rel
              and "build/Debug/8.1.1ADC_Measure.elf" in plan_rel
              and "build/Debug/8.1.1ADC_Measure.map" in plan_rel,
              str(sorted(plan_rel)))
        check("计划不含当前固件 / 用户文件 / 源码",
              not any(k in plan_rel for k in (
                  "build/Debug/8.1.2ADC_Measure.elf",
                  "build/Debug/8.1.2ADC_Measure.map",
                  "build/Debug/keep_notes.txt",
                  "Core/Src/main.c", "CMakeLists.txt")),
              str(sorted(plan_rel)))
        check("计划内路径全部位于 build/ 下",
              all(str(p).replace("\\", "/").startswith(str(proj / "build").replace("\\", "/"))
                  for p in plan))

        removed = build_cache.clean(audit)
        removed_rel = {p.relative_to(proj).as_posix() for p in removed}
        check("清理数量与计划一致", len(removed) == len(plan),
              f"{len(removed)} vs {len(plan)}")
        check("CMakeCache / CMakeFiles 已删除",
              not (proj / "build/Debug/CMakeCache.txt").exists()
              and not (proj / "build/Debug/CMakeFiles").exists())
        check("旧 elf / map 已删除",
              not (proj / "build/Debug/8.1.1ADC_Measure.elf").exists()
              and not (proj / "build/Debug/8.1.1ADC_Measure.map").exists())
        check("当前固件仍保留",
              (proj / "build/Debug/8.1.2ADC_Measure.elf").is_file()
              and (proj / "build/Debug/8.1.2ADC_Measure.map").is_file())
        check("用户文件与源码未被误删",
              (proj / "build/Debug/keep_notes.txt").is_file()
              and (proj / "Core/Src/main.c").is_file()
              and (proj / "Core/Inc/main.h").is_file()
              and (proj / "CMakeLists.txt").is_file())
        after_clean = build_cache.inspect(proj)
        check("清理后只剩缺少缓存（下一步重建配置）",
              after_clean.findings
              and {f.kind for f in after_clean.findings} == {"missing_cache"}
              and "缺少" in after_clean.reason(),
              after_clean.reason())

        print("\n[3] 配置一致时判定")
        configure_clean_fixture(proj)
        clean_audit = build_cache.inspect(proj)
        check("重新生成后体检通过", not clean_audit.dirty,
              clean_audit.reason())
        check("needs_configure 为 False", not clean_audit.needs_configure)
        need, why = runner.needs_configure(writers.Config(project=proj, elf_name="8.1.2ADC_Measure.elf"))
        check("runner.needs_configure 不再要求重建", (not need) and why == "", why)
        # 旧缓存时 runner 返回具体原因
        old2 = make_old_project(base / "again")
        dirty_proj = copy_renamed(base / "again", old2)
        need2, why2 = runner.needs_configure(writers.Config(project=dirty_proj))
        check("runner.needs_configure 给出旧目录原因",
              need2 and "旧目录" in why2, why2)

        print("\n[4] 仅残留旧产物：只清产物，不强制重配")
        _write(proj / "build/Debug/8.1.1ADC_Measure.elf", "stale")
        art_audit = build_cache.inspect(proj)
        check("仅旧产物时 dirty 但不需要重配",
              art_audit.dirty and not art_audit.needs_configure,
              art_audit.reason())
        art_plan = build_cache.plan_cleanup(art_audit)
        check("清理计划只含旧产物",
              [p.name for p in art_plan] == ["8.1.1ADC_Measure.elf"],
              str(art_plan))
        build_cache.clean(art_audit)
        check("旧产物被清理且缓存与当前固件保留",
              not (proj / "build/Debug/8.1.1ADC_Measure.elf").exists()
              and (proj / "build/Debug/CMakeCache.txt").is_file()
              and (proj / "build/Debug/8.1.2ADC_Measure.elf").is_file())
        need3, why3 = runner.needs_configure(writers.Config(project=proj))
        check("清完旧产物后构建前无需重配", (not need3) and why3 == "", why3)

        print("\n[5] 越界保护：清单被篡改也不删源码 / build 外文件")
        outside = base / "outside.txt"
        _write(outside, "keep me\n")
        bad = build_cache.Audit(project=proj, build_root=proj / "build",
                                project_name="8.1.2ADC_Measure",
                                elf_name="8.1.2ADC_Measure.elf",
                                config_dirs=[proj / "build" / "Debug"],
                                stale_artifacts=[proj / "Core/Src/main.c"])
        bad.findings = [build_cache.Finding("stale_artifact", "tampered")]
        raised = False
        try:
            build_cache.clean(bad)
        except ValueError:
            raised = True
        check("篡改清单指向源码时直接拒绝", raised and (proj / "Core/Src/main.c").is_file())
        check("拒绝时不清任何缓存",
              (proj / "build/Debug/CMakeCache.txt").is_file())
        bad2 = build_cache.Audit(project=proj, build_root=proj / "build",
                                 project_name="8.1.2ADC_Measure",
                                 elf_name="8.1.2ADC_Measure.elf",
                                 config_dirs=[proj / "build" / "Debug"],
                                 stale_artifacts=[outside])
        bad2.findings = [build_cache.Finding("stale_artifact", "tampered")]
        raised2 = False
        try:
            build_cache.clean(bad2)
        except ValueError:
            raised2 = True
        check("build 之外的文件同样拒绝", raised2 and outside.is_file())

        print("\n[6] 自定义固件名与 configure 参数")
        _write(proj / "build/Debug/Custom.elf", "custom")
        audit_custom = build_cache.inspect(proj, expected_elf="Custom.elf")
        check("自定义 ELF 名不被当作旧产物",
              all(p.name != "Custom.elf" for p in audit_custom.stale_artifacts))
        (proj / "build/Debug/Custom.elf").unlink()
        args_with = build_cache.configure_args(proj, has_presets=True)
        check("有 CMakePresets 用 --preset Debug",
              args_with == ["--preset", "Debug"], str(args_with))
        args_without = build_cache.configure_args(proj, has_presets=False)
        check("无 Presets 用 -S . -B build/Debug",
              args_without[:4] == ["-S", ".", "-B", "build/Debug"]
              and "Ninja" in args_without, str(args_without))

        print("\n[7] CLI 只读检测 / 清理")
        from tools import check_cache
        dirty_cli = copy_renamed(base / "cli", make_old_project(base / "cli"))
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = check_cache.main([str(dirty_cli)])
        out = buf.getvalue()
        check("CLI 检出旧缓存并返回 1", rc == 1 and "旧构建缓存" in out, out[:160])
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = check_cache.main([str(dirty_cli), "--clean"])
        check("CLI --clean 清理后返回 0",
              rc == 0 and not (dirty_cli / "build/Debug/CMakeCache.txt").exists(),
              buf.getvalue()[:200])
    finally:
        shutil.rmtree(base, ignore_errors=True)

    print(f"\n结果：{PASS} 通过 / {FAIL} 失败")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
