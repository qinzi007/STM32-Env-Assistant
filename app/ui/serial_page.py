"""串口助手页：连接参数、接收区、发送区、定时发送。"""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from app.core import serial_port as sp
from app.ui import theme
from app.ui.roundbutton import RoundButton
from app.ui.roundcard import RoundCard
from app.ui.flatcheck import FlatCheck
from app.ui.flatradio import FlatRadio
from app.ui.iconbutton import IconButton


class SerialPanel(tk.Frame):
    def __init__(self, master: tk.Misc, fonts: dict, log) -> None:
        super().__init__(master, bg=theme.BG)
        self.fonts = fonts
        self.log = log
        self.link = sp.SerialLink()
        self._timer_id: str | None = None
        self._remaining = 0
        self._autoscroll = tk.BooleanVar(value=True)
        self._timestamp = tk.BooleanVar(value=False)
        self._last_rx_time = 0.0
        self._decoder = sp.IncrementalTextDecoder()
        self._pending: list[str] = []
        self._recv_chars = 0
        self._placeholder_on = False
        self._port_tick = 0
        self._port_miss = 0
        self._open_port = ""
        self._expanded: str | None = None      # None | "recv" | "send"
        self._recv_wrap: tk.Frame | None = None
        self._send_wrap: tk.Frame | None = None

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self._build_conn()
        self._build_body()
        self.refresh_ports()
        self.after(40, self._poll)

    # ------------------------------------------------------------ 组件

    def _card(self, parent: tk.Misc, title: str) -> tuple[tk.Canvas, tk.Frame, tk.Frame]:
        wrap = RoundCard(parent, radius=12)
        head = tk.Frame(wrap.inner, bg=theme.CARD)
        head.pack(fill="x", padx=16, pady=(10, 0))
        tk.Frame(head, bg=theme.ACCENT, width=3, height=15).pack(side="left", padx=(0, 8))
        tk.Label(head, text=title, bg=theme.CARD, fg=theme.TEXT,
                 font=(self.fonts["family"], 10, "bold")).pack(side="left")
        body = tk.Frame(wrap.inner, bg=theme.CARD)
        body.pack(fill="both", expand=True, padx=16, pady=(10, 10))
        return wrap, head, body

    def _build_conn(self) -> None:
        f = self.fonts["family"]
        wrap, _, body = self._card(self, "串口连接")
        wrap.grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 0))

        g = tk.Frame(body, bg=theme.CARD)
        g.pack(fill="x")

        def field(label: str, col: int) -> None:
            tk.Label(g, text=label, bg=theme.CARD, fg=theme.MUTED,
                     font=self.fonts["small"]).grid(row=0, column=col, sticky="w",
                                                    padx=(0, 6), pady=(0, 3))

        field("串口", 0)
        field("波特率", 2)
        field("数据位", 4)
        field("停止位", 5)
        field("校验位", 6)

        self.port_var = tk.StringVar()
        self.port_box = ttk.Combobox(g, textvariable=self.port_var, state="readonly", width=12)
        self.port_box.grid(row=1, column=0, sticky="ew", padx=(0, 6))
        RoundButton(g, text="刷新", style="Secondary.TButton", width=6,
                   command=self.refresh_ports).grid(row=1, column=1, padx=(0, 14))

        self.baud_var = tk.StringVar(value="115200")
        ttk.Combobox(g, textvariable=self.baud_var, values=sp.BAUD_RATES,
                     width=9).grid(row=1, column=2, sticky="ew", padx=(0, 12))

        self.databits_var = tk.StringVar(value="8")
        ttk.Combobox(g, textvariable=self.databits_var, values=sp.DATA_BITS,
                     state="readonly", width=4).grid(row=1, column=4, sticky="w",
                                                     padx=(0, 12))
        self.stopbits_var = tk.StringVar(value="1")
        ttk.Combobox(g, textvariable=self.stopbits_var, values=sp.STOP_BITS,
                     state="readonly", width=4).grid(row=1, column=5, sticky="w",
                                                     padx=(0, 12))
        self.parity_var = tk.StringVar(value="无校验")
        ttk.Combobox(g, textvariable=self.parity_var, values=list(sp.PARITIES),
                     state="readonly", width=9).grid(row=1, column=6, sticky="w",
                                                     padx=(0, 14))

        self.btn_open = RoundButton(g, text="打开串口", style="Primary.TButton",
                                   command=self.toggle_port)
        self.btn_open.grid(row=1, column=7, padx=(0, 14))

        self.state_var = tk.StringVar(value="未连接")
        self.state_label = tk.Label(g, textvariable=self.state_var, bg=theme.CARD,
                                    fg=theme.MUTED, font=(f, 9), anchor="w")
        self.state_label.grid(row=1, column=8, sticky="w")
        g.columnconfigure(8, weight=1)

        ctrl = tk.Frame(body, bg=theme.CARD)
        ctrl.pack(fill="x", pady=(12, 0))
        for col in range(4):
            ctrl.columnconfigure(col, weight=1, uniform="serialctrl")

        flow = tk.Frame(ctrl, bg=theme.CARD)
        flow.grid(row=0, column=0, sticky="w")
        tk.Label(flow, text="流控", bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"]).pack(side="left", padx=(0, 8))
        self.flow_var = tk.StringVar(value="无")
        ttk.Combobox(flow, textvariable=self.flow_var, values=list(sp.FLOW_MODES),
                     state="readonly", width=9).pack(side="left")

        lines = tk.Frame(ctrl, bg=theme.CARD)
        lines.grid(row=0, column=1, sticky="w")
        tk.Label(lines, text="控制线", bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"]).pack(side="left", padx=(0, 8))
        self.dtr_var = tk.BooleanVar(value=True)
        self.rts_var = tk.BooleanVar(value=True)
        self.dtr_check = FlatCheck(lines, "DTR", self.dtr_var, font=self.fonts["small"],
                                   command=self._apply_control_lines)
        self.dtr_check.pack(side="left")
        self.rts_check = FlatCheck(lines, "RTS", self.rts_var, font=self.fonts["small"],
                                   command=self._apply_control_lines)
        self.rts_check.pack(side="left", padx=(12, 0))

        RoundButton(ctrl, text="一键复位", style="Secondary.TButton",
                   command=self._pulse_reset).grid(row=0, column=2, sticky="e", padx=(0, 12))

        mode = tk.Frame(ctrl, bg=theme.CARD)
        mode.grid(row=0, column=3, sticky="w")
        tk.Label(mode, text="方式", bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"]).pack(side="left", padx=(0, 8))
        self.reset_mode_var = tk.StringVar(value="DTR 脉冲")
        ttk.Combobox(mode, textvariable=self.reset_mode_var,
                     values=list(sp.RESET_MODES), state="readonly",
                     width=13).pack(side="left")

    def _build_body(self) -> None:
        body = tk.Frame(self, bg=theme.BG)
        body.grid(row=1, column=0, sticky="nsew", padx=18, pady=12)
        body.columnconfigure(0, weight=3, minsize=520)
        body.columnconfigure(1, weight=2, minsize=360)
        body.rowconfigure(0, weight=1)

        self._build_recv(body)
        self._build_send(body)
        self._sync_expand()

    def _build_recv(self, parent: tk.Frame) -> None:
        f = self.fonts["family"]
        wrap, head, body = self._card(parent, "接收区")
        wrap.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self._recv_wrap = wrap
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)

        self.recv_hex = tk.BooleanVar(value=False)
        FlatRadio(head, "文本", self.recv_hex, False, font=self.fonts["body"],
                  width=4, command=self._refresh_recv_mode).pack(side="left", padx=(12, 0))
        FlatRadio(head, "HEX", self.recv_hex, True, font=self.fonts["body"],
                  width=4, command=self._refresh_recv_mode).pack(side="left", padx=(6, 0))

        self.recv_expand_btn = IconButton(head, command=self._toggle_expand_recv)
        self.recv_expand_btn.pack(side="right")
        self.count_var = tk.StringVar(value="接收 0 · 发送 0")
        tk.Label(head, textvariable=self.count_var, bg=theme.CARD, fg=theme.MUTED,
                 font=(self.fonts["family"], 9)).pack(side="right", padx=(0, 8))

        text_wrap = tk.Frame(body, bg=theme.CARD)
        text_wrap.grid(row=0, column=0, sticky="nsew", pady=(0, 4))
        text_wrap.rowconfigure(0, weight=1)
        text_wrap.columnconfigure(0, weight=1)

        self.recv_text = tk.Text(text_wrap, wrap="char", width=20, height=8,
                                 bg="#fbfcfe", fg=theme.TEXT,
                                 font=self.fonts["log"], relief="flat", padx=10, pady=8,
                                 state="disabled", insertbackground=theme.TEXT,
                                 spacing1=1, spacing3=1)
        self.recv_text.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(text_wrap, orient="vertical", command=self.recv_text.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.recv_text.configure(yscrollcommand=sb.set)

        foot = tk.Frame(body, bg=theme.CARD)
        foot.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        RoundButton(foot, text="复制", style="Mini.TButton", width=4,
                   command=self._copy_recv).pack(side="right")
        RoundButton(foot, text="保存", style="Mini.TButton", width=4,
                   command=self._save_recv).pack(side="right", padx=(6, 0))
        RoundButton(foot, text="清空", style="Mini.TButton", width=4,
                   command=self._clear_recv).pack(side="right", padx=(6, 0))
        FlatCheck(foot, "自动滚动", self._autoscroll, font=self.fonts["small"]).pack(side="left")
        FlatCheck(foot, "时间戳", self._timestamp, font=self.fonts["small"]).pack(
            side="left", padx=(10, 0))
        self._show_placeholder("未连接 · 选择串口后点「打开串口」")

    def _build_send(self, parent: tk.Frame) -> None:
        f = self.fonts["family"]
        wrap, head, body = self._card(parent, "发送区")
        wrap.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        self._send_wrap = wrap
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)

        self.send_hex = tk.BooleanVar(value=False)
        FlatRadio(head, "文本", self.send_hex, False, font=self.fonts["body"],
                  width=4).pack(side="left", padx=(12, 0))
        FlatRadio(head, "HEX", self.send_hex, True, font=self.fonts["body"],
                  width=4).pack(side="left", padx=(6, 0))
        self.send_expand_btn = IconButton(head, command=self._toggle_expand_send)
        self.send_expand_btn.pack(side="right")
        RoundButton(head, text="清空", style="Mini.TButton", width=4,
                   command=self._clear_send).pack(side="right", padx=(0, 8))

        text_wrap = tk.Frame(body, bg=theme.CARD)
        text_wrap.grid(row=0, column=0, sticky="nsew", pady=(0, 4))
        text_wrap.rowconfigure(0, weight=1)
        text_wrap.columnconfigure(0, weight=1)

        self.send_text = tk.Text(text_wrap, width=20, height=6, wrap="char", bg="#fbfcfe",
                                 fg=theme.TEXT, font=self.fonts["log"], relief="flat",
                                 padx=10, pady=8, insertbackground=theme.TEXT,
                                 spacing1=1, spacing3=1)
        self.send_text.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(text_wrap, orient="vertical", command=self.send_text.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.send_text.configure(yscrollcommand=sb.set)

        row = tk.Frame(body, bg=theme.CARD)
        row.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        RoundButton(row, text="发送", style="Primary.TButton",
                   command=self.send_once).pack(side="left")
        self.newline_var = tk.BooleanVar(value=False)
        FlatCheck(row, "追加回车换行 CRLF", self.newline_var,
                  font=self.fonts["small"]).pack(side="left", padx=(10, 0))

        row2 = tk.Frame(body, bg=theme.CARD)
        row2.grid(row=2, column=0, sticky="ew")
        self.timer_var = tk.BooleanVar(value=False)
        self.timer_chk = FlatCheck(row2, "定时发送  间隔(ms)", self.timer_var,
                                   font=self.fonts["small"], command=self._toggle_timer)
        self.timer_chk.pack(side="left")
        self.interval_var = tk.StringVar(value="1000")
        ttk.Entry(row2, textvariable=self.interval_var, width=7).pack(side="left", padx=(6, 12))
        tk.Label(row2, text="次数", bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"]).pack(side="left")
        self.times_var = tk.StringVar(value="0")
        ttk.Entry(row2, textvariable=self.times_var, width=4).pack(side="left", padx=(6, 0))
        tk.Label(row2, text="0=不限", bg=theme.CARD, fg=theme.MUTED,
                 font=(f, 8)).pack(side="left", padx=(4, 0))

    # ------------------------------------------------------------ 展开 / 收起

    def _toggle_expand_recv(self) -> None:
        self._expanded = None if self._expanded == "recv" else "recv"
        self._sync_expand()

    def _toggle_expand_send(self) -> None:
        self._expanded = None if self._expanded == "send" else "send"
        self._sync_expand()

    def _sync_expand(self) -> None:
        recv, send = self._recv_wrap, self._send_wrap
        if recv is None or send is None:
            return
        # grid_remove 保留原有配置，恢复时重新 grid 即可
        recv.grid_remove()
        send.grid_remove()
        if self._expanded == "recv":
            recv.grid(row=0, column=0, columnspan=2, sticky="nsew", padx=(0, 0))
            self.recv_expand_btn.set_expanded(True)
            self.send_expand_btn.set_expanded(False)
        elif self._expanded == "send":
            send.grid(row=0, column=0, columnspan=2, sticky="nsew", padx=(0, 0))
            self.send_expand_btn.set_expanded(True)
            self.recv_expand_btn.set_expanded(False)
        else:
            recv.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
            send.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
            self.recv_expand_btn.set_expanded(False)
            self.send_expand_btn.set_expanded(False)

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
        # 串口打开期间不要改选中项：扫描抖动时会把用户正在用的口换掉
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
        self._pending.clear()
        self._open_port = port
        self.link.set_dtr(self.dtr_var.get())
        # RTS/CTS 由驱动接管 RTS，手动开关会让两边互相覆盖
        hardware_flow = flow == "rtscts"
        self.rts_check.set_enabled(not hardware_flow)
        if not hardware_flow:
            self.link.set_rts(self.rts_var.get())
        desc = getattr(self, "_port_map", {}).get(port, "")
        self.btn_open.configure(text="关闭串口", style="Danger.TButton")
        self._set_state(f"已连接 {port} @ {baud} · {desc}", theme.GREEN)
        self._show_placeholder(f"已连接 {port}，等待数据…")
        self.log("ok", f"串口已打开：{port} @ {baud} · 流控 {self.flow_var.get()}")
        if hardware_flow:
            self.log("info", "RTS/CTS 流控已启用，RTS 由驱动控制，手动 RTS 已禁用")

    def _close_link(self, state: str, placeholder: str) -> None:
        self.link.close()
        self._flush_recv()
        self._open_port = ""
        self.rts_check.set_enabled(True)
        self.btn_open.configure(text="打开串口", style="Primary.TButton")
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

    def send_once(self) -> None:
        payload = self._build_payload()
        if payload is None:
            return
        if not self.link.is_open:
            self.log("warn", "串口未打开，发送被忽略")
            return
        try:
            self.link.write(payload)
            self.log("info", f"发送 {len(payload)} 字节：" + self._preview(payload))
            self._update_counts()
        except Exception as exc:
            self.log("err", f"发送失败：{exc}")
            messagebox.showerror("发送失败", str(exc))

    def _build_payload(self) -> bytes | None:
        raw = self.send_text.get("1.0", "end-1c")
        if self.send_hex.get():
            try:
                return sp.parse_hex(raw)
            except ValueError as exc:
                messagebox.showwarning("HEX 格式错误", str(exc))
                return None
        data = raw.encode("utf-8")
        if self.newline_var.get():
            data += b"\r\n"
        return data

    def _preview(self, data: bytes) -> str:
        if self.send_hex.get():
            text = sp.format_hex(data)
        else:
            text = data.decode("utf-8", errors="replace").replace("\r", "\\r").replace("\n", "\\n")
        return text if len(text) <= 60 else text[:57] + "…"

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

    # ------------------------------------------------------------ 接收显示

    def _poll(self) -> None:
        try:
            if self.link.is_open:
                self.link.drain(self._on_rx)
                self._flush_recv()
                if self.link.error:
                    err = self.link.error
                    self.link.error = ""
                    self.log("err", f"串口读取异常：{err}")
                    self._close_link("连接已丢失", "连接已丢失 · 请检查串口线或设备供电")
            self._update_counts()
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

    MAX_RECV_CHARS = 200_000
    KEEP_RECV_CHARS = 150_000

    def _on_rx(self, chunk: bytes) -> None:
        if self.recv_hex.get():
            self._pending.append(sp.format_hex(chunk) + " ")
            return
        text = self._decoder.feed(chunk)
        if not text:
            return
        now = time.time()
        if self._timestamp.get() and now - self._last_rx_time > 0.5:
            self._pending.append(time.strftime("[%H:%M:%S] ", time.localtime(now)))
            self._last_rx_time = now
        self._pending.append(text)

    def _flush_recv(self) -> None:
        """一次轮询只写一次 Text：高波特率下逐块插入会明显卡顿。"""
        if not self._pending:
            return
        text = "".join(self._pending)
        self._pending.clear()
        self.recv_text.configure(state="normal")
        if self._placeholder_on:
            self.recv_text.delete("1.0", "end")
            self._placeholder_on = False
        self.recv_text.insert("end", text)
        self._recv_chars += len(text)
        if self._recv_chars > self.MAX_RECV_CHARS:
            drop = self._recv_chars - self.KEEP_RECV_CHARS
            self.recv_text.delete("1.0", f"1.0+{drop}c")
            self._recv_chars = self.KEEP_RECV_CHARS
        if self._autoscroll.get():
            self.recv_text.see("end")
        self.recv_text.configure(state="disabled")

    def _show_placeholder(self, text: str) -> None:
        """空接收区给一句占位说明，避免看起来像“坏了”。已有数据时不覆盖。"""
        if not self._placeholder_on and self.recv_text.get("1.0", "end-1c").strip():
            return
        self.recv_text.configure(state="normal")
        self.recv_text.delete("1.0", "end")
        self.recv_text.tag_configure("placeholder", foreground=theme.MUTED)
        self.recv_text.insert("1.0", text, "placeholder")
        self.recv_text.configure(state="disabled")
        self._placeholder_on = True

    def _update_counts(self) -> None:
        self.count_var.set(f"收 {self.link.rx_bytes} · 发 {self.link.tx_bytes} 字节")

    def _refresh_recv_mode(self) -> None:
        self._flush_recv()
        self._decoder.reset()
        self.log("info", "接收显示切换为 " + ("HEX" if self.recv_hex.get() else "文本")
                 + "（仅影响后续数据）")

    def _clear_recv(self) -> None:
        self._pending.clear()
        self._recv_chars = 0
        self.recv_text.configure(state="normal")
        self.recv_text.delete("1.0", "end")
        self.recv_text.configure(state="disabled")
        self._placeholder_on = False
        self._show_placeholder("已清空 · "
                               + ("已连接，等待数据…" if self.link.is_open else "未连接"))

    def _clear_send(self) -> None:
        self.send_text.delete("1.0", "end")

    def _copy_recv(self) -> None:
        if self._placeholder_on:
            return
        content = self.recv_text.get("1.0", "end-1c")
        if not content:
            return
        self.clipboard_clear()
        self.clipboard_append(content)
        self.log("ok", f"已复制接收区 {len(content)} 字符")

    def _save_recv(self) -> None:
        if self._placeholder_on:
            messagebox.showinfo("没有内容", "接收区为空")
            return
        content = self.recv_text.get("1.0", "end-1c")
        if not content:
            messagebox.showinfo("没有内容", "接收区为空")
            return
        path = filedialog.asksaveasfilename(
            title="保存接收数据", defaultextension=".txt",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fp:
                fp.write(content)
            self.log("ok", f"接收数据已保存：{path}")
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
                var.set(value)

    def shutdown(self) -> None:
        self._stop_timer()
        self.link.close()
