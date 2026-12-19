"""主窗口：环境检测（含写入选项 + 执行配置按钮）→ 源文件收录 → 编译烧录 → 串口 → 资源。"""
from __future__ import annotations

import os
import queue
import re
import sys
import threading
import traceback
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from app import __version__
from app.core import detect, profile, runner, writers
from app.core import maintenance, undo
from app.ui import theme
from app.ui.about import AboutDialog
from app.ui.flatcheck import FlatCheck
from app.ui.flatradio import FlatRadio
from app.ui.iconbutton import IconButton
from app.ui.navbar import NavBar
from app.ui.format import short_path, tool_version
from app.ui.roundbutton import RoundButton
from app.ui.roundcard import RoundCard, draw_round_rect, scale_factor
from app.ui.guidedialog import GuideDialog
from app.ui.window import center_on_parent
from app.ui.resources_page import ResourcesPage
from app.ui.sources_page import SourcesPage
from app.ui.serial_page import SerialPanel


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self._cleaned_old_copies = maintenance.cleanup_stale_copies()
        self.title(f"STM32 环境配置助手 v{__version__}")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        # 默认按截图那套比例：约占屏宽 70%、屏高 78%
        w, h = min(1790, sw - 40), min(1220, sh - 80)
        self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 2)}")
        self.minsize(min(1280, sw - 40), min(780, sh - 80))
        self.fonts = theme.apply(self)

        self.log_queue: queue.Queue[tuple[str, str]] = queue.Queue()
        self._ui_tasks: queue.Queue = queue.Queue()
        self.busy = False
        self._last: dict = {}
        self._suppress_device_event = False

        self._init_vars()
        self._build()
        self._bind_shortcuts()
        self._set_window_icon()
        self.report_callback_exception = self._report_callback_exception
        self.after(80, self._drain_log)
        self._restore_profile()
        self._refresh_guide()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        if self._cleaned_old_copies:
            self.after(200, lambda: self._log(
                "ok", "已自动清理旧版副本：" + "、".join(self._cleaned_old_copies)))
        self._log("info", "欢迎使用。先选择 STM32 工程根目录（含 CMakeLists.txt 与 .ioc 的目录）。")
        self._log("info", "第一次用可以直接跟着「从零开始」的六步走，点格子会跳到对应页签。")

    # ------------------------------------------------------------ 变量

    def _bind_shortcuts(self) -> None:
        """常用动作给键盘入口，省得每次都去点按钮。"""
        self.bind_all("<Control-o>", lambda _e: self.on_browse_project())
        self.bind_all("<Control-O>", lambda _e: self.on_browse_project())
        self.bind_all("<F5>", lambda _e: self.on_build_flash())
        self.bind_all("<F1>", lambda _e: self.open_guide())
        self.bind_all("<Control-l>", lambda _e: self._clear_log())
        self.bind_all("<Control-L>", lambda _e: self._clear_log())

    def _set_window_icon(self) -> None:
        bases: list[Path] = []
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            bases.append(Path(meipass))
        bases.append(Path(__file__).resolve().parent.parent.parent)
        for base in bases:
            ico = base / "assets" / "app.ico"
            try:
                if ico.is_file():
                    self.iconbitmap(str(ico))
                    return
            except Exception:
                continue

    def _report_callback_exception(self, exc, val, tb) -> None:
        """--noconsole 下 Tk 回调异常原本会写进不存在的 stderr，等于静默失败。"""
        text = "".join(traceback.format_exception(exc, val, tb))
        self._log("err", f"界面异常：{val}")
        self._log("info", text)
        path = maintenance.append_crash(text)
        if path:
            self._log("info", f"已写入崩溃日志：{path}")

    def _init_vars(self) -> None:
        self.project_var = tk.StringVar()
        self.openocd_var = tk.StringVar()
        self.device_var = tk.StringVar(value="DAPLink / CMSIS-DAP")
        self.interface_var = tk.StringVar(value="interface/cmsis-dap.cfg")
        self.transport_var = tk.StringVar(value="swd")
        self.speed_var = tk.StringVar(value="2000")
        self.family_var = tk.StringVar(value="f1")
        self.target_var = tk.StringVar(value="target/stm32f1x.cfg")
        self.elf_var = tk.StringVar()
        self.build_mode_var = tk.StringVar(value="keep")
        self.clang_var = tk.StringVar(value="full")
        self.format_save_var = tk.BooleanVar(value=False)
        self.cpp_mode_var = tk.StringVar(value="c")
        self.cpp_std_var = tk.StringVar(value="C++17")
        self.backup_var = tk.BooleanVar(value=True)
        self.fix_name_var = tk.BooleanVar(value=True)
        self.rebuild_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value="就绪")
        self.proj_status_var = tk.StringVar(value="尚未选择工程")
        self.project_var.trace_add("write", self._on_project_text_changed)

    # ------------------------------------------------------------ 布局

    def _build(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        self._build_header()
        self._build_body()
        self._build_log()
        self._build_footer()

        self.bind("<Configure>", self._on_window_configure)
        self.cpp_mode_var.trace_add("write", lambda *_: self._sync_cpp_std())

    def _on_window_configure(self, event) -> None:
        """窗口拉矮时把日志压到 2 行，别让展开的日志吃掉主区。"""
        if event.widget is not self or not getattr(self, "_log_expanded", False):
            return
        rows = 2 if event.height < 900 else 5
        if int(self.log_text.cget("height")) != rows:
            self.log_text.configure(height=rows)

    def _draw_brand_tile(self, cv: tk.Canvas, size: int, k: float) -> None:
        """左上角品牌小方块：蓝色圆角底 + 白色芯片线稿（纯装饰，不含功能）。"""
        draw_round_rect(cv, 0, 0, size, size, size * 0.26, theme.ACCENT, theme.ACCENT, 1)
        w = max(1, int(round(1.5 * k)))
        c = "#ffffff"
        cx = cy = size / 2.0
        half = size * 0.17
        cv.create_rectangle(cx - half, cy - half * 0.82, cx + half, cy + half * 0.82,
                            outline=c, width=w)
        inner = half * 0.42
        cv.create_rectangle(cx - inner, cy - inner, cx + inner, cy + inner,
                            outline=c, width=w)
        pin = size * 0.08
        for off in (-half * 0.55, half * 0.55):
            cv.create_line(cx + off, cy - half * 0.82, cx + off, cy - half * 0.82 - pin,
                           fill=c, width=w, capstyle="round")
            cv.create_line(cx + off, cy + half * 0.82, cx + off, cy + half * 0.82 + pin,
                           fill=c, width=w, capstyle="round")
            cv.create_line(cx - half, cy + off * 0.8, cx - half - pin, cy + off * 0.8,
                           fill=c, width=w, capstyle="round")
            cv.create_line(cx + half, cy + off * 0.8, cx + half + pin, cy + off * 0.8,
                           fill=c, width=w, capstyle="round")

    def _build_header(self) -> None:
        """顶栏：白底 + 细分割线；品牌块 / 标题 / 版本 / 副标题，第二行工程目录。"""
        f = self.fonts["family"]
        k = scale_factor(self)
        head = tk.Frame(self, bg=theme.TOP_BAR)
        head.grid(row=0, column=0, sticky="ew")
        head.columnconfigure(0, weight=1)

        inner = tk.Frame(head, bg=theme.TOP_BAR)
        inner.grid(row=0, column=0, sticky="ew", padx=20, pady=(11, 9))

        top = tk.Frame(inner, bg=theme.TOP_BAR)
        top.pack(fill="x")
        self.guide_var = tk.StringVar(value="从零开始")
        self.btn_guide = RoundButton(top, textvariable=self.guide_var,
                                     style="Secondary.TButton", command=self.open_guide)
        self.btn_guide.pack(side="right")

        tile_px = max(22, int(round(26 * k)))
        tile = tk.Canvas(top, width=tile_px, height=tile_px, bg=theme.TOP_BAR,
                         highlightthickness=0, bd=0)
        tile.pack(side="left", padx=(0, 10))
        self._draw_brand_tile(tile, tile_px, k)

        tk.Label(top, text="STM32 环境配置助手", bg=theme.TOP_BAR, fg=theme.TEXT,
                 font=self.fonts["h1"]).pack(side="left")
        self.version_badge = tk.Label(top, text=f"v{__version__}", bg=theme.ACCENT_SOFT,
                                     fg=theme.ACCENT, font=self.fonts["tiny"],
                                     padx=7, pady=2, cursor="hand2")
        self.version_badge.pack(side="left", padx=(9, 0))
        self.version_badge.bind("<Button-1>", lambda _e: self.on_about())
        tk.Label(top, text="路径检测 · 缓存修复 · 源文件收录 · 一键编译烧录", bg=theme.TOP_BAR,
                 fg=theme.MUTED, font=self.fonts["small"]).pack(side="left", padx=(12, 0))

        row = tk.Frame(inner, bg=theme.TOP_BAR)
        row.pack(fill="x", pady=(10, 0))
        tk.Label(row, text="工程目录", bg=theme.TOP_BAR, fg=theme.MUTED,
                 font=self.fonts["small"]).pack(side="left", padx=(0, 10))
        entry = ttk.Entry(row, textvariable=self.project_var)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda _e: self.on_detect())
        RoundButton(row, text="浏览…", style="Secondary.TButton",
                   command=self.on_browse_project).pack(side="left", padx=(8, 0))
        RoundButton(row, text="检测工程", style="Secondary.TButton",
                   command=self.on_detect).pack(side="left", padx=(6, 0))

        self.proj_status = tk.Label(inner, textvariable=self.proj_status_var, bg=theme.TOP_BAR,
                                    fg=theme.MUTED, font=self.fonts["small"], anchor="w")
        self.proj_status.pack(fill="x", pady=(7, 0))

        tk.Frame(head, bg=theme.BORDER, height=1).grid(row=1, column=0, sticky="ew")

    def _build_body(self) -> None:
        """左导航 + 主区：导航固定宽度，内容区吃掉其余空间。"""
        body = tk.Frame(self, bg=theme.BG)
        body.grid(row=1, column=0, sticky="nsew", padx=16, pady=(12, 0))
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, minsize=int(round(160 * scale_factor(self))))
        body.columnconfigure(2, weight=1)

        self.nav = NavBar(body, self.fonts["family"], self._select_tab)
        self.nav.grid(row=0, column=0, sticky="nsew")
        tk.Frame(body, bg=theme.BORDER, width=1).grid(row=0, column=1, sticky="ns")
        self._build_notebook(body)

    def _select_tab(self, index: int) -> None:
        self.nb.select(index)

    def _on_tab_changed(self, _event=None) -> None:
        nav = getattr(self, "nav", None)
        if nav is not None:
            try:
                nav.set_active(self.nb.index("current"))
            except tk.TclError:
                pass
        page = getattr(self, "page_sources", None)
        if page is not None:
            try:
                if self.nb.index("current") == self.nb.index(page):
                    page.on_show()
            except tk.TclError:
                pass
        self._refresh_guide()

    def _build_notebook(self, parent: tk.Misc) -> None:
        self.nb = ttk.Notebook(parent, style="Nav.TNotebook")
        self.nb.grid(row=0, column=2, sticky="nsew", padx=(16, 0))

        self.page_env = ScrollPage(self.nb)
        self.page_sources = SourcesPage(self.nb, self.fonts, self._log, self._project)
        self.page_run = ScrollPage(self.nb)
        self.page_serial = SerialPanel(self.nb, self.fonts, self._log)
        self.page_res = ResourcesPage(self.nb, self.fonts, self._log)
        self.nb.add(self.page_env, text="环境检测")
        self.nb.add(self.page_sources, text="源文件收录")
        self.nb.add(self.page_run, text="编译烧录")
        self.nb.add(self.page_serial, text="串口助手")
        self.nb.add(self.page_res, text="资源下载")

        self._build_env_page(self.page_env.inner)
        self._build_run_page(self.page_run.inner)
        self.nb.bind("<<NotebookTabChanged>>", self._on_tab_changed)

    # ------------------------------------------------------------ 卡片

    def _card(self, parent: tk.Frame, title: str, subtitle: str = "",
              grid: tuple[int, int] | None = None, fill: bool = False,
              bottom_pad: bool = True) -> tk.Frame:
        f = self.fonts["family"]
        card = RoundCard(parent, radius=12)
        if grid is None:
            if fill:
                # 栏内最后一张：吃掉多余高度，让左右两栏底边齐平
                card.pack(fill="both", expand=True)
            else:
                card.pack(fill="x", pady=(0, 8))
        else:
            row, col = grid
            # 最后一行的卡片不留底部间距，底边才能和页面底边（以及别的页）齐
            card.grid(row=row, column=col, sticky="nsew",
                      padx=(0, 8) if col == 0 else (8, 0),
                      pady=(0, 8) if bottom_pad else 0)
        inner = tk.Frame(card.inner, bg=theme.CARD)
        inner.pack(fill="both", expand=True, padx=16, pady=8)

        head = tk.Frame(inner, bg=theme.CARD)
        head.pack(fill="x")
        tk.Label(head, text=title, bg=theme.CARD, fg=theme.TEXT,
                 font=(f, 10, "bold")).pack(side="left")
        if subtitle:
            tk.Label(head, text=subtitle, bg=theme.CARD, fg=theme.MUTED,
                     font=(f, 9)).pack(side="left", padx=(10, 0))

        body = tk.Frame(inner, bg=theme.CARD)
        body.pack(fill="x", pady=(10, 0))
        return body

    def _check(self, parent: tk.Misc, text: str, var: tk.Variable,
               wraplength: int | None = None) -> FlatCheck:
        return FlatCheck(parent, text, var, font=self.fonts["body"],
                         wraplength=wraplength)

    # ------------------------------------------------------------ 页 1

    def _build_env_page(self, page: tk.Frame) -> None:
        f = self.fonts["family"]
        pad = tk.Frame(page, bg=theme.BG)
        # 八张卡 + 页内按钮条刚好一屏，上下留白收紧一点，不然会冒 8px 滚动条
        pad.pack(fill="both", expand=True, padx=18, pady=8)

        cols = tk.Frame(pad, bg=theme.BG)
        cols.pack(fill="both", expand=True)
        cols.columnconfigure(0, weight=1, uniform="envcol")
        cols.columnconfigure(1, weight=1, uniform="envcol")
        for row in range(4):
            cols.rowconfigure(row, weight=1)

        # ---- 上排：检测四卡（OpenOCD / 目标芯片 | 烧录器 / 工具链）
        # ---- 下排：写入选项四卡（构建目录 / 代码格式化 | 编译模式 / 高级修复）
        body = self._card(cols, "OpenOCD", "自动搜索环境变量 / PATH / 各盘符常见目录",
                          grid=(0, 0))
        g = tk.Frame(body, bg=theme.CARD)
        g.pack(fill="x")
        RoundButton(g, text="自动检测", style="Secondary.TButton", width=6,
                   command=self.on_detect).pack(side="right")
        RoundButton(g, text="选择…", style="Secondary.TButton", width=6,
                   command=self.on_browse_openocd).pack(side="right", padx=(8, 0))
        ttk.Entry(g, textvariable=self.openocd_var, width=16).pack(
            side="left", fill="x", expand=True, padx=(0, 8))
        self.openocd_status = tk.Label(body, text="未检测", bg=theme.CARD, fg=theme.MUTED,
                                       font=self.fonts["small"], anchor="w", justify="left",
                                       wraplength=480)
        self.openocd_status.pack(fill="x", pady=(10, 0))

        body = self._card(cols, "目标芯片", "由 startup_stm32*.s / CMakeLists / .ioc 推断",
                          grid=(1, 0))
        g = tk.Frame(body, bg=theme.CARD)
        g.pack(fill="x")
        g.columnconfigure(1, weight=1)
        tk.Label(g, text="芯片型号 / 系列", bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"]).grid(row=0, column=0, sticky="w", pady=(0, 3))
        tk.Label(g, text="target 配置", bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"]).grid(row=0, column=1, sticky="w",
                                                padx=(10, 0), pady=(0, 3))
        ttk.Combobox(g, textvariable=self.family_var, values=detect.SERIES_FULL,
                     width=14).grid(row=1, column=0, sticky="ew")
        self.family_var.trace_add("write", lambda *_: self._sync_target())
        ttk.Entry(g, textvariable=self.target_var, width=12).grid(
            row=1, column=1, sticky="ew", padx=(10, 0))
        RoundButton(g, text="校正", style="Secondary.TButton", width=5,
                   command=self._correct_target).grid(row=1, column=2, sticky="e", padx=(10, 0))

        # ---- 右栏：烧录器 + 工具链
        body = self._card(cols, "烧录器", "选择调试器自动填入 interface", grid=(0, 1))
        g = tk.Frame(body, bg=theme.CARD)
        g.pack(fill="x")
        g.columnconfigure(1, weight=1)
        tk.Label(g, text="调试器", bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"]).grid(row=0, column=0, sticky="w", pady=(0, 3))
        tk.Label(g, text="interface 配置", bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"]).grid(row=0, column=1, sticky="w",
                                                padx=(10, 0), pady=(0, 3))
        self.device_box = ttk.Combobox(g, textvariable=self.device_var, state="readonly",
                                       values=[n for n, _, _ in detect.DEVICE_INTERFACES],
                                       width=18)
        self.device_box.grid(row=1, column=0, sticky="ew")
        self.device_box.bind("<<ComboboxSelected>>", self._on_device_change)
        iface_entry = ttk.Entry(g, textvariable=self.interface_var, width=14)
        iface_entry.grid(row=1, column=1, sticky="ew", padx=(10, 0))
        # 手改 interface 后立刻把传输协议纠正过来（stlink.cfg 只能配 hla_swd）
        iface_entry.bind("<FocusOut>", self._sync_transport_from_iface)
        iface_entry.bind("<Return>", self._sync_transport_from_iface)

        g2 = tk.Frame(body, bg=theme.CARD)
        g2.pack(fill="x", pady=(8, 0))
        tk.Label(g2, text="传输协议", bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"]).grid(row=0, column=0, sticky="w", padx=(0, 8))
        ttk.Combobox(g2, textvariable=self.transport_var, state="readonly",
                     values=detect.TRANSPORTS, width=14).grid(row=0, column=1, sticky="w")
        # HLA 驱动只接受离散时钟档位，这种传输下藏掉 kHz 输入，避免写进无效值
        self.speed_box = tk.Frame(g2, bg=theme.CARD)
        self.speed_box.grid(row=0, column=2, sticky="w", padx=(24, 0))
        tk.Label(self.speed_box, text="SWD 时钟 (kHz)", bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"]).pack(side="left", padx=(0, 8))
        ttk.Entry(self.speed_box, textvariable=self.speed_var, width=7).pack(side="left")
        self.hla_hint = tk.Label(g2, text="时钟由 HLA 驱动决定，默认约 1000 kHz",
                                 bg=theme.CARD, fg=theme.MUTED, font=self.fonts["small"],
                                 anchor="w", justify="left", wraplength=420)
        self._sync_speed_state()
        self.transport_var.trace_add("write", lambda *_: self._sync_speed_state())

        body = self._card(cols, "工具链", "未找到时沿用原有配置", grid=(1, 1))
        self.tool_labels: dict[str, tk.Label] = {}
        for name in ("CMake", "Ninja", "GNU 工具链"):
            line = tk.Frame(body, bg=theme.CARD)
            line.pack(fill="x", pady=3)
            tk.Label(line, text=name, bg=theme.CARD, fg=theme.MUTED, width=10,
                     anchor="w", font=self.fonts["small"]).pack(side="left")
            lbl = tk.Label(line, text="检测中…", bg=theme.CARD, fg=theme.TEXT,
                           font=self.fonts["small"], anchor="w", justify="left",
                           wraplength=460)
            lbl.pack(side="left", fill="x", expand=True)
            self.tool_labels[name] = lbl

        # ---- 下排：写入选项四卡（和执行配置同页）
        self._build_write_cards(cols)

        # ---- 页内底部：执行配置那一排按钮，不随页面滚动
        self._build_config_actions(self.page_env.footer)

    def _build_config_actions(self, parent: tk.Misc) -> None:
        """预览变更 / 执行配置 / 撤销 / 移除：只在环境检测页底部出现。"""
        bar = tk.Frame(parent, bg=theme.BG)
        bar.pack(fill="x", padx=18, pady=(8, 10))
        tk.Frame(bar, bg=theme.BORDER, height=1).pack(fill="x", pady=(0, 10))
        row = tk.Frame(bar, bg=theme.BG)
        row.pack(fill="x")
        self.btn_preview = RoundButton(row, text="预览变更", style="Secondary.TButton",
                                       command=self.on_preview)
        self.btn_preview.pack(side="left")
        self.btn_apply = RoundButton(row, text="执行配置", style="Primary.TButton",
                                     command=self.on_apply)
        self.btn_apply.pack(side="left", padx=(10, 0))
        self.btn_undo = RoundButton(row, text="撤销配置", style="Secondary.TButton",
                                    command=self.on_undo)
        self.btn_undo.pack(side="left", padx=(24, 0))
        self.btn_remove = RoundButton(row, text="移除配置", style="Danger.TButton",
                                      command=self.on_remove)
        self.btn_remove.pack(side="left", padx=(10, 0))

    def _build_write_cards(self, cols: tk.Frame) -> None:
        """写入选项四卡，接在环境检测页下排（第 2、3 行），和检测卡同一栅格。"""
        body = self._card(cols, "构建目录 build/", "缓存过期会烧到旧程序", grid=(2, 0))
        for value, text, tip in (
            ("keep", "保留 build", "缓存不一致才重建"),
            ("backup_delete", "备份产物后删除", "ELF/HEX/BIN 留在备份目录"),
            ("delete", "直接删除", "不可恢复"),
        ):
            row = tk.Frame(body, bg=theme.CARD)
            row.pack(fill="x", pady=1)
            FlatRadio(row, text, self.build_mode_var, value, font=self.fonts["body"],
                      width=14).pack(side="left")
            tk.Label(row, text=tip, bg=theme.CARD, fg=theme.MUTED,
                     font=self.fonts["small"]).pack(side="left", padx=(4, 0))
        self.build_warn = tk.Label(body, text="", bg=theme.CARD, fg=theme.RED,
                                   font=self.fonts["small"], anchor="w", justify="left",
                                   wraplength=500)
        self.build_warn.pack(fill="x", pady=(4, 0))
        self.build_mode_var.trace_add("write", lambda *_: self._sync_build_warning())
        self._sync_build_warning()

        body = self._card(cols, "代码格式化 .clang-format", "已有且不写入时保持原样",
                          grid=(3, 0), bottom_pad=False)
        for value, text in (
            ("skip", "不写入，保留现有文件"),
            ("full", "Allman 完整规则（8 项）"),
            ("short", "Allman 精简（前 3 行）"),
        ):
            FlatRadio(body, text, self.clang_var, value,
                      font=self.fonts["body"]).pack(anchor="w", pady=1)
        self._check(body, "保存时自动格式化（editor.formatOnSave）",
                    self.format_save_var).pack(anchor="w", pady=(6, 0))

        body = self._card(cols, "编译模式", "可反复切换，托管块只有一份", grid=(2, 1))
        for value, text, tip in (
            ("c", "纯 C 环境", "所有 C 文件按 C 编译"),
            ("cpp_bare", "裸机 C++", "main.c 强制按 C++ 编译"),
            ("cpp_app", "应用层 C++", "仅设标准，main.c 仍是 C"),
        ):
            row = tk.Frame(body, bg=theme.CARD)
            row.pack(fill="x", pady=1)
            FlatRadio(row, text, self.cpp_mode_var, value, font=self.fonts["body"],
                      width=14).pack(side="left")
            tk.Label(row, text=tip, bg=theme.CARD, fg=theme.MUTED,
                     font=self.fonts["small"]).pack(side="left", padx=(4, 0))
        std_row = tk.Frame(body, bg=theme.CARD)
        std_row.pack(fill="x", pady=(4, 0))
        tk.Label(std_row, text="C++ 标准", bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"]).pack(side="left", padx=(0, 8))
        self.std_box = ttk.Combobox(std_row, textvariable=self.cpp_std_var, state="disabled",
                                    values=writers.CXX_STANDARDS, width=8)
        self.std_box.pack(side="left")

        body = self._card(cols, "高级修复与写入", grid=(3, 1), bottom_pad=False)
        self._check(body, "修正 CMAKE_PROJECT_NAME 与目录名不一致",
                    self.fix_name_var).pack(anchor="w", pady=1)
        self._check(body, "修改前备份原文件到 .stm32-env-backups/",
                    self.backup_var).pack(anchor="w", pady=1)
        g = tk.Frame(body, bg=theme.CARD)
        g.pack(fill="x", pady=(6, 0))
        tk.Label(g, text="ELF 文件名", bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"]).pack(side="left", padx=(0, 8))
        ttk.Entry(g, textvariable=self.elf_var, width=26).pack(side="left", fill="x", expand=True)

    # ------------------------------------------------------------ 页 3

    def _build_run_page(self, page: tk.Frame) -> None:
        f = self.fonts["family"]
        pad = tk.Frame(page, bg=theme.BG)
        pad.pack(fill="both", expand=True, padx=18, pady=12)

        cols = tk.Frame(pad, bg=theme.BG)
        cols.pack(fill="both", expand=True)
        cols.columnconfigure(0, weight=1, uniform="rcol")
        cols.columnconfigure(1, weight=1, uniform="rcol")
        cols.rowconfigure(0, weight=1)   # 两栏撑满页高，栏内最后一张卡片补齐到底边
        left = tk.Frame(cols, bg=theme.BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        right = tk.Frame(cols, bg=theme.BG)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        body = self._card(left, "执行", "日志实时输出到下方窗口，不会弹出控制台")
        row = tk.Frame(body, bg=theme.CARD)
        row.pack(fill="x")
        for col in range(3):
            row.columnconfigure(col, weight=1, uniform="runbtn")
        row.columnconfigure(3, weight=0)
        self.btn_build = RoundButton(row, text="仅编译", style="Secondary.TButton",
                                    command=lambda: self.on_build(False))
        self.btn_build.grid(row=0, column=0, sticky="ew")
        self.btn_flash = RoundButton(row, text="仅烧录", style="Secondary.TButton",
                                    command=lambda: self.on_build(True))
        self.btn_flash.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        self.btn_both = RoundButton(row, text="编译 + 烧录", style="Primary.TButton",
                                   command=self.on_build_flash)
        self.btn_both.grid(row=0, column=2, sticky="ew", padx=(8, 0))
        self.btn_stop = RoundButton(row, text="停止", style="Danger.TButton",
                                   command=self.on_stop, state="disabled")
        self.btn_stop.grid(row=0, column=3, sticky="ew", padx=(8, 0))
        self.btn_stop.grid_remove()  # 只有可取消的任务出现
        self._check(body, "强制重新生成 CMake 缓存（改过编译模式后勾选）",
                    self.rebuild_var).pack(anchor="w", pady=(8, 0))

        body = self._card(left, "工程", fill=True)
        row = tk.Frame(body, bg=theme.CARD)
        row.pack(fill="x")
        RoundButton(row, text="打开工程目录", style="Secondary.TButton", width=13,
                   command=self.on_open_folder).pack(side="left")
        RoundButton(row, text="打开 VS Code", style="Secondary.TButton", width=13,
                   command=self.on_open_vscode).pack(side="left", padx=(8, 0))
        tk.Label(body, text="改过配置后需在 VS Code 执行 Developer: Reload Window。",
                 bg=theme.CARD, fg=theme.MUTED, font=self.fonts["small"],
                 wraplength=520, anchor="w", justify="left").pack(fill="x", pady=(8, 0))
        # 卡片会拉伸到页底，底部补几条常用提示，别让下半截空着
        tip = tk.Frame(body, bg=theme.CARD)
        tip.pack(side="bottom", fill="x", pady=(10, 0))
        tk.Frame(tip, bg=theme.BORDER, height=1).pack(fill="x", pady=(0, 8))
        for text in ("快捷键 F5 编译 + 烧录 · Ctrl+O 换工程 · Ctrl+L 清空日志",
                     "烧录没反应：先查 BOOT0 是否接地、SWD 四根线、板子是否上电"):
            tk.Label(tip, text=text, bg=theme.CARD, fg=theme.MUTED,
                     font=self.fonts["small"], anchor="w", justify="left",
                     wraplength=520).pack(fill="x", pady=1)

        body = self._card(right, "当前配置摘要", "检测或写入后自动刷新", fill=True)
        bar = tk.Frame(body, bg=theme.CARD)
        bar.pack(fill="x")
        RoundButton(bar, text="复制", style="Mini.TButton", width=4,
                   command=self._copy_summary).pack(side="right")
        tk.Label(bar, text="共 8 项", bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"]).pack(side="left")

        grid = tk.Frame(body, bg=theme.CARD)
        grid.pack(fill="x", pady=(6, 0))
        grid.columnconfigure(1, weight=1)
        self.summary_values: dict[str, tk.Label] = {}
        for idx, key in enumerate(("工程", "芯片", "固件", "目标", "烧录", "接口",
                                   "OpenOCD", "工具")):
            tk.Label(grid, text=key, bg=theme.CARD, fg=theme.MUTED, width=9,
                     anchor="w", font=self.fonts["small"]).grid(
                row=idx, column=0, sticky="w", pady=1)
            value = tk.Label(grid, text="—", bg=theme.CARD, fg=theme.TEXT,
                             anchor="w", justify="left", wraplength=390,
                             font=(self.fonts["mono"], 9))
            value.grid(row=idx, column=1, sticky="w", padx=(4, 0), pady=1)
            self.summary_values[key] = value
        tk.Label(body, text="到「环境检测」页点「预览变更」→「执行配置」，写入内容就是这里显示的。",
                 bg=theme.CARD, fg=theme.MUTED, font=self.fonts["small"], anchor="w",
                 justify="left", wraplength=520).pack(side="bottom", fill="x")
        tk.Frame(body, bg=theme.BORDER, height=1).pack(side="bottom", fill="x", pady=(12, 8))
        self._refresh_summary()

    def _copy_summary(self) -> None:
        if not hasattr(self, "summary_values"):
            return
        text = "\n".join(f"{k}: {v.cget('text')}" for k, v in self.summary_values.items())
        self.clipboard_clear()
        self.clipboard_append(text)
        self.status_var.set("配置摘要已复制")

    def _refresh_summary(self) -> None:
        project = self._project()
        if not project or not hasattr(self, "summary_values"):
            return
        elf = self.elf_var.get().strip() or "—"
        chip = self.family_var.get().strip() or "—"
        fam = detect.family_from_text(chip)
        if fam != "unknown" and chip.upper() != detect.family_label(fam).upper():
            chip = f"{chip}（{detect.family_label(fam)}）"

        target = Path(self.target_var.get().strip() or "—").stem or "—"
        iface = Path(self.interface_var.get().strip() or "—").stem or "—"
        ocd_exe = self._openocd_exe() or ""
        ocd_root = short_path(str(Path(ocd_exe).parent.parent), 46) if ocd_exe else "未设置"
        cmake_ver = tool_version(self._last.get("cmake") or "")
        gcc_ver = tool_version(self._last.get("gcc") or "")

        transport = self.transport_var.get() or "swd"
        speed = ("（HLA 默认时钟）" if detect.is_hla(transport)
                 else f"@ {self.speed_var.get()} kHz")
        values = {
            "工程": project.name,
            "芯片": chip,
            "固件": elf,
            "目标": target,
            "烧录": f"{self.device_var.get()} · {transport} {speed}".strip(),
            "接口": iface,
            "OpenOCD": ocd_root,
            "工具": f"CMake {cmake_ver} · GCC {gcc_ver}",
        }
        for key, text in values.items():
            self.summary_values[key].configure(text=text)

    # ------------------------------------------------------------ 日志

    def _build_log(self) -> None:
        f = self.fonts["family"]
        card = RoundCard(self, radius=12)
        card.grid(row=2, column=0, sticky="ew", padx=16, pady=(8, 0))
        self._log_card = card
        wrap = tk.Frame(card.inner, bg=theme.CARD)
        wrap.pack(fill="both", expand=True, padx=12, pady=(8, 10))
        wrap.columnconfigure(0, weight=1)

        head = tk.Frame(wrap, bg=theme.CARD)
        head.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        head.columnconfigure(0, weight=1)
        self._log_head = head

        # 左：加粗标题 + 灰字摘要（收纳时显示最近一条日志）
        left = tk.Frame(head, bg=theme.CARD)
        left.grid(row=0, column=0, sticky="w")
        self.log_title_var = tk.StringVar(value="提示与日志")
        self.log_note_var = tk.StringVar(value="")
        self._log_note_raw = ""
        self._log_title_lbl = tk.Label(left, textvariable=self.log_title_var, bg=theme.CARD,
                                       fg=theme.TEXT, font=(f, 10, "bold"))
        self._log_title_lbl.pack(side="left")
        self._log_note_lbl = tk.Label(left, textvariable=self.log_note_var, bg=theme.CARD,
                                      fg=theme.MUTED, font=self.fonts["small"])
        self._log_note_lbl.pack(side="left", padx=(8, 0))
        self._log_note_font = tkfont.Font(root=self, family=f, size=9)

        # 右：动作按钮等宽 + 收纳开关贴最右
        acts = tk.Frame(head, bg=theme.CARD)
        acts.grid(row=0, column=1, sticky="e")
        self._log_acts = acts
        RoundButton(acts, text="清空", style="Mini.TButton", width=4,
                   command=self._clear_log).pack(side="left")
        RoundButton(acts, text="复制", style="Mini.TButton", width=4,
                   command=self._copy_log).pack(side="left", padx=(8, 0))
        self.btn_log_toggle = IconButton(acts, command=self._toggle_log)
        self.btn_log_toggle.pack(side="left", padx=(8, 0))
        head.bind("<Configure>", self._fit_log_note)

        text_wrap = tk.Frame(wrap, bg=theme.CARD)
        text_wrap.grid(row=1, column=0, sticky="nsew")
        text_wrap.columnconfigure(0, weight=1)
        self.log_text_wrap = text_wrap
        self._log_expanded = False
        text_wrap.grid_remove()  # 默认收纳，只留标题栏

        self.log_text = tk.Text(
            text_wrap, height=5, wrap="word", bg=theme.CARD_SOFT, fg=theme.TEXT,
            font=self.fonts["log"], relief="flat", padx=10, pady=8,
            insertbackground=theme.TEXT, state="disabled", spacing1=1, spacing3=1,
        )
        self.log_text.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(text_wrap, orient="vertical", command=self.log_text.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=sb.set)

        self.log_text.tag_configure("info", foreground=theme.MUTED)
        self.log_text.tag_configure("ok", foreground=theme.GREEN)
        self.log_text.tag_configure("warn", foreground=theme.AMBER)
        self.log_text.tag_configure("err", foreground=theme.RED)
        self.log_text.tag_configure("step", foreground=theme.ACCENT, font=(f, 9, "bold"))
        self.log_text.tag_configure("hint", foreground="#1d4ed8", font=(f, 9, "bold"))
        self.log_text.tag_configure("cmd", foreground="#7c3aed")
        self.log_text.tag_configure("out", foreground=theme.TEXT)

    # ------------------------------------------------------------ 底栏

    def _build_footer(self) -> None:
        """底部状态条：细线分隔 + 白底；只留状态与进度，执行配置按钮在环境检测页内。"""
        wrap = tk.Frame(self, bg=theme.TOP_BAR)
        wrap.grid(row=3, column=0, sticky="ew")
        tk.Frame(wrap, bg=theme.BORDER, height=1).pack(fill="x")
        foot = tk.Frame(wrap, bg=theme.TOP_BAR)
        foot.pack(fill="x", padx=20, pady=(7, 7))
        foot.columnconfigure(0, weight=1)

        right = tk.Frame(foot, bg=theme.TOP_BAR)
        right.grid(row=0, column=0, sticky="e")
        tk.Label(right, textvariable=self.status_var, bg=theme.TOP_BAR, fg=theme.MUTED,
                 font=self.fonts["small"]).pack(side="left", padx=(0, 10))
        self.progress = ttk.Progressbar(right, mode="indeterminate", length=140,
                                        value=0)
        self._progress_packed = False
        try:
            self.after_idle(self._sync_revert_buttons)
        except Exception:
            pass

    # ------------------------------------------------------------ 日志写入

    def _log(self, level: str, text: str) -> None:
        self.log_queue.put((level, text))

    def _drain_log(self) -> None:
        self._drain_ui_tasks()
        try:
            while True:
                level, text = self.log_queue.get_nowait()
                self._append_log(level, text)
        except queue.Empty:
            pass
        self.after(80, self._drain_log)

    def _post(self, func) -> None:
        """worker 线程统一把回调塞进队列，由主线程执行。"""
        self._ui_tasks.put(func)

    def _drain_ui_tasks(self) -> None:
        while True:
            try:
                task = self._ui_tasks.get_nowait()
            except queue.Empty:
                return
            try:
                task()
            except Exception:
                self._log("err", traceback.format_exc())

    def _append_log(self, level: str, text: str) -> None:
        prefix = {
            "ok": "✔ ", "err": "✘ ", "warn": "! ", "step": "▶ ",
            "cmd": "> ", "info": "· ", "out": "  ", "hint": "★ ",
        }.get(level, "  ")
        self.log_text.configure(state="normal")
        self.log_text.insert("end", prefix + text + "\n", level)
        lines = int(self.log_text.index("end-1c").split(".")[0])
        if lines > 1500:
            self.log_text.delete("1.0", f"{lines - 1200}.0")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")
        self._last_log_level = level
        if not self._log_expanded:
            self._sync_log_title()

    def _toggle_log(self) -> None:
        self._log_expanded = not self._log_expanded
        if self._log_expanded:
            # 矮窗口少给两行，别把主区挤没；高窗口保持 5 行
            self.log_text.configure(height=2 if self.winfo_height() < 900 else 5)
            self.log_text_wrap.grid()
            self.log_text.see("end")
        else:
            self.log_text_wrap.grid_remove()
        self.btn_log_toggle.set_expanded(self._log_expanded)
        self._sync_log_title()
        self.after_idle(self._log_card.sync)

    def _hint(self, *lines: str) -> None:
        """引导类提示：写进「提示与日志」并自动展开，保证用户第一眼看到。"""
        for line in lines:
            self._log("hint", line)   # 走队列，与检测日志保持先后顺序
        # 矮窗口不自动展开，免得把主区挤到只剩一条
        if not self._log_expanded and self.winfo_height() >= 880:
            self._toggle_log()

    def _sync_log_title(self) -> None:
        """收纳时标题栏显示最近一条日志，不用展开也能看到状态。"""
        if self._log_expanded:
            self._log_note_raw = ""
            self.log_note_var.set("")
            self._log_note_lbl.configure(fg=theme.MUTED)
            return
        try:
            lines = [x for x in self.log_text.get("1.0", "end-1c").splitlines() if x.strip()]
            last = lines[-1] if lines else ""
        except Exception:
            last = ""
        # 去掉日志前缀（· ✔ ✘ ! ▶ ★ > 等），避免和标题前的分隔符叠在一起
        last = last.lstrip("·✔✘!▶★> ").strip()
        if len(last) > 90:
            last = last[:89] + "…"
        level = getattr(self, "_last_log_level", "info")
        self._log_note_lbl.configure(
            fg={"ok": theme.GREEN, "err": theme.RED, "warn": theme.AMBER,
                "hint": theme.ACCENT, "step": theme.ACCENT}.get(level, theme.MUTED))
        # 折叠态用彩色圆点标示最近一条的级别，绿/红一眼可辨
        self._log_note_raw = ("● " + last) if last else ""
        self._fit_log_note()

    def _fit_log_note(self, _event: tk.Event | None = None) -> None:
        """按标题栏剩余宽度截断摘要，保证不压到右侧按钮。"""
        raw = self._log_note_raw
        if not raw:
            self.log_note_var.set("")
            return
        try:
            avail = (self._log_head.winfo_width() - self._log_acts.winfo_width()
                     - self._log_title_lbl.winfo_width() - 28)
        except Exception:
            avail = 400
        if avail < 80:
            avail = 80
        if self._log_note_font.measure(raw) <= avail:
            self.log_note_var.set(raw)
            return
        lo, hi = 0, len(raw)
        while lo < hi:
            mid = (lo + hi) // 2
            if self._log_note_font.measure(raw[:mid] + "…") <= avail:
                lo = mid + 1
            else:
                hi = mid
        self.log_note_var.set(raw[:max(0, lo - 1)] + "…")

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")
        self._last_log_level = "info"
        self._sync_log_title()

    def _copy_log(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(self.log_text.get("1.0", "end-1c"))
        self.status_var.set("日志已复制")

    # ------------------------------------------------------------ 异步

    def _run_async(self, func, done=None, busy_text: str = "处理中…",
                   stoppable: bool = False) -> None:
        if self.busy:
            self._log("warn", "已有任务在执行，请稍候")
            return
        self._set_busy(True, busy_text, stoppable=stoppable)

        def work() -> None:
            err = None
            try:
                func()
            except Exception:
                err = traceback.format_exc()
                self._log("err", err.splitlines()[-1])
                self._log("info", err)
            self._post(lambda: self._finish_async(done, err))

        threading.Thread(target=work, daemon=True).start()

    def _finish_async(self, done, err) -> None:
        self._set_busy(False)
        self._sync_revert_buttons()   # busy 结束会把按钮全置 normal，这里按快照/痕迹重新判定
        if done and not err:
            try:
                done()
            except Exception:
                self._log("err", traceback.format_exc())

    def _set_busy(self, busy: bool, text: str = "", stoppable: bool = False) -> None:
        self.busy = busy
        state = "disabled" if busy else "normal"
        for btn in (self.btn_preview, self.btn_apply, self.btn_build,
                    self.btn_flash, self.btn_both, self.btn_undo, self.btn_remove):
            btn.configure(state=state)
        try:
            self.btn_stop.configure(
                state="normal" if (busy and stoppable) else "disabled")
            if busy and stoppable:
                self.btn_stop.grid()
            else:
                self.btn_stop.grid_remove()
        except AttributeError:
            pass
        if busy:
            self.status_var.set(text)
            if not self._progress_packed:
                self.progress.pack(side="left")
                self._progress_packed = True
            self.progress.start(12)
        else:
            self.progress.stop()
            if self._progress_packed:
                self.progress.pack_forget()
                self._progress_packed = False

    # ------------------------------------------------------------ 交互

    def _on_project_text_changed(self, *_args) -> None:
        """手输/切换工程目录后，上一次的 ELF 名和摘要立即失效。"""
        raw = self.project_var.get().strip().strip('"')
        detected = str(self._last.get("project") or "")
        if detected and raw and raw != detected:
            self.elf_var.set("")
            self.proj_status_var.set("工程目录已更改，请点「检测工程」刷新")
            self.proj_status.configure(fg=theme.AMBER)

    def _on_device_change(self, _event=None) -> None:
        if self._suppress_device_event:
            return
        name = self.device_var.get()
        for label, iface, transport in detect.DEVICE_INTERFACES:
            if label == name and iface:
                self.interface_var.set(iface)
                self.transport_var.set(transport)
                break
        self._sync_speed_state()

    def _sync_transport_from_iface(self, _event=None) -> None:
        """interface 与传输协议必须成对：手改了 interface 就顺手纠正协议。"""
        iface = self.interface_var.get().strip()
        if not iface:
            return
        current = self.transport_var.get()
        fixed = detect.normalize_transport(iface, current)
        if fixed != current:
            self.transport_var.set(fixed)
            self._log("info", f"{Path(iface).name} 只接受 {fixed}，传输协议已自动纠正")
            self._refresh_summary()

    def _sync_speed_state(self, _event=None) -> None:
        """HLA 传输下藏掉时钟输入：驱动只认离散档位，写 kHz 反而会报错。"""
        hla = detect.is_hla(self.transport_var.get())
        try:
            if hla:
                self.speed_box.grid_remove()
                self.hla_hint.grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))
            else:
                self.hla_hint.grid_remove()
                self.speed_box.grid()
        except AttributeError:
            pass

    def _sync_build_warning(self) -> None:
        """删除类选项给出与风险相称的视觉提示，避免和普通单选项混在一起。"""
        label = getattr(self, "build_warn", None)
        if label is None:
            return
        mode = self.build_mode_var.get()
        if mode == "delete":
            label.configure(text="⚠ 执行时会直接删除 build/，不可恢复（仍会二次确认）",
                            fg=theme.RED)
        elif mode == "backup_delete":
            label.configure(text="执行时会先备份 ELF/HEX/BIN，再删除 build/", fg=theme.AMBER)
        else:
            label.configure(text="", fg=theme.MUTED)

    def _sync_cpp_std(self) -> None:
        state = "readonly" if self.cpp_mode_var.get() != "c" else "disabled"
        try:
            self.std_box.configure(state=state)
        except AttributeError:
            pass

    def _sync_target(self) -> None:
        fam = detect.family_from_text(self.family_var.get())
        if fam == "unknown":
            return
        wanted = detect.family_to_target(fam)
        current = self.target_var.get().strip()
        cur_name = Path(current).stem.lower() if current else ""
        if cur_name != wanted:
            self.target_var.set(f"target/{wanted}.cfg")

    def _correct_target(self) -> None:
        scripts = self._scripts_dir()
        if not scripts:
            self._log("warn", "还没有可用的 scripts 目录，无法校正")
            return
        available = detect.list_targets(scripts)
        if not available:
            self._log("warn", f"{scripts} 下没有找到 target/stm32*.cfg")
            return
        fam = detect.family_from_text(self.family_var.get())
        if fam == "unknown":
            fam = "f1"
        stem = detect.match_target(fam, available)
        self.target_var.set(f"target/{stem}.cfg")
        self._log("ok", f"已按 scripts 目录校正为 target/{stem}.cfg（共 {len(available)} 个可选）")

    def on_browse_project(self) -> None:
        folder = filedialog.askdirectory(title="选择 STM32 工程根目录")
        if folder:
            self.project_var.set(folder)
            self.on_detect()

    def on_browse_openocd(self) -> None:
        path = filedialog.askopenfilename(
            title="选择 openocd.exe",
            filetypes=[("OpenOCD", "openocd.exe"), ("可执行文件", "*.exe")],
        )
        if not path:
            return
        root = self._openocd_root_from(path)
        if root:
            self.openocd_var.set(root)
            self._log("ok", f"OpenOCD 根目录：{root}")
            self._refresh_openocd_status(root)
        else:
            messagebox.showerror("路径不正确",
                                 "该文件同级的上一级目录下找不到 share/openocd/scripts。\n"
                                 "请选择完整的 OpenOCD 安装目录。")

    def on_about(self) -> None:
        AboutDialog(self, self.fonts)

    def on_open_folder(self) -> None:
        p = self._project()
        if p and p.is_dir():
            os.startfile(str(p))  # type: ignore[attr-defined]
        else:
            self._log("warn", "请先选择有效的工程目录")

    def on_open_vscode(self) -> None:
        p = self._project()
        if not p or not p.is_dir():
            self._log("warn", "请先选择有效的工程目录")
            return
        try:
            import subprocess
            subprocess.Popen(["code", str(p)], shell=False,
                             creationflags=runner.CREATE_NO_WINDOW)
            self._log("ok", "已尝试用 VS Code 打开工程")
        except Exception as exc:
            self._log("warn", f"未找到 code 命令：{exc}")

    # ------------------------------------------------------------ 检测

    def _project(self) -> Path | None:
        raw = self.project_var.get().strip().strip('"')
        if not raw:
            return None
        p = Path(raw).expanduser()
        return p if p.is_dir() else None

    def _scripts_dir(self) -> str | None:
        root = self.openocd_var.get().strip().strip('"')
        if not root:
            return None
        p = Path(root)
        if p.name.lower() == "openocd.exe":
            p = p.parent.parent
        return detect.resolve_scripts(p)

    def _openocd_exe(self) -> str | None:
        root = self.openocd_var.get().strip().strip('"')
        if not root:
            return None
        p = Path(root)
        if p.name.lower() == "openocd.exe":
            return str(p) if p.is_file() else None
        exe = p / "bin" / "openocd.exe"
        return str(exe) if exe.is_file() else None

    def _openocd_root_from(self, exe_path: str) -> str | None:
        p = Path(exe_path)
        root = p.parent.parent
        return str(root) if detect.resolve_scripts(root) else None

    def on_detect(self) -> None:
        project = self._project()
        if not project:
            messagebox.showwarning("缺少工程目录", "请先选择 STM32 工程根目录。")
            return
        self._run_async(lambda: self._detect_worker(project), done=self._apply_detect,
                        busy_text="正在检测环境…")

    def _detect_worker(self, project: Path | None = None) -> None:
        # 工程路径在主线程取好再传进来：worker 里读 StringVar 会跨线程碰 Tk
        project = project or self._project()
        assert project is not None
        self._log("step", f"检测工程：{project}")

        info = detect.project_info(project)
        family = detect.detect_family(project)
        mcu_name, mcu_fam = detect.detect_mcu(project)
        presets = self._prefill_from_tasks(project)
        openocd = detect.find_openocd([presets.get("root", "")] if presets else None)

        result = {
            "project": project,
            "info": info,
            "family": family,
            "mcu": mcu_name,
            "mcu_family": mcu_fam,
            "elf": detect.detect_elf_name(project),
            "openocd": openocd,
            "presets": presets,
            "cmake": detect.find_cmake() or "",
            "ninja": detect.find_ninja() or "",
            "gcc": detect.find_gcc() or "",
        }
        targets = detect.list_targets((openocd or {}).get("scripts"))
        result["targets"] = targets
        self._last = result

        if info["has_cmake"]:
            self._log("ok", "找到 CMakeLists.txt")
        else:
            self._log("warn", "没有找到 CMakeLists.txt，可能不是 CubeMX CMake 工程")
        if info["has_ioc"]:
            self._log("ok", "找到 .ioc 工程文件")
        if mcu_name:
            self._log("ok", f"芯片型号：{mcu_name}（{detect.family_label(mcu_fam)} 系列）")
        elif family != "unknown":
            self._log("ok", f"芯片系列：{detect.family_label(family)}")
        else:
            self._log("warn", "未能识别芯片系列，按 stm32f1x 处理，请核对")
        if openocd:
            self._log("ok", f"OpenOCD：{openocd['exe']}")
        else:
            self._log("warn", "未自动找到 OpenOCD，请手动指定安装目录")
        self._log("info", f"ELF：{result['elf']}")

    def _apply_detect(self) -> None:
        r = self._last
        project: Path = r["project"]
        info = r["info"]
        fam = r["family"] if r["family"] != "unknown" else "f1"
        mcu_name = r.get("mcu") or ""
        self._mcu = mcu_name

        self.family_var.set(mcu_name or detect.family_label(fam))
        self.target_var.set(f"target/{detect.match_target(fam, r.get('targets', []))}.cfg")
        self.elf_var.set(r["elf"])

        openocd = r["openocd"]
        presets = r.get("presets") or {}
        if openocd:
            self.openocd_var.set(openocd["root"])
            self._refresh_openocd_status(openocd["root"])
            iface = presets.get("interface")
            if iface:
                self._apply_interface(iface, presets.get("transport", ""))
                if presets.get("speed"):
                    self.speed_var.set(presets["speed"])
                self._sync_speed_state()
                self._log("info", "沿用现有 tasks.json 的烧录器配置："
                                  f"{iface} · {self.transport_var.get()}")
        elif presets:
            root = presets.get("root") or ""
            if root:
                self.openocd_var.set(root)
                self._refresh_openocd_status(root)
                self._apply_interface(presets.get("interface", ""),
                                      presets.get("transport", ""))
        else:
            self._refresh_openocd_status("")

        for name, key in (("CMake", "cmake"), ("Ninja", "ninja"), ("GNU 工具链", "gcc")):
            value = r.get(key) or ""
            lbl = self.tool_labels[name]
            if value:
                lbl.configure(text=short_path(value, 38), fg=theme.TEXT)
            else:
                lbl.configure(text="未找到（将沿用原有配置）", fg=theme.AMBER)

        bits = []
        bits.append("CubeMX CMake 工程" if info["has_cmake"] else "未找到 CMakeLists.txt")
        if info["has_ioc"]:
            bits.append("含 .ioc")
        if info["has_presets"]:
            bits.append("含 CMakePresets")
        bits.append(("芯片 " + r.get("mcu")) if r.get("mcu") else detect.family_label(fam))
        self.proj_status_var.set("  ·  ".join(bits))
        self.proj_status.configure(fg=theme.GREEN if info["has_cmake"] else theme.AMBER)
        self._refresh_summary()
        self.status_var.set("检测完成")
        self._hint_for_project(project, info)
        self._refresh_guide()
        self._sync_revert_buttons()

    def _hint_for_project(self, project: Path, info: dict) -> None:
        """工程刚添加（或换了工程）时，在「提示与日志」里给出下一步该点什么。"""
        key = str(project)
        if getattr(self, "_hinted_project", "") == key:
            return
        self._hinted_project = key
        name = project.name
        if info["has_cmake"]:
            self._hint(
                f"工程已添加：{name}",
                "下一步：点「预览变更」看会改哪些文件 → 点「执行配置」写入 VS Code 任务",
                "想马上烧录：切到「编译烧录」页点「仅烧录」（用 build 里现有的固件），或点「编译 + 烧录」",
                "在 VS Code 里：点状态栏的编译/烧录按钮；改过配置后先执行 Developer: Reload Window",
            )
        else:
            self._hint(
                f"已选择目录：{name}",
                "这个目录下没有 CMakeLists.txt，可能不是 CubeMX 生成的 CMake 工程",
                "请选 CubeMX 里 Project Manager → Toolchain 选 CMake 生成的工程根目录",
                "环境检测、串口助手、资源下载仍然可以单独使用",
            )

    def _refresh_openocd_status(self, root: str) -> None:
        exe = self._openocd_exe()
        scripts = self._scripts_dir()
        if exe and scripts:
            self.openocd_status.configure(
                text=f"✔ openocd.exe：{exe}\n✔ scripts：{scripts}", fg=theme.GREEN)
        elif root:
            self.openocd_status.configure(
                text="✘ 该目录下没有 bin/openocd.exe 或 share/openocd/scripts", fg=theme.RED)
        else:
            self.openocd_status.configure(text="未检测到 OpenOCD，可手动指定安装目录", fg=theme.AMBER)

    def _apply_interface(self, iface: str, transport: str = "") -> None:
        iface = iface.strip()
        if not iface:
            return
        name = Path(iface).stem.lower()
        # stlink-v2 / stlink-v2-1 只是 stlink.cfg 的废弃别名，写进 tasks.json 会多一行 WARNING
        if name in ("stlink-v2", "stlink-v2-1"):
            name = "stlink"
        table = {"cmsis-dap": "DAPLink / CMSIS-DAP", "stlink": "ST-Link",
                 "stlink-dap": "ST-Link (dapdirect)", "jlink": "J-Link"}
        label = table.get(name)
        if label:
            self._suppress_device_event = True
            self.device_var.set(label)
            self._suppress_device_event = False
            self.interface_var.set(f"interface/{name}.cfg")
        else:
            self._suppress_device_event = True
            self.device_var.set("自定义")
            self._suppress_device_event = False
            self.interface_var.set(iface if "/" in iface else f"interface/{iface}")
        # tasks.json 里写了就以它为准；和 interface 不成对时按驱动纠正（stlink → hla_swd）
        self.transport_var.set(detect.normalize_transport(iface, transport))
        self._sync_speed_state()

    def _prefill_from_tasks(self, project: Path) -> dict:
        path = project / ".vscode" / "tasks.json"
        if not path.is_file():
            return {}
        try:
            data = writers.parse_jsonc(detect.read_text(path))
        except Exception:
            return {}
        for task in data.get("tasks") or []:
            if not isinstance(task, dict):
                continue
            command = str(task.get("command") or "")
            if "openocd" not in command.lower():
                continue
            args = [str(a) for a in (task.get("args") or [])]
            info: dict = {"exe": command}
            for i, arg in enumerate(args):
                if arg == "-s" and i + 1 < len(args):
                    info["scripts"] = args[i + 1]
                elif arg == "-f" and i + 1 < len(args):
                    nxt = args[i + 1]
                    if "interface" in nxt:
                        info["interface"] = nxt
                    elif "target" in nxt:
                        info["target"] = nxt
                elif arg.startswith("transport select"):
                    info["transport"] = arg.split()[-1]
                elif arg.startswith("adapter speed"):
                    info["speed"] = arg.split()[-1]
            exe = Path(command)
            if exe.is_file():
                root = exe.parent.parent
                if detect.resolve_scripts(root):
                    info["root"] = str(root)
            if info.get("scripts") or info.get("root"):
                return info
        return {}

    # ------------------------------------------------------------ 从零开始

    def _guide_steps(self) -> list[dict]:
        """六步走完整条链路；每一步都绑定一个页签或动作，点哪走哪。"""
        return [
            {"key": "tools", "title": "准备工具链",
             "desc": "缺哪个装哪个（含 OpenOCD）",
             "tag": "资源下载", "tab": 4},
            {"key": "project", "title": "选择工程",
             "desc": "选 CubeMX 生成的工程根目录",
             "tag": "选目录", "action": self.on_browse_project},
            {"key": "detect", "title": "核对检测",
             "desc": "四张卡片都该是 ✔，红字手动指定",
             "tag": "环境检测", "tab": 0},
            {"key": "write", "title": "写入配置",
             "desc": "本页下方选好写入选项 → 预览变更 → 执行配置",
             "tag": "写入配置", "tab": 0},
            {"key": "run", "title": "编译烧录",
             "desc": "点「编译 + 烧录」，结果看下方",
             "tag": "去执行", "tab": 2},
            {"key": "serial", "title": "串口输出",
             "desc": "打开串口看 printf 打印",
             "tag": "串口助手", "tab": 3},
        ]

    def _jump_step(self, step: dict) -> None:
        action = step.get("action")
        if callable(action):
            action()
            return
        tab = step.get("tab")
        if isinstance(tab, int) and 0 <= tab < len(self.nb.tabs()):
            self.nb.select(tab)
            self._refresh_guide()

    def open_guide(self) -> None:
        """右上角「从零开始」：弹窗里按现场状态列出六步。"""
        dialog = getattr(self, "_guide_dialog", None)
        if dialog is not None and dialog.winfo_exists():
            dialog.lift()
            dialog.focus_force()
            return
        self._guide_dialog = GuideDialog(self, self.fonts, self._guide_steps(),
                                         done=self._guide_done(), on_jump=self._jump_step)

    def _guide_done(self) -> set[str]:
        """用工程现场的真实状态判断每一步是否完成，不需要用户手点。"""
        done: set[str] = set()
        last = self._last or {}
        project = self._project()
        if last.get("cmake") and last.get("gcc"):
            done.add("tools")
        if project is not None and (project / "CMakeLists.txt").is_file():
            done.add("project")
        if last.get("openocd"):
            done.add("detect")
        if project is not None and self._has_own_tasks(project):
            done.add("write")
        elf = self.elf_var.get().strip()
        if project is not None and elf and (project / "build" / elf).is_file():
            done.add("run")
        try:
            if self.page_serial.link.is_open:
                done.add("serial")
        except Exception:
            pass
        return done

    @staticmethod
    def _has_own_tasks(project: Path) -> bool:
        path = project / ".vscode" / "tasks.json"
        try:
            return "STM32: CMake Build" in path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return False

    def _refresh_guide(self) -> None:
        """进度随时显示在按钮上：从零开始 4/6。"""
        button = getattr(self, "btn_guide", None)
        if button is None:
            return
        done = self._guide_done()
        total = len(self._guide_steps())
        text = "从零开始"
        if done:
            text += f"  {len(done)}/{total}"
        if self.guide_var.get() != text:
            self.guide_var.set(text)

    # ------------------------------------------------------------ 配置组装

    def _config(self) -> writers.Config:
        project = self._project()
        assert project is not None
        info = detect.project_info(project)

        iface = self.interface_var.get().strip() or "interface/cmsis-dap.cfg"
        if "/" not in iface:
            iface = f"interface/{iface}"
        target = self.target_var.get().strip() or "target/stm32f1x.cfg"
        if "/" not in target:
            target = f"target/{target}"
        if not target.endswith(".cfg"):
            target += ".cfg"

        try:
            speed = int(str(self.speed_var.get()).strip() or "2000")
        except ValueError:
            speed = 2000

        cpp_mode = self.cpp_mode_var.get()
        return writers.Config(
            project=project,
            openocd_exe=self._openocd_exe() or "",
            scripts_dir=self._scripts_dir() or "",
            interface_cfg=iface,
            transport=detect.normalize_transport(iface, self.transport_var.get()),
            adapter_speed=speed,
            target_cfg=target,
            elf_name=self.elf_var.get().strip() or detect.detect_elf_name(project),
            cmake_path=self._last.get("cmake") or detect.find_cmake() or "",
            gcc_bin=self._last.get("gcc") or detect.find_gcc() or "",
            ninja_bin=self._last.get("ninja") or detect.find_ninja() or "",
            device_name=self.device_var.get().replace(" / CMSIS-DAP", "") or "DAPLink",
            build_mode=self.build_mode_var.get(),
            clang_style=self.clang_var.get(),
            format_on_save=self.format_save_var.get(),
            cpp_mode=cpp_mode,
            cpp_std=self.cpp_std_var.get() if cpp_mode != "c" else "",
            backup=self.backup_var.get(),
            fix_name=self.fix_name_var.get(),
            has_presets=info["has_presets"],
        )

    def _validate(self, cfg: writers.Config, need_flash: bool = False) -> bool:
        if not cfg.project.is_dir():
            messagebox.showwarning("工程目录无效", "请先选择有效的工程目录。")
            return False
        if not (cfg.project / "CMakeLists.txt").is_file():
            messagebox.showwarning("缺少 CMakeLists.txt",
                                   "该目录下没有 CMakeLists.txt，无法写入工程配置。")
            return False
        if need_flash:
            if not cfg.openocd_exe:
                messagebox.showwarning("缺少 OpenOCD", "请先在「环境检测」页指定 OpenOCD 安装目录。")
                return False
            if not cfg.scripts_dir:
                messagebox.showwarning("缺少 scripts", "OpenOCD 的 scripts 目录无效。")
                return False
        return True

    # ------------------------------------------------------------ 动作

    def on_preview(self) -> None:
        cfg = self._config()
        if not self._validate(cfg):
            return
        lines = writers.plan_actions(cfg)
        TextDialog(self, "配置预览 — 尚未写入任何文件", "\n".join(lines))

    def on_apply(self) -> None:
        cfg = self._config()
        if not self._validate(cfg):
            return
        if cfg.build_mode != "keep":
            action = "备份产物后删除" if cfg.build_mode == "backup_delete" else "直接删除"
            if not messagebox.askyesno(
                    "确认删除构建目录",
                    f"即将{action}：\n{cfg.project / 'build'}\n\n"
                    "删除后需要重新编译，确定继续？", icon="warning"):
                return

        def work() -> None:
            self._log("step", "开始写入配置")
            ok = writers.apply_config(cfg, self._log)
            self._log("step", "写入完成" if ok else "写入过程中有失败项，见上方日志")

        self._run_async(work, done=self._after_write, busy_text="正在写入配置…")

    def _after_write(self) -> None:
        self.status_var.set("配置完成")
        self._refresh_summary()
        self._refresh_guide()
        self._sync_revert_buttons()
        self._save_profile()
        if self._project():
            project = self._project()
            self._run_async(lambda: self._detect_worker(project),
                            done=self._apply_detect, busy_text="正在复检…")

    # ------------------------------------------------------------ 撤销 / 移除

    def _sync_revert_buttons(self) -> None:
        """有快照才能撤销，工程里还留着本工具的东西才能移除。"""
        project = self._project()
        try:
            self.btn_undo.configure(
                state="normal" if project and undo.latest_backup(project) else "disabled")
            self.btn_remove.configure(
                state="normal" if project and undo.has_generated(project) else "disabled")
        except AttributeError:
            pass

    def on_undo(self) -> None:
        project = self._project()
        if not project:
            messagebox.showinfo("还没有选工程", "先在左上角选一个工程目录。")
            return
        info = undo.backup_info(project)
        if info is None:
            messagebox.showinfo(
                "没有可撤销的备份",
                "这个工程下没有 .stm32-env-backups 快照，撤销不了。\n\n"
                "如果只想清掉本工具写进去的配置，用「移除配置」。")
            return
        backup, count, when = info
        if not messagebox.askyesno(
                "撤销上一次配置",
                f"将用这份快照把工程恢复原样：\n{backup.name}（{when}，{count} 个文件）\n\n"
                "tasks.json / settings.json / CMakeLists.txt / .clang-format 会回到执行配置前的样子，"
                "本次新建的文件会被删除。\n\n"
                "撤销后建议重新点一次「检测工程」。确定继续？", icon="warning"):
            return

        def work() -> None:
            self._log("step", "开始撤销配置")
            changed = undo.restore(project, self._log)
            self._log("step", "撤销完成，工程已回到配置前" if changed else "没有可撤销的改动")

        self._run_async(work, done=lambda: self._after_revert("已撤销配置"),
                        busy_text="正在撤销配置…")

    def on_remove(self) -> None:
        project = self._project()
        if not project:
            messagebox.showinfo("还没有选工程", "先在左上角选一个工程目录。")
            return
        if not undo.has_generated(project):
            messagebox.showinfo("没有可移除的配置",
                                "这个工程里没找到本工具写入的任务、settings 键、托管块或 .clang-format。")
            return
        if not messagebox.askyesno(
                "移除本工具写入的配置",
                "只删掉本工具写进去的东西：\n"
                "· .vscode/tasks.json 里的 STM32: 任务\n"
                "· .vscode/settings.json 里的那几个键\n"
                "· CMakeLists.txt 里的托管块\n"
                "· 模板 .clang-format\n\n"
                "你自己的配置、源码和 build 都不动；备份也保留，之后还能「撤销配置」。\n\n"
                "确定继续？", icon="warning"):
            return

        def work() -> None:
            self._log("step", "开始移除配置")
            changed = undo.remove_generated(project, self._log)
            self._log("step", "移除完成" if changed else "没有找到需要移除的内容")

        self._run_async(work, done=lambda: self._after_revert("已移除配置"),
                        busy_text="正在移除配置…")

    def _after_revert(self, status: str) -> None:
        self.status_var.set(status)
        self._refresh_summary()
        self._refresh_guide()
        self._sync_revert_buttons()
        project = self._project()
        if project:
            def done() -> None:
                self._apply_detect()
                self.status_var.set(status)   # 复检会写「检测完成」，这里盖回撤销/移除的结果
                tail = {
                    "已撤销配置": "撤销完成：已按快照把工程还原到执行配置前",
                    "已移除配置": "移除完成：STM32 任务、settings 键、CMakeLists 托管块"
                                  "与模板 .clang-format 已清掉",
                }.get(status)
                if tail:
                    self._log("ok", tail)

            self._run_async(lambda: self._detect_worker(project),
                            done=done, busy_text="正在复检…")

    def on_build(self, flash: bool) -> None:
        cfg = self._config()
        if not self._validate(cfg, need_flash=flash):
            return
        rebuild = self.rebuild_var.get()
        state = {"ok": False}

        if flash:
            def work() -> None:
                self._log("step", "开始烧录")
                state["ok"] = runner.openocd_flash(cfg, self._log)
            self._run_async(work, done=lambda: self._after_build("flash", state["ok"], cfg),
                            busy_text="正在烧录…", stoppable=True)
        else:
            def work() -> None:
                self._log("step", "开始编译")
                state["ok"] = runner.cmake_build(cfg, rebuild=rebuild, log=self._log)
            self._run_async(work, done=lambda: self._after_build("build", state["ok"], cfg),
                            busy_text="正在编译…", stoppable=True)

    def on_build_flash(self) -> None:
        cfg = self._config()
        if not self._validate(cfg, need_flash=True):
            return
        rebuild = self.rebuild_var.get()
        state = {"stage": "build", "ok": False}

        def work() -> None:
            self._log("step", "开始编译 + 烧录")
            if not runner.cmake_build(cfg, rebuild=rebuild, log=self._log):
                self._log("err", "编译失败，已跳过烧录")
                return
            if not cfg.elf_abs.is_file():
                self._log("err", f"未找到固件：{cfg.elf_abs}")
                return
            state["stage"] = "flash"
            state["ok"] = runner.openocd_flash(cfg, self._log)

        self._run_async(work, done=lambda: self._after_build(
            state["stage"], state["ok"], cfg), busy_text="正在编译并烧录…", stoppable=True)

    def on_stop(self) -> None:
        if runner.cancel_current():
            self.status_var.set("正在停止…")
            self._log("warn", "已请求停止当前编译/烧录任务")
        else:
            self._log("info", "当前没有可停止的编译/烧录进程")

    def _after_build(self, stage: str = "", ok: bool = False,
                     cfg: writers.Config | None = None) -> None:
        label = {"build": "编译", "flash": "烧录"}.get(stage, "执行")
        self.status_var.set(f"{label}{'成功' if ok else '失败'}")
        self._save_profile()
        self._refresh_guide()
        if stage:
            self._build_hint(stage, ok, cfg)

    def _build_hint(self, stage: str, ok: bool, cfg: writers.Config | None = None) -> None:
        """编译/烧录结束后，用中文把结果和下一步说清楚。"""
        cfg = cfg or self._config()
        elf = cfg.elf_abs
        name = elf.name
        size = ""
        try:
            if elf.is_file():
                size = f"{elf.stat().st_size / 1024:.1f} KB"
        except OSError:
            size = ""
        chip = self.family_var.get().strip() or cfg.elf_name

        if stage == "build" and ok:
            self._hint(
                f"编译成功：{name}" + (f"（{size}）" if size else ""),
                "下一步：点「仅烧录」把这份固件写进芯片，或到 VS Code 点烧录按钮",
                "改完代码再点一次「仅编译」即可，不需要重新执行配置",
            )
        elif stage == "build":
            self._hint(
                "编译失败：先看上面第一条 error 行，那里才是真正原因",
                "常见原因：工具链没找到 / 源文件没加入构建 / 编译模式与源码不匹配",
                "点「环境检测」看 CMake、Ninja、GNU 工具链是否都为 ✔",
            )
        elif ok:
            self._hint(
                f"烧录成功：{name} 已写入 {chip}，板子复位后开始运行",
                "没反应时按顺序查：BOOT0 是否接地、SWD 四根线、板子是否上电",
                "想一步到位：改完代码直接点「编译 + 烧录」",
            )
        else:
            self._hint(
                "烧录失败：先看上面 openocd 输出的最后几行",
                "常见原因：调试器没插好 / 目标板没上电 / 芯片读保护 / target 与芯片不符",
                "可在「环境检测」页核对烧录器与 target 配置后重试",
            )

    # ------------------------------------------------------------ 记忆

    def _save_profile(self) -> None:
        profile.save({
            "project": self.project_var.get(),
            "openocd": self.openocd_var.get(),
            "device": self.device_var.get(),
            "interface": self.interface_var.get(),
            "transport": self.transport_var.get(),
            "speed": self.speed_var.get(),
            "family": self.family_var.get(),
            "target": self.target_var.get(),
            "build_mode": self.build_mode_var.get(),
            "clang": self.clang_var.get(),
            "format_save": self.format_save_var.get(),
            "cpp_mode": self.cpp_mode_var.get(),
            "cpp_std": self.cpp_std_var.get(),
            "backup": self.backup_var.get(),
            "fix_name": self.fix_name_var.get(),
            "serial": self.page_serial.get_state(),
            "download_dir": self.page_res.dir_var.get(),
            "tab": self.nb.index(self.nb.select()),
            "tab_count": len(self.nb.tabs()),
            "window": self._window_geometry(),
        })

    def _window_geometry(self) -> str:
        try:
            return self.geometry()
        except tk.TclError:
            return ""

    def _restore_window(self, value) -> None:
        """恢复上次窗口大小与位置；跑到屏幕外或尺寸不合理就丢掉，回默认居中。"""
        if not isinstance(value, str):
            return
        match = re.match(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)$", value.strip())
        if not match:
            return
        w, h, x, y = (int(part) for part in match.groups())
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        if w < 1280 or h < 780 or w > sw or h > sh:
            return
        # 至少 40% 面积落在屏幕内，副屏拔掉后不会把窗口丢到看不见的地方
        visible_w = max(0, min(x + w, sw) - max(x, 0))
        visible_h = max(0, min(y + h, sh) - max(y, 0))
        if visible_w * visible_h < w * h * 0.4:
            return
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _restore_profile(self) -> None:
        data = profile.load()
        if not data:
            self._sync_cpp_std()
            self.after(700, self.open_guide)   # 首次启动直接把教程弹出来
            return
        self._restore_window(data.get("window"))
        mapping = [
            (self.project_var, "project"), (self.openocd_var, "openocd"),
            (self.device_var, "device"), (self.interface_var, "interface"),
            (self.transport_var, "transport"), (self.speed_var, "speed"),
            (self.family_var, "family"), (self.target_var, "target"),
            (self.build_mode_var, "build_mode"), (self.clang_var, "clang"),
            (self.cpp_mode_var, "cpp_mode"), (self.cpp_std_var, "cpp_std"),
        ]
        for var, key in mapping:
            value = data.get(key)
            if isinstance(value, str) and value:
                var.set(value)
        for var, key in ((self.format_save_var, "format_save"),
                         (self.backup_var, "backup"),
                         (self.fix_name_var, "fix_name")):
            if key in data:
                var.set(bool(data[key]))

        # 旧版本存下来的 stlink.cfg + swd 是烧不了的（HLA 不认 swd），按 interface 纠正一次
        fixed = detect.normalize_transport(self.interface_var.get(), self.transport_var.get())
        if fixed != self.transport_var.get():
            self.transport_var.set(fixed)
        self._sync_speed_state()

        serial_state = data.get("serial")
        if isinstance(serial_state, dict):
            self.page_serial.set_state(serial_state)
        dl_dir = data.get("download_dir")
        if isinstance(dl_dir, str) and dl_dir:
            self.page_res.dir_var.set(dl_dir)

        self._sync_cpp_std()
        tab = data.get("tab")
        count = data.get("tab_count")
        if isinstance(tab, int):
            total = len(self.nb.tabs())
            if count == 6:
                # v2.14 及之前：写入选项是独立页；现在并进环境检测（索引 1 被省掉）
                tab = {1: 0, 2: 1, 3: 2, 4: 3, 5: 4}.get(tab, tab)
            elif count is None:
                # 更早版本（5 页：环境检测/写入选项/编译烧录/串口/资源）：只有写入选项→环境检测
                tab = {1: 0}.get(tab, tab)
            tab = max(0, min(tab, total - 1))
            if 0 <= tab < total:
                self.nb.select(tab)
        if self.project_var.get() and self._project():
            self.after(200, self.on_detect)

    def _on_close(self) -> None:
        self._save_profile()
        try:
            runner.cancel_current()
        except Exception:
            pass
        try:
            self.page_serial.shutdown()
            self.page_res.shutdown()
        except Exception:
            pass
        self.destroy()


class ScrollPage(tk.Frame):
    """可纵向滚动的页签容器：小屏或高缩放下不会被裁切。"""

    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, bg=theme.BG)
        # footer 是页面内常驻底栏（不参与滚动，如执行配置按钮组）；空着时高度为 0
        self.footer = tk.Frame(self, bg=theme.BG)
        self.footer.pack(side="bottom", fill="x")
        self.body = tk.Frame(self, bg=theme.BG)
        self.body.pack(side="top", fill="both", expand=True)
        self.canvas = tk.Canvas(self.body, bg=theme.BG, highlightthickness=0, bd=0)
        self.vsb = ttk.Scrollbar(self.body, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._on_scroll)
        self.canvas.pack(side="left", fill="both", expand=True)

        self.inner = tk.Frame(self.canvas, bg=theme.BG)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda _e: self._refresh())
        self.canvas.bind("<Configure>", self._on_canvas)
        self.canvas.bind("<Enter>", lambda _e: self.canvas.bind_all("<MouseWheel>", self._on_wheel))
        self.canvas.bind("<Leave>", lambda _e: self.canvas.unbind_all("<MouseWheel>"))

    def _on_canvas(self, event) -> None:
        self.canvas.itemconfigure(self._win, width=event.width)
        self._refresh()

    def _fit_height(self) -> None:
        """内容比可视区矮时，把内层拉到与画布等高，页内卡片才能撑到底边。"""
        try:
            need = self.inner.winfo_reqheight()
            avail = self.canvas.winfo_height()
            current = int(float(self.canvas.itemcget(self._win, "height") or 0))
        except (tk.TclError, ValueError):
            return
        want = max(need, avail)
        if want > 1 and want != current:
            self.canvas.itemconfigure(self._win, height=want)

    def _refresh(self) -> None:
        self._fit_height()
        bbox = self.canvas.bbox("all")
        need = bool(bbox) and bbox[3] > self.canvas.winfo_height() + 2
        if bbox:
            self.canvas.configure(scrollregion=bbox)
        if need and not self.vsb.winfo_ismapped():
            self.vsb.pack(side="right", fill="y")
        elif not need:
            if self.vsb.winfo_ismapped():
                self.vsb.pack_forget()
            self.canvas.yview_moveto(0)

    def _on_scroll(self, first: str, last: str) -> None:
        self.vsb.set(first, last)

    def _on_wheel(self, event) -> None:
        self.canvas.yview_scroll(int(-event.delta / 120), "units")


class TextDialog(tk.Toplevel):
    """只读文本弹窗，用于配置预览。"""

    def __init__(self, master: tk.Misc, title: str, body: str) -> None:
        super().__init__(master)
        self.title(title)
        self.configure(bg=theme.BG)
        self.transient(master)
        center_on_parent(self, master, 760, 580, margin=24)

        card = RoundCard(self, radius=12)
        card.pack(fill="both", expand=True, padx=16, pady=16)
        wrap = tk.Frame(card.inner, bg=theme.CARD)
        wrap.pack(fill="both", expand=True, padx=10, pady=10)
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)

        text = tk.Text(wrap, wrap="word", bg=theme.CARD_SOFT, fg=theme.TEXT, relief="flat",
                       padx=14, pady=12, font=(theme.FONT_FAMILY, 10))
        text.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=text.yview)
        sb.grid(row=0, column=1, sticky="ns", padx=(0, 4))
        text.configure(yscrollcommand=sb.set)
        text.insert("1.0", body)
        text.configure(state="disabled")

        RoundButton(self, text="关闭", style="Primary.TButton",
                   command=self.destroy).pack(anchor="e", padx=16, pady=(0, 16))
        self.bind("<Escape>", lambda _e: self.destroy())
        self.after(50, self.grab_set)
