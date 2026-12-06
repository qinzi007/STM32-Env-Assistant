"""从零开始的教学弹窗：六格步骤 + 进度 + 关闭。

点任意一格会先关掉弹窗，再跳到该去的页签（或直接弹出选目录），
避免弹窗的 grab 挡住随后弹出的文件选择框。窗口高度按内容量一次，
换个 DPI 也不会把最后一行按钮切掉。
"""
from __future__ import annotations

import tkinter as tk
from typing import Callable

from app.ui import theme
from app.ui.roundbutton import RoundButton
from app.ui.roundcard import RoundCard
from app.ui.stepguide import StepList
from app.ui.window import apply_app_icon, center_on_parent

WIDTH = 1060


class GuideDialog(tk.Toplevel):
    def __init__(self, master: tk.Misc, fonts: dict, steps: list[dict],
                 done: set[str], on_jump: Callable[[dict], None]) -> None:
        super().__init__(master)
        self.title("从零开始 · 使用步骤")
        self.configure(bg=theme.BG)
        self.transient(master)
        self.resizable(False, False)
        self._on_jump = on_jump
        self._steps = list(steps)

        f = fonts["family"]
        card = RoundCard(self, radius=12)
        card.pack(fill="both", expand=True, padx=14, pady=14)
        wrap = tk.Frame(card.inner, bg=theme.CARD)
        wrap.pack(fill="both", expand=True, padx=16, pady=14)
        wrap.columnconfigure(0, weight=1)

        head = tk.Frame(wrap, bg=theme.CARD)
        head.grid(row=0, column=0, sticky="ew")
        tk.Frame(head, bg=theme.ACCENT, width=3, height=17).pack(side="left", padx=(0, 8))
        tk.Label(head, text="从零开始", bg=theme.CARD, fg=theme.TEXT,
                 font=(f, 12, "bold")).pack(side="left")
        self.count_var = tk.StringVar(value="")
        tk.Label(head, textvariable=self.count_var, bg=theme.CARD, fg=theme.MUTED,
                 font=fonts["small"]).pack(side="left", padx=(10, 0))

        tk.Label(wrap, text="按顺序点每一步：蓝色是当前该做的一步，绿色 ✓ 表示已完成；"
                            "点任意一格会关掉本窗口并跳到对应页签。",
                 bg=theme.CARD, fg=theme.MUTED, font=fonts["small"], anchor="w",
                 justify="left").grid(row=1, column=0, sticky="ew", pady=(6, 10))

        self.list = StepList(wrap, fonts, self._steps, on_jump=self._jump)
        self.list.grid(row=2, column=0, sticky="nsew")
        self.list.set_state(done)

        foot = tk.Frame(wrap, bg=theme.CARD)
        foot.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        self.tip_var = tk.StringVar(value="")
        tk.Label(foot, textvariable=self.tip_var, bg=theme.CARD, fg=theme.MUTED,
                 font=fonts["small"]).pack(side="left")
        RoundButton(foot, text="关闭", style="Primary.TButton",
                    command=self.destroy).pack(side="right")
        self._sync_count(done)

        self.update_idletasks()
        height = wrap.winfo_reqheight() + 2 * 14 + 2 * 14 + 6
        center_on_parent(self, master, WIDTH, height, margin=24)
        apply_app_icon(self)

        self.bind("<Escape>", lambda _e: self.destroy())
        self.after(60, self.grab_set)

    # ------------------------------------------------------------ 状态

    def _sync_count(self, done: set[str]) -> None:
        total = len(self._steps)
        current = self.list.current
        label = next((str(s.get("title")) for s in self._steps
                      if str(s.get("key")) == current), "")
        text = f"已完成 {len(done)}/{total}"
        if label:
            text += f" · 下一步：{label}"
            self.tip_var.set(f"建议下一步：{label}")
        elif len(done) >= total:
            text = f"已完成 {total}/{total} · 全部走通"
            self.tip_var.set("六步都走通了，之后改代码只需要「编译 + 烧录」")
        self.count_var.set(text)

    # ------------------------------------------------------------ 交互

    def _jump(self, step: dict) -> None:
        self.destroy()
        if callable(self._on_jump):
            self._on_jump(step)
