# STM32 环境配置助手

给 **CubeMX 生成的 CMake 工程** 做「VS Code 里点一下就能编译、烧录」的 Windows 桌面小工具。

选一个 STM32 工程目录，它会自动找到 OpenOCD / CMake / Ninja / arm-none-eabi-gcc，识别芯片与 target，写好 `.vscode/tasks.json`、`settings.json`、`.clang-format` 和 `CMakeLists.txt` 的编译模式托管块，然后就能在窗口里直接编译、烧录，或者到 VS Code 状态栏点按钮。

当前版本：**v3.2**

> **最近更新**：构建前自动体检复制 / 改名工程的旧 CMake 缓存、旧引用与旧固件（只在 `build` 内白名单清理并自动重配）· 串口助手升级三栏工作台与快捷输入 · 蓝白配色。完整说明见 [Releases](../../releases) 和 [CHANGELOG](CHANGELOG.md)。

![platform](https://img.shields.io/badge/platform-Windows-2563eb)
![python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![license](https://img.shields.io/badge/license-MIT-green)

![从零开始](截图/从零开始.png)

## 它解决的问题

CubeMX 导出的 CMake 工程在 VS Code 里通常要手配一堆东西：tasks.json 里写三条命令、settings.json 里配 CMake 预设、target 配置和芯片型号对不上、工程名和目录名不一致导致烧的还是旧固件……这个工具把这一整套做成了一次点击。

- **从零开始的分步教学**：标题栏右上角「从零开始 x/6」按钮（或 F1）弹出六步向导（装工具链 → 选工程 → 核对检测 → 写配置 → 编译烧录 → 看串口），点哪步跳到哪页，蓝色是当前该做的一步，绿色 ✓ 表示已完成，状态来自工程现场而不是手动打勾
- **自动检测**：OpenOCD、CMake、Ninja、GNU 工具链、芯片型号 / 系列、OpenOCD `target`、调试器 `interface`
- **安全写入**：改文件前自动备份到 `.stm32-env-backups/<时间戳>/`，保留原文件的 CRLF / LF 换行风格
- **配错了能退**：底栏「撤销配置」按最新快照把 `tasks.json` / `settings.json` / `CMakeLists.txt` / `.clang-format` 还原到执行前；「移除配置」只剥掉本工具写进去的任务、settings 键和托管块，你自己的配置与源码不动
- **托管块幂等**：`CMakeLists.txt` 里按「纯 C / 裸机 C++ / 应用层 C++」三种模式反复切换，托管块始终只有一份；标记不完整时直接拒绝写入，不会误删文件
- **不覆盖自定义**：`settings.json` 里你已经调过的键只在缺失时补默认值
- **顺手修两个老坑**：工程名与目录名不一致、CMake 缓存还指向旧工程；复制 / 改名工程后构建前自动识别旧路径、旧工程名与 `build` 内旧产物，只清理构建目录内生成物并重新生成配置（也可用 `tools/check_cache.py` 单独检测 / 清理 / 重建）
- **源文件收录独立成页**：扫描全工程的 `.c/.h`（含子目录、按完整路径比对），校验 `#include` 并自动补 include 根目录，一键写进顶层 CMakeLists，也可用 `tools/add_sources.py` 批量跑
- **内置编译 / 烧录**：日志实时打到窗口，可随时「停止」，关窗口会连带结束子进程
- **左侧导航**：五个页面竖排在左边（图标 + 文字），窗口默认 1790×1220 并记住上次大小位置
- **内置串口助手（三栏工作台）**：左「串口设置」参数栏 + 中终端式收发区 + 右「快捷输入」分组指令卡片（填入发送框 / 直接发送 / 编辑 / 新增命令与分组）/ 顶栏搜索记录与面板工具 / 收、发 HEX 独立开关 / 发送默认补 CRLF、Enter 即发、自动发送与发送选项 / 发送文件与导出 / 流控·控制线·复位收进高级设置弹窗 / 热插拔自动断开
- **资源下载页**：OpenOCD、VS Code、CubeMX、常用插件的直链下载与本机安装状态检测；LED 字模助手（波特律动在线取模）可直接跳转

## 界面

| 环境检测（含写入选项与执行配置） | 源文件收录 |
| --- | --- |
| ![环境检测](截图/环境检测.png) | ![源文件收录](截图/源文件收录.png) |

| 编译烧录 | 串口助手 |
| --- | --- |
| ![编译烧录](截图/shot_tab3.png) | ![串口助手](截图/串口助手.png) |

## 使用

### 直接运行 exe

到 [Releases](../../releases) 下载最新的 `STM32-Env-Assistant-vX.Y.exe`，双击即可，不需要装 Python，全程不弹控制台窗口。

### 从源码运行

```bash
py -m pip install -r requirements.txt
py main.py
```

需要 Python 3.10+（开发环境为 3.14）。

### 三步上手

1. 点「浏览…」选工程根目录（含 `CMakeLists.txt` 与 `.ioc` 的目录），工具自动检测并回填
2. 点「预览变更」看会改哪些文件，确认后点「执行配置」
3. 到「编译烧录」页点「编译 + 烧录」，或在 VS Code 里按 `F5` / 点状态栏按钮

第一次用直接点右上角「从零开始」（或按 `F1`）：六步按顺序点，蓝色是当前该做的一步，绿色 ✓ 表示已完成；点某一步会关掉弹窗并跳到对应页签（「选择工程」直接弹出选目录）。首次启动会自动弹一次，之后想再看随时点按钮。

> 在 VS Code 里如果看不到新任务，执行一次 `Developer: Reload Window`。

### 配错了怎么退

| 按钮 | 什么时候用 | 做什么 |
| --- | --- | --- |
| 撤销配置 | 刚执行完发现不对，想回到执行前 | 按 `.stm32-env-backups/` 最新快照还原被改的 4 个文件；本次新建的文件删掉 |
| 移除配置 | 不想留任何痕迹，但工程里已有自己的配置要保 | 只删 `STM32:` 任务、本工具写的 settings 键、CMakeLists 托管块和模板 `.clang-format` |

两个按钮都会先弹确认框；没快照时「撤销配置」置灰，工程里没有本工具痕迹时「移除配置」置灰。移除只认当时写进去的值（记在 `.vscode/.stm32-env-state.json`），你后来改过的选项不会被误删。

## 打包

```bash
py -m pip install -r requirements-dev.txt
py build_exe.py          # 输出 STM32环境配置助手.exe
py tools/test_exe.py     # 启动 exe 并截图验证
```

版本号只有一处定义：`app/__init__.py` 的 `__version__`。标题、版本徽章、关于框、exe 文件属性全部跟随它。

## 目录结构

```
app/
  core/detect.py         工程 / OpenOCD / 工具链 / 芯片 / ELF 检测
  core/writers.py        备份 + tasks.json / settings.json / .clang-format / CMakeLists 写入
  core/sources.py        源文件收录与 #include 校验
  core/build_cache.py    构建前缓存体检与 build 内白名单清理
  core/undo.py           撤销快照 / 按痕迹移除本工具写入的配置
  core/runner.py         子进程流式执行（cmake / openocd），可取消
  core/serial_port.py    串口收发与热插拔
  core/quick_commands.py 串口快捷输入的分组与指令持久化
  core/downloader.py     断点续传下载
  core/resources.py      资源目录与本机安装状态
  core/maintenance.py    备份保留与旧副本清理
  ui/stepguide.py        从零开始的分步教学：六格步骤绘制 + 真实进度标记
  ui/guidedialog.py      「从零开始」弹窗（按内容量高、居中、点步骤跳页）
  ui/serial_page.py      串口助手三栏工作台
  ui/                    主窗口与五个页面、圆角卡片 / 胶囊按钮等自绘控件
tests/                   核心逻辑回归测试（构造假工程验证写入结果）
tools/                   开发脚本：截图、界面冒烟、exe 启动测试、更新日志、check_cache / add_sources
```

## 测试

```bash
py tests/test_core.py           # 写入层与检测
py tests/test_serial.py         # 串口收发与复位
py tests/test_sources.py        # 源文件收录与 #include 校验
py tests/test_resources.py      # 资源下载与安装检测
py tests/test_version.py        # 版本号单点维护
py tests/test_maintenance.py    # 备份清理与异常路径
py tests/test_undo.py           # 撤销快照与按痕迹移除
py tests/test_build_cache.py    # 构建前缓存体检与白名单清理
py tests/test_quick_commands.py # 串口快捷输入
py tools/smoke.py               # 界面级链路冒烟
```

## 适用边界

- 只支持 **CubeMX 生成的 CMake 工程**。Keil MDK / 标准库（StdPeriph）工程没有 `CMakeLists.txt`，写入层会跳过并提示；这类工程建议走 VS Code + EIDE 插件。
- 烧录依赖 OpenOCD + ST-Link / J-Link / DAPLink，Windows 平台，Python 3.10+。
- 环境检测、串口助手、资源下载不依赖工程类型，标准库工程也能单独用。

## 文档

- [使用说明](使用说明.md)：功能细节、常见问题、发版流程
- [设计方案](DESIGN.md)：关键设计决策与各版本修订
- [更新记录](CHANGELOG.md)：由 `app/core/changelog.py` 生成

## 许可

[MIT](LICENSE) © 2026 qinzi007

自己改着用、二次分发、放进商业项目都可以，保留版权声明即可。
