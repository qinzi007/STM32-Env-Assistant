"""源文件收录页：把非 CubeMX 生成的 .c/.h 挂进顶层 CMakeLists。

CubeMX 每次 Generate 都会重写 cmake/stm32cubemx/CMakeLists.txt，所以自己加的
源文件只能写顶层 CMakeLists 的 target_sources / target_include_directories
（CubeIDE 里「添加文件链接」的等价物）。这一页只干这件事，和「环境检测」页的执行配置解耦。
"""
from __future__ import annotations

import os
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Callable

from app.core import sources
from app.ui import theme
from app.ui.format import short_path
from app.ui.flatcheck import FlatCheck
from app.ui.roundbutton import RoundButton
from app.ui.roundcard import RoundCard, scale_factor


class SourcesPage(tk.Frame):
    def __init__(self, master: tk.Misc, fonts: dict, log,
                 project_getter: Callable[[], Path | None]) -> None:
        super().__init__(master, bg=theme.BG)
        self.fonts = fonts
        self.log = log
        self._project_getter = project_getter
        self._plan: sources.Plan | None = None
        self._scanned_for: str = ""

        self.summary_var = tk.StringVar(value="尚未扫描")
        self.status_var = tk.StringVar(value="就绪")
        self.project_var = tk.StringVar(value="未选择工程")
        self.prune_var = tk.BooleanVar(value=False)

        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        self._build_top()
        self._build_tree()
        self._build_actions()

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
        tk.Label(head, text="源文件收录", bg=theme.CARD, fg=theme.TEXT,
                 font=(f, 10, "bold")).pack(side="left")
        RoundButton(head, text="打开 CMakeLists", style="Secondary.TButton",
                    command=self._open_cmake).pack(side="right")

        tk.Label(inner, text="只改顶层 CMakeLists（cmake/stm32cubemx 每次 Generate 会被重写）",
                 bg=theme.CARD, fg=theme.MUTED, font=self.fonts["small"],
                 anchor="w").pack(fill="x", pady=(4, 0))

        row = tk.Frame(inner, bg=theme.CARD)
        row.pack(fill="x", pady=(8, 0))
        tk.Label(row, text="工程", bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"]).pack(side="left", padx=(0, 8))
        tk.Label(row, textvariable=self.project_var, bg=theme.CARD, fg=theme.TEXT,
                 font=self.fonts["small"], anchor="w").pack(side="left", fill="x",
                                                            expand=True)
        RoundButton(row, text="重新扫描", style="Mini.TButton",
                    command=lambda: self.scan(force=True)).pack(side="right")

        self.summary_label = tk.Label(inner, textvariable=self.summary_var, bg=theme.CARD,
                                      fg=theme.MUTED, font=self.fonts["small"], anchor="w")
        self.summary_label.pack(fill="x", pady=(6, 0))

    def _build_tree(self) -> None:
        card = RoundCard(self, radius=12)
        card.grid(row=2, column=0, sticky="nsew", padx=18, pady=(0, 8))
        body = tk.Frame(card.inner, bg=theme.CARD)
        body.pack(fill="both", expand=True, padx=12, pady=10)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        cols = ("kind", "path", "note")
        self.tree = ttk.Treeview(body, columns=cols, show="headings",
                                 style="Dl.Treeview", selectmode="browse")
        for col, text, width, anchor in (("kind", "类型", 86, "w"),
                                         ("path", "路径（相对工程根目录）", 340, "w"),
                                         ("note", "说明", 320, "w")):
            self.tree.heading(col, text=text, anchor=anchor)
            self.tree.column(col, width=width, minwidth=60, anchor=anchor,
                             stretch=(col == "path"))
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.sb = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        self.sb.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=self.sb.set)
        self.tree.tag_configure("src", foreground=theme.TEXT)
        self.tree.tag_configure("inc", foreground=theme.ACCENT)
        self.tree.tag_configure("warn", foreground=theme.AMBER)
        self.tree.tag_configure("stale", foreground=theme.MUTED)
        self.tree.bind("<Double-1>", self._open_row)
        self.tree.bind("<Configure>", self._fit_columns)

        self.empty_var = tk.StringVar(value="选好工程后会自动扫描")
        self.empty = tk.Label(body, textvariable=self.empty_var, bg=theme.CARD,
                              fg=theme.MUTED, font=self.fonts["small"],
                              anchor="center", justify="center")
        self.empty.grid(row=0, column=0, columnspan=2, sticky="nsew", pady=20)

    def _fit_columns(self, event) -> None:
        """按可视宽度分配三列，避免说明列被裁掉。"""
        width = max(360, event.width - 6)
        kind = int(round(86 * scale_factor(self)))
        path = max(180, int(width * 0.36))
        self.tree.column("kind", width=kind)
        self.tree.column("path", width=path)
        self.tree.column("note", width=max(160, width - kind - path - 4))

    def _build_actions(self) -> None:
        card = RoundCard(self, radius=12)
        card.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 12))
        bar = tk.Frame(card.inner, bg=theme.CARD)
        bar.pack(fill="x", padx=14, pady=10)

        FlatCheck(bar, "同时清理已失效的登记（文件已删除）", self.prune_var,
                  font=self.fonts["small"]).pack(side="left")
        tk.Label(bar, textvariable=self.status_var, bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"]).pack(side="left", padx=(14, 0))

        RoundButton(bar, text="收录到 CMakeLists", style="Primary.TButton",
                    command=self.apply).pack(side="right")
        RoundButton(bar, text="扫描", style="Secondary.TButton",
                    command=lambda: self.scan(force=True)).pack(side="right", padx=(0, 8))

    # ------------------------------------------------------------ 数据

    def project(self) -> Path | None:
        return self._project_getter()

    def on_show(self) -> None:
        """切到本页时自动扫描一次；工程没变就不重复扫。"""
        proj = self.project()
        key = str(proj) if proj else ""
        if key != self._scanned_for or self._plan is None:
            self.scan()

    def scan(self, force: bool = False) -> None:
        proj = self.project()
        if proj is None:
            self._plan = None
            self._scanned_for = ""
            self.project_var.set("未选择工程（在上方「工程目录」里选）")
            self.summary_var.set("尚未扫描")
            self.status_var.set("先选工程目录")
            self._fill(None)
            return
        if not force and str(proj) == self._scanned_for and self._plan is not None:
            return

        self.project_var.set(short_path(str(proj), 72))
        plan = sources.plan(proj)
        self._plan = plan
        self._scanned_for = str(proj)
        if plan.error:
            self.summary_var.set(plan.error)
            self.status_var.set("扫描失败")
            self._fill(None)
            return

        self.summary_var.set(self._summary_text(plan))
        self.status_var.set("扫描完成" if not plan.empty or plan.stale else "已一致")
        self._fill(plan)

    @staticmethod
    def _summary_text(plan: sources.Plan) -> str:
        parts = [f"待收录源文件 {len(plan.sources)}",
                 f"头文件目录 {len(plan.includes)}"]
        if plan.unresolved:
            parts.append(f"include 待补 {len(plan.unresolved)}")
        if plan.stale:
            parts.append(f"失效登记 {len(plan.stale)}")
        return "  ·  ".join(parts)

    def _fill(self, plan: sources.Plan | None) -> None:
        self.tree.delete(*self.tree.get_children())
        if plan is None:
            self._show_empty("先在上方选择工程目录")
            return
        rows: list[tuple[str, str, str, str]] = []
        for rel in plan.sources:
            rows.append(("src", "源文件", rel, "加入 target_sources"))
        for rel in plan.includes:
            rows.append(("inc", "头目录", rel, "加入 target_include_directories"))
        for issue in plan.unresolved:
            note = (f"{issue.token} → 补 {issue.root}" if issue.root
                    else f"{issue.token} → 工程里找不到该头文件")
            rows.append(("warn", "include", issue.source, note))
        for rel in plan.stale_sources:
            rows.append(("stale", "失效源文件", rel, "文件已删除，勾选后可清理"))
        for rel in plan.stale_includes:
            rows.append(("stale", "失效头目录", rel, "目录已删除，勾选后可清理"))
        for tag, kind, path, note in rows:
            self.tree.insert("", "end", values=(kind, path, note), tags=(tag,))
        if rows:
            self._show_tree()
        elif plan.empty and not plan.stale:
            self._show_empty("构建列表与源码一致，没有需要收录的文件\n"
                             "新加的 .c/.h 放进工程任意目录后，点「扫描」即可发现")
        else:
            self._show_empty("")

    def _show_tree(self) -> None:
        self.empty.grid_remove()
        if not self.tree.winfo_manager():
            self.tree.grid()
            self.sb.grid()

    def _show_empty(self, text: str) -> None:
        self.empty_var.set(text)
        if self.tree.winfo_manager():
            self.tree.grid_remove()
            self.sb.grid_remove()
        if not self.empty.winfo_manager():
            self.empty.grid(row=0, column=0, columnspan=2, sticky="nsew", pady=20)

    # ------------------------------------------------------------ 动作

    def apply(self) -> None:
        proj = self.project()
        if proj is None:
            messagebox.showinfo("源文件收录", "先在上方选择工程目录")
            return
        if self._plan is None or str(proj) != self._scanned_for:
            self.scan(force=True)
        plan = self._plan
        if plan is None or plan.error:
            messagebox.showerror("源文件收录", plan.error if plan else "扫描失败")
            return
        if plan.empty and not plan.unresolved and not (self.prune_var.get() and plan.stale):
            self.status_var.set("无需收录")
            self.log("info", "源文件收录：构建列表与源码一致，无需改动")
            return

        ok, msg = sources.apply(proj, prune=self.prune_var.get())
        self.log("ok" if ok else "err", f"源文件收录：{msg}")
        if not ok:
            messagebox.showerror("源文件收录", msg)
        self.status_var.set("已写入" if ok else "写入失败")
        self.scan(force=True)

    def _open_cmake(self) -> None:
        proj = self.project()
        if proj is None:
            messagebox.showinfo("源文件收录", "先在上方选择工程目录")
            return
        target = proj / "CMakeLists.txt"
        if not target.is_file():
            messagebox.showwarning("源文件收录", f"没有找到 {target}")
            return
        try:
            os.startfile(str(target))       # noqa: S606 - Windows 打开默认编辑器
        except Exception as exc:
            self.log("err", f"打开 CMakeLists 失败：{exc}")

    def _open_row(self, _event=None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        kind, rel, _note = self.tree.item(sel[0], "values")
        proj = self.project()
        if proj is None:
            return
        target = proj / rel
        if not target.exists() and kind == "失效源文件":
            return
        try:
            os.startfile(str(target if target.is_file() else target.parent))
        except Exception as exc:
            self.log("err", f"打开失败：{exc}")
