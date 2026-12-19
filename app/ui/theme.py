"""浅色主题（蓝白配色）：蓝色强调 + 白色卡片 + 浅蓝灰底。

只维护这一处色板：外壳、各页面、弹窗都引用这里的常量，换肤改这里即可。
"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

# ---- 表面与线条 ----
BG = "#f5f7fa"            # 页面底 / 外壳底
TOP_BAR = "#ffffff"       # 标题栏、状态条
CARD = "#ffffff"          # 卡片、弹窗内容面
CARD_SOFT = "#f7f9fc"     # 内嵌文本区、次级卡片
SOFT = "#eef2f8"          # 分段底、轻填充
FIELD_BG = "#ffffff"      # 下拉 / 字段底
HOVER = "#f0f4fb"         # hover 填充
BORDER = "#e5e9f0"        # 常规描边
HAIRLINE = "#e5e9f0"      # 分隔线 / 顶栏底边
LINE_SOFT = "#eef2f8"     # 更轻的内边

# ---- 文字 ----
TEXT = "#1f2937"
MUTED = "#6b7280"
FAINT = "#9ca3af"
DISABLED_FG = "#a5adba"

# ---- 语义色 ----
ACCENT = "#2563eb"        # 主强调：主按钮、选中态、勾选
ACCENT_DARK = "#1d4ed8"
ACCENT_SOFT = "#eef4ff"
CYAN = "#2563eb"          # HEX 高亮（蓝白配色下与主色统一）
CYAN_SOFT = "#eef4ff"
CYAN_LINE = "#bfdbfe"
BLUE = "#2563eb"          # 信息 / 当前步骤
BLUE_DARK = "#1d4ed8"
GREEN = "#15803d"
GREEN_SOFT = "#e7f6ec"
AMBER = "#b45309"
AMBER_SOFT = "#fdf6e7"
RED = "#dc2626"
RED_SOFT = "#fff1f2"

# ---- 串口页补充 ----
DARK = "#2563eb"          # 强调 chip（蓝色填充）
TEXT_SOFT = "#475569"     # 字段标签
TEXT_2 = "#4b5563"        # 次级控件文字
CHIP_OFF_BORDER = "#dfe6f1"
DISABLED_BG = "#a8b6d6"   # 禁用主按钮
SEND_BG = "#2563eb"
SEND_BG_HOVER = "#1d4ed8"
SEND_BG_PRESS = "#1e40af"

FONT_FAMILY = "Microsoft YaHei UI"


def pick_family(root: tk.Misc) -> str:
    try:
        families = set(tkfont.families(root))
    except tk.TclError:
        return FONT_FAMILY
    for name in (FONT_FAMILY, "Microsoft YaHei", "微软雅黑", "Segoe UI"):
        if name in families:
            return name
    return "TkDefaultFont"


def mono_family(root: tk.Misc) -> str:
    try:
        families = set(tkfont.families(root))
    except tk.TclError:
        return "Courier New"
    for name in ("Cascadia Mono", "Consolas", "JetBrains Mono", "Courier New"):
        if name in families:
            return name
    return "TkFixedFont"


def apply(root: tk.Tk) -> dict:
    family = pick_family(root)
    mono = mono_family(root)
    style = ttk.Style(root)
    style.theme_use("clam")

    root.configure(bg=BG)
    style.configure(".", background=BG, foreground=TEXT, font=(family, 10))

    # 下拉列表走系统 Listbox，这里的 option 让配色与整体一致
    try:
        root.option_add("*TCombobox*Listbox.background", CARD)
        root.option_add("*TCombobox*Listbox.foreground", TEXT)
        root.option_add("*TCombobox*Listbox.selectBackground", SOFT)
        root.option_add("*TCombobox*Listbox.selectForeground", TEXT)
        root.option_add("*TCombobox*Listbox.borderWidth", 0)
    except tk.TclError:
        pass

    style.configure("TFrame", background=BG)
    style.configure("Card.TFrame", background=CARD)
    style.configure("Header.TFrame", background=TOP_BAR)

    style.configure("TLabel", background=BG, foreground=TEXT, font=(family, 10))
    style.configure("Card.TLabel", background=CARD, foreground=TEXT, font=(family, 10))
    style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=(family, 9))
    style.configure("CardMuted.TLabel", background=CARD, foreground=MUTED, font=(family, 9))
    style.configure("Title.TLabel", background=CARD, foreground=TEXT, font=(family, 13, "bold"))
    style.configure("Sub.TLabel", background=CARD, foreground=MUTED, font=(family, 9))
    style.configure("Section.TLabel", background=CARD, foreground=ACCENT, font=(family, 10, "bold"))
    style.configure("FieldLabel.TLabel", background=CARD, foreground=TEXT, font=(family, 9))
    style.configure("Status.TLabel", background=BG, foreground=MUTED, font=(family, 9))

    style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(2, 6, 2, 0))
    style.configure(
        "TNotebook.Tab",
        background=BG,
        foreground=MUTED,
        padding=(16, 8),
        borderwidth=0,
        font=(family, 10),
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", ACCENT_SOFT), ("active", HOVER)],
        foreground=[("selected", ACCENT), ("active", TEXT)],
        expand=[("selected", (0, 0, 0, 0))],
    )

    # 左导航模式：顶级 Notebook 隐藏页签，只留内容区
    style.layout("Nav.TNotebook.Tab", [])
    style.configure("Nav.TNotebook", background=BG, borderwidth=0,
                    tabmargins=(0, 0, 0, 0), padding=0)

    # 页内子页签（比顶级页签更紧凑）
    style.configure("Sub.TNotebook", background=BG, borderwidth=0, tabmargins=(0, 5, 0, 0))
    style.configure(
        "Sub.TNotebook.Tab",
        background=BG,
        foreground=MUTED,
        padding=(12, 5),
        borderwidth=0,
        font=(family, 9),
    )
    style.map(
        "Sub.TNotebook.Tab",
        background=[("selected", CARD), ("active", "#eceff5")],
        foreground=[("selected", ACCENT), ("active", TEXT)],
        expand=[("selected", (0, 0, 0, 0))],
    )

    style.configure(
        "TEntry",
        fieldbackground=CARD,
        background=CARD,
        foreground=TEXT,
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
        insertcolor=TEXT,
        padding=7,
    )
    style.map("TEntry", bordercolor=[("focus", ACCENT)])

    style.configure(
        "TCombobox",
        fieldbackground=FIELD_BG,
        background=FIELD_BG,
        foreground=TEXT,
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
        arrowcolor=MUTED,
        padding=6,
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", CARD), ("disabled", "#eef2f8")],
        foreground=[("disabled", FAINT)],
        # 焦点时不再变蓝：避免下拉框看起来像"被选中/异常高亮"
        bordercolor=[("focus", BORDER)],
        selectbackground=[("readonly", CARD)],
        selectforeground=[("readonly", TEXT)],
        background=[("active", HOVER)],
    )

    style.configure(
        "Primary.TButton",
        background=ACCENT,
        foreground="#ffffff",
        bordercolor=ACCENT,
        focuscolor=ACCENT,
        padding=(18, 8),
        borderwidth=0,
        font=(family, 10, "bold"),
        relief="flat",
    )
    style.map(
        "Primary.TButton",
        background=[("pressed", ACCENT_DARK), ("active", ACCENT_DARK), ("disabled", "#a8b6d6")],
        foreground=[("disabled", "#f2f4f8")],
    )

    style.configure(
        "Secondary.TButton",
        background="#edf1f8",
        foreground="#33415c",
        bordercolor="#dbe2ee",
        lightcolor="#edf1f8",
        darkcolor="#edf1f8",
        padding=(14, 7),
        borderwidth=1,
        font=(family, 10),
        relief="flat",
    )
    style.map(
        "Secondary.TButton",
        background=[("pressed", "#d9e3f5"), ("active", "#e2e9f5"), ("disabled", "#f6f7fa")],
        foreground=[("disabled", "#9aa3b2")],
    )

    style.configure(
        "Mini.TButton",
        background="#edf1f8",
        foreground="#33415c",
        bordercolor="#dbe2ee",
        lightcolor="#edf1f8",
        darkcolor="#edf1f8",
        padding=(10, 4),
        borderwidth=1,
        font=(family, 9),
        relief="flat",
    )
    style.map(
        "Mini.TButton",
        background=[("pressed", "#d9e3f5"), ("active", "#e2e9f5"), ("disabled", "#f6f7fa")],
        foreground=[("disabled", "#9aa3b2")],
    )
    # 侧栏窄行里的极紧凑按钮（如「复位」），只求放得下两个字
    style.configure(
        "Tiny.TButton",
        background="#edf1f8", foreground="#33415c", bordercolor="#dbe2ee",
        lightcolor="#edf1f8", darkcolor="#edf1f8",
        padding=(6, 3), borderwidth=1, font=(family, 9), relief="flat",
    )
    style.map(
        "Tiny.TButton",
        background=[("pressed", "#d9e3f5"), ("active", "#e2e9f5"), ("disabled", "#f6f7fa")],
        foreground=[("disabled", "#9aa3b2")],
    )

    style.configure(
        "Danger.TButton",
        background="#fff1f2",
        foreground=RED,
        bordercolor="#fecdd3",
        padding=(14, 7),
        borderwidth=1,
        font=(family, 10),
        relief="flat",
    )
    style.map("Danger.TButton", background=[("active", "#ffe4e6")],
              foreground=[("disabled", "#e3a5ab")])

    for name in ("TRadiobutton", "TCheckbutton"):
        style.configure(name, background=CARD, foreground=TEXT, font=(family, 10), focuscolor=CARD)
        style.map(name, background=[("active", CARD)], foreground=[("disabled", "#9aa3b2")])

    style.configure(
        "TProgressbar",
        background=ACCENT,
        troughcolor="#e6eaf2",
        borderwidth=0,
        thickness=4,
    )

    style.configure(
        "Treeview",
        background=CARD,
        fieldbackground=CARD,
        foreground=TEXT,
        borderwidth=0,
        rowheight=31,
        font=(family, 10),
    )
    style.map(
        "Treeview",
        background=[("selected", ACCENT_SOFT)],
        foreground=[("selected", TEXT)],
    )
    style.configure("Dl.Treeview", rowheight=31)

    style.configure(
        "Treeview.Heading",
        background="#eef2f8",
        foreground="#33415c",
        relief="flat",
        borderwidth=0,
        padding=(10, 8),
        font=(family, 9, "bold"),
    )
    style.map("Treeview.Heading", background=[("active", "#e4eaf6")])

    style.configure("TSeparator", background=BORDER)
    style.configure("Vertical.TScrollbar", background="#dbe0e9", troughcolor=CARD,
                    bordercolor=CARD, arrowcolor=MUTED, borderwidth=0, arrowsize=10,
                    relief="flat")
    style.configure("Horizontal.TScrollbar", background="#dbe0e9", troughcolor=CARD,
                    bordercolor=CARD, arrowcolor=MUTED, borderwidth=0, arrowsize=10,
                    relief="flat")

    return {
        "family": family,
        "mono": mono,
        "bold": (family, 10, "bold"),
        "small": (family, 9),
        "body": (family, 10),
        "log": (mono, 9),
        "h1": (family, 13, "bold"),
        "h2": (family, 11, "bold"),
        "h3": (family, 10, "bold"),
        "tiny": (family, 8),
    }
