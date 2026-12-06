# TASK — STM32 环境配置助手

- [x] T1 核心检测 `core/detect.py`：工程识别 / OpenOCD / cmake·ninja·gcc / 芯片系列 / target / interface / ELF 名 / 缓存陈旧判定
- [x] T2 写入器 `core/writers.py`：JSONC 合并、tasks.json、settings.json、.clang-format、CMakeLists 托管块、备份到 `.stm32-env-backups/<ts>/`、build 目录处理
- [x] T3 执行器 `core/runner.py`：流式子进程（无窗口），cmake 配置/构建，openocd 烧录
- [x] T4 配置记忆 `core/profile.py`
- [x] T5 界面 `ui/theme.py` + `ui/app.py`：三页签 + 内嵌日志 + 预览确认 + 后台线程
- [x] T6 回归测试 `tests/test_core.py`：假工程端到端验证（T1 依赖）
- [x] T7 打包 `build_exe.py` → 单文件 exe 到桌面 + `使用说明.md`

依赖：T2/T3 依赖 T1；T5 依赖 T1~T4；T6 依赖 T2；T7 依赖 T5+T6 通过。

## 完成情况

- 核心回归：`py tests/test_core.py` → 38 项全通过
- 界面冒烟：`py tools/smoke.py` → 通过（检测回填 + 写入 + 摘要）
- 实机验证：在 `C:/Users/ASUS/Desktop/STM32_HAL_Project/3.1Through_beam_Infrared_Sensor`
  上自动识别 STM32F1 / `D://openocd` / 沿用 tasks.json 的 `stlink-v2.cfg`
- 打包：`dist/STM32环境配置助手.exe`（12.9 MB，单文件，无控制台）

## 迭代二（2026-12-05 17:00）

- [x] T8 串口底层 `core/serial_port.py`：pyserial、后台读线程、rx 队列、HEX 解析/格式化、UTF-8→GBK 回退
- [x] T9 串口页 `ui/serial_page.py`：连接条（口/波特率/数据位/停止位/校验）、接收区（文本·HEX·时间戳·计数·清空/保存/复制）、发送区（文本·HEX·CRLF·定时发送间隔与次数）
- [x] T10 芯片选型改全称：`.ioc` 的 `Mcu.UserName/Name` 全称 + `detect.family_from_text` 反解系列
- [x] T11 摘要卡片改为紧凑单行（工程/芯片/固件/目标/烧录/接口/OpenOCD/工具版本）
- [x] T12 回归：core 38 项 + serial 20 项 + 界面冒烟 全通过；`--selftest` 在冻结 exe 内验证 pyserial 可用

## 迭代三（2026-12-05 17:10）

- [x] T13 下载器 `core/downloader.py`：urllib 流式下载、进度/速度、取消、`.part` 临时文件、错误分类
- [x] T14 资源清单 `core/resources.py`：官方包 / 网盘镜像 / 3 个 VS Code 插件 / 3 个工具链 + `LocalState` 本机状态
- [x] T15 资源页 `ui/resources_page.py`：Treeview 列表（资源·类别·本机状态·说明）、动态主按钮、下载目录、进度条、一键装插件
- [x] T16 页签记忆：启动恢复上次停留的页签
- [x] T17 回归：core 38 + serial 20 + resources 31 + 冒烟（含界面级真下载）全通过；冻结 exe 打开资源页截图验证

## 迭代四：版本号体系（2026-12-05 17:15，v1.3）

- [x] T18 版本单点维护：`app/__init__.py:__version__ = "1.3"`
- [x] T19 更新记录 `core/changelog.py`（1.0→1.3）+ `tools/gen_changelog.py` 生成 CHANGELOG.md
- [x] T20 关于对话框 `ui/about.py`：版本徽章可点、构建日期、运行环境、更新记录、复制信息
- [x] T21 构建脚本自动生成 exe 版本资源（右键属性可见 1.3）
- [x] T22 回归：core 38 + serial 20 + resources 31 + version 14 + 冒烟（含标题/徽章版本断言）

## 迭代五：修复插件状态误判（2026-12-05 17:22，v1.4）

