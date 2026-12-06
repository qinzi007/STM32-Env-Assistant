"""由 app/core/changelog.py 生成 CHANGELOG.md，避免手写两份漂移。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import __version__  # noqa: E402
from app.core import changelog  # noqa: E402


def main() -> int:
    lines = [
        "# 更新记录",
        "",
        f"当前版本：**v{__version__}**",
        "",
        "> 本文件由 `tools/gen_changelog.py` 从 `app/core/changelog.py` 生成，",
        "> 请改前者，再运行 `py tools/gen_changelog.py`。",
        "",
    ]
    for entry in changelog.CHANGELOG:
        lines.append(f"## v{entry['version']} — {entry['date']}")
        lines.append("")
        lines.extend(f"- {item}" for item in entry["items"])
        lines.append("")
    path = ROOT / "CHANGELOG.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"已生成 {path}（{len(changelog.CHANGELOG)} 个版本）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
