"""撤销上一次配置 / 只移除本工具写进去的内容（v2.6）。

两种粒度，对应底部两个按钮：

- `restore()`：按 `.stm32-env-backups/` 里最新一份快照整体回滚，工程回到
  「执行配置」之前的样子；本次新建、快照里没有的文件直接删除。
- `remove_generated()`：不动备份，只从现有文件里剥掉本工具写的东西。
  靠 `.vscode/.stm32-env-state.json` 记下的「写了哪些键、什么值」逐项比对，
  用户后来改过的值一律保留，所以比撤销更保守。

没有状态文件的老工程（2.5 及以前配置的）会退化成按特征识别：
`STM32:` 前缀的任务、结构完全等于默认值的 settings 键、模板 `.clang-format`。
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from . import detect, writers

MANIFEST = writers.MANIFEST
BACKUP_ROOT = ".stm32-env-backups"

TASKS_REL = Path(".vscode") / "tasks.json"
SETTINGS_REL = Path(".vscode") / "settings.json"
CLANG_REL = Path(".clang-format")


# ---------------------------------------------------------------- 快照


def list_backups(project: Path) -> list[Path]:
    """按时间从新到旧返回有内容的快照目录。"""
    root = project / BACKUP_ROOT
    if not root.is_dir():
        return []
    try:
        dirs = [d for d in root.iterdir() if d.is_dir()]
    except OSError:
        return []
    out: list[Path] = []
    for d in sorted(dirs, key=lambda p: p.name, reverse=True):
        if (d / MANIFEST).is_file() or any(
                p.is_file() and p.name != MANIFEST and "build" not in p.relative_to(d).parts
                for p in d.rglob("*")):
            out.append(d)
    return out


def latest_backup(project: Path) -> Path | None:
    found = list_backups(project)
    return found[0] if found else None


def backup_info(project: Path) -> tuple[Path, int, str] | None:
    """(目录, 文件数, 时间说明)，给确认框用。"""
    backup = latest_backup(project)
    if backup is None:
        return None
    manifest = read_manifest(backup)
    count = len([p for p in backup.rglob("*")
                 if p.is_file() and p.name != MANIFEST
                 and "build" not in p.relative_to(backup).parts])
    when = str(manifest.get("time") or backup.name)
    return backup, count, when


def read_manifest(backup: Path) -> dict:
    try:
        data = json.loads((backup / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


# ---------------------------------------------------------------- 判定「这是本工具写的」


def _settings_is_ours(key: str, value) -> bool:
    """只看结构完全等于默认值的键；cmake.cmakePath 这种可能被用户改过的不猜。"""
    if key == "cmake.preferredGenerators":
        return value == ["Ninja"]
    if key == "cmake.configureArgs":
        return value == []
    if key == "stm32cube-ide-clangd.path":
        return value == "cube"
    if key == "stm32cube-ide-clangd.arguments":
        return isinstance(value, list) and value[:1] == ["starm-clangd"]
    if key == "editor.formatOnSave":
        return value is True
    if key == "VsCodeTaskButtons.showCounter":
        return value is False
    if key == "VsCodeTaskButtons.tasks":
        return bool(value) and isinstance(value, list) and all(
            isinstance(x, dict) and str(x.get("task", "")).startswith("STM32:")
            for x in value)
    return False


def _settings_removable(data: dict, state: dict) -> list[str]:
    recorded = state.get("settings")
    if isinstance(recorded, dict) and recorded:
        # 值还是我们当时写的 → 可以删；用户改过就不动
        return [k for k, v in data.items() if k in recorded and v == recorded[k]]
    return [k for k, v in data.items() if _settings_is_ours(k, v)]


def _tasks_ours(data: dict) -> list:
    tasks = data.get("tasks")
    if not isinstance(tasks, list):
        return []
    return [t for t in tasks
            if isinstance(t, dict) and str(t.get("label", "")).startswith("STM32:")]


def _clang_is_ours(text: str, state: dict | None = None) -> bool:
    flat = text.replace("\r\n", "\n").strip()
    style = (state or {}).get("clang_style") or ""
    if style and style in writers.CLANG_STYLES:
        content = writers.CLANG_STYLES[style]
        if content and flat == content.strip():
            return True
    return any(flat == (content or "").strip()
               for content in writers.CLANG_STYLES.values() if content)


def _only_generated(path: Path, state: dict | None = None) -> bool:
    """整份文件是否只由本工具的内容组成（决定能不能直接删）。"""
    name = path.name
    try:
        if name == "tasks.json":
            data = writers.parse_jsonc(detect.read_text(path))
            extra = [k for k in data if k not in ("version", "tasks")]
            if extra:
                return False
            tasks = data.get("tasks") or []
            return all(isinstance(t, dict) and str(t.get("label", "")).startswith("STM32:")
                       for t in tasks)
        if name == "settings.json":
            data = writers.parse_jsonc(detect.read_text(path))
            if not data:
                return True
            removable = set(_settings_removable(data, state or {}))
            return len(removable) == len(data)
        if name == ".clang-format":
            return _clang_is_ours(detect.read_text(path), state)
    except Exception:
        return False
    return False


# ---------------------------------------------------------------- 写入


def _write_json(path: Path, data: dict) -> None:
    old = detect.read_text(path)
    text = json.dumps(data, indent=2, ensure_ascii=False)
    nl = detect.newline_of(old)
    if nl != "\n":
        text = text.replace("\n", nl)
    detect.write_text(path, text + nl)


def _drop_empty_vscode(project: Path) -> None:
    folder = project / ".vscode"
    try:
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    except OSError:
        pass


def _strip_tasks(project: Path, log) -> bool:
    path = project / TASKS_REL
    if not path.is_file():
        return False
    try:
        data = writers.parse_jsonc(detect.read_text(path))
    except Exception as exc:
        log("warn", f"tasks.json 解析失败，未改动：{exc}")
        return False
    tasks = data.get("tasks")
    if not isinstance(tasks, list):
        return False
    ours = _tasks_ours(data)
    if not ours:
        return False
    kept = [t for t in tasks if t not in ours]
    if kept or [k for k in data if k not in ("version", "tasks")]:
        data["tasks"] = kept
        _write_json(path, data)
        log("ok", f"tasks.json：移除 {len(ours)} 个 STM32 任务，保留你自己的 {len(kept)} 个")
    else:
        path.unlink()
        log("ok", "已删除 .vscode/tasks.json（里面只剩本工具的任务）")
    return True


def _strip_settings(project: Path, log) -> bool:
    path = project / SETTINGS_REL
    if not path.is_file():
        return False
    try:
        data = writers.parse_jsonc(detect.read_text(path))
    except Exception as exc:
        log("warn", f"settings.json 解析失败，未改动：{exc}")
        return False
    drop = _settings_removable(data, writers.read_state(project))
    if not drop:
        log("info", "settings.json 里没有本工具写入的键（或都已被你改过），保留")
        return False
    for key in drop:
        data.pop(key, None)
    if data:
        _write_json(path, data)
        log("ok", f"settings.json：移除 {len(drop)} 个本工具写入的键，其余保留")
    else:
        path.unlink()
        log("ok", "已删除 .vscode/settings.json（里面只剩本工具写的项）")
    return True


def _strip_cmake(project: Path, log) -> bool:
    ok, msg = writers.remove_cmake_mode(project)
    if ok:
        log("ok", msg)
    elif "没有" not in msg:
        log("warn", msg)
    return ok


def _strip_clang(project: Path, log) -> bool:
    path = project / CLANG_REL
    if not path.is_file():
        return False
    try:
        if not _clang_is_ours(detect.read_text(path), writers.read_state(project)):
            log("info", ".clang-format 不是本工具生成的，保留")
            return False
    except OSError:
        return False
    path.unlink()
    log("ok", "已删除模板 .clang-format")
    return True


def _drop_state(project: Path) -> bool:
    path = writers.state_path(project)
    if not path.is_file():
        return False
    try:
        path.unlink()
        return True
    except OSError:
        return False


# ---------------------------------------------------------------- 对外两个动作


def restore(project: Path, log) -> bool:
    """按最新快照回滚。返回是否真的改了东西。"""
    backup = latest_backup(project)
    if backup is None:
        log("warn", "这个工程下没有可用的备份快照，撤销不了；可以改用「移除配置」")
        return False

    manifest = read_manifest(backup)
    state = writers.read_state(project)
    log("info", f"使用快照 {backup.name}"
        + (f"（{manifest.get('time')}）" if manifest.get("time") else ""))

    restored: list[str] = []
    for src in sorted(backup.rglob("*")):
        if not src.is_file() or src.name == MANIFEST:
            continue
        rel = src.relative_to(backup)
        if rel.parts and rel.parts[0] == "build":
            continue
        dest = project / rel
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            restored.append(rel.as_posix())
        except OSError as exc:
            log("err", f"还原 {rel.as_posix()} 失败：{exc}")
    if restored:
        log("ok", f"已恢复 {len(restored)} 个文件：{', '.join(restored)}")

    removed: list[str] = []
    created = [Path(str(x)) for x in manifest.get("created", [])]
    for rel in created:
        path = project / rel
        if path.is_file() and _only_generated(path, state):
            try:
                path.unlink()
                removed.append(rel.as_posix())
            except OSError as exc:
                log("err", f"删除 {rel.as_posix()} 失败：{exc}")
    if not manifest:
        # 老版本备份没有清单：只清「整份都是本工具写的」文件，绝不误删用户内容
        for rel in (TASKS_REL, SETTINGS_REL, CLANG_REL):
            path = project / rel
            if path.is_file() and rel.as_posix() not in restored and _only_generated(path, state):
                try:
                    path.unlink()
                    removed.append(rel.as_posix())
                except OSError as exc:
                    log("err", f"删除 {rel.as_posix()} 失败：{exc}")
    if removed:
        log("ok", f"已删除本次新建的文件：{', '.join(removed)}")

    if not restored and not removed:
        log("info", "快照里没有需要还原的内容，工程本来就是配置前的样子")
        return False
    if _drop_state(project):
        log("info", "已清掉本工具的写入痕迹记录")
    _drop_empty_vscode(project)
    return True


def remove_generated(project: Path, log) -> bool:
    """只剥掉本工具写入的内容，不还原旧文件。四类文件各试一次。"""
    results = [
        _strip_tasks(project, log),
        _strip_settings(project, log),
        _strip_cmake(project, log),
        _strip_clang(project, log),
    ]
    changed = any(results)
    if changed and _drop_state(project):
        log("info", "已清掉本工具的写入痕迹记录")
    _drop_empty_vscode(project)
    return changed


def has_generated(project: Path) -> bool:
    """工程里是否还留着本工具的痕迹（决定「移除配置」按钮是否可点）。"""
    state = writers.read_state(project)
    tasks = project / TASKS_REL
    if tasks.is_file():
        try:
            data = writers.parse_jsonc(detect.read_text(tasks))
            if _tasks_ours(data):
                return True
        except Exception:
            pass
    settings = project / SETTINGS_REL
    if settings.is_file():
        try:
            data = writers.parse_jsonc(detect.read_text(settings))
            if _settings_removable(data, state):
                return True
        except Exception:
            pass
    top = project / "CMakeLists.txt"
    if top.is_file():
        try:
            text = detect.read_text(top)
            if writers.BEGIN in text or writers.END in text:
                return True
        except OSError:
            pass
    clang = project / CLANG_REL
    if clang.is_file():
        try:
            if _clang_is_ours(detect.read_text(clang), state):
                return True
        except OSError:
            return False
    return False
