"""撤销 / 移除配置的回归测试：构造假工程，验证快照回滚与按痕迹清理。

运行： py tests/test_undo.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core import undo, writers  # noqa: E402

PASS = 0
FAIL = 0

CMAKE_TEXT = (
    "cmake_minimum_required(VERSION 3.22)\n"
    "set(CMAKE_PROJECT_NAME Demo_Project)\n"
    "project(${CMAKE_PROJECT_NAME} C CXX ASM)\n"
    "\n"
    "add_subdirectory(cmake/stm32cubemx)\n"
    "\n"
    "target_sources(${CMAKE_PROJECT_NAME} PRIVATE\n"
    "    Core/Src/main.c\n"
    ")\n"
)


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  {detail}")


def build_project(base: Path) -> Path:
    proj = base / "Demo_Project"
    (proj / "Core" / "Src").mkdir(parents=True)
    (proj / "cmake" / "stm32cubemx").mkdir(parents=True)
    (proj / ".vscode").mkdir(parents=True)
    (proj / "CMakeLists.txt").write_text(CMAKE_TEXT, encoding="utf-8", newline="")
    (proj / "Core" / "Src" / "main.c").write_text("/* code */\n", encoding="utf-8")
    (proj / ".vscode" / "settings.json").write_text(
        '{\n  "files.associations": { "*.h": "c" }\n}\n', encoding="utf-8")
    (proj / ".vscode" / "tasks.json").write_text(
        '{\n  "version": "2.0.0",\n  "tasks": [\n'
        '    { "label": "My Own Task", "type": "shell", "command": "echo hi" }\n'
        "  ]\n}\n", encoding="utf-8")
    return proj


def make_cfg(proj: Path) -> writers.Config:
    return writers.Config(
        project=proj,
        openocd_exe="C:/ocd/bin/openocd.exe",
        scripts_dir="C:/ocd/share/openocd/scripts",
        target_cfg="target/stm32f1x.cfg",
        elf_name="Demo_Project.elf",
        cmake_path="C:/cmake/bin/cmake.exe",
        gcc_bin="C:/gcc/bin",
        device_name="ST-Link",
        clang_style="full",
        cpp_mode="cpp_bare",
        cpp_std="C++17",
        backup=True,
    )


def quiet(_level: str, _text: str) -> None:
    pass


def main() -> int:
    base = Path(tempfile.mkdtemp(prefix="stm32undo-"))
    try:
        print("\n[1] 备份清单与状态文件")
        proj = build_project(base)
        ok = writers.apply_config(make_cfg(proj), quiet)
        check("执行配置成功", ok)
        snaps = undo.list_backups(proj)
        check("生成了快照", len(snaps) == 1, str(snaps))
        manifest = undo.read_manifest(snaps[0]) if snaps else {}
        check("清单记录了 4 个文件", len(manifest.get("files", [])) == 4,
              str(manifest.get("files")))
        check("清单标记 .clang-format 为新建",
              ".clang-format" in manifest.get("created", []), str(manifest.get("created")))
        state = writers.read_state(proj)
        check("状态文件记录了写入的 settings 键",
              "cmake.cmakePath" in state.get("settings", {}))
        check("状态文件记录了任务名", len(state.get("tasks", [])) == 3)

        print("\n[2] 撤销回到配置前")
        changed = undo.restore(proj, quiet)
        check("restore 报告有改动", changed)
        top = (proj / "CMakeLists.txt").read_text(encoding="utf-8")
        check("托管块已消失", writers.BEGIN not in top and writers.END not in top)
        check("CMakeLists 与原始内容一致", top == CMAKE_TEXT)
        settings = json.loads((proj / ".vscode" / "settings.json").read_text(encoding="utf-8"))
        check("settings 回到只有用户键", settings == {"files.associations": {"*.h": "c"}},
              str(settings))
        tasks = json.loads((proj / ".vscode" / "tasks.json").read_text(encoding="utf-8"))
        check("tasks 回到只有用户任务",
              [t["label"] for t in tasks["tasks"]] == ["My Own Task"], str(tasks))
        check("新建的 .clang-format 被删除", not (proj / ".clang-format").exists())
        check("状态文件已清理", not writers.state_path(proj).exists())
        check("快照仍保留（还能再撤）", undo.latest_backup(proj) is not None)
        check("撤销后没有可移除的东西", not undo.has_generated(proj))

        print("\n[3] 移除配置（保留用户内容）")
        writers.apply_config(make_cfg(proj), quiet)
        check("再次配置后有痕迹", undo.has_generated(proj))
        changed = undo.remove_generated(proj, quiet)
        check("remove_generated 报告有改动", changed)
        settings = json.loads((proj / ".vscode" / "settings.json").read_text(encoding="utf-8"))
        check("settings 只留用户键", settings == {"files.associations": {"*.h": "c"}},
              str(settings))
        tasks = json.loads((proj / ".vscode" / "tasks.json").read_text(encoding="utf-8"))
        check("tasks 只留用户任务",
              [t["label"] for t in tasks["tasks"]] == ["My Own Task"], str(tasks))
        top = (proj / "CMakeLists.txt").read_text(encoding="utf-8")
        check("托管块被移除", writers.BEGIN not in top)
        check(".clang-format 被删除", not (proj / ".clang-format").exists())
        check("源码未被动过", (proj / "Core" / "Src" / "main.c").is_file())
        check("移除后 has_generated = False", not undo.has_generated(proj))

        print("\n[4] 用户改过的值不删")
        writers.apply_config(make_cfg(proj), quiet)
        spath = proj / ".vscode" / "settings.json"
        data = json.loads(spath.read_text(encoding="utf-8"))
        data["editor.formatOnSave"] = False          # 用户事后关掉自动格式化
        spath.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        undo.remove_generated(proj, quiet)
        data = json.loads(spath.read_text(encoding="utf-8"))
        check("用户改过的 editor.formatOnSave 保留", data.get("editor.formatOnSave") is False,
              str(data))
        check("本工具写的 cmake.cmakePath 被移除", "cmake.cmakePath" not in data, str(data))

        print("\n[5] 没有备份时不硬来")
        bare = build_project(base / "bare")
        check("没有快照 → 撤销返回 False", undo.restore(bare, quiet) is False)
        check("没有痕迹 → 移除返回 False", undo.remove_generated(bare, quiet) is False)

        print(f"\n结果：{PASS} 通过 / {FAIL} 失败")
        return 0 if FAIL == 0 else 1
    finally:
        import shutil
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