- [x] T23 插件检测改为「扩展目录扫描 + CLI 并集」，`extension_dirs()` 兼容自定义安装的 `data/extensions`
- [x] T24 实测：本机 31 个扩展全部识别，中文包 / STM32CubeIDE / Task Buttons 均显示「已安装」
- [x] T25 回归：resources 36 项（新增目录解析 5 项）+ version 14 项
- [x] T26 版本升 1.4，CHANGELOG 重新生成，exe 属性 = 1.4

## 迭代六：弹窗居中（2026-12-05 17:26，v1.5）

- [x] T27 新增 `app/ui/window.py:center_on_parent()`：隐藏态量一次窗口装饰偏移再反推位置，兼容不同 DPI
- [x] T28 关于框 / 配置预览框统一居中，尺寸按屏幕收敛并夹在可见区内
- [x] T29 `tools/check_dialog.py` 数值校验：两框中心偏移 0×0 px；冒烟测试加入居中断言
- [x] T30 版本升 1.5，CHANGELOG 6 条，exe 属性 = 1.5

## 迭代七：下载与检测分家（2026-12-05 17:38，v1.5.1）

- [x] T31 资源页改为页内两个子页「下载 / 本机检测」，顶级页签仍为 5 个
- [x] T32 下载子页去掉状态列，空闲不显示空进度条
- [x] T33 新增 `app/ui/health_page.py`：8 项检查、路径压缩、汇总、复制报告、一键补装
- [x] T34 抽出 `app/ui/format.py`（short_path / tool_version）供两处复用
- [x] T35 回归：core 38 / serial 20 / resources 39 / version 14 + 冒烟（页签 5、检测 8 行）全过
- [x] T36 打包 v1.5.1（运行中旧文件改名腾位），exe 属性 = 1.5.1

## 迭代八：打开网页 + 下载暂停 + 插件防重复 → v1.5.3（2026-12-05 17:44）

- [x] T37 资源项加 `page` 字段与 `web_url`，「打开网页」按钮可跳官网/发布页/市场页
- [x] T38 下载器重写：HTTP Range 断点续传、暂停/继续、取消清理 .part、连接提前结束时提示可续传
- [x] T39 UI：主按钮随状态切换 下载/暂停/继续，独立「取消」按钮，暂停时进度条保留
- [x] T40 测试服务器支持 Range；新增续传 9 项 + 暂停取消 3 项（resources 共 51 项）
- [x] T41 打包 v1.5.2（用户指定版本号），清掉上一版遗留副本，exe 属性 = 1.5.2
- [x] T42 已安装插件在资源页显示「已安装」并禁用按钮；安装完成后即时刷新集合
- [x] T43 版本改为 1.5.3；实测插件目录无重复（task-buttons 仅一份、无 .obsolete）
- [x] T44 页签名去掉 ①②③④⑤ 序号
- [x] T45 插件安装改为可中止：`install_extension` 用 Popen，新增 `cancel_install()` + `is_installing()`；安装中主按钮「安装中…」+ 取消可用
- [x] T46 测试：假 code 命令验证正常安装与 1s 后取消（resources 共 58 项）；冒烟加「页签名不含序号」
- [x] T47 版本 1.5.4，exe 属性实测

## 改进：替换 exe 不再需要手动清理（版本仍 1.5.4）

- [x] T48 `app/core/maintenance.py:cleanup_stale_copies()`：启动时删除同目录 `_运行中_*.exe` 旧副本
- [x] T49 `build_exe.py` 遇到 PermissionError 自动改名旧 exe 再写新版，不再要求用户先关窗
- [x] T50 测试：maintenance 7 项；`tools/test_exe.py` 实测启动前存在旧副本 → 启动后自动清零
- [x] T51 版本保持 1.5.4，CHANGELOG 不新增

## 发布 v1.5.5（18:05）
- [x] T52 把「自动替换 exe + 启动清理旧副本」发布为 1.5.5；CHANGELOG 10 条，exe 属性实测

