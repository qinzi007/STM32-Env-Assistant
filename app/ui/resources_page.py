"""资源页：页内分「下载」与「本机检测」两个子页。

- 下载：官方安装包 / VS Code 插件，负责把东西拿到手
- 本机检测：这台机器装了没、装在哪，负责体检
"""
from __future__ import annotations

import os
import queue
import shutil
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from app.core import resources as rc
from app.core.downloader import Downloader, human_size
from app.ui import theme
from app.ui.roundbutton import RoundButton
from app.ui.roundcard import RoundCard
from app.ui.health_page import HealthPage


class ResourcesPage(tk.Frame):
    def __init__(self, master: tk.Misc, fonts: dict, log, download_dir: str = "") -> None:
        super().__init__(master, bg=theme.BG)
        self.fonts = fonts
        self.log = log
        self.dl = Downloader()
        self.items: dict[str, rc.Resource] = {r.key: r for r in rc.DOWNLOADS}
        self._download_done_flag = True
        self._installed_exts: set[str] | None = None   # None = 还没查到
        self._exts_ready = False
        self._installing = False
        self._ui_tasks: queue.Queue = queue.Queue()

        self.dir_var = tk.StringVar(value=download_dir or str(rc.default_download_dir()))
        self.status_var = tk.StringVar(value="就绪")
        self.progress_var = tk.StringVar(value="")
        self.primary_text = tk.StringVar(value="下载")

        self.nb = ttk.Notebook(self, style="Sub.TNotebook")
        self.nb.pack(fill="both", expand=True, padx=16, pady=(12, 0))

        self.page_dl = tk.Frame(self.nb, bg=theme.BG)
        self.page_health = HealthPage(self.nb, fonts, log)
        self.nb.add(self.page_dl, text="下载")
        self.nb.add(self.page_health, text="本机检测")

        self._build_top()
        self._build_tree()
        self._build_actions()
        self._fill_tree()
        threading.Thread(target=self._scan_exts, daemon=True).start()
        self.after(150, self._poll)

    # ------------------------------------------------------------ 布局

    def _build_top(self) -> None:
        parent = self.page_dl
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(2, weight=1)

        f = self.fonts["family"]
        card = RoundCard(parent, radius=12)
        card.grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 6))
        inner = tk.Frame(card.inner, bg=theme.CARD)
        inner.pack(fill="x", padx=16, pady=10)

        head = tk.Frame(inner, bg=theme.CARD)
        head.pack(fill="x")
        tk.Frame(head, bg=theme.ACCENT, width=3, height=15).pack(side="left", padx=(0, 8))
        tk.Label(head, text="资源下载", bg=theme.CARD, fg=theme.TEXT,
                 font=(f, 10, "bold")).pack(side="left")
        tk.Label(head, text="双击列表项执行主操作；装没装看「本机检测」子页",
                 bg=theme.CARD, fg=theme.MUTED, font=self.fonts["small"]).pack(
            side="left", padx=(10, 0))
        RoundButton(head, text="打开下载目录", style="Secondary.TButton",
                   command=self._open_dir).pack(side="right")

        row = tk.Frame(inner, bg=theme.CARD)
        row.pack(fill="x", pady=(6, 0))
        tk.Label(row, text="下载目录", bg=theme.CARD, fg=theme.MUTED,
                 font=self.fonts["small"]).pack(side="left", padx=(0, 8))
        ttk.Entry(row, textvariable=self.dir_var).pack(side="left", fill="x", expand=True)
        RoundButton(row, text="选择…", style="Mini.TButton", width=5,
                   command=self._choose_dir).pack(side="left", padx=(8, 0))

    def _build_tree(self) -> None:
        parent = self.page_dl
        card = RoundCard(parent, radius=12)
        card.grid(row=2, column=0, sticky="nsew", padx=18)
        wrap = tk.Frame(card.inner, bg=theme.CARD)
        wrap.pack(fill="both", expand=True, padx=10, pady=8)
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)

        self.tree = ttk.Treeview(wrap, columns=("name", "cat", "desc"), show="headings",
                                 height=10, selectmode="browse", style="Dl.Treeview")
        for col, title, width in (("name", "资源", 320), ("cat", "类别", 150),
                                  ("desc", "说明", 460)):
            self.tree.heading(col, text=title, anchor="w")
            self.tree.column(col, width=width, anchor="w", stretch=(col == "desc"))
        self.tree.grid(row=0, column=0, sticky="nsew")

        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        sb.grid(row=0, column=1, sticky="ns", padx=(4, 0))
        self.tree.configure(yscrollcommand=sb.set)

        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._sync_primary())
        self.tree.bind("<Double-1>", lambda _e: self.run_primary())
        self.tree.bind("<Configure>", self._resize_columns)

    def _build_actions(self) -> None:
        parent = self.page_dl
        bar = tk.Frame(parent, bg=theme.BG)
        bar.grid(row=3, column=0, sticky="ew", padx=18, pady=(8, 0))

        bar.columnconfigure(4, weight=1)

        self.btn_primary = RoundButton(bar, textvariable=self.primary_text,
                                      style="Primary.TButton", command=self.run_primary)
        self.btn_primary.grid(row=0, column=0, sticky="w")
        self.btn_web = RoundButton(bar, text="打开网页", style="Secondary.TButton",
                                  command=self._open_page)
        self.btn_web.grid(row=0, column=1, sticky="w", padx=(14, 0))
        RoundButton(bar, text="复制链接", style="Secondary.TButton",
                   command=self._copy_link).grid(row=0, column=2, sticky="w", padx=(14, 0))
        self.btn_cancel = RoundButton(bar, text="取消", style="Danger.TButton",
                                     command=self._on_cancel)
        self.btn_cancel.grid(row=0, column=3, sticky="w", padx=(8, 0))
        self.btn_cancel.grid_remove()  # 只有下载中/暂停时才出现

        self.progress = ttk.Progressbar(bar, mode="determinate", length=200, value=0)
        self.progress.grid(row=0, column=5, sticky="e", padx=(12, 10))
        self.progress.grid_remove()  # 空闲时不占位
        tk.Label(bar, textvariable=self.progress_var, bg=theme.BG, fg=theme.MUTED,
                 font=self.fonts["small"]).grid(row=0, column=6, sticky="e", padx=(0, 10))
        tk.Label(bar, textvariable=self.status_var, bg=theme.BG, fg=theme.MUTED,
                 font=self.fonts["small"]).grid(row=0, column=7, sticky="e")

    def _resize_columns(self, event) -> None:
        fixed = 320 + 150 + 26
        self.tree.column("desc", width=max(240, event.width - fixed))

    def _scan_exts(self) -> None:
        try:
            code = rc.vscode_exe()
            self._installed_exts = rc.list_extensions(code) if code else set()
        except Exception as exc:
            self.log("warn", f"读取已装插件失败：{exc}")
            self._installed_exts = set()
        self._exts_ready = True

    def _is_ext_installed(self, res: rc.Resource) -> bool:
        if not res.ext_id or self._installed_exts is None:
            return False
        return res.ext_id.lower() in self._installed_exts

    # ------------------------------------------------------------ 列表

    def _fill_tree(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for res in rc.DOWNLOADS:
            self.tree.insert("", "end", iid=res.key,
                             values=(res.name, res.category, res.desc))
        children = self.tree.get_children()
        if children:
            self.tree.selection_set(children[0])
            self.tree.focus(children[0])
        self._sync_primary()

    def _selected(self) -> rc.Resource | None:
        sel = self.tree.selection()
        return self.items.get(sel[0]) if sel else None

    def _sync_primary(self) -> None:
        res = self._selected()
        active = self.dl.active or self._installing
        if active:
            self.btn_cancel.grid()
        else:
            self.btn_cancel.grid_remove()
        self.btn_web.configure(state="normal" if (res and res.web_url) else "disabled")
        if not self.dl.active:
            self.btn_primary.configure(state="normal")

        if res is None:
            self.primary_text.set("下载")
            return
        if self.dl.running:
            self.primary_text.set("暂停")
            return
        if self.dl.status == "paused":
            self.primary_text.set("继续")
            return
        if res.kind == "download":
            exists = (Path(self.dir_var.get()) / res.filename).is_file()
            part = Path(self.dir_var.get()) / (res.filename + ".part")
            if part.is_file() and not exists:
                self.primary_text.set("继续下载")
            else:
                self.primary_text.set("重新下载" if exists else "下载")
        elif res.kind == "ext" and self._installing:
            self.primary_text.set("安装中…")
            self.btn_primary.configure(state="disabled")
        elif res.kind == "ext":
            if self._installed_exts is None:
                self.primary_text.set("检查中…")
                self.btn_primary.configure(state="disabled")
            elif self._is_ext_installed(res):
                self.primary_text.set("已安装")
                self.btn_primary.configure(state="disabled")
            else:
                self.primary_text.set("安装插件")
        else:
            self.primary_text.set("在浏览器打开")

    # ------------------------------------------------------------ 轮询

    def _post(self, func) -> None:
        """worker 线程只往队列里塞回调，由主线程轮询执行（Tk 不保证跨线程安全）。"""
        self._ui_tasks.put(func)

    def _drain_ui_tasks(self) -> None:
        while True:
            try:
                task = self._ui_tasks.get_nowait()
            except queue.Empty:
                return
            try:
                task()
            except Exception as exc:
                self.log("err", f"资源页回调异常：{exc}")

    def _poll(self) -> None:
        self._drain_ui_tasks()
        try:
            if self._exts_ready:
                self._exts_ready = False
                self._sync_primary()
            if self.dl.running:
                self.progress.configure(value=int(self.dl.ratio * 100))
                if self.dl.total:
                    self.progress_var.set(
                        f"{human_size(self.dl.received)} / {human_size(self.dl.total)}"
                        f" · {human_size(self.dl.speed)}/s")
                else:
                    self.progress_var.set(f"{human_size(self.dl.received)} · "
                                          f"{human_size(self.dl.speed)}/s")
                self.status_var.set(f"正在下载 {self.dl.dest.name if self.dl.dest else ''}…")
            elif self.dl.status == "paused":
                self.status_var.set("已暂停")
                if self.dl.total:
                    self.progress_var.set(
                        f"已暂停 · {human_size(self.dl.received)} / {human_size(self.dl.total)}")
                else:
                    self.progress_var.set(f"已暂停 · {human_size(self.dl.received)}")
                self._sync_primary()
            elif self.dl.status == "done" and not self._download_done_flag:
                self._download_done_flag = True
                self.progress.configure(value=100)
                self.progress_var.set(human_size(self.dl.received))
                self.status_var.set("下载完成")
                self.btn_primary.configure(state="normal")
                self.log("ok", f"下载完成：{self.dl.dest}")
                self.btn_cancel.grid_remove()
                self._maybe_unpack(self.dl.dest)
                self._sync_primary()
            elif self.dl.status in ("error", "cancelled") and not self._download_done_flag:
                self._download_done_flag = True
                self.progress.grid_remove()
                self.btn_primary.configure(state="normal")
                if self.dl.status == "cancelled":
                    self.status_var.set("已取消")
                    self.progress_var.set("")
                    self.log("warn", "下载已取消")
                else:
                    self.status_var.set("下载失败")
                    self.log("err", f"下载失败：{self.dl.error}")
                    messagebox.showerror("下载失败", self.dl.error)
                self._sync_primary()
        except Exception as exc:
            self.log("err", f"资源页刷新异常：{exc}")
        self.after(150, self._poll)

    # ------------------------------------------------------------ 动作

    def run_primary(self) -> None:
        if self.dl.running:
            self.dl.pause()
            self.status_var.set("正在暂停…")
            self._sync_primary()
            return

        if self.dl.status == "paused":
            self._download_done_flag = False
            if self.dl.resume():
                self.progress.grid()
                self.status_var.set("继续下载…")
                self.log("info", f"继续下载（从 {human_size(self.dl.received)} 处续传）")
            else:
                messagebox.showwarning("无法继续", "没有可续传的临时文件，请重新下载")
            return

        res = self._selected()
        if res is None:
            messagebox.showinfo("未选择", "请先在列表里选一项资源")
            return

        if res.kind == "download":
            self._start_download(res)
        elif res.kind == "ext":
            self._install_ext(res)
        else:
            self._open_url(res)

    def _start_download(self, res: rc.Resource) -> None:
        folder = Path(self.dir_var.get().strip() or str(rc.default_download_dir()))
        if not folder.is_dir():
            try:
                folder.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                messagebox.showerror("目录不可用", f"{folder}\n{exc}")
                return
        dest = folder / res.filename
        if dest.exists() and not messagebox.askyesno("文件已存在",
                                                    f"{dest.name} 已存在，覆盖下载？"):
            return
        self._download_done_flag = False
        self.progress.grid()
        self.progress.configure(value=0)
        self.progress_var.set("")
        self.btn_primary.configure(state="disabled")
        if self.dl.start(res.url, dest):
            self.log("info", f"开始下载 {res.name} → {dest}")
            self.status_var.set("连接中…")
            self.after(400, lambda: self.btn_primary.configure(state="normal"))
        else:
            messagebox.showwarning("已有下载任务", "请等待当前下载结束")

    def _on_cancel(self) -> None:
        if self._installing:
            if rc.cancel_install():
                self.status_var.set("正在取消安装…")
                self.log("warn", "已请求取消插件安装")
            return
        self._cancel_download()

    def _cancel_download(self) -> None:
        if not self.dl.active:
            return
        self.dl.cancel()
        self.progress.grid_remove()
        self.progress_var.set("")
        self.status_var.set("已取消")
        self.log("warn", "下载已取消，临时文件已清理")
        self._sync_primary()

    def _maybe_unpack(self, dest: Path | None) -> None:
        """下载的是压缩包就顺手解开：普通用户拿到 tar.gz 通常不会处理。"""
        if dest is None:
            return
        name = dest.name.lower()
        if not (name.endswith(".zip") or name.endswith(".tar.gz") or name.endswith(".tgz")):
            return
        if name.endswith(".tar.gz"):
            folder_name = dest.name[:-7]
        elif name.endswith(".tgz"):
            folder_name = dest.name[:-4]
        else:
            folder_name = dest.stem
        target = dest.parent / folder_name
        self.status_var.set("正在解压…")

        def work() -> None:
            try:
                shutil.unpack_archive(str(dest), str(target))
                self._post(lambda: self._after_unpack(target, ""))
            except Exception as exc:
                self._post(lambda: self._after_unpack(target, str(exc)))

        threading.Thread(target=work, daemon=True).start()

    def _after_unpack(self, target: Path, error: str) -> None:
        if error:
            self.log("warn", f"自动解压失败：{error}")
            self.status_var.set("下载完成（解压失败，可手动解压）")
            return
        self.log("ok", f"已解压到：{target}")
        self.status_var.set("下载并解压完成")

    def _open_page(self) -> None:
        res = self._selected()
        if res is None or not res.web_url:
            return
        try:
            webbrowser.open(res.web_url)
            self.log("ok", f"已打开网页：{res.name} → {res.web_url}")
            self.status_var.set("已在浏览器打开网页")
        except Exception as exc:
            messagebox.showerror("打开失败", str(exc))

    def _install_ext(self, res: rc.Resource) -> None:
        if self._is_ext_installed(res):
            self.log("info", f"{res.name} 已安装，跳过重复安装")
            self.status_var.set("该插件已安装，无需重复安装")
            self._sync_primary()
            return
        code = rc.vscode_exe()
        if not code:
            messagebox.showwarning("未安装 VS Code", "请先安装 Visual Studio Code，再装插件")
            self._open_url(res, "已打开 VS Code 下载页")
            return
        self._installing = True
        self.status_var.set(f"正在安装 {res.name}…（可点取消）")
        self.btn_primary.configure(state="disabled")
        self._sync_primary()
        self.update_idletasks()

        def work() -> None:
            ok, text = rc.install_extension(code, res.ext_id)
            last = (text.splitlines() or [""])[-1]
            self.log("ok" if ok else "err",
                     f"{res.name}：{'安装成功' if ok else '安装失败'} · {last}")
            self._post(lambda: self._after_ext(ok))

        threading.Thread(target=work, daemon=True).start()

    def _after_ext(self, ok: bool) -> None:
        self._installing = False
        self.btn_primary.configure(state="normal")
        self.status_var.set("插件安装完成" if ok else "插件安装失败")
        self._sync_primary()
        threading.Thread(target=self._refresh_exts, daemon=True).start()
        try:
            self.page_health.refresh()
        except Exception:
            pass

    def _refresh_exts(self) -> None:
        """code --list-extensions 最慢要 25 秒，必须离开主线程。"""
        try:
            code = rc.vscode_exe()
            exts = rc.list_extensions(code) if code else set()
        except Exception as exc:
            self.log("warn", f"刷新插件状态失败：{exc}")
            exts = set()
        self._post(lambda: self._apply_exts(exts))

    def _apply_exts(self, exts: set[str] | None) -> None:
        self._installed_exts = exts
        self._sync_primary()

    def _open_url(self, res: rc.Resource, note: str = "") -> None:
        if not res.url:
            return
        try:
            webbrowser.open(res.url)
            extra = f"（提取码 {res.password}）" if res.password else ""
            self.log("ok", f"已在浏览器打开：{res.name}{extra}")
            if note:
                self.status_var.set(note)
        except Exception as exc:
            messagebox.showerror("打开失败", str(exc))

    def _copy_link(self) -> None:
        res = self._selected()
        if res is None:
            return
        if not res.url:
            self.log("warn", f"{res.name} 没有可复制的链接")
            return
        text = f"链接: {res.url}  提取码: {res.password}" if res.password else res.url
        self.clipboard_clear()
        self.clipboard_append(text)
        self.log("ok", f"已复制链接：{text}")

    def _choose_dir(self) -> None:
        folder = filedialog.askdirectory(title="选择下载目录", initialdir=self.dir_var.get())
        if folder:
            self.dir_var.set(folder)
            self._sync_primary()

    def _open_dir(self) -> None:
        folder = Path(self.dir_var.get().strip())
        if not folder.is_dir():
            messagebox.showwarning("目录不存在", str(folder))
            return
        try:
            os.startfile(str(folder))  # type: ignore[attr-defined]
        except Exception as exc:
            messagebox.showerror("打开失败", str(exc))

    def shutdown(self) -> None:
        if self.dl.running:
            self.dl.cancel()
