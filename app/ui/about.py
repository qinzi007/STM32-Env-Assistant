"""关于对话框：版本号、构建信息、更新记录。"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from app import __version__
from app.core import changelog
from app.ui import theme
from app.ui.roundbutton import RoundButton
from app.ui.roundcard import RoundCard
from app.ui.window import apply_app_icon, center_on_parent


class AboutDialog(tk.Toplevel):
    def __init__(self, master: tk.Misc, fonts: dict) -> None:
        super().__init__(master)
        self.title("关于 STM32 环境配置助手")
        self.configure(bg=theme.BG)
        self.transient(master)
        self.minsize(560, 440)
        center_on_parent(self, master, 700, 540, margin=24)
        apply_app_icon(self)

        f = fonts["family"]
        card = RoundCard(self, radius=12)
        card.pack(fill="both", expand=True, padx=14, pady=14)
        wrap = tk.Frame(card.inner, bg=theme.CARD)
        wrap.pack(fill="both", expand=True, padx=4, pady=4)
        wrap.rowconfigure(2, weight=1)
        wrap.columnconfigure(0, weight=1)

        head = tk.Frame(wrap, bg=theme.CARD)
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 0))
        tk.Label(head, text="STM32 环境配置助手", bg=theme.CARD, fg=theme.TEXT,
                 font=(f, 13, "bold")).pack(side="left")
        tk.Label(head, text=f"v{__version__}", bg=theme.ACCENT_SOFT, fg=theme.ACCENT,
                 font=(f, 8), padx=7, pady=2).pack(side="left", padx=(9, 0))

        meta = tk.Label(wrap,
                        text=f"构建日期 {changelog.build_stamp()}    ·    {changelog.runtime_line()}",
                        bg=theme.CARD, fg=theme.MUTED, font=(f, 9), anchor="w")
        meta.grid(row=1, column=0, sticky="ew", padx=18, pady=(6, 10))

        text_wrap = tk.Frame(wrap, bg=theme.CARD)
        text_wrap.grid(row=2, column=0, sticky="nsew", padx=(18, 8), pady=0)
        text_wrap.rowconfigure(0, weight=1)
        text_wrap.columnconfigure(0, weight=1)

        body = tk.Text(text_wrap, wrap="char", bg=theme.CARD_SOFT, fg=theme.TEXT, relief="flat",
                       padx=12, pady=10, font=(f, 9), spacing1=2, spacing3=2,
                       state="normal")
        body.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(text_wrap, orient="vertical", command=body.yview)
        sb.grid(row=0, column=1, sticky="ns")
        body.configure(yscrollcommand=sb.set)

        body.tag_configure("ver", foreground=theme.ACCENT, font=(f, 10, "bold"),
                           spacing1=6, spacing3=2)
        body.tag_configure("item", foreground=theme.TEXT)
        body.insert("end", "更新记录\n\n", "ver")
        for entry in changelog.CHANGELOG:
            body.insert("end", f"v{entry['version']}    {entry['date']}\n", "ver")
            for item in entry["items"]:
                body.insert("end", f"·  {item}\n", "item")
            body.insert("end", "\n")
        body.configure(state="disabled")

        foot = tk.Frame(wrap, bg=theme.CARD)
        foot.grid(row=3, column=0, sticky="ew", padx=18, pady=(10, 14))
        RoundButton(foot, text="复制信息", style="Secondary.TButton",
                   command=self._copy).pack(side="left")
        RoundButton(foot, text="关闭", style="Primary.TButton",
                   command=self.destroy).pack(side="right")

        self.bind("<Escape>", lambda _e: self.destroy())
        self.after(60, self.grab_set)

    def _copy(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(changelog.plain_text())