## 全量 UI 排版复查 → v1.6（18:15）
- [x] T53 逐页截图核对：环境检测 / 写入选项 / 编译烧录 / 串口助手 / 资源下载（含本机检测子页）/ 关于框
- [x] T54 新增 `app/ui/flatcheck.py` 自绘复选框 □/☑，替换经典 tk 与 ttk 复选框
- [x] T55 修复：工具链路径单行、强制重建文案截断、检测页列宽截断、子页签/按钮间距、写入页多余滚动条
- [x] T56 全量回归 38+20+56+14+7 + 冒烟全过；打包 v1.6（旧 exe 被占用时自动改名腾位，验证新流程生效）

## 串口展开按钮 → v1.6.1（18:22）
- [x] T57 接收区/发送区头部新增「展开 / 收起」按钮，展开时互斥占满整页，再点恢复左右分栏
- [x] T58 验证状态切换（展开接收/收起/展开发送/再收起）与截图；全量回归通过

## 收纳图标按钮 → v1.6.2（18:26）
- [x] T59 新增 `app/ui/iconbutton.py`：圆角方框 + 短横的小图标按钮，展开态变强调色并显示内部小方块
- [x] T60 串口接收/发送区与日志标题栏的展开按钮统一换成图标，日志区一键折叠/展开
- [x] T61 截图核对图标与参考图一致；全量回归通过，打包 v1.6.2

## 日志真正收纳（18:30，版本仍 1.6.2）
- [x] T62 日志区默认收纳：隐藏内容区只留标题栏，页签区自动长高占满剩余空间
- [x] T63 收纳态标题栏显示最近一条日志摘要；图标按钮切换展开/收纳
- [x] T64 修 _append_log 未同步摘要的问题；全量回归通过，重打包版本不变

## 稳定性大修 → v2.0（2026-12-05）
- [x] T65 `detect.read_text` 改用 `newline=""`，`writers` 统一走 `detect.write_text`，CRLF 文件不再被整份转成 LF
- [x] T66 `_strip_managed_block` 校验 BEGIN/END 各出现一次，标记不完整时拒绝写入；空行只在块位置合并
- [x] T67 工程改名后同步 `cfg.elf_name`，tasks.json / 预览 / 烧录第一次就指向新 ELF
- [x] T68 settings.json 软键（configureArgs / preferredGenerators / clangd 参数）只在缺失时补默认值
- [x] T69 `runner.needs_configure()` 接入 `read_cache_home` + `is_cache_stale`，陈旧缓存自动重建
- [x] T70 `Runner` 保存子进程并提供 `cancel()` / `cancel_current()`；界面新增「停止」，关窗结束进程树
- [x] T71 串口新增 `IncrementalTextDecoder`（跨包 UTF-8/GBK 拼接）；接收区 20 万字符封顶 + 每轮只插一次
- [x] T72 资源页 OpenOCD 直链改为官方 tar.gz，下载后自动解压；`code --list-extensions` 移出主线程
- [x] T73 主窗口：窗口图标、`report_callback_exception` + 崩溃日志、工程目录变更后失效 ELF、UI 回调队列
- [x] T74 测试补 10 项（core 48 / serial 23）；`test_version` 不再往仓库根写临时文件；新增 requirements / .gitignore
- [x] T75 版本 2.0，CHANGELOG 重新生成，重打包并实测 exe 属性

## 界面一致性 → v2.1（2026-12-05）
- [x] T76 新增 `app/ui/flatradio.py`，替换写入选项页 3 组、串口页 4 处系统单选按钮
- [x] T77 构建目录删除类选项增加橙色/红色风险提示；「直接删除」用红色告警文案
- [x] T78 配置摘要改为两列键值网格（等宽字体），新增「复制」按钮
- [x] T79 日志收纳态用彩色圆点标注最近一条日志级别；本机检测去掉与底部状态栏重复的「检测完成」
- [x] T80 串口页：未连接占位提示、DTR/RTS 开关、一键复位、端口热插拔自动刷新
- [x] T81 快捷键 Ctrl+O / F5 / Ctrl+L；关于框与预览弹窗支持 Esc 关闭
- [x] T82 版本 2.1，CHANGELOG / 使用说明 / DESIGN 同步；全量回归 + 截图核对 + 重打包

