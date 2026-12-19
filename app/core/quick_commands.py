"""快捷输入：指令分组与指令条目的数据层（校验 / 存取 / 增删）。

存放位置：%APPDATA%\\Stm32EnvTool\\quick_commands.json（与 profile.json 同目录）。
写入走「临时文件 + os.replace」原子替换；读到坏文件先备份 .bak 再回退默认数据。
"""
from __future__ import annotations

import copy
import json
import os
import shutil
from pathlib import Path

from app.core import serial_port as sp

FILE_NAME = "quick_commands.json"
MODE_TEXT = "text"
MODE_HEX = "hex"


def _dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    path = Path(base) / "Stm32EnvTool"
    path.mkdir(parents=True, exist_ok=True)
    return path


def path() -> Path:
    return _dir() / FILE_NAME


def defaults() -> dict:
    """首次启动的示例数据：常用 5 条 + BD-BT26 27 条。"""
    common = [
        {"id": "c_001", "title": "重启模块", "mode": "text", "payload": "AT+RST"},
        {"id": "c_002", "title": "查询版本信息", "mode": "text", "payload": "AT+GMR"},
        {"id": "c_003", "title": "扫描 WiFi 热点", "mode": "text", "payload": "AT+CWLAP"},
        {"id": "c_004", "title": "HEX 测试数据", "mode": "hex", "payload": "01 02 03 04"},
        {"id": "c_005", "title": "连接 WiFi 网络", "mode": "text",
         "payload": 'AT+CWJAP="SSID","PASSWORD"'},
    ]
    bt26 = [
        {"id": "b_001", "title": "测试通信", "mode": "text", "payload": "AT"},
        {"id": "b_002", "title": "重启模块", "mode": "text", "payload": "AT+RST"},
        {"id": "b_003", "title": "查询版本信息", "mode": "text", "payload": "AT+GMR"},
        {"id": "b_004", "title": "恢复出厂设置", "mode": "text", "payload": "AT+RESTORE"},
        {"id": "b_005", "title": "查询当前模式", "mode": "text", "payload": "AT+CWMODE?"},
        {"id": "b_006", "title": "设置 Station 模式", "mode": "text", "payload": "AT+CWMODE=1"},
        {"id": "b_007", "title": "设置 AP 模式", "mode": "text", "payload": "AT+CWMODE=2"},
        {"id": "b_008", "title": "设置 AP+Station", "mode": "text", "payload": "AT+CWMODE=3"},
        {"id": "b_009", "title": "扫描 WiFi 热点", "mode": "text", "payload": "AT+CWLAP"},
        {"id": "b_010", "title": "连接 WiFi 网络", "mode": "text",
         "payload": 'AT+CWJAP="SSID","PASSWORD"'},
        {"id": "b_011", "title": "断开 WiFi 连接", "mode": "text", "payload": "AT+CWQAP"},
        {"id": "b_012", "title": "查询已连接热点", "mode": "text", "payload": "AT+CWJAP?"},
        {"id": "b_013", "title": "查询本机 IP", "mode": "text", "payload": "AT+CIFSR"},
        {"id": "b_014", "title": "查询 AP 配置", "mode": "text", "payload": "AT+CWSAP?"},
        {"id": "b_015", "title": "设置 AP 名称与密码", "mode": "text",
         "payload": 'AT+CWSAP="SSID","PASSWORD",1,3'},
        {"id": "b_016", "title": "查询 DHCP 状态", "mode": "text", "payload": "AT+CWDHCP?"},
        {"id": "b_017", "title": "开启 Station DHCP", "mode": "text", "payload": "AT+CWDHCP=1,1"},
        {"id": "b_018", "title": "查询透传模式", "mode": "text", "payload": "AT+CIPMODE?"},
        {"id": "b_019", "title": "进入透传模式", "mode": "text", "payload": "AT+CIPMODE=1"},
        {"id": "b_020", "title": "开启多连接", "mode": "text", "payload": "AT+CIPMUX=1"},
        {"id": "b_021", "title": "建立 TCP 连接", "mode": "text",
         "payload": 'AT+CIPSTART="TCP","192.168.4.1",8080'},
        {"id": "b_022", "title": "发送数据", "mode": "text", "payload": "AT+CIPSEND=4"},
        {"id": "b_023", "title": "关闭 TCP 连接", "mode": "text", "payload": "AT+CIPCLOSE"},
        {"id": "b_024", "title": "查询连接状态", "mode": "text", "payload": "AT+CIPSTATUS"},
        {"id": "b_025", "title": "设置波特率", "mode": "text",
         "payload": "AT+UART_DEF=115200,8,1,0,0"},
        {"id": "b_026", "title": "HEX 测试数据", "mode": "hex", "payload": "01 02 03 04"},
        {"id": "b_027", "title": "查询 MAC 地址", "mode": "text", "payload": "AT+CIPSTAMAC?"},
    ]
    return {
        "version": 1,
        "active_group": "common",
        "groups": [
            {"id": "common", "name": "常用", "commands": common},
            {"id": "bdbt26", "name": "BD-BT26", "commands": bt26},
        ],
    }


def _clean_text(value, fallback: str = "") -> str:
    if isinstance(value, str):
        text = value.replace("\r\n", "\n").replace("\r", "\n")
        return text.strip() or fallback
    return fallback


