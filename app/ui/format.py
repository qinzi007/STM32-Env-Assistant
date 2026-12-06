"""路径/文本展示格式：把长路径压成 %LOCALAPPDATA%/… 形式，避免表格里被截断。"""
from __future__ import annotations

import os
import re
from pathlib import Path


def short_path(path: str, limit: int = 60) -> str:
    if not path:
        return ""
    text = path
    for env, mark in (("LOCALAPPDATA", "%LOCALAPPDATA%"), ("USERPROFILE", "~")):
        base = os.environ.get(env, "")
        if base and text.lower().startswith(base.lower()):
            text = mark + text[len(base):]
            break
    text = text.replace("\\", "/")
    if len(text) > limit:
        parts = [x for x in text.split("/") if x]
        if len(parts) > 3:
            text = parts[0] + "/…/" + "/".join(parts[-3:])
            if len(text) > limit and len(parts) > 2:
                # 还是太长就只留最后一两级
                text = parts[0] + "/…/" + "/".join(parts[-2:])
        if len(text) > limit:
            text = "…" + text[-(limit - 1):]
    return text


def tool_version(path: str) -> str:
    """从工具路径里抠版本号：.../cmake/4.4.3+st.1/bin/cmake.exe → 4.4.3+st.1"""
    if not path:
        return "未找到"
    m = re.search(r"(\d+\.\d+(?:\.\d+)?(?:\+st\.\d+)?)", Path(path).as_posix())
    return m.group(1) if m else "已找到"