## 串口能力补齐 → v2.2（2026-12-05）
- [x] T83 连接区新增「流控」下拉：无 / RTS/CTS / XON/XOFF，打开串口时传给 `SerialLink.open(flow=...)`
- [x] T84 `FlatCheck.set_enabled()`：RTS/CTS 下自动锁住手动 RTS，断开后恢复可点
- [x] T85 「一键复位」增加方式下拉：DTR / RTS / DTR+RTS 脉冲，三种都走 120 ms 低电平再释放
- [x] T86 热插拔重构：1.2 秒轮询、连续两次缺失才判定拔出；打开期间扫描不改变已选端口
- [x] T87 串口参数存取补 `flow` / `reset_mode`；测试新增 6 项（流控生效、控制线、复位方式）
- [x] T88 版本 2.2，CHANGELOG/使用说明同步，重打包并实测 exe 属性

## 界面圆角化 → v2.3（2026-12-05）
- [x] T89 新增 `app/ui/roundcard.py`：Canvas 自绘圆角卡片容器，覆盖全部卡片外框（含关于框、预览框、日志栏）
- [x] T90 新增 `app/ui/roundbutton.py`：胶囊形自绘按钮，兼容 ttk.Button 的 text/textvariable/style/command/state/width/configure/cget/invoke；全项目 36 处替换
- [x] T91 重写 `flatcheck.py` / `flatradio.py`：圆角方框 + 对勾、圆环 + 圆点，尺寸随 DPI 缩放
- [x] T92 卡片高度按 inner 请求高度自适应 + 250 ms 轮询兜底，修复首版卡片渲染成空白的问题
- [x] T93 配色微调：背景 `#f5f7fa`、边框 `#e5e9f0`，页签未选态与背景同色，滚动条改浅灰细条
- [x] T94 修 `_detect_worker` 跨线程读工程路径（主循环空闲时报 main thread is not in main loop）
- [x] T95 版本 2.3，CHANGELOG / 使用说明 / DESIGN 同步；5 套测试 + 冒烟 + 逐页截图 + 重打包 exe 实测
- [x] T96 卡片底边对齐：写入选项页改 2×2 栅格；编译烧录页两栏最后一张卡片自动补齐高度（截图数值核对：底边同为 y=744 / y=656）
- [x] T97 日志区更名「提示与日志」；新增 `hint` 级别与 `_hint_for_project()`，添加/切换工程后自动展开并提示下一步（含「仅烧录」入口）
- [x] T98 编译/烧录结束的中文结论：`_after_build(stage, ok, cfg)` + `_build_hint()`，成功给固件名/大小/下一步，失败给常见原因；状态栏同步「编译成功 / 烧录失败」

## 中文提示与结果反馈 → v2.4（2026-12-06）
- [x] T99 日志区更名「提示与日志」，新增 `hint` 级别（蓝色 ★）与 `_hint_for_project()`，添加/切换工程后自动展开并给出下一步
- [x] T100 编译/烧录后中文结果提示：成功给固件名与大小，失败给常见原因与排查入口；「编译 + 烧录」按实际卡住的阶段给结论
- [x] T101 「仅编译」重建缓存选项移到主线程读取，worker 不再跨线程碰 Tk 变量
- [x] T102 版本 2.4，CHANGELOG / 使用说明 / DESIGN 同步；5 套测试 + 冒烟 + 真实编译一次 + 重打包 exe 实测属性

