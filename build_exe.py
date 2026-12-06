"""一键打包脚本：生成单文件 exe 到 dist/ 并复制到桌面。

用法： py build_exe.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = "STM32环境配置助手"


def read_version() -> str:
    """版本号唯一来源：app/__init__.py 的 __version__。"""
    init = (ROOT / "app" / "__init__.py").read_text(encoding="utf-8")
    for line in init.splitlines():
        if line.strip().startswith("__version__"):
            return line.split("=", 1)[1].strip().strip('"\'')
    return "0.0"


def write_version_file(version: str, out_dir: Path | None = None) -> Path:
    """生成 PyInstaller 版本资源，让 exe 右键属性里能看到版本。"""
    nums = [int(x) if x.isdigit() else 0 for x in version.split(".")]
    nums += [0] * (4 - len(nums))
    nums = nums[:4]
    text = f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=({nums[0]}, {nums[1]}, {nums[2]}, {nums[3]}),
    prodvers=({nums[0]}, {nums[1]}, {nums[2]}, {nums[3]}),
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          '080404B0',
          [StringStruct('CompanyName', 'Techos'),
          StringStruct('FileDescription', 'STM32 环境配置助手'),
          StringStruct('FileVersion', '{version}'),
          StringStruct('InternalName', 'Stm32EnvTool'),
          StringStruct('LegalCopyright', 'Free to use'),
          StringStruct('OriginalFilename', '{NAME}.exe'),
          StringStruct('ProductName', 'STM32 环境配置助手'),
          StringStruct('ProductVersion', '{version}')])
      ]),
    VarFileInfo([VarStruct('Translation', [2052, 1200])])
  ]
)
"""
    path = (out_dir or (ROOT / "build_py")) / "version_info.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def main() -> int:
    version = read_version()
    print(f"版本号：v{version}")
    icon = ROOT / "assets" / "app.ico"
    if not icon.is_file():
        print("生成图标…")
        subprocess.run([sys.executable, str(ROOT / "tools" / "make_icon.py")], check=True)

    print("清理旧产物…")
    for folder in ("dist", "build_py"):
        shutil.rmtree(ROOT / folder, ignore_errors=True)

    vfile = write_version_file(version)
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile", "--noconsole",
        "--name", NAME,
        "--icon", str(icon),
        "--version-file", str(vfile),
        "--add-data", f"{ROOT / 'assets'}{os.pathsep}assets",
        "--distpath", str(ROOT / "build_py" / "dist"),
        "--workpath", str(ROOT / "build_py"),
        str(ROOT / "main.py"),
    ]
    print("打包中…")
    result = subprocess.run(cmd, cwd=str(ROOT))
    if result.returncode != 0:
        print("打包失败")
        return result.returncode

    built = ROOT / "build_py" / "dist" / f"{NAME}.exe"
    if not built.is_file():
        print("未生成 exe")
        return 1

    exe = ROOT / f"{NAME}.exe"
    try:
        shutil.copy2(built, exe)  # 覆写而不是删除重建，避免被安全策略拦
    except PermissionError:
        # 旧版正开着：改名腾位，新版占正式名；下次启动新版时会自动清理旧副本
        stamp = time.strftime("%H%M%S")
        old = exe.with_name(f"{exe.stem}_运行中_{stamp}.exe")
        exe.rename(old)
        shutil.copy2(built, exe)
        print(f"旧版正被占用，已改名为 {old.name}")
        print("下次启动新版时会自动清理该旧副本，无需手动删除")

    size = exe.stat().st_size / 1024 / 1024
    print(f"生成成功：{exe}（v{version}，{size:.1f} MB）")

    # 中间产物默认清掉，只留 exe
    shutil.rmtree(ROOT / "build_py", ignore_errors=True)
    spec = ROOT / f"{NAME}.spec"
    if spec.is_file():
        spec.unlink()

    # 需要往桌面放一份时才加 --desktop
    if "--desktop" in sys.argv:
        desktop = Path(os.environ.get("USERPROFILE", "")) / "Desktop"
        if desktop.is_dir():
            target = desktop / exe.name
            shutil.copy2(exe, target)
            print(f"已复制到桌面：{target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
