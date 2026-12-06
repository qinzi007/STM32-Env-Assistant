"""记忆上次使用的配置，避免每次重选。存放在 %APPDATA%\\Stm32EnvTool\\profile.json。"""
from __future__ import annotations

import json
import os
from pathlib import Path


def _dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    path = Path(base) / "Stm32EnvTool"
    path.mkdir(parents=True, exist_ok=True)
    return path


def path() -> Path:
    return _dir() / "profile.json"


def load() -> dict:
    p = path()
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save(data: dict) -> None:
    try:
        path().write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
