"""串口助手页（参考图三栏布局）：

顶栏（搜索 / 视图切换 / 工具按钮 / 快捷输入标题）+ 主体三栏
（左「串口设置」参数栏 · 中 接收区 / 工具条 / 发送区 / 元信息 · 右「快捷输入」）
+ 页内底部状态栏。收发核心逻辑沿用 SerialLink（后台读线程 + 队列）。
"""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from app.core import quick_commands as qc
from app.core import serial_port as sp
from app.ui import theme
from app.ui.flatcheck import FlatCheck
from app.ui.roundbutton import RoundButton
from app.ui.roundcard import scale_factor
from app.ui.serial_widgets import (
    ChipButton, CommandDialog, Composer, DevicePickerDialog, DividerHandle,
    FieldSelect, IconBtn, LogView, NameDialog, PrimaryButton, QuickPanel,
    SearchBox, SegTabs, SendButton, StatusBar,
)
from app.ui.window import apply_app_icon, center_on_parent

_VIEW_NAMES = ("数据", "绘图", "终端")


class SerialPanel(tk.Frame):
    RX_IDLE_FLUSH = 0.18          # 没有换行时，静默这么久就把半行吐出来

    def __init__(self, master: tk.Misc, fonts: dict, log) -> None:
        super().__init__(master, bg=theme.BG)
        self.fonts = fonts
        self.log = log
        self.link = sp.SerialLink()
        self._k = scale_factor(self)
        self._alive = True
        self._decoder = sp.IncrementalTextDecoder()
        self._rx_buf = ""
        self._rx_last = 0.0
        self._open_port = ""
        self._port_map: dict[str, str] = {}
        self._port_miss = 0
        self._timer_id = None
        self._times_left = 0
        self._poll_id = None
        self._info_tick = 0
        self._port_tick = 0
        self._search_term = ""
        self._file_job = None
        self._file_bytes = b""
        self._file_name = ""
        self._file_pos = 0
        self._adv_dialog = None
        self._adv_job = None
        self._adv_info_lbl = None
        self._adv_warn_lbl = None
        self._adv_rts_chk = None
        self._opts_dlg = None
        self._left_visible = True
        self._right_visible = True
        self._right_user_visible: bool | None = None
        self._right_w = 330
        self._manual_composer_h: int | None = None
        self._composer_default_px = int(round(170 * self._k))
        self._layout_bucket = None
        self._drag_base: int | None = None
        self._composer_has_text = False

        # ---- 连接参数
        self.port_var = tk.StringVar(master=self, value="")
        self.baud_var = tk.StringVar(master=self, value="115200")
        self.databits_var = tk.StringVar(master=self, value="8")
        self.stopbits_var = tk.StringVar(master=self, value="1")
        self.parity_var = tk.StringVar(master=self, value="无校验")
        self.flow_var = tk.StringVar(master=self, value="无")
        self.reset_mode_var = tk.StringVar(master=self, value="DTR")
        self.dtr_var = tk.BooleanVar(master=self, value=True)
        self.rts_var = tk.BooleanVar(master=self, value=True)

        # ---- 显示与发送选项：接收 / 发送 HEX 互相独立
        self.recv_hex = tk.BooleanVar(master=self, value=False)
        self.send_hex = tk.BooleanVar(master=self, value=False)
        self.autoscroll_var = tk.BooleanVar(master=self, value=True)
        self.timestamp_var = tk.BooleanVar(master=self, value=True)
        self.newline_var = tk.BooleanVar(master=self, value=True)
        self.timer_var = tk.BooleanVar(master=self, value=False)
        self.interval_var = tk.StringVar(master=self, value="1000")
        self.times_var = tk.StringVar(master=self, value="0")

        self.qc_data = qc.load()

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self._build_topbar()
        self._build_body()
        self._build_statusbar()

        self.bind("<Configure>", self._on_page_configure)
        self.refresh_ports()
        self._apply_panels()
        self._set_composer_height(self._composer_default_px)
        self._refresh_format(reset_recv=True, quiet=True)
        self._sync_connection_ui()
        self._set_status_tag("等待连接", theme.BLUE)
        self._set_status_message(self._idle_message())
        self._poll_id = self.after(40, self._poll)

    # ================================================================ 顶栏

    def _build_topbar(self) -> None:
        k = self._k
        h = int(round(48 * k))
        self.topbar = tk.Frame(self, bg=theme.TOP_BAR, height=h)
        self.topbar.pack_propagate(False)
        self.topbar.grid(row=0, column=0, sticky="ew")
        tk.Frame(self.topbar, bg=theme.BORDER, height=1).pack(side="bottom", fill="x")
        row = tk.Frame(self.topbar, bg=theme.TOP_BAR)
        row.pack(fill="both", expand=True)

        self.quick_head = tk.Frame(row, bg=theme.TOP_BAR,
                                   width=int(round(self._right_w * k)))
        self.quick_head.pack_propagate(False)
        self.quick_head.pack(side="right", fill="y")
        tk.Frame(self.quick_head, bg=theme.HAIRLINE, width=1).place(
            x=0, y=0, relheight=1.0)

        self.top_main = tk.Frame(row, bg=theme.TOP_BAR)
        self.top_main.pack(side="left", fill="both", expand=True)

        self.search_box = SearchBox(
            self.top_main, placeholder="搜索记录", font=self.fonts["small"],
            bg=theme.TOP_BAR, width=194, height=30,
            on_change=self._on_search_change, on_submit=self._on_search_submit)
        self.search_box.place(relx=0.5, rely=0.5, anchor="center")

        self.tools = tk.Frame(self.top_main, bg=theme.TOP_BAR)
        self.tools.place(relx=1.0, rely=0.5, anchor="e", x=-int(round(8 * k)))
        self.view_tabs = SegTabs(
            self.tools,
            [{"text": "数据", "icon": "list", "enabled": False},
             {"text": "绘图", "icon": "chart", "enabled": False},
             {"text": "终端", "icon": "terminal", "enabled": True}],
            variant="pill", value=2, bg=theme.TOP_BAR, font=self.fonts["small"],
            height=30, icon_size=13, on_disabled=self._on_view_disabled)
        self.view_tabs.pack(side="left")
        btns = tk.Frame(self.tools, bg=theme.TOP_BAR)
        btns.pack(side="left", padx=(int(round(8 * k)), 0))
        self.tool_btns = [
            IconBtn(btns, "panel_left", command=self._toggle_left, size=30,
                    variant="box", bg=theme.TOP_BAR, icon_size=16),
            IconBtn(btns, "split_h", command=self._toggle_layout_height, size=30,
                    variant="box", bg=theme.TOP_BAR, icon_size=16),
            IconBtn(btns, "split_v", command=self._toggle_right, size=30,
                    variant="box", bg=theme.TOP_BAR, icon_size=16),
            IconBtn(btns, "expand", command=self._toggle_fullscreen, size=30,
                    variant="box", bg=theme.TOP_BAR, icon_size=16),
        ]
        for i, btn in enumerate(self.tool_btns):
            btn.pack(side="left", padx=(int(round(4 * k)) if i else 0, 0))

        # ---- 右侧标题栏（快捷输入）
        self.quick_collapse_btn = IconBtn(
            self.quick_head, "collapse_right", variant="ghost", size=30,
            icon_size=17, bg=theme.TOP_BAR, command=self._toggle_right)
        self.quick_collapse_btn.pack(side="right", padx=(0, int(round(8 * k))))
        self.quick_more_btn = IconBtn(
            self.quick_head, "more", variant="ghost", size=30, icon_size=18,
            bg=theme.TOP_BAR, command=self._open_quick_more_menu)
        self.quick_more_btn.pack(side="right", padx=(0, int(round(2 * k))))
        tk.Label(self.quick_head, text="快捷输入", bg=theme.TOP_BAR,
                 fg=theme.TEXT, font=self.fonts["h2"]).pack(
            side="left", padx=(int(round(22 * k)), 0))

    # ================================================================ 三栏主体

    def _build_body(self) -> None:
        k = self._k
        self.body = tk.Frame(self, bg=theme.BG)
        self.body.grid(row=1, column=0, sticky="nsew")
        self.body.columnconfigure(1, weight=1)
        self.body.rowconfigure(0, weight=1)

        self.side = self._build_side(self.body)
        self.side.configure(width=int(round(246 * k)))
        self.side.pack_propagate(False)
        self.side.grid(row=0, column=0, sticky="nsew")
        self.center = self._build_center(self.body)
        self.center.grid(row=0, column=1, sticky="nsew")
        self.quick_panel = QuickPanel(self.body, self.fonts, bg=theme.BG)
        self.quick_panel.configure(width=int(round(self._right_w * k)))
        self.quick_panel.pack_propagate(False)
        self.quick_panel.set_callbacks(
            on_fill=self._on_cmd_fill, on_send=self._on_cmd_send,
            on_more=self._on_cmd_more, on_add_cmd=self._on_cmd_add,
            on_add_group=self._on_group_add,
            on_group_change=self._on_group_change)
        self.quick_panel.load(self.qc_data)
        self.quick_panel.grid(row=0, column=2, sticky="nsew")
        self.body.columnconfigure(0, minsize=int(round(246 * k)))
        self.body.columnconfigure(2, minsize=int(round(self._right_w * k)))

    def _build_side(self, parent: tk.Misc) -> tk.Frame:
        k = self._k
        fonts = self.fonts
        side = tk.Frame(parent, bg=theme.BG)
        tk.Frame(side, bg=theme.HAIRLINE, width=1).place(
            relx=1.0, rely=0.0, relheight=1.0, anchor="ne")
        self._side_canvas = tk.Canvas(side, bg=theme.BG, highlightthickness=0,
                                      bd=0, width=1, height=1)
        self._side_canvas.pack(side="left", fill="both", expand=True)
        self._side_sb = ttk.Scrollbar(side, orient="vertical",
                                      command=self._side_canvas.yview)
        self._side_sb_on = False
        self._side_canvas.configure(yscrollcommand=self._side_sb.set)
        wrap = tk.Frame(self._side_canvas, bg=theme.BG)
        self._side_win = self._side_canvas.create_window((0, 0), window=wrap,
                                                         anchor="nw")
        self._side_canvas.bind("<Configure>", self._on_side_canvas)
        wrap.bind("<Configure>", self._on_side_inner)
        content = tk.Frame(wrap, bg=theme.BG)
        content.pack(fill="both", expand=True,
                     padx=(int(round(24 * k)), int(round(23 * k))),
                     pady=(int(round(12 * k)), int(round(12 * k))))

        self.side_tabs = SegTabs(
            content,
            [{"text": "串口", "icon": "plug"},
             {"text": "蓝牙", "icon": "bluetooth", "enabled": False}],
            variant="pill", value=0, bg=theme.BG, font=fonts["small"],
            height=31, stretch=True, icon_size=13,
            on_disabled=self._on_side_tab_disabled)
        self.side_tabs.pack(fill="x")

        title_row = tk.Frame(content, bg=theme.BG)
        title_row.pack(fill="x", pady=(int(round(22 * k)), 0))
        tk.Label(title_row, text="串口设置", bg=theme.BG, fg=theme.TEXT,
                 font=fonts["h1"], anchor="w").pack(side="left")
        self.adv_link = tk.Label(title_row, text="高级设置 ›", bg=theme.BG,
                                 fg=theme.MUTED, font=fonts["small"],
                                 cursor="hand2")
        self.adv_link.pack(side="right")
        self.adv_link.bind("<Button-1>", lambda _e: self._open_advanced())
        self.adv_link.bind("<Enter>", lambda _e: self.adv_link.configure(fg=theme.TEXT))
        self.adv_link.bind("<Leave>", lambda _e: self.adv_link.configure(fg=theme.MUTED))
        tk.Label(content, text="请选择串口连接相关参数", bg=theme.BG,
                 fg="#8a94a6", font=fonts["small"], anchor="w").pack(
            fill="x", pady=(int(round(4 * k)), 0))

        form = tk.Frame(content, bg=theme.BG)
        form.pack(fill="x", pady=(int(round(18 * k)), 0))
        self._field_sels: dict[str, FieldSelect] = {}
        for label, var, values in (
                ("波特率", self.baud_var, list(sp.BAUD_RATES)),
                ("数据位", self.databits_var, list(sp.DATA_BITS)),
                ("校验位", self.parity_var, list(sp.PARITIES.keys())),
                ("停止位", self.stopbits_var, list(sp.STOP_BITS))):
            group = tk.Frame(form, bg=theme.BG)
            group.pack(fill="x", pady=(0, int(round(12 * k))))
            tk.Label(group, text=label, bg=theme.BG, fg=theme.TEXT_SOFT,
                     font=fonts["small"], anchor="w").pack(
                fill="x", pady=(0, int(round(6 * k))))
            sel = FieldSelect(group, var, values, font=fonts["body"],
                              bg=theme.BG, height=40, radius=9, padx=12)
            sel.pack(fill="x")
            self._field_sels[label] = sel

        self.primary_btn = PrimaryButton(content, text="选择串口设备",
                                         command=self._on_primary_button,
                                         bg=theme.BG, font=fonts["body"])
        self.primary_btn.pack(fill="x")
        self._bind_side_wheel(content)
        return side

    # ---- 左栏滚动（窗口矮时保证底部字段与主按钮仍可滚到）

    def _on_side_canvas(self, event) -> None:
        try:
            self._side_canvas.itemconfigure(self._side_win, width=event.width)
        except tk.TclError:
            return
        self._sync_side_scroll()

    def _on_side_inner(self, _e=None) -> None:
        try:
            self._side_canvas.configure(scrollregion=self._side_canvas.bbox("all"))
        except tk.TclError:
            return
        self._sync_side_scroll()

    def _sync_side_scroll(self) -> None:
        try:
            box = self._side_canvas.bbox("all")
            need = bool(box) and box[3] > self._side_canvas.winfo_height() + 2
        except tk.TclError:
            need = False
        if need and not self._side_sb_on:
            self._side_sb.pack(side="right", fill="y")
            self._side_sb_on = True
        elif not need and self._side_sb_on:
            self._side_sb.pack_forget()
            self._side_sb_on = False
            self._side_canvas.yview_moveto(0)

    def _bind_side_wheel(self, widget: tk.Misc) -> None:
        widget.bind("<MouseWheel>", self._side_wheel, add="+")
        widget.bind("<Button-4>", lambda _e: self._side_wheel_delta(-3), add="+")
        widget.bind("<Button-5>", lambda _e: self._side_wheel_delta(3), add="+")
        for child in widget.winfo_children():
            self._bind_side_wheel(child)

    def _side_wheel(self, event) -> None:
        if self._side_sb_on:
            self._side_canvas.yview_scroll(-3 if event.delta > 0 else 3, "units")

    def _side_wheel_delta(self, delta: int) -> None:
        if self._side_sb_on:
            self._side_canvas.yview_scroll(delta, "units")

    def _build_center(self, parent: tk.Misc) -> tk.Frame:
        k = self._k
        fonts = self.fonts
        center = tk.Frame(parent, bg=theme.CARD)
        center.columnconfigure(0, weight=1)
        center.rowconfigure(0, weight=1)

        self.log_view = LogView(center, fonts, on_change=None)
        self.log_view.grid(row=0, column=0, sticky="nsew")

        self.divider = DividerHandle(center, on_drag=self._on_divider_drag,
                                     on_reset=self._reset_composer_h,
                                     bg=theme.CARD)
        self.divider.grid(row=1, column=0, sticky="ew")

        # ---- 工具条
        th = int(round(41 * k))
        self.toolbar = tk.Frame(center, bg=theme.CARD, height=th)
        self.toolbar.grid_propagate(False)
        self.toolbar.grid(row=2, column=0, sticky="ew")
        left = tk.Frame(self.toolbar, bg=theme.CARD)
        left.pack(side="left", fill="y", padx=(int(round(10 * k)), 0))
        gap = int(round(8 * k))

        def _chip(parent_, text, icon, variant, command, active=False):
            return ChipButton(parent_, text=text, icon=icon, variant=variant,
                              active=active, command=command, font=fonts["tiny"],
                              bg=theme.CARD, height=28, radius=8, padx=10,
                              gap=6, icon_size=13)

        self.recv_chip = _chip(left, "接收:HEX", "chevron_down", "toggle",
                               self._toggle_recv_hex, self.recv_hex.get())
        self.send_chip = _chip(left, "发送:HEX", "chevron_up", "toggle",
                               self._toggle_send_hex, self.send_hex.get())
        self.auto_chip = _chip(left, "自动滚动", "scroll",
                               "dark" if self.autoscroll_var.get() else "light",
                               self._toggle_autoscroll)
        self.export_chip = _chip(left, "导出", "download", "dark",
                                 self._export_records)
        self._toolbar_compact = None
        for c in (self.recv_chip, self.send_chip, self.auto_chip, self.export_chip):
            c.pack(side="left", padx=(0, gap))

        right = tk.Frame(self.toolbar, bg=theme.CARD)
        right.pack(side="right", fill="y", padx=(0, int(round(12 * k))))
        self.file_chip = _chip(right, "发送文件", "file_send", "light",
                               self._send_file)
        self.file_chip.pack(side="left", padx=(0, gap))
        self.clear_chip = _chip(right, "清屏", "clear", "dark", self._clear_recv)
        self.clear_chip.pack(side="left")
        self._toolbar_chips = (self.recv_chip, self.send_chip, self.auto_chip,
                               self.export_chip, self.file_chip, self.clear_chip)
        self.toolbar.bind("<Configure>", self._fit_toolbar)

        # ---- 发送区
        self.composer = Composer(center, fonts, on_change=self._on_composer_change,
                                 on_send=self.send_once)
        self.composer.pack_propagate(False)
        self.composer.grid(row=3, column=0, sticky="ew")

        # ---- 发送操作行
        fh = int(round(36 * k))
        self.foot = tk.Frame(center, bg=theme.CARD, height=fh)
        self.foot.grid_propagate(False)
        self.foot.grid(row=4, column=0, sticky="ew")
        foot_inner = tk.Frame(self.foot, bg=theme.CARD)
        foot_inner.pack(side="right", fill="y", padx=(0, int(round(20 * k))))
        self.send_options_btn = IconBtn(
            foot_inner, "sliders", variant="ghost", size=28, icon_size=16,
            bg=theme.CARD, command=self._open_send_options)
        self.send_options_btn.pack(side="left", padx=(0, int(round(14 * k))))
        self.newline_chk = FlatCheck(foot_inner, "自动换行", self.newline_var,
                                     font=fonts["small"], bg=theme.CARD)
        self.newline_chk.pack(side="left", padx=(0, int(round(18 * k))))
        self.timer_chk = FlatCheck(foot_inner, "自动发送", self.timer_var,
                                   font=fonts["small"], bg=theme.CARD,
                                   command=self._toggle_timer)
        self.timer_chk.pack(side="left", padx=(0, int(round(18 * k))))
        self.timer_chk.set_enabled(False)
        self.send_btn = SendButton(foot_inner, text="发送", command=self.send_once,
                                   bg=theme.CARD, font=fonts["body"],
                                   enabled=False)
        self.send_btn.pack(side="left")

        # ---- 元信息行
        mh = int(round(18 * k))
        self.meta = tk.Frame(center, bg=theme.CARD, height=mh)
        self.meta.grid_propagate(False)
        self.meta.grid(row=5, column=0, sticky="ew")
        meta_inner = tk.Frame(self.meta, bg=theme.CARD)
        meta_inner.pack(side="right", fill="y", padx=(0, int(round(20 * k))))
        self.meta_mode_lbl = tk.Label(meta_inner, text="手动发送", bg=theme.CARD,
                                      fg="#8a94a6", font=fonts["tiny"])
        self.meta_mode_lbl.pack(side="left")
        for label_attr, text in (("tx_lbl", "Tx: 0 Bytes"), ("rx_lbl", "Rx: 0 Bytes")):
            dot = tk.Label(meta_inner, text="·", bg=theme.CARD, fg="#c3cbd8",
                           font=fonts["tiny"])
            dot.pack(side="left", padx=(int(round(7 * k)), int(round(7 * k))))
            lbl = tk.Label(meta_inner, text=text, bg=theme.CARD, fg="#8a94a6",
                           font=fonts["tiny"])
            lbl.pack(side="left")
            setattr(self, label_attr, lbl)
        return center

    def _fit_toolbar(self, event) -> None:
        """中间栏变窄时给 chip 换紧凑内边距（图标/文字不变），保证右侧按钮不被挤出。"""
        if event.widget is not self.toolbar:
            return
        k = self._k
        gap = int(round(8 * k))
        normal = sum(c.normal_width() for c in self._toolbar_chips) + 5 * gap
        pads = int(round(10 * k)) + int(round(12 * k))
        compact = event.width < normal + pads
        if compact == self._toolbar_compact:
            return
        self._toolbar_compact = compact
        for c in self._toolbar_chips:
            c.set_compact(compact)

    def _build_statusbar(self) -> None:
        self.statusbar = StatusBar(self, self.fonts, bg=theme.BG)
        self.statusbar.grid(row=2, column=0, sticky="ew")

    # ================================================================ 响应式

    def _on_page_configure(self, event) -> None:
        if event.widget is not self or event.width <= 2:
            return
        k = self._k
        lw, lh = event.width / k, event.height / k
        # 右栏需要至少 500 逻辑像素给中间收发区，才不至于把工具条挤掉
        rw = (420 if lw >= 1500 else 380 if lw >= 1280
              else 360 if lw >= 1080 else None)
        ch = 170 if lh >= 750 else (150 if lh >= 660
                                    else (140 if lh >= 540 else 120))
        bucket = (rw, ch)
        if bucket == self._layout_bucket:
            return
        self._layout_bucket = bucket
        self._apply_responsive(rw, ch)

    def _apply_responsive(self, rw: int | None, ch: int) -> None:
        k = self._k
        self._right_w = rw if rw else 330
        # 窄于断点时强制收起右栏（用户手动隐藏的偏好保留）
        self._right_visible = (rw is not None) and (self._right_user_visible is not False)
        self._composer_default_px = int(round(ch * k))
        self._apply_panels()
        if self._manual_composer_h is None:
            self._set_composer_height(self._composer_default_px)
        else:
            self._set_composer_height(self._manual_composer_h, manual=True)

    def _apply_panels(self) -> None:
        k = self._k
        if not hasattr(self, "body"):
            return
        if self._left_visible:
            self.side.configure(width=int(round(246 * k)))
            self.side.grid(row=0, column=0, sticky="nsew")
            self.body.columnconfigure(0, minsize=int(round(246 * k)))
        else:
            self.side.grid_remove()
            self.body.columnconfigure(0, minsize=0)
        if self._right_visible:
            self.quick_panel.configure(width=int(round(self._right_w * k)))
            self.quick_panel.grid(row=0, column=2, sticky="nsew")
            self.body.columnconfigure(2, minsize=int(round(self._right_w * k)))
            self.quick_head.configure(width=int(round(self._right_w * k)))
            if not self.quick_head.winfo_manager():
                self.quick_head.pack(side="right", fill="y")
        else:
            self.quick_panel.grid_remove()
            self.body.columnconfigure(2, minsize=0)
            if self.quick_head.winfo_manager():
                self.quick_head.pack_forget()

    def _toggle_left(self) -> None:
        self._left_visible = not self._left_visible
        self._apply_panels()

    def _toggle_right(self) -> None:
        new = not self._right_visible
        if new:
            lw = self.winfo_width() / self._k
            left_w = 246 if self._left_visible else 0
            if lw - left_w - 330 < 480:
                self._set_status_hint(
                    "窗口较窄，右侧面板空间不足，请先放大窗口或收起左侧参数栏",
                    theme.AMBER)
                return
        self._right_user_visible = new
        self._right_visible = new
        self._apply_panels()

    def _toggle_layout_height(self) -> None:
        k = self._k
        if self._manual_composer_h is None:
            self._manual_composer_h = int(round(110 * k))
            self._set_composer_height(self._manual_composer_h, manual=True)
        else:
            self._manual_composer_h = None
            self._set_composer_height(self._composer_default_px)

    def _toggle_fullscreen(self) -> None:
        top = self.winfo_toplevel()
        try:
            top.state("normal" if top.state() == "zoomed" else "zoomed")
        except tk.TclError:
            pass

    def _set_composer_height(self, h_px: int, manual: bool = False) -> None:
        k = self._k
        min_h = int(round(110 * k))
        if manual:
            center_h = self.center.winfo_height() if self.center.winfo_height() > 1 else 600
            max_h = max(min_h, int(round(center_h * 0.46)))
            h_px = min(int(h_px), max_h)
        h_px = max(min_h, int(h_px))
        try:
            self.composer.configure(height=h_px)
        except tk.TclError:
            pass

    def _on_divider_drag(self, dy: int) -> None:
        if dy == 0:
            self._drag_base = None
            return
        if self._drag_base is None:
            self._drag_base = self.composer.winfo_height()
        self._manual_composer_h = max(0, self._drag_base + dy)
        self._set_composer_height(self._manual_composer_h, manual=True)

    def _reset_composer_h(self) -> None:
        self._manual_composer_h = None
        self._set_composer_height(self._composer_default_px)

    # ================================================================ 状态提示

    def _idle_message(self) -> str:
        return "串口未连接 · 请在左侧选择设备并打开串口，即可开始收发数据"

    def _connected_message(self) -> str:
        port = self._open_port or self.port_var.get().strip()
        return f"{port} · {self.baud_var.get()} bps · 流控 {self.flow_var.get()}"

    def _set_status_tag(self, text: str, color: str | None = None) -> None:
        self.statusbar.set_tag(text, color)

    def _set_status_message(self, text: str, color: str | None = None) -> None:
        self.statusbar.set_message(text, color)

    def _set_status_hint(self, text: str, color: str | None = None) -> None:
        self._set_status_message(text, color or "#5f7389")

    def _restore_status_message(self) -> None:
        if self.link.is_open:
            self._set_status_message(self._connected_message())
        else:
            self._set_status_message(self._idle_message())

    def _sync_connection_ui(self) -> None:
        opened = self.link.is_open
        port = self.port_var.get().strip()
        if opened:
            self.primary_btn.set_text(f"关闭串口 · {self._open_port or port}")
        elif port:
            self.primary_btn.set_text(f"打开串口 · {port}")
        else:
            self.primary_btn.set_text("选择串口设备")
        self.quick_panel.set_connected(opened)
        self.timer_chk.set_enabled(opened)
        if not opened and self.timer_var.get():
            self._stop_timer()
        if self._adv_rts_chk is not None and self._adv_rts_chk.winfo_exists():
            self._adv_rts_chk.set_enabled(self.flow_var.get() != "RTS/CTS")
        self._update_send_state()

    # ================================================================ 串口动作

    def refresh_ports(self, silent: bool = False) -> None:
        self._apply_ports(sp.available_ports(), silent=silent)

    def _apply_ports(self, ports: list[tuple[str, str]], silent: bool = False) -> None:
        self._port_map = {dev: desc for dev, desc in ports}
        values = [dev for dev, _ in ports]
        if not self.link.is_open:
            current = self.port_var.get().strip()
            if values and current not in values:
                self.port_var.set(values[0])
        self._sync_connection_ui()

    def _pick_ports(self) -> list[tuple[str, str]]:
        ports = sp.available_ports()
        self._port_map = {dev: desc for dev, desc in ports}
        return ports

    def _on_primary_button(self) -> None:
        if self.link.is_open:
            self.toggle_port()
            return
        if not self.port_var.get().strip():
            self._open_device_picker()
        else:
            self.toggle_port()

    def _open_device_picker(self) -> None:
        ports = sp.available_ports()
        self._port_map = {dev: desc for dev, desc in ports}
        dlg = DevicePickerDialog(self, self.fonts, ports,
                                 current=self.port_var.get(),
                                 on_refresh=self._pick_ports)
        if dlg.result:
            self.port_var.set(dlg.result)
            self.log("info", f"已选择串口设备：{dlg.result}")
            self._set_status_hint(f"已选择 {dlg.result} · 点击「打开串口」开始连接")
            self._sync_connection_ui()

    def toggle_port(self) -> None:
        if self.link.is_open:
            self._close_link("已断开", "串口已关闭 · 重新打开即可继续接收")
            self.log("info", "串口已关闭")
            return

        port = self.port_var.get().strip()
        if not port:
            self._set_status_hint("请先点击左侧「选择串口设备」选择端口", theme.AMBER)
            return
        try:
            baud = int(self.baud_var.get())
        except ValueError:
            self._set_status_hint("波特率无效，请输入数字", theme.AMBER)
            return
        try:
            parity = sp.PARITIES.get(self.parity_var.get(), "N")
            flow = sp.FLOW_MODES.get(self.flow_var.get(), "none")
            self.link.open(port, baud, int(self.databits_var.get()), parity,
                           self.stopbits_var.get(), flow=flow)
        except Exception as exc:
            self.log("err", f"打开 {port} 失败：{exc}")
            self._set_status_tag("打开失败", theme.RED)
            self._set_status_message(f"{port} 无法打开：{exc}", theme.RED)
            self._sync_connection_ui()
            return

        self._decoder.reset()
        self._rx_buf = ""
        self._rx_last = 0.0
        self._port_miss = 0
        self._open_port = port
        self.link.set_dtr(bool(self.dtr_var.get()))
        hardware_flow = flow == "rtscts"
        if not hardware_flow:
            self.link.set_rts(bool(self.rts_var.get()))
        self.log("ok", f"串口已打开：{port} @ {baud} · 流控 {self.flow_var.get()}")
        if hardware_flow:
            self.log("info", "RTS/CTS 流控已启用，RTS 由驱动控制，手动 RTS 不可用")
        self.log_view.set_empty_hint(sub=f"已连接 {port}，等待数据…")
        self._set_status_tag("已连接", theme.BLUE)
        self._set_status_message(self._connected_message())
        self._sync_connection_ui()

    def _close_link(self, tag: str, message: str) -> None:
        self.link.close()
        self._flush_partial()
        self._open_port = ""
        self._port_miss = 0
        self._stop_timer()
        if self._adv_rts_chk is not None and self._adv_rts_chk.winfo_exists():
            self._adv_rts_chk.set_enabled(True)
        self.log_view.set_empty_hint(sub="打开串口后，接收到的数据会显示在这里")
        if tag == "已断开":
            color = theme.BLUE
        elif tag in ("连接已丢失", "设备已拔出"):
            color = theme.RED
        else:
            color = theme.MUTED
        self._set_status_tag(tag, color)
        self._set_status_message(
            message, theme.RED if tag in ("连接已丢失", "设备已拔出") else "#5f7389")
        self._sync_connection_ui()

    def _apply_control_lines(self) -> None:
        if not self.link.is_open:
            self._refresh_modem_ui()
            return
        self.link.set_dtr(bool(self.dtr_var.get()))
        if sp.FLOW_MODES.get(self.flow_var.get()) != "rtscts":
            self.link.set_rts(bool(self.rts_var.get()))
        self.log("info", f"DTR={'高' if self.dtr_var.get() else '低'} · "
                         f"RTS={'高' if self.rts_var.get() else '低'}")
        self._refresh_modem_ui()

    def _pulse_reset(self) -> None:
        if not self.link.is_open:
            self.log("warn", "请先打开串口，再执行一键复位")
            self._set_status_hint("请先打开串口，再执行一键复位", theme.AMBER)
            return
        mode = sp.RESET_MODES.get(self.reset_mode_var.get(), "dtr")
        lines = {"dtr": ("dtr",), "rts": ("rts",), "both": ("dtr", "rts")}[mode]
        hardware_flow = sp.FLOW_MODES.get(self.flow_var.get()) == "rtscts"
        if "rts" in lines and hardware_flow:
            self.log("warn", "RTS/CTS 流控下 RTS 由驱动控制，复位脉冲可能无效")

        for name in lines:
            if name == "dtr":
                self.dtr_var.set(False)
                self.link.set_dtr(False)
            else:
                self.rts_var.set(False)
                self.link.set_rts(False)

        def release() -> None:
            if not self._alive:
                return
            for name in lines:
                if name == "dtr":
                    self.dtr_var.set(True)
                    self.link.set_dtr(True)
                else:
                    self.rts_var.set(True)
                    self.link.set_rts(True)
            self.log("ok", f"已按「{self.reset_mode_var.get()}」拉低并释放（复位脉冲）")
            self._refresh_modem_ui()

        self.after(120, release)

    # ================================================================ 高级设置弹窗

    def _open_advanced(self) -> None:
        if self._adv_dialog is not None and self._adv_dialog.winfo_exists():
            self._adv_dialog.lift()
            return
        k = self._k
        fonts = self.fonts
        dlg = tk.Toplevel(self)
        dlg.title("高级设置")
        dlg.configure(bg=theme.CARD)
        apply_app_icon(dlg)
        dlg.resizable(False, False)
        wrap = tk.Frame(dlg, bg=theme.CARD)
        wrap.pack(fill="both", expand=True, padx=int(round(20 * k)),
                  pady=int(round(14 * k)))
        tk.Label(wrap, text="高级设置", bg=theme.CARD, fg=theme.TEXT,
                 font=fonts["h3"], anchor="w").pack(fill="x")
        tk.Label(wrap, text="流控、控制线与复位脉冲；修改立即作用于当前串口配置",
                 bg=theme.CARD, fg=theme.MUTED, font=fonts["small"],
                 anchor="w").pack(fill="x", pady=(int(round(3 * k)), int(round(10 * k))))

        tk.Label(wrap, text="流控", bg=theme.CARD, fg=theme.TEXT_SOFT,
                 font=fonts["small"], anchor="w").pack(fill="x")
        flow_sel = FieldSelect(wrap, self.flow_var, list(sp.FLOW_MODES.keys()),
                               font=fonts["body"], bg=theme.CARD, height=38,
                               radius=9, padx=10, command=self._on_flow_changed)
        flow_sel.pack(fill="x", pady=(int(round(5 * k)), int(round(6 * k))))

        line_row = tk.Frame(wrap, bg=theme.CARD)
        line_row.pack(fill="x", pady=(0, int(round(8 * k))))
        dtr_chk = FlatCheck(line_row, "DTR", self.dtr_var, font=fonts["small"],
                            bg=theme.CARD, command=self._apply_control_lines)
        dtr_chk.pack(side="left")
        self._adv_rts_chk = FlatCheck(line_row, "RTS", self.rts_var,
                                      font=fonts["small"], bg=theme.CARD,
                                      command=self._apply_control_lines)
        self._adv_rts_chk.pack(side="left", padx=(int(round(16 * k)), 0))
        self._adv_rts_chk.set_enabled(self.flow_var.get() != "RTS/CTS")
        tk.Label(wrap, text="勾选 = 拉高；RTS/CTS 流控下 RTS 由驱动接管，手动开关不可用",
                 bg=theme.CARD, fg=theme.FAINT, font=fonts["tiny"], anchor="w",
                 justify="left", wraplength=int(round(376 * k))).pack(
            fill="x", pady=(0, int(round(8 * k))))

        tk.Label(wrap, text="复位方式", bg=theme.CARD, fg=theme.TEXT_SOFT,
                 font=fonts["small"], anchor="w").pack(fill="x")
        reset_row = tk.Frame(wrap, bg=theme.CARD)
        reset_row.pack(fill="x", pady=(int(round(5 * k)), int(round(10 * k))))
        reset_sel = FieldSelect(reset_row, self.reset_mode_var,
                                list(sp.RESET_MODES.keys()), font=fonts["body"],
                                bg=theme.CARD, height=38, radius=9, padx=10)
        reset_sel.pack(side="left", fill="x", expand=True)
        RoundButton(reset_row, text="执行复位", style="Secondary.TButton",
                    command=self._pulse_reset).pack(
            side="left", padx=(int(round(8 * k)), 0))

        self._adv_info_lbl = tk.Label(wrap, text="", bg=theme.CARD,
                                      fg=theme.MUTED, font=fonts["small"],
                                      anchor="w", justify="left",
                                      wraplength=int(round(376 * k)))
        self._adv_info_lbl.pack(fill="x")
        self._adv_warn_lbl = tk.Label(wrap, text="", bg=theme.AMBER_SOFT,
                                      fg=theme.AMBER, font=fonts["small"],
                                      anchor="w", justify="left",
                                      wraplength=int(round(356 * k)),
                                      padx=int(round(8 * k)),
                                      pady=int(round(6 * k)))
        tk.Label(wrap, text="修改流控后需重新打开串口生效。",
                 bg=theme.CARD, fg=theme.FAINT, font=fonts["tiny"],
                 anchor="w").pack(fill="x", pady=(int(round(6 * k)), 0))

        btn_row = tk.Frame(wrap, bg=theme.CARD)
        btn_row.pack(fill="x", pady=(int(round(10 * k)), 0))
        RoundButton(btn_row, text="关闭", style="Secondary.TButton",
                    command=self._close_advanced).pack(side="right")

        self._adv_dialog = dlg
        dlg.protocol("WM_DELETE_WINDOW", self._close_advanced)
        try:
            dlg.transient(self.winfo_toplevel())
        except tk.TclError:
            pass
        center_on_parent(dlg, self.winfo_toplevel(),
                         int(round(420 * k)), int(round(430 * k)))
        self._refresh_modem_ui()
        self._adv_poll()

    def _on_flow_changed(self, value: str) -> None:
        if self._adv_rts_chk is not None and self._adv_rts_chk.winfo_exists():
            self._adv_rts_chk.set_enabled(value != "RTS/CTS")
        if self.link.is_open:
            flow = sp.FLOW_MODES.get(value, "none")
            try:
                self.link.set_dtr(bool(self.dtr_var.get()))
                if flow != "rtscts":
                    self.link.set_rts(bool(self.rts_var.get()))
            except Exception:
                pass
        self.log("info", f"流控选项改为「{value}」，重新打开串口后生效")
        self._refresh_modem_ui()

    def _adv_poll(self) -> None:
        if not self._alive:
            return
        if self._adv_dialog is None or not self._adv_dialog.winfo_exists():
            self._adv_job = None
            return
        self._refresh_modem_ui()
        self._adv_job = self.after(600, self._adv_poll)

    def _refresh_modem_ui(self) -> None:
        if self._adv_info_lbl is None or not self._adv_info_lbl.winfo_exists():
            return
        opened = self.link.is_open
        st = self.link.modem_status() if opened else {
            "cts": False, "dsr": False, "ri": False, "cd": False}

        def hi(flag: bool) -> str:
            return "高" if flag else "低"

        text = (f"连接信息：DTR {hi(self.dtr_var.get())} · RTS {hi(self.rts_var.get())} · "
                f"CTS {hi(st.get('cts'))} · DSR {hi(st.get('dsr'))}\n"
                f"RI {hi(st.get('ri'))} · CD {hi(st.get('cd'))}")
        if not opened:
            text += " · 串口未打开"
        self._adv_info_lbl.configure(text=text)
        warn = opened and self.flow_var.get() == "RTS/CTS" and not st.get("cts")
        if warn:
            self._adv_warn_lbl.configure(
                text="CTS 为低：RTS/CTS 流控下设备可能卡住发送（Write timeout），"
                     "请检查接线或把流控改为「无」")
            if not self._adv_warn_lbl.winfo_manager():
                self._adv_warn_lbl.pack(fill="x", pady=(int(round(8 * self._k)), 0),
                                        before=self._adv_info_lbl)
        elif self._adv_warn_lbl.winfo_manager():
            self._adv_warn_lbl.pack_forget()

    def _close_advanced(self) -> None:
        if self._adv_job is not None:
            try:
                self.after_cancel(self._adv_job)
            except tk.TclError:
                pass
            self._adv_job = None
        dlg = self._adv_dialog
        self._adv_dialog = None
        self._adv_info_lbl = None
        self._adv_warn_lbl = None
        self._adv_rts_chk = None
        if dlg is not None and dlg.winfo_exists():
            dlg.destroy()

    # ================================================================ 选项弹窗

    def _open_send_options(self) -> None:
        if self._opts_dlg is not None and self._opts_dlg.winfo_exists():
            self._opts_dlg.lift()
            return
        k = self._k
        fonts = self.fonts
        dlg = tk.Toplevel(self)
        dlg.title("发送选项")
        dlg.configure(bg=theme.CARD)
        apply_app_icon(dlg)
        dlg.resizable(False, False)
        wrap = tk.Frame(dlg, bg=theme.CARD)
        wrap.pack(fill="both", expand=True, padx=int(round(20 * k)),
                  pady=int(round(14 * k)))
        tk.Label(wrap, text="发送选项", bg=theme.CARD, fg=theme.TEXT,
                 font=fonts["h3"], anchor="w").pack(fill="x")
        tk.Label(wrap, text="修改立即生效", bg=theme.CARD, fg=theme.MUTED,
                 font=fonts["small"], anchor="w").pack(
            fill="x", pady=(int(round(2 * k)), int(round(10 * k))))

        def _entry_row(label: str, var: tk.StringVar) -> None:
            row = tk.Frame(wrap, bg=theme.CARD)
            row.pack(fill="x", pady=(0, int(round(8 * k))))
            tk.Label(row, text=label, bg=theme.CARD, fg=theme.TEXT_SOFT,
                     font=fonts["small"], width=18, anchor="w").pack(side="left")
            tk.Entry(row, textvariable=var, width=8, relief="flat",
                     bg=theme.FIELD_BG, fg=theme.TEXT, highlightthickness=1,
                     highlightbackground=theme.BORDER, highlightcolor="#93b4f5",
                     insertbackground=theme.TEXT, font=fonts["body"]).pack(
                side="left", ipady=4, ipadx=6, padx=(int(round(8 * k)), 0))

        _entry_row("自动发送间隔 (ms)", self.interval_var)
        _entry_row("自动发送次数（0=不限）", self.times_var)

        chk = FlatCheck(wrap, "接收记录显示时间戳", self.timestamp_var,
                        font=fonts["small"], bg=theme.CARD,
                        command=self._on_timestamp_toggle)
        chk.pack(anchor="w", pady=(0, int(round(6 * k))))
        tk.Label(wrap, text="勾选「自动发送」后按间隔与次数循环发送当前输入内容",
                 bg=theme.CARD, fg=theme.FAINT, font=fonts["tiny"],
                 anchor="w").pack(fill="x")
        btn_row = tk.Frame(wrap, bg=theme.CARD)
        btn_row.pack(fill="x", pady=(int(round(10 * k)), 0))
        RoundButton(btn_row, text="关闭", style="Secondary.TButton",
                    command=self._close_send_options).pack(side="right")
        self._opts_dlg = dlg
        dlg.protocol("WM_DELETE_WINDOW", self._close_send_options)
        try:
            dlg.transient(self.winfo_toplevel())
        except tk.TclError:
            pass
        center_on_parent(dlg, self.winfo_toplevel(),
                         int(round(390 * k)), int(round(270 * k)))

    def _close_send_options(self) -> None:
        dlg = self._opts_dlg
        self._opts_dlg = None
        if dlg is not None and dlg.winfo_exists():
            dlg.destroy()

    def _on_timestamp_toggle(self) -> None:
        self.log_view.set_timestamp(bool(self.timestamp_var.get()))

    # ================================================================ 发送

    def _on_composer_change(self, has_text: bool) -> None:
        self._composer_has_text = bool(has_text)
        self._update_send_state()

    def _update_send_state(self, has_text: bool | None = None) -> None:
        text = self.composer.get_text()
        if has_text is None:
            has_text = bool(text.strip())
        self._composer_has_text = bool(has_text)
        ok = self.link.is_open and bool(has_text)
        if ok and self.send_hex.get():
            try:
                sp.parse_hex(text)
            except ValueError:
                ok = False
        if hasattr(self, "send_btn"):
            self.send_btn.set_enabled(ok)

    def _on_send_key(self, _event=None) -> str:
        self.send_once()
        return "break"

    def send_once(self) -> None:
        payload = self._build_payload()
        if payload is None:
            return
        if not self.link.is_open:
            self._set_status_hint("串口未打开，发送被忽略", theme.AMBER)
            return
        try:
            self.link.write(payload)
        except Exception as exc:
            self.log("err", f"发送失败：{exc}")
            self._set_status_hint(f"发送失败：{exc}", theme.RED)
            return
        self._after_sent(payload, self.send_hex.get())

    def _after_sent(self, data: bytes, is_hex: bool) -> None:
        if is_hex:
            shown = sp.format_hex(data)
        else:
            shown = data.decode("utf-8", errors="replace").rstrip("\r\n")
            shown = shown.replace("\r\n", " ↵ ").replace("\n", " ↵ ")
        if shown.strip():
            self.log_view.append("tx", shown)
        self._update_counts()

    def _build_payload(self) -> bytes | None:
        raw = self.composer.get_text()
        if not raw.strip():
            return None
        if self.send_hex.get():
            try:
                return sp.parse_hex(raw)
            except ValueError as exc:
                self.log("warn", f"HEX 格式错误：{exc}")
                self._set_status_hint(f"HEX 格式错误：{exc}", theme.RED)
                return None
        data = raw.encode("utf-8")
        # 自动换行：只在末尾确实没有换行符时补，避免重复
        if self.newline_var.get() and not data.endswith((b"\n", b"\r")):
            data += b"\r\n"
        return data

    def _preview(self, data: bytes, is_hex: bool = False) -> str:
        if is_hex:
            text = sp.format_hex(data)
        else:
            text = data.decode("utf-8", errors="replace").replace("\r", "\\r").replace("\n", "\\n")
        return text if len(text) <= 60 else text[:57] + "…"

    def _toggle_recv_hex(self) -> None:
        self.recv_hex.set(not self.recv_hex.get())
        self._refresh_format(reset_recv=True)

    def _toggle_send_hex(self) -> None:
        self.send_hex.set(not self.send_hex.get())
        self._refresh_format(reset_recv=False)

    def _refresh_format(self, reset_recv: bool = True, quiet: bool = False) -> None:
        """切换格式只影响后续数据；接收侧切换时把半行缓冲吐出来再重置解码器。"""
        if reset_recv:
            self._flush_partial()
            self._rx_buf = ""
            self._decoder.reset()
        self.recv_chip.set_active(bool(self.recv_hex.get()))
        self.send_chip.set_active(bool(self.send_hex.get()))
        self.composer.set_placeholder(
            "输入 HEX 字节，如 01 02 AB…" if self.send_hex.get()
            else "输入要发送的内容…")
        self._update_send_state()
        if not quiet:
            self.log("info", f"格式切换：接收 {'HEX' if self.recv_hex.get() else '文本'} · "
                             f"发送 {'HEX' if self.send_hex.get() else '文本'}（仅影响后续数据）")

    def _toggle_autoscroll(self) -> None:
        flag = not self.autoscroll_var.get()
        self.autoscroll_var.set(flag)
        self.auto_chip.set_variant("dark" if flag else "light")
        self.log_view.set_autoscroll(flag)

    # ---- 定时发送

    def _toggle_timer(self) -> None:
        if self.timer_var.get():
            if not self.link.is_open:
                self.timer_var.set(False)
                self._set_status_hint("请先打开串口再开启自动发送", theme.AMBER)
                return
            try:
                self._times_left = int(self.times_var.get())
            except ValueError:
                self._times_left = 0
            self._tick()
        else:
            self._stop_timer()

    def _stop_timer(self) -> None:
        self.timer_var.set(False)
        if self._timer_id:
            try:
                self.after_cancel(self._timer_id)
            except tk.TclError:
                pass
            self._timer_id = None

    def _tick(self) -> None:
        if not self._alive:
            return
        if not self.timer_var.get() or not self.link.is_open:
            self._stop_timer()
            return
        self.send_once()
        if self._times_left > 0:
            self._times_left -= 1
            if self._times_left == 0:
                self._stop_timer()
                self.log("info", "自动发送已完成设定次数")
                return
        try:
            interval = max(20, int(self.interval_var.get()))
        except ValueError:
            interval = 1000
        self._timer_id = self.after(interval, self._tick)

    # ================================================================ 接收

    def _poll(self) -> None:
        if not self._alive:
            return
        try:
            if self.link.is_open:
                self.link.drain(self._on_rx)
                self._flush_partial()
                if self.link.error:
                    err = self.link.error
                    self.link.error = ""
                    self.log("err", f"串口读取异常：{err}")
                    self._close_link("连接已丢失", f"连接已丢失：{err}")
            self._update_counts()
            self._info_tick += 1
            if self._info_tick % 10 == 0 and self._adv_dialog is not None:
                self._refresh_modem_ui()
            self._port_tick += 1
            if self._port_tick % 20 == 0:
                ports = sp.available_ports()
                if self.link.is_open and self._open_port:
                    if self._open_port in [dev for dev, _ in ports]:
                        self._port_miss = 0
                    else:
                        self._port_miss += 1
                        if self._port_miss >= 2:
                            self.log("warn", f"{self._open_port} 已拔出，串口自动断开")
                            self._port_miss = 0
                            self._close_link("设备已拔出", "设备已拔出 · 重新插上后点击按钮重新打开")
                self._apply_ports(ports, silent=True)
        except Exception as exc:
            self.log("err", f"串口轮询异常：{exc}")
        if self._alive:
            self._poll_id = self.after(60, self._poll)

    def _on_rx(self, chunk: bytes) -> None:
        if self.recv_hex.get():
            self.log_view.append("rx", sp.format_hex(chunk))
            return
        text = self._decoder.feed(chunk)
        if not text:
            return
        self._rx_buf += text
        self._rx_last = time.time()
        self._emit_lines()
        if len(self._rx_buf) > 4000:      # 长时间没有换行的异常数据，别憋着
            self._flush_partial()

    def _emit_lines(self) -> None:
        while True:
            idx = self._rx_buf.find("\n")
            if idx < 0:
                return
            line = self._rx_buf[:idx].rstrip("\r")
            self._rx_buf = self._rx_buf[idx + 1:]
            if line.strip():
                self.log_view.append("rx", line)

    def _flush_partial(self) -> None:
        """没有换行结尾的半行（比如 "R0" 提示符），静默一小会儿就单独成行。"""
        if not self._rx_buf:
            return
        if time.time() - self._rx_last < self.RX_IDLE_FLUSH:
            return
        line = self._rx_buf.rstrip("\r\n")
        self._rx_buf = ""
        if line.strip():
            self.log_view.append("rx", line)

    def _update_counts(self) -> None:
        if hasattr(self, "tx_lbl"):
            self.tx_lbl.configure(text=f"Tx: {self.link.tx_bytes} Bytes")
            self.rx_lbl.configure(text=f"Rx: {self.link.rx_bytes} Bytes")

    def _clear_recv(self) -> None:
        self.log_view.clear()
        self._rx_buf = ""
        self._rx_last = 0.0
        if self.search_box.get():
            self.search_box.clear()

    # ================================================================ 搜索

    def _on_search_change(self, term: str) -> None:
        term = (term or "").strip()
        self._search_term = term
        if not term:
            self.log_view.search("")
            self._restore_status_message()
            return
        count = self.log_view.search(term)
        if count:
            self._set_status_hint(f"搜索「{term}」：{count} 处匹配 · Enter 跳到下一处")
        else:
            self._set_status_hint(f"未找到「{term}」", theme.AMBER)

    def _on_search_submit(self, term: str) -> None:
        term = (term or "").strip()
        if not term:
            return
        if self.log_view.hit_count == 0:
            count = self.log_view.search(term)
            if not count:
                self._set_status_hint(f"未找到「{term}」", theme.AMBER)
                return
        idx = self.log_view.next_hit()
        if idx >= 0:
            self._set_status_hint(
                f"搜索「{term}」：第 {idx + 1} / {self.log_view.hit_count} 处")

    # ================================================================ 导出 / 发送文件

    def _export_records(self) -> None:
        content = self.log_view.export_text()
        if not content:
            self._set_status_hint("还没有可导出的收发记录", theme.AMBER)
            return
        path = filedialog.asksaveasfilename(
            title="导出接收记录", defaultextension=".txt",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fp:
                fp.write(content + "\n")
        except OSError as exc:
            self.log("err", f"导出失败：{exc}")
            self._set_status_hint(f"导出失败：{exc}", theme.RED)
            return
        n = len(self.log_view.records)
        self.log("ok", f"串口记录已导出：{path}")
        self._set_status_hint(f"已导出 {n} 条记录")

    def _send_file(self) -> None:
        if self._file_job is not None:
            return
        if not self.link.is_open:
            self._set_status_hint("请先打开串口再发送文件", theme.AMBER)
            return
        path = filedialog.askopenfilename(title="选择要发送的文件")
        if not path:
            return
        try:
            with open(path, "rb") as fp:
                data = fp.read()
        except OSError as exc:
            self.log("err", f"读取文件失败：{exc}")
            self._set_status_hint(f"读取文件失败：{exc}", theme.RED)
            return
        if not data:
            self._set_status_hint("文件为空，未发送", theme.AMBER)
            return
        self._file_bytes = data
        self._file_pos = 0
        self._file_name = str(path).replace("\\", "/").split("/")[-1]
        self.file_chip.set_enabled(False)
        self._set_status_hint(f"正在发送文件 {self._file_name}（{len(data)} 字节）…")
        self._pump_file()

    def _pump_file(self) -> None:
        self._file_job = None
        if not self._alive:
            return
        if not self.link.is_open:
            self._finish_file(False, "串口已断开，文件发送中止")
            return
        chunk = self._file_bytes[self._file_pos:self._file_pos + 4096]
        try:
            self.link.write(chunk)
        except Exception as exc:
            self._finish_file(False, f"文件发送失败：{exc}")
            return
        self._file_pos += len(chunk)
        if self._file_pos >= len(self._file_bytes):
            self._finish_file(True, f"文件已发送：{self._file_name}（{len(self._file_bytes)} 字节）")
            return
        self._file_job = self.after(20, self._pump_file)

    def _finish_file(self, ok: bool, msg: str) -> None:
        self._file_job = None
        self._file_bytes = b""
        self._file_pos = 0
        self.file_chip.set_enabled(True)
        self._update_counts()
        self.log("ok" if ok else "err", msg)
        self.log_view.append_sys(msg)
        self._set_status_hint(msg, theme.GREEN if ok else theme.RED)

    # ================================================================ 快捷输入

    def _save_qc(self) -> bool:
        try:
            qc.save(self.qc_data)
            return True
        except OSError as exc:
            self.log("err", f"快捷命令保存失败：{exc}")
            self._set_status_hint(f"快捷命令保存失败：{exc}", theme.RED)
            return False

    def _on_group_change(self, gid: str) -> None:
        self._save_qc()

    def _on_group_add(self) -> None:
        dlg = NameDialog(self, self.fonts, "新建分组", "分组名称：")
        name = dlg.result
        if not name:
            return
        group = qc.add_group(self.qc_data, name)
        self.qc_data["active_group"] = group["id"]
        self.quick_panel.active_group = group["id"]
        self._save_qc()
        self.quick_panel.reload()
        self.log("info", f"已新建快捷分组：{name}")

    def _on_cmd_add(self) -> None:
        gid = self.quick_panel.active_group
        if not gid:
            return
        dlg = CommandDialog(self, self.fonts, "新增命令")
        if not dlg.result:
            return
        cmd = qc.add_command(self.qc_data, gid, dlg.result["title"],
                             dlg.result["mode"], dlg.result["payload"])
        if cmd is not None:
            self._save_qc()
            self.quick_panel.reload()
            self.log("ok", f"已新增快捷命令：{cmd['title']}")

    def _on_cmd_fill(self, cmd: dict) -> None:
        want_hex = cmd.get("mode") == qc.MODE_HEX
        self.composer.set_text(cmd.get("payload", ""))
        if bool(self.send_hex.get()) != want_hex:
            self.send_hex.set(want_hex)
            self._refresh_format(reset_recv=False, quiet=True)
        self.composer.focus_end()
        self._update_send_state(True)
        self._set_status_hint(f"已填入快捷命令「{cmd.get('title', '')}」")

    def _encode_command(self, cmd: dict) -> tuple[bytes | None, bool, str]:
        is_hex = cmd.get("mode") == qc.MODE_HEX
        payload = cmd.get("payload", "")
        try:
            if is_hex:
                data = sp.parse_hex(payload)
            else:
                data = payload.encode("utf-8")
                if self.newline_var.get() and not data.endswith((b"\n", b"\r")):
                    data += b"\r\n"
        except ValueError as exc:
            return None, is_hex, str(exc)
        if not data:
            return None, is_hex, "内容为空"
        return data, is_hex, ""

    def _on_cmd_send(self, cmd: dict) -> None:
        if not self.link.is_open:
            self._set_status_hint("串口未打开，无法发送快捷命令", theme.AMBER)
            return
        data, is_hex, err = self._encode_command(cmd)
        if data is None:
            self.log("warn", f"快捷命令无法发送：{err}")
            self._set_status_hint(f"快捷命令无法发送：{err}", theme.AMBER)
            return
        try:
            self.link.write(data)
        except Exception as exc:
            self.log("err", f"快捷命令发送失败：{exc}")
            self._set_status_hint(f"快捷命令发送失败：{exc}", theme.RED)
            return
        shown = sp.format_hex(data) if is_hex else cmd.get("payload", "").strip()
        self.log_view.append("tx", shown)
        self._update_counts()
        self._set_status_hint(
            f"已发送快捷命令「{cmd.get('title', '')}」· {len(data)} 字节")

    def _on_cmd_more(self, cmd: dict, anchor: tk.Misc) -> None:
        gid = self.quick_panel.active_group
        if not gid:
            return
        menu = tk.Menu(self, tearoff=0, bg=theme.CARD, fg=theme.TEXT,
                       activebackground=theme.SOFT, activeforeground=theme.TEXT,
                       bd=0, relief="flat", activeborderwidth=0,
                       font=self.fonts["small"])
        menu.add_command(label="编辑…", command=lambda: self._edit_command(gid, cmd))
        menu.add_command(label="复制一条", command=lambda: self._duplicate_command(gid, cmd))
        menu.add_separator()
        menu.add_command(label="删除", command=lambda: self._delete_command(gid, cmd))
        try:
            menu.tk_popup(anchor.winfo_rootx(),
                          anchor.winfo_rooty() + anchor.winfo_height() + 2)
        finally:
            try:
                menu.grab_release()
            except tk.TclError:
                pass

    def _edit_command(self, gid: str, cmd: dict) -> None:
        dlg = CommandDialog(self, self.fonts, "编辑命令", initial=cmd)
        if not dlg.result:
            return
        qc.update_command(self.qc_data, gid, cmd["id"], dlg.result["title"],
                          dlg.result["mode"], dlg.result["payload"])
        self._save_qc()
        self.quick_panel.reload()
        self.log("ok", f"已更新快捷命令：{dlg.result['title']}")

    def _duplicate_command(self, gid: str, cmd: dict) -> None:
        new_cmd = qc.add_command(self.qc_data, gid, cmd.get("title", "") + " 副本",
                                 cmd.get("mode", qc.MODE_TEXT), cmd.get("payload", ""))
        if new_cmd is not None:
            self._save_qc()
            self.quick_panel.reload()
            self.log("info", f"已复制快捷命令：{new_cmd['title']}")

    def _delete_command(self, gid: str, cmd: dict) -> None:
        if not messagebox.askyesno(
                "删除命令", f"确定删除快捷命令「{cmd.get('title', '')}」？",
                parent=self.winfo_toplevel()):
            return
        if qc.delete_command(self.qc_data, gid, cmd.get("id", "")):
            self._save_qc()
            self.quick_panel.reload()
            self.log("info", f"已删除快捷命令：{cmd.get('title', '')}")

    def _open_quick_more_menu(self) -> None:
        menu = tk.Menu(self, tearoff=0, bg=theme.CARD, fg=theme.TEXT,
                       activebackground=theme.SOFT, activeforeground=theme.TEXT,
                       bd=0, relief="flat", activeborderwidth=0,
                       font=self.fonts["small"])
        menu.add_command(label="新建分组…", command=self._on_group_add)
        menu.add_separator()
        menu.add_command(label="恢复默认命令", command=self._restore_quick_defaults)
        btn = self.quick_more_btn
        try:
            menu.tk_popup(btn.winfo_rootx() - int(round(60 * self._k)),
                          btn.winfo_rooty() + btn.winfo_height() + 2)
        finally:
            try:
                menu.grab_release()
            except tk.TclError:
                pass

    def _restore_quick_defaults(self) -> None:
        if not messagebox.askyesno(
                "恢复默认命令", "将丢弃自定义的快捷命令并恢复为示例数据，继续吗？",
                parent=self.winfo_toplevel()):
            return
        self.qc_data = qc.defaults()
        self.quick_panel.active_group = None
        self._save_qc()
        self.quick_panel.load(self.qc_data)
        self.log("info", "快捷命令已恢复为默认示例")

    # ================================================================ 顶栏 / 标签提示

    def _on_view_disabled(self, index: int) -> None:
        name = _VIEW_NAMES[index] if 0 <= index < len(_VIEW_NAMES) else ""
        self._set_status_hint(f"「{name}」视图规划中，当前使用「终端」视图")

    def _on_side_tab_disabled(self, index: int) -> None:
        self._set_status_hint("蓝牙连接暂未支持，当前仅支持串口", theme.AMBER)

    # ================================================================ 状态存取

    def get_state(self) -> dict:
        return {
            "port": self.port_var.get(),
            "baud": self.baud_var.get(),
            "databits": self.databits_var.get(),
            "stopbits": self.stopbits_var.get(),
            "parity": self.parity_var.get(),
            "flow": self.flow_var.get(),
            "reset_mode": self.reset_mode_var.get(),
            "recv_hex": bool(self.recv_hex.get()),
            "send_hex": bool(self.send_hex.get()),
            "autoscroll": bool(self.autoscroll_var.get()),
            "timestamp": bool(self.timestamp_var.get()),
            "newline": bool(self.newline_var.get()),
            "interval": str(self.interval_var.get()),
            "times": str(self.times_var.get()),
        }

    def set_state(self, data: dict) -> None:
        if not isinstance(data, dict):
            return
        for key, var in (("port", self.port_var), ("baud", self.baud_var),
                         ("databits", self.databits_var), ("stopbits", self.stopbits_var),
                         ("parity", self.parity_var), ("flow", self.flow_var),
                         ("reset_mode", self.reset_mode_var)):
            value = data.get(key)
            if isinstance(value, str) and value:
                if key == "reset_mode":
                    value = sp.RESET_ALIASES.get(value, value)
                var.set(value)
        legacy = data.get("hex_mode")
        recv = data.get("recv_hex", legacy if isinstance(legacy, bool) else None)
        send = data.get("send_hex", legacy if isinstance(legacy, bool) else None)
        if isinstance(recv, bool):
            self.recv_hex.set(recv)
        if isinstance(send, bool):
            self.send_hex.set(send)
        for key, var in (("autoscroll", self.autoscroll_var),
                         ("timestamp", self.timestamp_var),
                         ("newline", self.newline_var)):
            value = data.get(key)
            if isinstance(value, bool):
                var.set(value)
        for key, var in (("interval", self.interval_var), ("times", self.times_var)):
            value = data.get(key)
            if isinstance(value, (str, int)) and str(value).strip():
                var.set(str(value))
        self.auto_chip.set_variant("dark" if self.autoscroll_var.get() else "light")
        self.log_view.set_autoscroll(bool(self.autoscroll_var.get()))
        self.log_view.set_timestamp(bool(self.timestamp_var.get()))
        self._refresh_format(reset_recv=True, quiet=True)
        self._sync_connection_ui()

    def shutdown(self) -> None:
        self._alive = False
        self._stop_timer()
        if self._poll_id is not None:
            try:
                self.after_cancel(self._poll_id)
            except tk.TclError:
                pass
            self._poll_id = None
        if self._file_job is not None:
            try:
                self.after_cancel(self._file_job)
            except tk.TclError:
                pass
            self._file_job = None
        if self._adv_job is not None:
            try:
                self.after_cancel(self._adv_job)
            except tk.TclError:
                pass
            self._adv_job = None
        self.link.close()