def _next_id(prefix: str, taken: set[str]) -> str:
    i = 1
    while True:
        cand = f"{prefix}_{i:03d}"
        if cand not in taken:
            taken.add(cand)
            return cand
        i += 1


def normalize(raw) -> dict:
    """把任意读到的 JSON 收敛成合法结构；坏到没法用就回退默认示例。"""
    if not isinstance(raw, dict):
        return defaults()
    groups_in = raw.get("groups")
    if not isinstance(groups_in, list):
        return defaults()

    groups: list[dict] = []
    taken_g: set[str] = set()
    taken_c: set[str] = set()
    for gi, g in enumerate(groups_in):
        if not isinstance(g, dict):
            continue
        gid = g.get("id")
        gid = gid.strip() if isinstance(gid, str) else ""
        if not gid or gid in taken_g:
            gid = _next_id("g", taken_g)
        else:
            taken_g.add(gid)
        name = _clean_text(g.get("name"), f"分组 {gi + 1}")
        cmds: list[dict] = []
        raw_cmds = g.get("commands")
        if isinstance(raw_cmds, list):
            for c in raw_cmds:
                if not isinstance(c, dict):
                    continue
                payload = _clean_text(c.get("payload"))
                if not payload:
                    continue
                mode = c.get("mode") if c.get("mode") in (MODE_TEXT, MODE_HEX) else MODE_TEXT
                title = _clean_text(c.get("title"), "未命名命令")
                cid = c.get("id")
                cid = cid.strip() if isinstance(cid, str) else ""
                if not cid or cid in taken_c:
                    cid = _next_id("c", taken_c)
                else:
                    taken_c.add(cid)
                cmds.append({"id": cid, "title": title, "mode": mode, "payload": payload})
        groups.append({"id": gid, "name": name, "commands": cmds})

    if not groups:
        return defaults()
    ids = [g["id"] for g in groups]
    active = raw.get("active_group")
    if active not in ids:
        active = ids[0]
    return {"version": 1, "active_group": active, "groups": groups}


def load() -> dict:
    p = path()
    if not p.is_file():
        return defaults()
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        try:
            shutil.copyfile(p, p.with_suffix(".json.bak"))
        except OSError:
            pass
        return defaults()
    return normalize(raw)


def save(data: dict) -> None:
    """原子写入；目录不存在会自动建。写失败抛 OSError 由界面提示。"""
    p = path()
    cleaned = normalize(copy.deepcopy(data))
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(cleaned, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def validate(mode: str, payload: str) -> tuple[bool, str]:
    """返回 (是否合法, 错误提示)。text 非空；hex 允许空格/逗号/0x，必须是偶数字节。"""
    text = (payload or "").strip()
    if not text:
        return False, "内容不能为空"
    if mode == MODE_HEX:
        try:
            sp.parse_hex(text)
        except ValueError as exc:
            return False, str(exc) or "HEX 格式不正确"
    return True, ""


def find_group(data: dict, gid: str) -> dict | None:
    for g in data.get("groups", []):
        if g.get("id") == gid:
            return g
    return None


def find_command(data: dict, gid: str, cid: str) -> dict | None:
    g = find_group(data, gid)
    if not g:
        return None
    for c in g.get("commands", []):
        if c.get("id") == cid:
            return c
    return None


def add_group(data: dict, name: str) -> dict:
    gid = _next_id("g", {g["id"] for g in data.get("groups", [])})
    group = {"id": gid, "name": name.strip() or "未命名分组", "commands": []}
    data.setdefault("groups", []).append(group)
    return group


def delete_group(data: dict, gid: str) -> bool:
    groups = data.get("groups", [])
    for i, g in enumerate(groups):
        if g.get("id") == gid:
            if len(groups) <= 1:
                return False
            groups.pop(i)
            if data.get("active_group") == gid:
                data["active_group"] = groups[0]["id"]
            return True
    return False


def add_command(data: dict, gid: str, title: str, mode: str,
                payload: str) -> dict | None:
    g = find_group(data, gid)
    if not g:
        return None
    taken: set[str] = set()
    for grp in data.get("groups", []):
        for c in grp.get("commands", []):
            taken.add(c.get("id", ""))
    cmd = {
        "id": _next_id("c", taken),
        "title": title.strip() or "未命名命令",
        "mode": MODE_HEX if mode == MODE_HEX else MODE_TEXT,
        "payload": payload.strip().replace("\r\n", "\n").replace("\r", "\n"),
    }
    g.setdefault("commands", []).append(cmd)
    return cmd


def update_command(data: dict, gid: str, cid: str, title: str, mode: str,
                   payload: str) -> dict | None:
    cmd = find_command(data, gid, cid)
    if cmd is None:
        return None
    cmd["title"] = title.strip() or "未命名命令"
    cmd["mode"] = MODE_HEX if mode == MODE_HEX else MODE_TEXT
    cmd["payload"] = payload.strip().replace("\r\n", "\n").replace("\r", "\n")
    return cmd


def delete_command(data: dict, gid: str, cid: str) -> bool:
    g = find_group(data, gid)
    if not g:
        return False
    cmds = g.get("commands", [])
    for i, c in enumerate(cmds):
        if c.get("id") == cid:
            cmds.pop(i)
            return True
    return False
