"""浅色主题：配色常量 + ttk 样式（clam 基底）。"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

BG = "#f5f7fa"
CARD = "#ffffff"
BORDER = "#e5e9f0"
TEXT = "#1f2937"
MUTED = "#6b7280"
ACCENT = "#2563eb"
ACCENT_DARK = "#1d4ed8"
ACCENT_SOFT = "#eef4ff"
HOVER = "#f4f6fb"
GREEN = "#15803d"
AMBER = "#b45309"
RED = "#dc2626"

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

    style.configure("TFrame", background=BG)
    style.configure("Card.TFrame", background=CARD)
    style.configure("Header.TFrame", background=CARD)

    style.configure("TLabel", background=BG, foreground=TEXT, font=(family, 10))
    style.configure("Card.TLabel", background=CARD, foreground=TEXT, font=(family, 10))
    style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=(family, 9))
    style.configure("CardMuted.TLabel", background=CARD, foreground=MUTED, font=(family, 9))
    style.configure("Title.TLabel", background=CARD, foreground=TEXT, font=(family, 17, "bold"))
    style.configure("Sub.TLabel", background=CARD, foreground=MUTED, font=(family, 9))
    style.configure("Section.TLabel", background=CARD, foreground=ACCENT, font=(family, 10, "bold"))
    style.configure("FieldLabel.TLabel", background=CARD, foreground=TEXT, font=(family, 9))
    style.configure("Status.TLabel", background=BG, foreground=MUTED, font=(family, 9))

    style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(2, 6, 2, 0))
    style.configure(
        "TNotebook.Tab",
        background=BG,
        foreground=MUTED,
        padding=(18, 9),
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
        padding=(12, 4),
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
        padding=6,
    )
    style.map("TEntry", bordercolor=[("focus", ACCENT)])

    style.configure(
        "TCombobox",
        fieldbackground=CARD,
        background=CARD,
        foreground=TEXT,
        bordercolor=BORDER,
        arrowcolor=MUTED,
        padding=5,
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", CARD)],
        # 焦点时不再变蓝：避免下拉框看起来像"被选中/异常高亮"
        bordercolor=[("focus", BORDER)],
        selectbackground=[("readonly", CARD)],
        selectforeground=[("readonly", TEXT)],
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
        borderwidth=0,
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
        padding=(9, 4),
        borderwidth=0,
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
        padding=(5, 3), borderwidth=0, font=(family, 9),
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
    style.map("Danger.TButton", background=[("active", "#ffe4e6")])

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
        rowheight=29,
        font=(family, 10),
    )
    style.map(
        "Treeview",
        background=[("selected", ACCENT_SOFT)],
        foreground=[("selected", TEXT)],
    )
    style.configure("Dl.Treeview", rowheight=29)

    style.configure(
        "Treeview.Heading",
        background="#eef2f8",
        foreground="#33415c",
        relief="flat",
        borderwidth=0,
        padding=(10, 7),
        font=(family, 10, "bold"),
    )
    style.map("Treeview.Heading", background=[("active", "#e4eaf6")])

    style.configure("TSeparator", background=BORDER)
    style.configure("Vertical.TScrollbar", background="#dbe0e9", troughcolor=BG,
                    bordercolor=BG, arrowcolor=MUTED, borderwidth=0, arrowsize=11)
    style.configure("Horizontal.TScrollbar", background="#dbe0e9", troughcolor=BG,
                    bordercolor=BG, arrowcolor=MUTED, borderwidth=0, arrowsize=11)

    return {
        "family": family,
        "mono": mono,
        "bold": (family, 10, "bold"),
        "small": (family, 9),
        "body": (family, 10),
        "log": (mono, 9),
    }
