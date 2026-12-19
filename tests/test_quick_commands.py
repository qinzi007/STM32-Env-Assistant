"""快捷输入数据层测试：默认数据、校验、归一化、增删改、原子存取与坏文件回退。"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core import quick_commands as qc  # noqa: E402

PASS = 0
FAIL = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  {detail}")


def main() -> int:
    print("\n[1] 默认数据")
    data = qc.defaults()
    groups = data["groups"]
    check("两个默认分组", len(groups) == 2, str([g["name"] for g in groups]))
    check("常用 5 条", len(groups[0]["commands"]) == 5)
    check("BD-BT26 27 条", len(groups[1]["commands"]) == 27,
          str(len(groups[1]["commands"])))
    ids = [c["id"] for g in groups for c in g["commands"]]
    check("指令 id 不重复", len(ids) == len(set(ids)))
    check("默认激活常用组", data["active_group"] == groups[0]["id"])
    check("包含 HEX 示例",
          any(c["mode"] == "hex" for c in groups[0]["commands"]))
    check("示例数据可被 normalize 原样收敛",
          qc.normalize(data) == data)

    print("\n[2] 校验")
    check("文本非空合法", qc.validate("text", "AT")[0])
    check("文本全空白不合法", not qc.validate("text", "   ")[0])
    check("HEX 空格合法", qc.validate("hex", "01 02 AB")[0])
    check("HEX 连续/0x/逗号合法", qc.validate("hex", "0x01,0x02,0A")[0])
    check("HEX 奇数位不合法", not qc.validate("hex", "ABC")[0])
    check("HEX 非法字符不合法", not qc.validate("hex", "ZZ")[0])
    ok, msg = qc.validate("hex", "ABC")
    check("错误提示非空", (not ok) and bool(msg))

    print("\n[3] normalize 容错")
    check("非 dict 回退默认", qc.normalize("oops")["groups"][0]["name"] == "常用")
    check("缺 groups 回退默认", qc.normalize({"version": 1}) == qc.defaults())
    raw = {
        "active_group": "missing",
        "groups": [
            "bad",
            {"id": "a", "name": "", "commands": [
                "bad", {"title": "", "payload": "AT"},
                {"id": "a1", "title": "T", "payload": "   "},
                {"id": "a1", "title": "重复", "mode": "weird", "payload": "AT+X"},
            ]},
            {"id": "a", "name": "重名组", "commands": []},
        ],
    }
    n = qc.normalize(raw)
    check("跳过非 dict 分组", len(n["groups"]) == 2, str(len(n["groups"])))
    first = n["groups"][0]
    check("空 payload 指令被丢弃", len(first["commands"]) == 2, str(first["commands"]))
    check("缺失标题补默认", first["commands"][0]["title"] == "未命名命令")
    check("未知模式回退文本", first["commands"][1]["mode"] == "text")
    check("重复指令 id 被改名", len({c["id"] for c in first["commands"]}) == 2,
          str([c["id"] for c in first["commands"]]))
    check("重复分组 id 被改名", n["groups"][1]["id"] != "a")
    check("空分组名补默认", bool(n["groups"][1]["name"]))
    check("失效 active_group 回退首个", n["active_group"] == first["id"])

    print("\n[4] 增删改")
    data = qc.defaults()
    g = qc.add_group(data, "自定义")
    check("新建分组 id 唯一", g["id"] not in ("common", "bdbt26"))
    cmd = qc.add_command(data, g["id"], "点灯", "text", "LED ON")
    check("新增命令成功", cmd is not None and qc.find_command(data, g["id"], cmd["id"]) is cmd)
    upd = qc.update_command(data, g["id"], cmd["id"], "点灯2", "hex", "01 FF")
    check("编辑命令生效",
          upd is not None and upd["title"] == "点灯2" and upd["mode"] == "hex"
          and upd["payload"] == "01 FF")
    check("删除命令", qc.delete_command(data, g["id"], cmd["id"])
          and qc.find_command(data, g["id"], cmd["id"]) is None)
    check("删除不存在命令返回 False", not qc.delete_command(data, g["id"], "nope"))
    check("删除空分组成功", qc.delete_group(data, g["id"]))
    only = {"version": 1, "active_group": data["groups"][0]["id"],
            "groups": [data["groups"][0]]}
    check("最后一个分组不允许删", not qc.delete_group(only, data["groups"][0]["id"]))
    qc.delete_group(data, "bdbt26")
    check("删掉当前激活组后 active 回退", data["active_group"] == data["groups"][0]["id"])

    print("\n[5] 存取与回退")
    tmp = Path(tempfile.mkdtemp(prefix="stm32qc-"))
    old_dir = qc._dir
    try:
        qc._dir = lambda: tmp
        check("路径指向临时目录", qc.path().parent == tmp)
        data = qc.defaults()
        data["active_group"] = "bdbt26"
        qc.add_command(data, "bdbt26", "测试", "hex", "AA BB")
        qc.save(data)
        check("保存后无临时文件残留", not qc.path().with_name(qc.path().name + ".tmp").exists())
        loaded = qc.load()
        check("读取与保存一致（含新命令）",
              loaded == qc.normalize(data)
              and any(c["title"] == "测试" for c in loaded["groups"][1]["commands"]))
        check("读取后 active_group 保留", loaded["active_group"] == "bdbt26")

        qc.path().write_text("{broken json", encoding="utf-8")
        fallback = qc.load()
        check("坏 JSON 回退默认", fallback == qc.defaults())
        check("坏文件已备份 .bak", qc.path().with_suffix(".json.bak").is_file())
    finally:
        qc._dir = old_dir
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\n结果：{PASS} 通过 / {FAIL} 失败")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