## 从零开始步骤教学 → v2.5（2026-12-06）
- [x] T103 新增 `app/ui/stepguide.py`：三列两行的六格步骤卡（编号徽标 + 标题 + 说明 + 去处），整格可点，标题按最长标题折算字符宽度保证同列对齐
- [x] T104 `App._guide_steps()` 定义六步与去处；`_jump_step()` 跳页签或调 `on_browse_project()`；「从零开始」卡片固定在环境检测页顶部
- [x] T105 `App._guide_done()` 用现场状态判定每步完成（工具链 / 工程 / OpenOCD / tasks.json / build 内 ELF / 串口已打开），蓝色标当前步、绿色 ✓ 标已完成，标题栏常显「已完成 x/6 · 下一步」
- [x] T106 空间处理：教程展开 193 px、收起 51 px；添加工程后（日志已展开给出 ★ 指引）自动收起教程，用户手动开合过则不干预；六步全通自动收起一次；`guide_open` 随配置记忆
- [x] T107 冒烟测试补 5 项（六步数量 / 状态跟随检测 / 当前步未完成 / 进度文案 / 点「编译烧录」跳页签）
- [x] T108 页面底部对齐：`ScrollPage._fit_height()` 内容不足一屏时把内层拉到与画布等高；三页栅格 `rowconfigure(weight=1)`、最后一行卡片去掉 8 px 尾部间距；实测三页卡片底边同为 y=1185（页底 1197）
- [x] T109 编译烧录页「工程」卡片拉伸后补快捷键 / 烧录排查提示；摘要卡片底部补「预览 → 执行」说明
- [x] T110 版本 2.5，CHANGELOG / 使用说明 / DESIGN / README 同步；5 套测试 + 冒烟 + 截图核对 + 重打包 exe 实测属性

## 教学卡片改弹窗 → v2.5 内迭代（2026-12-06）
- [x] T111 `ui/stepguide.py` 重写为 `StepList(tk.Frame)`：只保留六格绘制、徽标、悬停 / 点击、`set_state()`，不再自带标题与折叠
- [x] T112 新增 `ui/guidedialog.py`：`GuideDialog` 圆角卡片 + 标题进度 + 一行说明 + 六格 + 底部建议 / 关闭；宽度 1060、高度按 `wrap.winfo_reqheight()` 现算后居中，Esc 关闭，点格子先销毁再跳页避免 grab 挡住选目录
- [x] T113 `app.py`：删环境检测页的教程卡片，标题栏右上角加「从零开始 x/6」按钮，`open_guide()` / `F1` / 首次启动自动弹；移除 `_on_guide_toggle`、`_guide_touched`、`_guide_closed`、profile 的 `guide_open`
- [x] T114 弹窗与关于框套 `assets/app.ico`（`window.apply_app_icon()`），不再显示默认 Tk 图标
- [x] T115 冒烟测试改写为按钮 / 弹窗版 5 项（入口文案 / 六步定义 / 已选工程标记完成 / 弹窗六格 / 点「编译烧录」关闭并跳第 3 页）
- [x] T116 文档与截图同步（README / 使用说明 / DESIGN / CHANGELOG 重生成），`截图/从零开始.png` 换成弹窗截图，重打包 exe 实测 FileVersion=2.5

## 已配置工程的撤销 / 删除 → v2.6（2026-12-06）
- [x] T117 备份升级：`writers.backup_files()` 同步写 `.manifest.json`（files / created / time），撤销能分清「恢复」还是「删除」
- [x] T118 新增写入痕迹 `.vscode/.stm32-env-state.json`（`writers.write_state/read_state`），记录写入的 settings 键值、任务名与 clang 样式
- [x] T119 新增 `app/core/undo.py`：`restore()` 按最新快照回滚、`remove_generated()` 按痕迹逐项剥离、`has_generated()` 判定按钮可用性；老工程无状态文件时退化为特征识别
- [x] T120 `writers.remove_cmake_mode()` 抽出剥托管块的公开入口，撤销与移除共用
- [x] T121 底栏加「撤销配置」（次要样式）/「移除配置」（危险样式）两个按钮，二次确认写明会动哪些文件；`_sync_revert_buttons()` 按快照与痕迹置灰
- [x] T122 执行后 `_after_revert()`：复检 → 盖回状态栏 → 日志末尾补中文结论，摘要与「从零开始」进度同步刷新
- [x] T123 新增 `tests/test_undo.py` 27 项（清单/状态/撤销/移除/用户改值保留/无备份不硬来），冒烟补 3 项按钮检查
- [x] T124 版本 2.6，CHANGELOG / 使用说明 / DESIGN / README 同步；6 套测试 + 冒烟 + 截图 + 重打包 exe
