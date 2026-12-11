"""串口助手页：左侧连接参数，右侧对话式收发（每条消息一个气泡）。

布局参考聊天式串口工具：参数集中在左边，右边从上到下是
消息区 → 状态条 → 输入区；接收按行拆成气泡，发送默认补 CRLF。
"""
from __future__ import annotations

import time
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

from app.core import serial_port as sp
from app.ui import theme
from app.ui.flatcheck import FlatCheck
from app.ui.flatradio import FlatRadio
from app.ui.roundbutton import RoundButton
from app.ui.roundcard import RoundCard, draw_round_rect, scale_factor

# 微信聊天配色：会话区浅灰、收到白气泡、发出绿气泡
WX_BG = "#ededed"
WX_RX_BG = "#ffffff"
WX_TX_BG = "#95ec69"
WX_TEXT = "#1a1a1a"
WX_TIME = "#b2b2b2"
WX_AV_RX = "#dfe3ea"
WX_AV_RX_TXT = "#5b6472"
WX_AV_TX = "#c9f2ad"
WX_AV_TX_TXT = "#2f6b1e"


class SerialPanel(tk.Frame):
    MAX_MESSAGES = 400          # 超过就丢最旧的，避免长时间跑内存涨飞
    MAX_TEXT = 2000             # 单条消息最多显示的字符数
    RX_IDLE_FLUSH = 0.18        # 没有换行时，静默这么久就把半行吐出来（应对 "R0" 这类提示符）

    def __init__(self, master: tk.Misc, fonts: dict, log) -> None:
        super().__init__(master, bg=theme.BG)
        self.fonts = fonts
        self.log = log
        self.link = sp.SerialLink()
        self._k = scale_factor(self)
        self._decoder = sp.IncrementalTextDecoder()

        self._rx_buf = ""
        self._rx_last = 0.0
        self._messages: list[dict] = []
        self._seq = 0
        self._y = 0
        self._chat_w = 0
        self._render_job: str | None = None
        self._placeholder = "未连接 · 选择串口后点「打开串口」"

        self._timer_id: str | None = None
        self._times_left = 0
        self._open_port = ""
        self._port_map: dict[str, str] = {}
        self._port_tick = 0
        self._port_miss = 0
        self._info_tick = 0

        # ---- 连接参数
        self.port_var = tk.StringVar()
        self.baud_var = tk.StringVar(value="115200")
        self.databits_var = tk.StringVar(value="8")
        self.stopbits_var = tk.StringVar(value="1")
        self.parity_var = tk.StringVar(value="无校验")
        self.flow_var = tk.StringVar(value="无")
        self.reset_mode_var = tk.StringVar(value="DTR")
        self.state_var = tk.StringVar(value="未连接")

        # ---- 显示与发送选项：换行默认开，符合"发送消息默认换行"
        # 收发共用一个格式开关：同一时刻要么文本、要么 HEX，少一个开关少一处歧义
        self.hex_mode = tk.BooleanVar(value=False)
        self.newline_var = tk.BooleanVar(value=True)
        self._autoscroll = tk.BooleanVar(value=True)
        self._timestamp = tk.BooleanVar(value=True)
        self.timer_var = tk.BooleanVar(value=False)
        self.count_var = tk.StringVar(value="Rx 0 B · Tx 0 B")

        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        self._build_sidebar()
        self._build_main()
        self.refresh_ports()
        self.after(40, self._poll)

    # ------------------------------------------------------------ 左侧参数栏

    def _field_row(self, parent: tk.Misc, text: str) -> tk.Frame:
        """紧凑一行：标签在左、控件在右（侧栏矮一点，日志展开时也放得下）。"""
        row = tk.Frame(parent, bg=theme.CARD)
        row.pack(fill="x", pady=(4, 0))
        tk.Label(row, text=text, bg=theme.CARD, fg=theme.MUTED, width=6, anchor="w",
                 font=self.fonts["small"]).pack(side="left")
        return row

    def _build_sidebar(self) -> None:
        # 250px（1x 设计稿 188）：只放控件，省下的宽度全给消息区
        self.columnconfigure(0, minsize=int(round(210 * self._k)))
        card = RoundCard(self, radius=12)
        card.grid(row=0, column=0, sticky="nsew", padx=(16, 8), pady=10)
        # 页面被日志挤矮时（或窗口拉小），侧栏能滚，不会被裁掉
        scroll = ScrollArea(card.inner, bg=theme.CARD)
        scroll.pack(fill="both", expand=True)
        body = tk.Frame(scroll.inner, bg=theme.CARD)
        body.pack(fill="both", expand=True, padx=10, pady=10)

        head = tk.Frame(body, bg=theme.CARD)
        head.pack(fill="x")
        tk.Frame(head, bg=theme.ACCENT, width=3, height=15).pack(side="left", padx=(0, 8))
        tk.Label(head, text="串口连接", bg=theme.CARD, fg=theme.TEXT,
                 font=(self.fonts["family"], 10, "bold")).pack(side="left")

        row = self._field_row(body, "串口")
        RoundButton(row, text="刷新", style="Mini.TButton", width=4,
                    command=self.refresh_ports).pack(side="right")
        self.port_box = ttk.Combobox(row, textvariable=self.port_var, state="readonly",
                                     width=6)
        self.port_box.pack(side="left", fill="x", expand=True, padx=(0, 6))

        row = self._field_row(body, "波特率")
        ttk.Combobox(row, textvariable=self.baud_var, values=sp.BAUD_RATES,
                     width=9).pack(side="left", fill="x", expand=True)

        self.btn_open = RoundButton(body, text="打开串口", style="Primary.TButton",
                                    command=self.toggle_port)
        self.btn_open.pack(fill="x", pady=(8, 3))

        self.state_label = tk.Label(body, textvariable=self.state_var, bg=theme.CARD,
                                    fg=theme.MUTED, font=self.fonts["small"],
                                    anchor="w", justify="left",
                                    wraplength=int(round(190 * self._k)))
        self.state_label.pack(fill="x")

        # ---- 高级设置：位宽 / 流控 / 控制线 / 复位，默认收起
        self.adv = FoldSection(body, "高级设置", self.fonts,
                               on_toggle=self._sync_info_visible)
        self.adv.pack(fill="x", pady=(8, 0))
        self._build_advanced(self.adv.content)

        # ---- 连接信息：吃掉侧栏剩余高度
        self._build_info(body)

    def _sync_info_visible(self, expanded: bool) -> None:
        """展开高级参数时先收起「连接信息」，窄侧栏才装得下所有控件。"""
        box = getattr(self, "info_box", None)
        if box is None:
            return
        if expanded and box.winfo_manager():
            box.pack_forget()
        elif not expanded and not box.winfo_manager():
            box.pack(fill="both", expand=True, pady=(8, 0))

    def _build_advanced(self, parent: tk.Frame) -> None:
        # 侧栏只有 250px：位宽三项竖排，横排三个下拉会被裁字
        for text, var, values in (
                ("数据位", self.databits_var, sp.DATA_BITS),
                ("校验位", self.parity_var, list(sp.PARITIES)),
                ("停止位", self.stopbits_var, sp.STOP_BITS)):
            row = self._field_row(parent, text)
            ttk.Combobox(row, textvariable=var, values=values, state="readonly",
                         width=6).pack(side="left", fill="x", expand=True)

        row = self._field_row(parent, "流控")
        ttk.Combobox(row, textvariable=self.flow_var, values=list(sp.FLOW_MODES),
                     state="readonly", width=6).pack(side="left", fill="x", expand=True)

        row = tk.Frame(parent, bg=theme.CARD)
        row.pack(fill="x", pady=(8, 0))
        self.dtr_var = tk.BooleanVar(value=True)
        self.rts_var = tk.BooleanVar(value=True)
        self.dtr_check = FlatCheck(row, "DTR", self.dtr_var, font=self.fonts["small"],
                                   bg=theme.CARD, command=self._apply_control_lines)
        self.dtr_check.pack(side="left")
        self.rts_check = FlatCheck(row, "RTS", self.rts_var, font=self.fonts["small"],
                                   bg=theme.CARD, command=self._apply_control_lines)
        self.rts_check.pack(side="left", padx=(14, 0))

        # 复位行：标签与其他行同宽保持对齐；按钮用 Mini 样式，给下拉留够显示空间
        row = self._field_row(parent, "复位")
        ttk.Button(row, text="复位", style="Tiny.TButton", width=3,
                   command=self._pulse_reset).pack(side="right")
        ttk.Combobox(row, textvariable=self.reset_mode_var, values=list(sp.RESET_MODES),
                     state="readonly", width=10).pack(side="left", fill="x",
                                                     expand=True, padx=(0, 4))

    def _build_info(self, body: tk.Frame) -> None:
        """连接信息：收发计数 + 输出线/输入线电平 + 设备描述，填满侧栏下方空白。"""
        self.info_box = box = tk.Frame(body, bg=theme.CARD)
        box.pack(fill="both", expand=True, pady=(8, 0))
        tk.Frame(box, bg=theme.BORDER, height=1).pack(fill="x", pady=(0, 8))

        tk.Label(box, text="连接信息", bg=theme.CARD, fg=theme.MUTED,
                 font=(self.fonts["family"], 8), anchor="w").pack(fill="x")

        self.info_count_var = tk.StringVar(value="Rx 0 B · Tx 0 B")
        tk.Label(box, textvariable=self.info_count_var, bg=theme.CARD, fg=theme.TEXT,
                 font=self.fonts["small"], anchor="w").pack(fill="x", pady=(5, 0))

        self.info_out_var = tk.StringVar(value="DTR 高 · RTS 高")
        tk.Label(box, textvariable=self.info_out_var, bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"], anchor="w").pack(fill="x", pady=(2, 0))

        self.info_in_var = tk.StringVar(value="CTS — · DSR —")
        tk.Label(box, textvariable=self.info_in_var, bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"], anchor="w").pack(fill="x", pady=(2, 0))

        # 提示只在真的有问题时出现（例如流控开着但 CTS 一直是低）
        self.info_hint_var = tk.StringVar(value="")
        self.info_hint = tk.Label(box, textvariable=self.info_hint_var, bg=theme.CARD,
                                  fg=theme.AMBER, font=(self.fonts["family"], 8),
                                  anchor="w", justify="left",
                                  wraplength=int(round(185 * self._k)))

    def _refresh_info(self) -> None:
        if not hasattr(self, "info_count_var"):
            return
        self.info_count_var.set(f"Rx {self.link.rx_bytes} B · Tx {self.link.tx_bytes} B")

        rts_text = ("驱动" if sp.FLOW_MODES.get(self.flow_var.get()) == "rtscts"
                    else ("高" if self.rts_var.get() else "低"))
        self.info_out_var.set(
            f"DTR {'高' if self.dtr_var.get() else '低'} · RTS {rts_text}")

        hint = ""
        if self.link.is_open:
            status = self.link.modem_status()
            self.info_in_var.set(
                f"CTS {'高' if status['cts'] else '低'} · "
                f"DSR {'高' if status['dsr'] else '低'}")
            if (sp.FLOW_MODES.get(self.flow_var.get()) == "rtscts"
                    and not status["cts"]):
                hint = "CTS 一直为低：硬件流控下发送会超时，建议把流控改成「无」"
        else:
            self.info_in_var.set("CTS — · DSR —")
        if hasattr(self, "info_hint_var"):
            self.info_hint_var.set(hint)
            if hint and not self.info_hint.winfo_manager():
                self.info_hint.pack(fill="x", pady=(6, 0))
            elif not hint and self.info_hint.winfo_manager():
                self.info_hint.pack_forget()



    # ------------------------------------------------------------ 右侧

    def _build_main(self) -> None:
        main = tk.Frame(self, bg=theme.BG)
        main.grid(row=0, column=1, sticky="nsew", padx=(8, 16), pady=16)
        main.columnconfigure(0, weight=1)
        main.rowconfigure(0, weight=1)
        self._build_chat(main)
        self._build_bar(main)
        self._build_input(main)

    def _build_chat(self, parent: tk.Frame) -> None:
        card = RoundCard(parent, radius=12)
        card.grid(row=0, column=0, sticky="nsew")
        body = tk.Frame(card.inner, bg=theme.CARD)
        body.pack(fill="both", expand=True, padx=10, pady=10)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)

        self.chat = tk.Canvas(body, bg=WX_BG, highlightthickness=0, bd=0,
                              width=200, height=1)
        self.chat.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(body, orient="vertical", command=self.chat.yview)
        sb.grid(row=0, column=1, sticky="ns", padx=(6, 0))
        self.chat.configure(yscrollcommand=sb.set)
        self.chat.bind("<Configure>", self._on_chat_resize)
        self.chat.bind("<MouseWheel>", self._on_wheel)
        self.chat.bind("<Button-4>", lambda _e: self.chat.yview_scroll(-3, "units"))
        self.chat.bind("<Button-5>", lambda _e: self.chat.yview_scroll(3, "units"))

    def _build_bar(self, parent: tk.Frame) -> None:
        bar = tk.Frame(parent, bg=theme.BG)
        bar.grid(row=1, column=0, sticky="ew", pady=(8, 6))

        self.fmt_label = tk.Label(bar, text="格式", bg=theme.BG, fg=theme.MUTED,
                                  font=self.fonts["small"])
        self.fmt_label.pack(side="left", padx=(2, 6))
        FlatRadio(bar, "文本", self.hex_mode, False, font=self.fonts["small"], width=4,
                  bg=theme.BG, command=self._refresh_format).pack(side="left")
        FlatRadio(bar, "HEX", self.hex_mode, True, font=self.fonts["small"], width=4,
                  bg=theme.BG, command=self._refresh_format).pack(side="left", padx=(4, 0))

        self.count_label = tk.Label(bar, textvariable=self.count_var, bg=theme.BG,
                                    fg=theme.MUTED, font=self.fonts["small"])
        self.count_label.pack(side="left", padx=(12, 0))

        RoundButton(bar, text="保存", style="Mini.TButton",
                    command=self._save_recv).pack(side="right")
        RoundButton(bar, text="复制", style="Mini.TButton",
                    command=self._copy_recv).pack(side="right", padx=(6, 0))
        RoundButton(bar, text="清空", style="Mini.TButton",
                    command=self._clear_recv).pack(side="right", padx=(6, 0))
        FlatCheck(bar, "时间戳", self._timestamp, font=self.fonts["small"],
                  bg=theme.BG).pack(side="right", padx=(10, 10))
        FlatCheck(bar, "自动滚动", self._autoscroll, font=self.fonts["small"],
                  bg=theme.BG).pack(side="right")
        bar.bind("<Configure>", self._fit_bar)

    def _fit_input(self, event) -> None:
        """窄窗口先把「次数」整组收起，保证发送按钮和 CRLF 不被挤掉。"""
        narrow = event.width < int(round(700 * self._k))
        shown = bool(self.times_box.winfo_manager())
        if narrow and shown:
            self.times_box.pack_forget()
        elif not narrow and not shown:
            self.times_box.pack(side="left")

    def _fit_bar(self, event) -> None:
        """窄窗口依次收起 Rx/Tx 计数、「格式」标签，保证复选框与按钮不被挤出。"""
        # 阈值按 DPI 折算：界面整体放大后控件更宽，阈值不跟着放大就会重叠
        narrow = event.width < int(round(820 * self._k))
        shown = bool(self.count_label.winfo_manager())
        if narrow and shown:
            self.count_label.pack_forget()
        elif not narrow and not shown:
            self.count_label.pack(side="left", padx=(12, 0))

        tight = event.width < int(round(700 * self._k))
        tag_shown = bool(self.fmt_label.winfo_manager())
        if tight and tag_shown:
            self.fmt_label.pack_forget()
        elif not tight and not tag_shown:
            self.fmt_label.pack(side="left", padx=(2, 6))

    def _build_input(self, parent: tk.Frame) -> None:
        card = RoundCard(parent, radius=12)
        card.grid(row=2, column=0, sticky="ew")
        body = tk.Frame(card.inner, bg=theme.CARD)
        body.pack(fill="x", padx=12, pady=10)

        head = tk.Frame(body, bg=theme.CARD)
        head.pack(fill="x")
        tk.Frame(head, bg=theme.ACCENT, width=3, height=15).pack(side="left", padx=(0, 8))
        tk.Label(head, text="发送", bg=theme.CARD, fg=theme.TEXT,
                 font=(self.fonts["family"], 10, "bold")).pack(side="left")
        # 格式开关在工具条上，这里放个小标签提示当前生效的格式，省得来回看
        self.mode_chip = tk.Label(head, text="文本", bg=theme.ACCENT_SOFT, fg=theme.ACCENT,
                                  font=(self.fonts["family"], 8), padx=6)
        self.mode_chip.pack(side="left", padx=(8, 0))
        tk.Label(head, text="Enter 发送 · Shift+Enter 换行", bg=theme.CARD,
                 fg=theme.MUTED, font=(self.fonts["family"], 8)).pack(side="right")
        RoundButton(head, text="清空", style="Mini.TButton", width=4,
                    command=self._clear_send).pack(side="right", padx=(0, 10))

        wrap = tk.Frame(body, bg="#fbfcfe", highlightbackground=theme.BORDER,
                        highlightthickness=1)
        wrap.pack(fill="x", pady=(8, 0))
        self.send_text = tk.Text(wrap, height=2, wrap="word", bg="#fbfcfe", fg=theme.TEXT,
                                 font=self.fonts["log"], relief="flat", padx=10, pady=8,
                                 insertbackground=theme.TEXT, spacing1=1, spacing3=1)
        self.send_text.pack(fill="x")
        self.send_text.bind("<Return>", self._on_send_key)
        self.send_text.bind("<KP_Enter>", self._on_send_key)

        foot = tk.Frame(body, bg=theme.CARD)
        foot.pack(fill="x", pady=(8, 0))
        RoundButton(foot, text="发送", style="Wx.TButton", width=5,
                    command=self.send_once).pack(side="right")
        self.times_box = tk.Frame(foot, bg=theme.CARD)
        self.timer_chk = FlatCheck(foot, "自动发送  间隔(ms)", self.timer_var,
                                   font=self.fonts["small"], command=self._toggle_timer)
        self.timer_chk.pack(side="left")
        self.interval_var = tk.StringVar(value="1000")
        ttk.Entry(foot, textvariable=self.interval_var, width=6).pack(side="left", padx=(6, 10))
        self.times_box.pack(side="left")
        tk.Label(self.times_box, text="次数", bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"]).pack(side="left")
        self.times_var = tk.StringVar(value="0")
        ttk.Entry(self.times_box, textvariable=self.times_var, width=4).pack(side="left", padx=(6, 0))
        tk.Label(self.times_box, text="0=不限", bg=theme.CARD, fg=theme.MUTED,
                 font=(self.fonts["family"], 8)).pack(side="left", padx=(4, 0))
        FlatCheck(foot, "末尾加 CRLF", self.newline_var,
                  font=self.fonts["small"]).pack(side="left", padx=(14, 0))
        foot.bind("<Configure>", self._fit_input)

    # ------------------------------------------------------------ 消息气泡

    def _msg_font(self, mono: bool) -> tuple[str, int]:
        return self.fonts["log"] if mono else self.fonts["body"]

    def _margins(self) -> tuple[int, int]:
        return int(round(14 * self._k)), int(round(10 * self._k))

    def _stamp(self) -> str:
        now = datetime.now()
        return now.strftime("%H:%M:%S.") + f"{now.microsecond // 1000:03d}"

    def _chat_width(self) -> int:
        w = self.chat.winfo_width()
        return w if w > 50 else max(self.winfo_width() - int(260 * self._k), 320)

    def _add_message(self, kind: str, text: str, mono: bool = False) -> None:
        text = text.rstrip("\r\n")
        if not text.strip():
            return
        if len(text) > self.MAX_TEXT:
            text = text[: self.MAX_TEXT - 1] + "…"
        self._placeholder = ""
        self.chat.delete("placeholder")
        if not self._messages:
            self._y = int(round(10 * self._k))
        msg = {"id": self._seq, "kind": kind, "text": text,
               "stamp": self._stamp(), "mono": mono}
        self._seq += 1
        self._messages.append(msg)
        if len(self._messages) > self.MAX_MESSAGES:
            self._messages = self._messages[-self.MAX_MESSAGES:]
            self._render_all()
            return
        self._draw_message(msg)
        self._update_scrollregion()
        if self._autoscroll.get():
            self.chat.yview_moveto(1.0)

    def _draw_avatar(self, x: float, y: float, kind: str, tag: str) -> None:
        size = int(round(34 * self._k))
        rx = kind == "rx"
        draw_round_rect(self.chat, x, y, x + size, y + size, int(round(6 * self._k)),
                        WX_AV_RX if rx else WX_AV_TX, "", 0, tags=(tag + "a",))
        self.chat.create_text(x + size / 2, y + size / 2, text="板" if rx else "我",
                              fill=WX_AV_RX_TXT if rx else WX_AV_TX_TXT,
                              font=(self.fonts["family"], 9), tags=(tag + "a",))

    def _draw_message(self, msg: dict) -> None:
        """一条消息：头像 + 气泡 + 小三角，接收在左（白）、发送在右（绿）。"""
        wx = self._chat_width()
        k = self._k
        margin = int(round(12 * k))
        gap = int(round(10 * k))
        avatar = int(round(34 * k))
        gap_av = int(round(7 * k))
        pad_x = int(round(11 * k))
        pad_y = int(round(7 * k))
        tail = int(round(6 * k))
        rx = msg["kind"] == "rx"
        tag = f"m{msg['id']}"

        if self._timestamp.get():
            self.chat.create_text(wx / 2, self._y, text=msg["stamp"], anchor="n",
                                  fill=WX_TIME, font=(self.fonts["family"], 8), tags=(tag,))
            self._y += int(round(15 * k))

        max_text = max(120, int(wx * 0.62) - 2 * pad_x)
        item = self.chat.create_text(0, 0, text=msg["text"], anchor="nw", width=max_text,
                                     font=self._msg_font(msg["mono"]), fill=WX_TEXT,
                                     tags=(tag + "t",))
        bbox = self.chat.bbox(item) or (0, 0, max_text, 20)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        bw, bh = tw + 2 * pad_x, th + 2 * pad_y

        y0 = self._y
        if rx:
            ax = margin
            bx = margin + avatar + gap_av
        else:
            ax = wx - margin - avatar
            bx = ax - gap_av - bw
        bx = max(ax + avatar + gap_av, bx) if rx else max(margin + avatar, bx)

        self._draw_avatar(ax, y0, msg["kind"], tag)

        fill = WX_RX_BG if rx else WX_TX_BG
        draw_round_rect(self.chat, bx, y0, bx + bw, y0 + bh, int(round(6 * k)),
                        fill, "", 0, tags=(tag + "r",))
        ty = y0 + int(round(12 * k))
        if rx:
            tri = [(bx + 1, ty), (bx - tail, ty - tail), (bx - tail, ty + tail)]
        else:
            edge = bx + bw - 1
            tri = [(edge, ty), (edge + tail, ty - tail), (edge + tail, ty + tail)]
        self.chat.create_polygon(tri, fill=fill, outline="", tags=(tag + "r",))

        self.chat.coords(item, bx + pad_x, y0 + pad_y)
        self.chat.tag_lower(tag + "r", tag + "t")
        self._y = y0 + bh + gap

    def _render_all(self) -> None:
        self._render_job = None
        self.chat.delete("all")
        self._y = int(round(10 * self._k))
        if not self._messages:
            self._draw_placeholder()
        else:
            for msg in self._messages:
                self._draw_message(msg)
        self._update_scrollregion()
        if self._autoscroll.get():
            self.chat.yview_moveto(1.0)

    def _draw_placeholder(self) -> None:
        w = self.chat.winfo_width()
        h = self.chat.winfo_height()
        if w <= 50 or h <= 50:
            return
        self.chat.create_text(w / 2, max(h * 0.42, 40), text=self._placeholder,
                              anchor="center", fill=theme.MUTED, width=max(200, w - 80),
                              justify="center", font=self.fonts["body"],
                              tags=("placeholder",))

    def _update_scrollregion(self) -> None:
        w = self._chat_width()
        h = self.chat.winfo_height()
        self.chat.configure(scrollregion=(0, 0, w, max(self._y + 10, h)))

    def _on_chat_resize(self, event) -> None:
        if abs(event.width - self._chat_w) < 4:
            # 只是高度变了：文字换行不用重排，但占位说明要重新居中
            if not self._messages:
                self.chat.delete("placeholder")
                self._draw_placeholder()
            self._update_scrollregion()
            return
        self._chat_w = event.width
        if self._render_job is None:
            self._render_job = self.after_idle(self._render_all)

    def _on_wheel(self, event) -> None:
        self.chat.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def _show_placeholder(self, text: str) -> None:
        """空对话时给一句说明，已有消息就不打扰。"""
        self._placeholder = text
        if not self._messages:
            self._render_all()

    # ------------------------------------------------------------ 串口动作

    def refresh_ports(self, silent: bool = False) -> None:
        self._apply_ports(sp.available_ports(), silent=silent)

    def _apply_ports(self, ports: list[tuple[str, str]], silent: bool = False) -> None:
        values = [dev for dev, _ in ports]
        old = [str(v) for v in self.port_box.cget("values") if str(v)]
        # 列表没变就不重设，避免自动刷新时把用户正在展开的下拉框关掉
        if old != values:
            self.port_box.configure(values=values)
        self._port_map = {dev: desc for dev, desc in ports}
        if not self.link.is_open:
            current = self.port_var.get()
            if values and current not in values:
                self.port_var.set(values[0])
            if not values:
                self.port_var.set("")
        if values and not self.link.is_open and self.state_var.get().startswith("未发现"):
            self._set_state("未连接", theme.MUTED)
        if not values and not silent and not self.link.is_open:
            self._set_state("未发现串口设备", theme.AMBER)

    def toggle_port(self) -> None:
        if self.link.is_open:
            self._close_link("已断开", "已断开 · 重新打开即可继续接收")
            self.log("info", "串口已关闭")
            return

        port = self.port_var.get().strip()
        try:
            baud = int(self.baud_var.get())
        except ValueError:
            messagebox.showwarning("波特率无效", "请输入数字波特率")
            return
        try:
            parity = sp.PARITIES.get(self.parity_var.get(), "N")
            flow = sp.FLOW_MODES.get(self.flow_var.get(), "none")
            self.link.open(port, baud, int(self.databits_var.get()), parity,
                           self.stopbits_var.get(), flow=flow)
        except Exception as exc:
            messagebox.showerror("打开串口失败", f"{port} 无法打开：\n{exc}")
            self.log("err", f"打开 {port} 失败：{exc}")
            return

        self._decoder.reset()
        self._rx_buf = ""
        self._open_port = port
        self.link.set_dtr(self.dtr_var.get())
        # RTS/CTS 由驱动接管 RTS，手动开关会让两边互相覆盖
        hardware_flow = flow == "rtscts"
        self.rts_check.set_enabled(not hardware_flow)
        if not hardware_flow:
            self.link.set_rts(self.rts_var.get())
        desc = self._port_map.get(port, "")
        self.btn_open.configure(text="断开", style="DangerSolid.TButton")
        self._set_state(f"已连接 {port} @ {baud}", theme.GREEN)
        self._show_placeholder(f"已连接 {port}，等待数据…")
        self.log("ok", f"串口已打开：{port} @ {baud} · 流控 {self.flow_var.get()}")
        self._refresh_info()
        if hardware_flow:
            self.log("info", "RTS/CTS 流控已启用，RTS 由驱动控制，手动 RTS 已禁用")

    def _close_link(self, state: str, placeholder: str) -> None:
        self.link.close()
        self._flush_partial()
        self._open_port = ""
        self.rts_check.set_enabled(True)
        self.btn_open.configure(text="打开串口", style="Primary.TButton")
        self._refresh_info()
        self._set_state(state, theme.MUTED if state == "已断开" else theme.RED)
        self._show_placeholder(placeholder)
        self._stop_timer()

    def _set_state(self, text: str, color: str) -> None:
        self.state_var.set(text)
        self.state_label.configure(fg=color)

    def _apply_control_lines(self) -> None:
        if not self.link.is_open:
            return
        self.link.set_dtr(self.dtr_var.get())
        if sp.FLOW_MODES.get(self.flow_var.get()) != "rtscts":
            self.link.set_rts(self.rts_var.get())
        self.log("info", f"DTR={'高' if self.dtr_var.get() else '低'} · "
                         f"RTS={'高' if self.rts_var.get() else '低'}")

    def _pulse_reset(self) -> None:
        if not self.link.is_open:
            messagebox.showinfo("串口未打开", "请先打开串口，再执行一键复位")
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
            for name in lines:
                if name == "dtr":
                    self.dtr_var.set(True)
                    self.link.set_dtr(True)
                else:
                    self.rts_var.set(True)
                    self.link.set_rts(True)
            self.log("ok", f"已按「{self.reset_mode_var.get()}」拉低并释放（复位脉冲）")

        self.after(120, release)

    # ------------------------------------------------------------ 发送

    def _on_send_key(self, _event=None) -> str:
        self.send_once()
        return "break"

    def send_once(self) -> None:
        payload = self._build_payload()
        if payload is None:
            return
        if not self.link.is_open:
            self.log("warn", "串口未打开，发送被忽略")
            return
        try:
            self.link.write(payload)
        except Exception as exc:
            self.log("err", f"发送失败：{exc}")
            messagebox.showerror("发送失败", str(exc))
            return
        self.log("info", f"发送 {len(payload)} 字节：" + self._preview(payload))
        if self.hex_mode.get():
            shown = sp.format_hex(payload)
        else:
            shown = payload.decode("utf-8", errors="replace").rstrip("\r\n")
        self._add_message("tx", shown, mono=self.hex_mode.get())
        self._update_counts()

    def _build_payload(self) -> bytes | None:
        raw = self.send_text.get("1.0", "end-1c")
        if not raw.strip():
            return None
        if self.hex_mode.get():
            try:
                return sp.parse_hex(raw)
            except ValueError as exc:
                messagebox.showwarning("HEX 格式错误", str(exc))
                return None
        data = raw.encode("utf-8")
        # 默认换行：只在末尾确实没有换行符时补，避免 Ctrl+Enter 之类重复加
        if self.newline_var.get() and not data.endswith((b"\n", b"\r")):
            data += b"\r\n"
        return data

    def _preview(self, data: bytes) -> str:
        if self.hex_mode.get():
            text = sp.format_hex(data)
        else:
            text = data.decode("utf-8", errors="replace").replace("\r", "\\r").replace("\n", "\\n")
        return text if len(text) <= 60 else text[:57] + "…"

    def _refresh_format(self) -> None:
        """格式对收发同时生效；切换只影响后续数据，已显示的不动。"""
        self._flush_partial()
        self._rx_buf = ""
        self._decoder.reset()
        mode = "HEX" if self.hex_mode.get() else "文本"
        self.mode_chip.configure(text=mode)
        self.log("info", f"收发格式切换为 {mode}（仅影响后续数据）")

    # ------------------------------------------------------------ 定时发送

    def _toggle_timer(self) -> None:
        if self.timer_var.get():
            if not self.link.is_open:
                self.timer_var.set(False)
                messagebox.showinfo("串口未打开", "请先打开串口再开启定时发送")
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
            self.after_cancel(self._timer_id)
            self._timer_id = None

    def _tick(self) -> None:
        if not self.timer_var.get() or not self.link.is_open:
            self._stop_timer()
            return
        self.send_once()
        if self._times_left > 0:
            self._times_left -= 1
            if self._times_left == 0:
                self._stop_timer()
                self.log("info", "定时发送已完成设定次数")
                return
        try:
            interval = max(20, int(self.interval_var.get()))
        except ValueError:
            interval = 1000
        self._timer_id = self.after(interval, self._tick)

    # ------------------------------------------------------------ 接收

    def _poll(self) -> None:
        try:
            if self.link.is_open:
                self.link.drain(self._on_rx)
                self._flush_partial()
                if self.link.error:
                    err = self.link.error
                    self.link.error = ""
                    self.log("err", f"串口读取异常：{err}")
                    self._close_link("连接已丢失", "连接已丢失 · 请检查串口线或设备供电")
            self._update_counts()
            self._info_tick += 1
            if self._info_tick % 10 == 0:      # 约 0.6 秒读一次 CTS/DSR，别每次都碰驱动
                self._refresh_info()
            self._port_tick += 1
            if self._port_tick % 20 == 0:          # 约 1.2 秒扫一次，兼顾热插拔与开销
                ports = sp.available_ports()
                if self.link.is_open and self._open_port:
                    if self._open_port in [dev for dev, _ in ports]:
                        self._port_miss = 0
                    else:
                        self._port_miss += 1
                        if self._port_miss >= 2:   # 连续两次缺失才判定拔出，避免扫描抖动
                            self.log("warn", f"{self._open_port} 已拔出，串口自动断开")
                            self._port_miss = 0
                            self._close_link("设备已拔出",
                                             "设备已拔出 · 重新插上后会自动出现在列表里")
                self._apply_ports(ports, silent=True)
        except Exception as exc:
            self.log("err", f"串口轮询异常：{exc}")
        self.after(60, self._poll)

    def _on_rx(self, chunk: bytes) -> None:
        if self.hex_mode.get():
            self._add_message("rx", sp.format_hex(chunk), mono=True)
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
        """按行出气泡：接收到的每条消息默认一行。"""
        while True:
            idx = self._rx_buf.find("\n")
            if idx < 0:
                return
            line = self._rx_buf[:idx].rstrip("\r")
            self._rx_buf = self._rx_buf[idx + 1:]
            if line.strip():
                self._add_message("rx", line)

    def _flush_partial(self) -> None:
        """没有换行结尾的半行（比如 "R0" 提示符），静默一小会儿就单独成条。"""
        if not self._rx_buf:
            return
        if time.time() - self._rx_last < self.RX_IDLE_FLUSH:
            return
        line = self._rx_buf.rstrip("\r\n")
        self._rx_buf = ""
        if line.strip():
            self._add_message("rx", line)

    def _update_counts(self) -> None:
        self.count_var.set(f"Rx {self.link.rx_bytes} B · Tx {self.link.tx_bytes} B")
        if hasattr(self, "info_count_var"):
            self.info_count_var.set(self.count_var.get())

    def _clear_recv(self) -> None:
        self._messages.clear()
        self._rx_buf = ""
        self._placeholder = "已清空 · " + ("已连接，等待数据…" if self.link.is_open else "未连接")
        self._render_all()

    def _clear_send(self) -> None:
        self.send_text.delete("1.0", "end")

    # ------------------------------------------------------------ 复制 / 保存

    def _messages_text(self) -> str:
        return "\n".join(f"[{m['stamp']}] {'Rx' if m['kind'] == 'rx' else 'Tx'}  {m['text']}"
                         for m in self._messages)

    def _copy_recv(self) -> None:
        content = self._messages_text()
        if not content:
            return
        self.clipboard_clear()
        self.clipboard_append(content)
        self.log("ok", f"已复制 {len(self._messages)} 条收发记录")

    def _save_recv(self) -> None:
        content = self._messages_text()
        if not content:
            messagebox.showinfo("没有内容", "还没有收发记录")
            return
        path = filedialog.asksaveasfilename(
            title="保存串口记录", defaultextension=".txt",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fp:
                fp.write(content)
            self.log("ok", f"串口记录已保存：{path}")
        except OSError as exc:
            messagebox.showerror("保存失败", str(exc))

    # ------------------------------------------------------------ 状态存取

    def get_state(self) -> dict:
        return {
            "port": self.port_var.get(),
            "baud": self.baud_var.get(),
            "databits": self.databits_var.get(),
            "stopbits": self.stopbits_var.get(),
            "parity": self.parity_var.get(),
            "flow": self.flow_var.get(),
            "reset_mode": self.reset_mode_var.get(),
        }

    def set_state(self, data: dict) -> None:
        for key, var in (("port", self.port_var), ("baud", self.baud_var),
                         ("databits", self.databits_var), ("stopbits", self.stopbits_var),
                         ("parity", self.parity_var), ("flow", self.flow_var),
                         ("reset_mode", self.reset_mode_var)):
            value = data.get(key)
            if isinstance(value, str) and value:
                if key == "reset_mode":
                    value = sp.RESET_ALIASES.get(value, value)
                var.set(value)

    def shutdown(self) -> None:
        self._stop_timer()
        self.link.close()


class ScrollArea(tk.Frame):
    """竖向滚动容器：内容高于可视区时才出现滚动条。

    侧栏参数项比页面高的时候（日志展开、窗口拉小），靠它保证
    「控制线 / 复位」这些行仍然能滚到，不会被卡片裁掉。
    """

    def __init__(self, master: tk.Misc, bg: str = theme.CARD) -> None:
        super().__init__(master, bg=bg)
        self._sb_on = False
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0,
                                width=1, height=1)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.sb.set)

        self.inner.bind("<Configure>", self._on_inner)
        self.canvas.bind("<Configure>", self._on_canvas)
        self.canvas.bind("<Enter>", self._bind_wheel)
        self.canvas.bind("<Leave>", self._unbind_wheel)

    def _on_inner(self, _event=None) -> None:
        self._fit_height()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._sync_bar()

    def _on_canvas(self, event) -> None:
        self.canvas.itemconfigure(self._win, width=event.width)
        self._fit_height()
        self._sync_bar()

    def _fit_height(self) -> None:
        """内容比可视区矮时把内层拉满，侧栏底部的信息块才能吃到剩余高度。"""
        try:
            need = self.inner.winfo_reqheight()
            avail = self.canvas.winfo_height()
            current = int(float(self.canvas.itemcget(self._win, "height") or 0))
        except (tk.TclError, ValueError):
            return
        want = max(need, avail)
        if want > 1 and want != current:
            self.canvas.itemconfigure(self._win, height=want)

    def _sync_bar(self) -> None:
        need = self.inner.winfo_reqheight() > self.canvas.winfo_height() + 2
        if need and not self._sb_on:
            self.sb.pack(side="right", fill="y")
            self._sb_on = True
        elif not need and self._sb_on:
            self.sb.pack_forget()
            self._sb_on = False
            self.canvas.yview_moveto(0)

    def _bind_wheel(self, _event=None) -> None:
        self.canvas.bind_all("<MouseWheel>", self._wheel)

    def _unbind_wheel(self, _event=None) -> None:
        self.canvas.unbind_all("<MouseWheel>")

    def _wheel(self, event) -> None:
        if self._sb_on:
            self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")


class FoldSection(tk.Frame):
    """可折叠分组：一行标题 + ▸/▾，点开后把内容展开。

    侧栏低频参数（位宽、流控、控制线、复位）收在这里，
    默认收起只留「串口 + 波特率 + 打开」，窄侧栏也不再满屏控件。
    """

    def __init__(self, master: tk.Misc, title: str, fonts: dict,
                 expanded: bool = False, on_toggle=None) -> None:
        super().__init__(master, bg=theme.CARD)
        self._expanded = False
        self._on_toggle = on_toggle
        tk.Frame(self, bg=theme.BORDER, height=1).pack(fill="x", pady=(0, 5))

        head = tk.Frame(self, bg=theme.CARD, cursor="hand2")
        head.pack(fill="x")
        self._title = tk.Label(head, text=title, bg=theme.CARD, fg=theme.MUTED,
                               font=fonts["small"], anchor="w")
        self._title.pack(side="left")
        self._arrow = tk.Label(head, text="▸", bg=theme.CARD, fg=theme.MUTED,
                               font=fonts["small"])
        self._arrow.pack(side="right")

        self.content = tk.Frame(self, bg=theme.CARD)
        for widget in (head, self._title, self._arrow):
            widget.bind("<Button-1>", self._toggle)
            widget.bind("<Enter>", lambda _e: self._hover(True))
            widget.bind("<Leave>", lambda _e: self._hover(False))
        self.set_expanded(expanded)

    def _hover(self, on: bool) -> None:
        color = theme.TEXT if on else theme.MUTED
        self._title.configure(fg=color)
        self._arrow.configure(fg=color)

    def _toggle(self, _event=None) -> None:
        self.set_expanded(not self._expanded)

    def set_expanded(self, flag: bool) -> None:
        self._expanded = flag
        self._arrow.configure(text="▾" if flag else "▸")
        if flag:
            self.content.pack(fill="x", pady=(6, 0))
        else:
            self.content.pack_forget()
        if self._on_toggle is not None:
            self._on_toggle(flag)
