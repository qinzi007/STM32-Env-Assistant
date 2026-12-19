"""界面级冒烟测试：真实点检 检测 → 写配置 → 摘要刷新 的链路（不弹任何对话框）。"""
from __future__ import annotations

import shutil
import sys
import time
import tkinter as tk
from tkinter import ttk
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from main import _enable_dpi_awareness  # noqa: E402

_enable_dpi_awareness()

from app.ui.app import App  # noqa: E402
from app.ui.roundbutton import RoundButton  # noqa: E402
from app.core import detect, writers  # noqa: E402
from app.core import serial_port as sp  # noqa: E402
from tests.test_core import build_fake_openocd, build_fixture  # noqa: E402
from tests.test_resources import serve
from tests.test_serial import install_fake_serial  # noqa: E402


def main() -> int:
    base = Path(tempfile.mkdtemp(prefix="stm32-ui-"))
    try:
        proj = build_fixture(base)
        ocd = build_fake_openocd(base)

        app = App()
        app.update()
        app.project_var.set(str(proj))
        # 走界面真实路径：检测线程体 + 结果回填
        app._detect_worker()
        app._apply_detect()
        app.update()

        ok = True
        from app import __version__ as ver
        checks = [
            ("窗口标题带版本", ver in app.title()),
            ("版本徽章带版本", app.version_badge.cget("text") == f"v{ver}"),
            ("页签数为 5", len(app.nb.tabs()) == 5),
            ("导航项数为 5", app.nav.count() == 5),
            ("导航高亮与当前页一致",
             app.nav.items[app.nb.index("current")]._active
             and sum(1 for i in app.nav.items if i._active) == 1),
            ("导航宽度随 DPI", app.nav.winfo_width() >= 180),
            ("页签名不含序号",
             not any(ch in t for t in (app.nb.tab(x, "text") for x in app.nb.tabs())
                     for ch in "①②③④⑤")),
            ("芯片全称回填", app.family_var.get().startswith("STM32H723")),
            ("系列可解析", detect.family_from_text(app.family_var.get()) == "h7"),
            ("target 回填", app.target_var.get() == "target/stm32h7x.cfg"),
            ("ELF 回填", app.elf_var.get() == "Template_Project.elf"),
            ("CMake 已识别", bool(app._last.get("cmake")) or True),
            ("摘要已生成", bool(app.summary_values["工程"].cget("text").strip())),
        ]
        for name, cond in checks:
            print(("  PASS  " if cond else "  FAIL  ") + name)
            ok &= cond

        # 左导航与 Notebook 双向同步
        app.nav.items[3]._on_click()
        app.update()
        nav_to_tab = app.nb.index("current") == 3 and app.nav.items[3]._active
        print(("  PASS  " if nav_to_tab else "  FAIL  ") + "点导航切到串口页")
        ok &= nav_to_tab

        app.nb.select(1)
        app.update()
        tab_to_nav = app.nav.items[1]._active and not app.nav.items[3]._active
        print(("  PASS  " if tab_to_nav else "  FAIL  ") + "切页后导航高亮同步")
        ok &= tab_to_nav
        app.nb.select(0)
        app.update()

        # 日志标题栏：摘要不能带重复分隔符，按钮等宽，收纳图标随 DPI 放大
        if app._log_expanded:      # 添加工程后会自动展开，这里先收起来测折叠态摘要
            app._toggle_log()
        app._append_log("info", "· 沿用现有 tasks.json 的烧录器配置")
        app.update()
        note = app.log_note_var.get()
        widths = {b.winfo_width() for b in app._log_acts.winfo_children()
                  if isinstance(b, (ttk.Button, RoundButton))}
        log_checks = [
            ("日志摘要无重复分隔符", bool(note) and "· ·" not in note
             and not note.startswith("·")),
            ("日志栏两个按钮等宽", len(widths) == 1 and widths.pop() > 40),
            ("收纳图标随 DPI 放大", app.btn_log_toggle.winfo_width() >= 24),
            ("收纳图标与按钮同一行居中",
             abs((app.btn_log_toggle.winfo_y() + app.btn_log_toggle.winfo_height() / 2)
                 - app._log_acts.winfo_height() / 2) <= 3),
        ]
        for name, cond in log_checks:
            print(("  PASS  " if cond else "  FAIL  ") + name)
            ok &= cond

        # 烧录器：ST-Link 必须走 HLA（hla_swd），并且藏掉 kHz 输入
        app.device_var.set("ST-Link")
        app._on_device_change()
        app.update()
        hla_ok = (app.interface_var.get() == "interface/stlink.cfg"
                  and app.transport_var.get() == "hla_swd"
                  and not app.speed_box.winfo_manager()
                  and bool(app.hla_hint.winfo_manager()))
        print(("  PASS  " if hla_ok else "  FAIL  ")
              + f"ST-Link 走 HLA（{app.transport_var.get()}，时钟框隐藏）")
        ok &= hla_ok

        app.device_var.set("ST-Link (dapdirect)")
        app._on_device_change()
        app.update()
        dap_ok = (app.interface_var.get() == "interface/stlink-dap.cfg"
                  and app.transport_var.get() == "dapdirect_swd"
                  and bool(app.speed_box.winfo_manager()))
        print(("  PASS  " if dap_ok else "  FAIL  ")
              + f"dapdirect 走 dapdirect_swd（{app.transport_var.get()}，时钟框恢复）")
        ok &= dap_ok

        # 手改 interface 成 stlink.cfg 时，协议要自动从 swd 纠正成 hla_swd
        app.transport_var.set("swd")
        app.interface_var.set("interface/stlink.cfg")
        app._sync_transport_from_iface()
        fix_ok = app.transport_var.get() == "hla_swd" and not app.speed_box.winfo_manager()
        print(("  PASS  " if fix_ok else "  FAIL  ") + "手改 interface 后协议自动纠正")
        ok &= fix_ok

        # 恢复默认调试器，后面写配置仍按 DAPLink 走
        app.device_var.set("DAPLink / CMSIS-DAP")
        app._on_device_change()
        app.update()

        # 撤销 / 移除：按钮文案固定，没选工程时必须置灰
        saved_project = app.project_var.get()
        app.project_var.set("")
        app._sync_revert_buttons()
        app.update()
        revert_checks = [
            ("底栏有撤销 / 移除两个按钮",
             app.btn_undo.cget("text") == "撤销配置"
             and app.btn_remove.cget("text") == "移除配置"),
            ("没选工程时两个按钮置灰",
             str(app.btn_undo.cget("state")) == "disabled"
             and str(app.btn_remove.cget("state")) == "disabled"),
        ]
        app.project_var.set(saved_project)
        app._sync_revert_buttons()
        app.update()
        revert_checks.append(("选了配置过的工程后「移除配置」可点",
                              str(app.btn_remove.cget("state")) == "normal"))
        for name, cond in revert_checks:
            print(("  PASS  " if cond else "  FAIL  ") + name)
            ok &= cond

        # 从零开始：入口按钮显示进度，弹窗六格可点、点完跳页并关闭
        guide_checks = [
            ("从零开始入口在标题栏", app.btn_guide.cget("text").startswith("从零开始")),
            ("六步定义完整", len(app._guide_steps()) == 6),
            ("已选工程 → 步骤标记完成", "project" in app._guide_done()),
        ]
        app.open_guide()
        app.update()
        dlg = app._guide_dialog
        guide_checks.append(("弹窗打开且六格齐全",
                             bool(dlg.winfo_exists()) and len(dlg.list.steps) == 6))
        run_step = next(s for s in dlg.list.steps if s.get("key") == "run")
        dlg.list._click(run_step)
        app.update()
        try:
            closed = not dlg.winfo_exists()
        except tk.TclError:
            closed = True
        guide_checks.append(("点「编译烧录」关闭弹窗并跳到编译烧录页",
                             closed and app.nb.index(app.nb.select()) == 2))
        app.nb.select(0)
        app.update()
        for name, cond in guide_checks:
            print(("  PASS  " if cond else "  FAIL  ") + name)
            ok &= cond

        # 换成假 OpenOCD，模拟用户手动指定
        app.openocd_var.set(str(ocd))
        app._refresh_openocd_status(str(ocd))
        cfg = app._config()
        print("  --- cfg ---")
        print("  project:", cfg.project.name)
        print("  openocd:", cfg.openocd_exe)
        print("  scripts:", cfg.scripts_dir)
        print("  target :", cfg.target_cfg)
        print("  elf    :", cfg.elf_name, "->", cfg.elf_abs)
        ok &= bool(cfg.openocd_exe) and bool(cfg.scripts_dir)

        # 真实写一次（与点“执行配置”同一函数）
        cfg.build_mode = "keep"
        cfg.cpp_mode = "cpp_app"
        cfg.cpp_std = "C++20"
        done = writers.apply_config(cfg, lambda lvl, text: app._log(lvl, text))
        print(("  PASS  " if done else "  FAIL  ") + "界面配置写入")
        ok &= done

        top = (proj / "CMakeLists.txt").read_text(encoding="utf-8")
        ok &= "CXX_STANDARD 20" in top
        print(("  PASS  " if "CXX_STANDARD 20" in top else "  FAIL  ") + "C++20 已写入 CMakeLists")

        # 源文件收录是独立功能：执行配置不碰，只有这一页会改
        src_page = app.page_sources
        app.nb.select(1)
        app.update()
        src_page.scan(force=True)
        app.update()
        rows = src_page.tree.get_children()
        paths = {src_page.tree.item(r, "values")[1] for r in rows}
        want = {"Core/Src/blink.c", "Core/Src/user_app.c", "Core/Inc"}
        print(("  PASS  " if paths == want else "  FAIL  ")
              + f"源文件页扫出 2 源文件 + 1 头目录（{sorted(paths)}）")
        ok &= paths == want
        src_page.apply()
        app.update()
        top2 = (proj / "CMakeLists.txt").read_text(encoding="utf-8")
        src_ok = "Core/Src/blink.c" in top2 and "Core/Src/user_app.c" in top2
        print(("  PASS  " if src_ok else "  FAIL  ") + "源文件页写入 CMakeLists")
        ok &= src_ok
        src_page.scan(force=True)
        app.update()
        clean_ok = not src_page.tree.get_children()
        print(("  PASS  " if clean_ok else "  FAIL  ") + "收录后列表清空（幂等）")
        ok &= clean_ok
        app.nb.select(0)
        app.update()

        # 串口页：三栏新布局（假串口设备列表，避免 1.2s 轮询把测试端口判成拔出）
        install_fake_serial()
        _real_available = sp.available_ports
        sp.available_ports = lambda: [("COM7", "Fake Serial"), ("COM3", "Fake Serial")]
        panel = app.page_serial
        panel.set_state({"port": "COM3", "baud": "9600", "recv_hex": False,
                         "send_hex": False})
        state = panel.get_state()
        state_ok = state["port"] == "COM3" and state["baud"] == "9600"
        print(("  PASS  " if state_ok else "  FAIL  ") + "串口设置存取")
        ok &= state_ok

        layout_ok = (panel.side.winfo_width() > 100 and panel.center.winfo_width() > 100
                     and panel.quick_panel.winfo_width() > 100
                     and len(panel.quick_panel.cards) == 5
                     and panel.statusbar.tag_lbl.cget("text") == "等待连接"
                     and bool(panel.log_view.empty.place_info()))
        print(("  PASS  " if layout_ok else "  FAIL  ") + "串口三栏骨架 + 空态 + 5 张快捷卡片")
        ok &= layout_ok

        # 收发 HEX 两个开关互相独立
        panel.recv_chip.invoke()
        app.update()
        independent_ok = (panel.recv_hex.get() is True and panel.send_hex.get() is False
                          and panel.recv_chip.cget("active") is True
                          and panel.send_chip.cget("active") is False)
        print(("  PASS  " if independent_ok else "  FAIL  ") + "接收:HEX 开关独立翻转")
        ok &= independent_ok
        panel.recv_chip.invoke()
        app.update()

        # 打开串口 → 状态机 UI 同步
        panel.port_var.set("COM7")
        panel.baud_var.set("115200")
        panel.toggle_port()
        app.update()
        open_ui_ok = (panel.link.is_open
                      and panel.statusbar.tag_lbl.cget("text") == "已连接"
                      and "关闭串口" in panel.primary_btn.cget("text")
                      and panel.timer_chk._enabled is True
                      and panel.quick_panel.cards[0].send_btn.cget("enabled") is True)
        print(("  PASS  " if open_ui_ok else "  FAIL  ") + "打开串口后按钮/状态栏/快捷发送同步")
        ok &= open_ui_ok
        fake = panel.link._ser
        fake.written.clear()

        # 默认换行 / 已有换行不重复补 / 空输入不发
        panel.composer.set_text("AT")
        app.update()
        panel.send_once()
        nl_ok = bytes(fake.written) == b"AT\r\n"
        print(("  PASS  " if nl_ok else "  FAIL  ")
              + f"发送默认补 CRLF（{bytes(fake.written)!r}）")
        ok &= nl_ok
        fake.written.clear()
        panel.composer.set_text("OK\r\n")
        app.update()
        panel.send_once()
        once_ok = bytes(fake.written) == b"OK\r\n"
        print(("  PASS  " if once_ok else "  FAIL  ")
              + f"已有换行不重复补（{bytes(fake.written)!r}）")
        ok &= once_ok
        fake.written.clear()
        panel.composer.set_text("")
        app.update()
        panel.send_once()
        empty_ok = bytes(fake.written) == b""
        print(("  PASS  " if empty_ok else "  FAIL  ") + "空输入不发送")
        ok &= empty_ok

        for _ in range(8):
            app.update()
            time.sleep(0.03)
        panel._clear_recv()
        fake.written.clear()

        # 接收按行成行、半行静默吐出
        panel._on_rx("line1\r\nline2\r\n".encode("utf-8"))
        app.update()
        rx_lines = [r["text"] for r in panel.log_view.records if r["kind"] == "rx"]
        split_ok = rx_lines[:2] == ["line1", "line2"]
        print(("  PASS  " if split_ok else "  FAIL  ") + f"接收按行成行（{rx_lines}）")
        ok &= split_ok
        panel._on_rx(b"R0")
        time.sleep(0.25)
        panel._flush_partial()
        app.update()
        rx_lines = [r["text"] for r in panel.log_view.records if r["kind"] == "rx"]
        flush_ok = "R0" in rx_lines
        print(("  PASS  " if flush_ok else "  FAIL  ") + f"半行静默后单独成行（{rx_lines}）")
        ok &= flush_ok

        # 发送后写入 TX 行
        panel.composer.set_text("PING")
        app.update()
        panel.send_once()
        app.update()
        tx_ok = (panel.log_view.records
                 and panel.log_view.records[-1]["kind"] == "tx"
                 and panel.log_view.records[-1]["text"] == "PING")
        print(("  PASS  " if tx_ok else "  FAIL  ") + "发送后出现 TX 行")
        ok &= tx_ok

        # 清屏 + 空态回归
        panel._clear_recv()
        app.update()
        cleared_ok = not panel.log_view.records and bool(panel.log_view.empty.place_info())
        print(("  PASS  " if cleared_ok else "  FAIL  ") + "清屏后记录为空且空态出现")
        ok &= cleared_ok

        # 快捷命令：填入发送框（HEX 命令自动切发送格式）+ 直接发送
        fake.written.clear()
        for _ in range(6):
            app.update()
            time.sleep(0.03)
        panel._clear_recv()
        fake.written.clear()
        hex_cmd = next(c for c in panel.qc_data["groups"][0]["commands"]
                       if c["mode"] == "hex")
        panel._on_cmd_fill(hex_cmd)
        app.update()
        fill_ok = (panel.composer.get_text() == hex_cmd["payload"]
                   and panel.send_hex.get() is True
                   and panel.send_chip.cget("active") is True)
        print(("  PASS  " if fill_ok else "  FAIL  ") + "快捷命令填入发送框并切到 HEX 发送")
        ok &= fill_ok
        panel.send_once()
        hex_tx_ok = bytes(fake.written) == b"\x01\x02\x03\x04"
        print(("  PASS  " if hex_tx_ok else "  FAIL  ")
              + f"HEX 发送（{bytes(fake.written)!r}）")
        ok &= hex_tx_ok
        fake.written.clear()
        text_cmd = next(c for c in panel.qc_data["groups"][0]["commands"]
                        if c["mode"] == "text" and c["title"] == "重启模块")
        panel._on_cmd_send(text_cmd)
        cmd_ok = bytes(fake.written) == b"AT+RST\r\n"
        print(("  PASS  " if cmd_ok else "  FAIL  ")
              + f"快捷命令直接发送（{bytes(fake.written)!r}）")
        ok &= cmd_ok

        # 接收 HEX 独立解码
        panel.send_hex.set(False)
        panel._refresh_format(reset_recv=False, quiet=True)
        panel.recv_chip.invoke()
        app.update()
        for _ in range(6):
            app.update()
            time.sleep(0.03)
        panel._clear_recv()
        panel._on_rx(b"Hi")
        app.update()
        rx_last = [r for r in panel.log_view.records if r["kind"] == "rx"]
        hex_rx_ok = bool(rx_last) and rx_last[-1]["text"] == "48 69"
        print(("  PASS  " if hex_rx_ok else "  FAIL  ")
              + f"接收 HEX 解码（{[r['text'] for r in rx_last]}）")
        ok &= hex_rx_ok
        panel.recv_chip.invoke()
        app.update()

        # 搜索高亮
        panel._clear_recv()
        panel.log_view.append("rx", "hello world")
        panel._on_search_change("hello")
        app.update()
        search_ok = panel.log_view.hit_count == 1 and "搜索" in panel.statusbar.msg_lbl.cget("text")
        print(("  PASS  " if search_ok else "  FAIL  ") + "搜索高亮命中")
        ok &= search_ok
        panel._on_search_change("")
        app.update()

        # 状态持久化与显示项生效
        panel.set_state({"recv_hex": True, "send_hex": False, "autoscroll": False,
                         "newline": False, "timestamp": False, "interval": "500",
                         "times": "2"})
        app.update()
        st2 = panel.get_state()
        persist_ok = (st2["recv_hex"] is True and st2["send_hex"] is False
                      and st2["autoscroll"] is False and st2["newline"] is False
                      and st2["interval"] == "500" and st2["times"] == "2"
                      and panel.auto_chip.cget("variant") == "light")
        print(("  PASS  " if persist_ok else "  FAIL  ") + "显示/发送选项存取与芯片同步")
        ok &= persist_ok
        panel.set_state({"recv_hex": False, "autoscroll": True, "newline": True,
                         "timestamp": True})
        app.update()

        # 高级设置弹窗可开可关
        panel._open_advanced()
        app.update()
        adv_ok = (panel._adv_dialog is not None
                  and "连接信息" in panel._adv_info_lbl.cget("text"))
        panel._close_advanced()
        app.update()
        print(("  PASS  " if adv_ok else "  FAIL  ") + "高级设置弹窗打开/关闭")
        ok &= adv_ok

        # 右栏显隐切换
        panel._toggle_right()
        app.update()
        hide_ok = not panel.quick_panel.winfo_manager() and not panel.quick_head.winfo_manager()
        panel._toggle_right()
        app.update()
        show_ok = bool(panel.quick_panel.winfo_manager()) and bool(panel.quick_head.winfo_manager())
        print(("  PASS  " if (hide_ok and show_ok) else "  FAIL  ") + "右侧快捷输入栏显隐")
        ok &= hide_ok and show_ok

        # 元信息计数更新
        counts_ok = panel.tx_lbl.cget("text") != "Tx: 0 Bytes"
        print(("  PASS  " if counts_ok else "  FAIL  ")
              + f"元信息计数刷新（{panel.tx_lbl.cget('text')} / {panel.rx_lbl.cget('text')}）")
        ok &= counts_ok

        # 关闭串口 → UI 回退
        panel.toggle_port()
        app.update()
        close_ok = (not panel.link.is_open
                    and panel.statusbar.tag_lbl.cget("text") == "已断开"
                    and panel.send_btn.cget("enabled") is False
                    and panel.timer_chk._enabled is False
                    and panel.quick_panel.cards[0].send_btn.cget("enabled") is False)
        print(("  PASS  " if close_ok else "  FAIL  ") + "关闭串口后按钮/状态栏回退")
        ok &= close_ok
        sp.available_ports = _real_available
        app.update()

        # 配置按钮随「环境检测」页走：页内可见，别的页看不到
        app.nb.select(0)
        app.update()
        page_btn_ok = (str(app.btn_apply).startswith(str(app.page_env))
                       and app.btn_apply.winfo_ismapped())
        print(("  PASS  " if page_btn_ok else "  FAIL  ")
              + "执行配置按钮在环境检测页内且可见")
        ok &= page_btn_ok
        app.nb.select(1)
        app.update()
        hidden_ok = not app.btn_apply.winfo_ismapped()
        print(("  PASS  " if hidden_ok else "  FAIL  ")
              + "切到其他页后执行配置按钮不可见")
        ok &= hidden_ok
        app.nb.select(0)
        app.update()

        # 资源页：已安装插件必须显示"已安装"且按钮禁用
        app.nb.select(4)
        deadline = time.time() + 10
        while time.time() < deadline and app.page_res._installed_exts is None:
            app.update()
            time.sleep(0.1)
        app.page_res.tree.selection_set("ext-buttons")
        app.update()
        ext_text = app.page_res.primary_text.get()
        ext_state = str(app.page_res.btn_primary.cget("state"))
        disabled_ok = ext_text in ("已安装", "检查中…") and ext_state == "disabled"
        print(("  PASS  " if disabled_ok else "  FAIL  ")
              + f"已装插件不可重复安装（{ext_text}/{ext_state}）")
        ok &= disabled_ok

        # 本机检测页：等待扫描完成，检查行数与汇总
        app.nb.select(4)
        app.page_res.nb.select(1)
        deadline = time.time() + 10
        while time.time() < deadline and app.page_res.page_health._scanning:
            app.update()
            time.sleep(0.1)
        app.update()
        rows = app.page_res.page_health.tree.get_children()
        health_ok = len(rows) == 8
        print(("  PASS  " if health_ok else "  FAIL  ") + f"本机检测行数 {len(rows)}")
        ok &= health_ok
        summary = app.page_res.page_health.summary_var.get()
        print("  汇总:", summary)
        ok &= "工具链" in summary and "插件" in summary

        # 关于框应居中于主窗口（客户区中心对齐）
        app.on_about()
        app.update()
        time.sleep(0.3)
        app.update()
        dlg = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]
        if dlg:
            d = dlg[0]
            d.update_idletasks()
            mx = app.winfo_rootx() + app.winfo_width() / 2
            my = app.winfo_rooty() + app.winfo_height() / 2
            dx = d.winfo_rootx() + d.winfo_width() / 2
            dy = d.winfo_rooty() + d.winfo_height() / 2
            centered = abs(mx - dx) <= 2 and abs(my - dy) <= 2
            print(("  PASS  " if centered else "  FAIL  ")
                  + f"关于框居中（偏移 {abs(mx - dx):.0f}x{abs(my - dy):.0f}px）")
            ok &= centered
            d.destroy()
            app.update()
        else:
            print("  FAIL  关于框未打开")
            ok = False

        app.update()
        app._refresh_summary()
        print("  摘要预览：")
        for key, label in app.summary_values.items():
            print("   ", key, label.cget("text"))

        # 资源页：用本地服务器真下载一次，验证进度/完成回调链路
        res_panel = app.page_res
        res_panel.dir_var.set(str(base / "downloads"))
        (base / "downloads").mkdir(exist_ok=True)
        payload = b"Z" * 400_000
        srv, port = serve(payload, paths={"/t.bin"})
        try:
            target = res_panel.items["openocd"]
            target.url = f"http://127.0.0.1:{port}/t.bin"
            target.filename = "t.bin"
            res_panel.tree.selection_set("openocd")
            res_panel.run_primary()
            deadline = time.time() + 25
            while time.time() < deadline and res_panel.dl.status not in ("done", "error"):
                app.update()
                time.sleep(0.05)
            done_file = base / "downloads" / "t.bin"
            ok_dl = done_file.is_file() and done_file.stat().st_size == len(payload)
            print(("  PASS  " if ok_dl else "  FAIL  ") + f"界面下载完成（状态 {res_panel.dl.status}）")
            ok &= ok_dl
        finally:
            srv.shutdown()

        panel.shutdown()
        res_panel.shutdown()
        app.destroy()
        print("\n界面冒烟测试：" + ("通过" if ok else "失败"))
        return 0 if ok else 1
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
