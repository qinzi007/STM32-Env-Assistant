"""本机检测页：这台机器上装了哪些工具 / 编辑器 / 插件，装在哪，缺什么。

和「资源下载」分开：那边负责拿东西，这边负责体检。
"""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk

from app.core import resources as rc
from app.ui import theme
from app.ui.roundbutton import RoundButton
from app.ui.roundcard import RoundCard
from app.ui.format import short_path


class HealthPage(tk.Frame):
    def __init__(self, master: tk.Misc, fonts: dict, log) -> None:
        super().__init__(master, bg=theme.BG)
        self.fonts = fonts
        self.log = log
        self.state = rc.LocalState()
        self._scanning = False
        self._scan_ready = False
        self._rows: dict[str, rc.Resource] = {}
        self._ui_tasks: queue.Queue = queue.Queue()

        self.summary_var = tk.StringVar(value="尚未检测")
        self.status_var = tk.StringVar(value="就绪")
        self.primary_text = tk.StringVar(value="打开目录")

        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        self._build_top()
        self._build_tree()
        self._build_actions()
        self._fill_tree()
        self.refresh()
        self.after(120, self._poll)

    # ------------------------------------------------------------ 布局

    def _build_top(self) -> None:
        f = self.fonts["family"]
        card = RoundCard(self, radius=12)
        card.grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 8))
        inner = tk.Frame(card.inner, bg=theme.CARD)
        inner.pack(fill="x", padx=16, pady=10)

        head = tk.Frame(inner, bg=theme.CARD)
        head.pack(fill="x")
        tk.Frame(head, bg=theme.ACCENT, width=3, height=15).pack(side="left", padx=(0, 8))
        tk.Label(head, text="本机检测", bg=theme.CARD, fg=theme.TEXT,
                 font=(f, 10, "bold")).pack(side="left")
        tk.Label(head, text="与工程无关，只看这台机器装了什么、装在哪",
                 bg=theme.CARD, fg=theme.MUTED, font=self.fonts["small"]).pack(
            side="left", padx=(10, 0))
        RoundButton(head, text="重新检测", style="Secondary.TButton",
                   command=self.refresh).pack(side="right")

        tk.Label(inner, textvariable=self.summary_var, bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"], anchor="w").pack(fill="x", pady=(8, 0))

    def _build_tree(self) -> None:
        card = RoundCard(self, radius=12)
        card.grid(row=2, column=0, sticky="nsew", padx=18)
        wrap = tk.Frame(card.inner, bg=theme.CARD)
        wrap.pack(fill="both", expand=True, padx=10, pady=8)
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)

        self.tree = ttk.Treeview(wrap, columns=("name", "cat", "status", "where"),
                                 show="headings", height=11, selectmode="browse")
        for col, title, width in (("name", "检查项", 320), ("cat", "类别", 120),
                                  ("status", "状态", 100), ("where", "位置 / 标识", 500)):
            self.tree.heading(col, text=title, anchor="w")
            self.tree.column(col, width=width, anchor="w", stretch=(col == "where"))
        self.tree.grid(row=0, column=0, sticky="nsew")

        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        sb.grid(row=0, column=1, sticky="ns", padx=(4, 0))
        self.tree.configure(yscrollcommand=sb.set)

        self.tree.tag_configure("ok", foreground=theme.GREEN)
        self.tree.tag_configure("miss", foreground=theme.AMBER)
        self.tree.tag_configure("na", foreground=theme.MUTED)

        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._sync_primary())
        self.tree.bind("<Double-1>", lambda _e: self.run_primary())
        self.tree.bind("<Configure>", self._resize_columns)

    def _build_actions(self) -> None:
        bar = tk.Frame(self, bg=theme.BG)
        bar.grid(row=3, column=0, sticky="ew", padx=18, pady=(8, 0))
        bar.columnconfigure(1, weight=1)

        self.btn_primary = RoundButton(bar, textvariable=self.primary_text,
                                      style="Primary.TButton", command=self.run_primary)
        self.btn_primary.grid(row=0, column=0, sticky="w")
        RoundButton(bar, text="复制报告", style="Secondary.TButton",
                   command=self._copy_report).grid(row=0, column=1, sticky="w", padx=(8, 0))
        tk.Label(bar, textvariable=self.status_var, bg=theme.BG, fg=theme.MUTED,
                 font=self.fonts["small"]).grid(row=0, column=2, sticky="e")

    def _resize_columns(self, event) -> None:
        fixed = 320 + 120 + 100 + 26
        self.tree.column("where", width=max(220, event.width - fixed))

    # ------------------------------------------------------------ 检查项

    def _check_items(self) -> list[tuple[rc.Resource, str]]:
        """(资源, 类别) —— 顺序即展示顺序。"""
        by_key = {r.key: r for r in rc.CATALOG}
        items: list[tuple[rc.Resource, str]] = [
            (by_key["openocd"], "烧录"),
            (by_key["tool-cmake"], "工具链"),
            (by_key["tool-ninja"], "工具链"),
            (by_key["tool-gcc"], "工具链"),
        ]
        # VS Code 用一条合成项展示，位置取 code.cmd
        code_item = rc.Resource("vscode", "Visual Studio Code", "编辑器",
                                "编辑器本体", "browser", url=by_key["vscode"].url)
        items.append((code_item, "编辑器"))
        for key in ("ext-zh", "ext-stm32", "ext-buttons"):
            items.append((by_key[key], "插件"))
        return items

    def _where_of(self, res: rc.Resource) -> str:
        if res.key == "openocd":
            info = self.state.openocd or {}
            return info.get("root") or "未找到"
        if res.key == "vscode":
            return self.state.code or "未找到"
        if res.kind == "tool":
            return self.state.tool_dir(res.key) or "未找到"
        return res.ext_id or res.url

    # ------------------------------------------------------------ 刷新

    def refresh(self) -> None:
        if self._scanning:
            return
        self._scanning = True
        self.status_var.set("正在检测本机环境…")
        self.summary_var.set("正在检测…")
        threading.Thread(target=self._scan, daemon=True).start()

    def _scan(self) -> None:
        try:
            self.state.refresh()
        except Exception as exc:
            self.log("err", f"本机检测失败：{exc}")
        self._scan_ready = True

    def _fill_tree(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self._rows.clear()
        for res, category in self._check_items():
            text, level = self.state.status_for(res)
            where = self._where_of(res)
            self.tree.insert("", "end", iid=res.key,
                             values=(res.name, category, text, short_path(where, 42)),
                             tags=(level,))
            self._rows[res.key] = res
        children = self.tree.get_children()
        if children and not self.tree.selection():
            self.tree.selection_set(children[0])
            self.tree.focus(children[0])
        self._sync_primary()

    def _apply_scan(self) -> None:
        self._scanning = False
        self._fill_tree()
        by_key = {r.key: r for r in rc.CATALOG}
        ok_tools = sum(1 for k in ("tool-cmake", "tool-ninja", "tool-gcc")
                       if k in by_key and self.state.status_for(by_key[k])[1] == "ok")
        exts = self.state.extensions or set()
        ok_ext = sum(1 for e in ("ms-ceintl.vscode-language-pack-zh-hans",
                                 "stmicroelectronics.stm32-vscode-extension",
                                 "spencerwmiles.vscode-task-buttons") if e in exts)
        ocd = "已装" if self.state.openocd else "未装"
        vsc = "已装" if self.state.code else "未装"
        self.summary_var.set(
            f"工具链 {ok_tools}/3 · 插件 {ok_ext}/3 · OpenOCD {ocd} · VS Code {vsc}"
            f" · 共识别 {len(exts)} 个插件")
        self.status_var.set("")   # 收尾状态交给底部全局状态栏，避免两处都写“检测完成”

    # ------------------------------------------------------------ 选中与动作

    def _selected(self) -> rc.Resource | None:
        sel = self.tree.selection()
        return self._rows.get(sel[0]) if sel else None

    def _sync_primary(self) -> None:
        res = self._selected()
        if res is None:
            self.primary_text.set("打开目录")
            return
        text, level = self.state.status_for(res)
        if res.kind == "ext":
            self.primary_text.set("重新安装" if level == "ok" else "安装插件")
        elif level == "ok":
            self.primary_text.set("打开目录")
        else:
            self.primary_text.set("打开下载页")

    def run_primary(self) -> None:
        res = self._selected()
        if res is None:
            messagebox.showinfo("未选择", "请先在列表里选一项")
            return

        text, level = self.state.status_for(res)
        if res.kind == "ext":
            self._install_ext(res)
            return
        if level == "ok":
            folder = self._where_of(res)
            if res.key == "openocd":
                info = self.state.openocd or {}
                target = info.get("root") or folder
            else:
                target = folder
            self._open_path(target)
            return
        if res.url:
            webbrowser.open(res.url)
            self.log("info", f"{res.name} 未安装，已打开下载页")

    def _install_ext(self, res: rc.Resource) -> None:
        code = self.state.code or rc.vscode_exe()
        if not code:
            messagebox.showwarning("未安装 VS Code", "请先安装 Visual Studio Code")
            return
        self.status_var.set(f"正在安装 {res.name}…")
        self.btn_primary.configure(state="disabled")

        def work() -> None:
            ok, text = rc.install_extension(code, res.ext_id)
            self.state.extensions = rc.list_extensions(code)
            last = (text.splitlines() or [""])[-1]
            self.log("ok" if ok else "err",
                     f"{res.name}：{'安装成功' if ok else '安装失败'} · {last}")
            self._post(lambda: self._after_install(ok))

        threading.Thread(target=work, daemon=True).start()

    def _after_install(self, ok: bool) -> None:
        self.btn_primary.configure(state="normal")
        self._fill_tree()
        self._apply_scan()
        self.status_var.set("插件安装完成" if ok else "插件安装失败")

    def _open_path(self, path: str) -> None:
        p = Path(path)
        target = str(p if p.is_dir() else p.parent)
        if not Path(target).is_dir():
            messagebox.showwarning("目录不存在", target)
            return
        try:
            os.startfile(target)  # type: ignore[attr-defined]
        except Exception as exc:
            messagebox.showerror("打开失败", str(exc))

    def _copy_report(self) -> None:
        lines = ["STM32 环境配置助手 · 本机检测报告", ""]
        for res, category in self._check_items():
            text, _ = self.state.status_for(res)
            lines.append(f"{res.name}\t{category}\t{text}\t{self._where_of(res)}")
        lines.append("")
        lines.append(self.summary_var.get())
        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))
        self.status_var.set("检测报告已复制")
        self.log("ok", "检测报告已复制到剪贴板")

    # ------------------------------------------------------------ 轮询

    def _post(self, func) -> None:
        self._ui_tasks.put(func)

    def _poll(self) -> None:
        while True:
            try:
                task = self._ui_tasks.get_nowait()
            except queue.Empty:
                break
            try:
                task()
            except Exception as exc:
                self.log("err", f"检测页回调异常：{exc}")
        if self._scan_ready:
            self._scan_ready = False
            try:
                self._apply_scan()
            except Exception as exc:
                self.log("err", f"检测结果刷新失败：{exc}")
        self.after(120, self._poll)
