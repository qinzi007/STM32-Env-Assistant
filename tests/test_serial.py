"""串口层测试：HEX 解析、文本解码、打开/写入/后台读取/关闭（用假串口环回）。"""
from __future__ import annotations

import sys
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core import serial_port as sp  # noqa: E402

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


class FakeSerial:
    """最小串口替身：写入即回环到接收缓冲。"""

    def __init__(self, port=None, baudrate=0, bytesize=8, parity="N", stopbits=1,
                 timeout=0.05, write_timeout=1.0):
        if port == "COM404":
            raise OSError("拒绝访问，端口被占用")
        self.port = port
        self.baudrate = baudrate
        self.is_open = True
        self._buf = bytearray()
        self.written = bytearray()
        self.rtscts = False
        self.xonxoff = False
        self.dtr = True
        self.rts = True

    @property
    def in_waiting(self) -> int:
        return len(self._buf)

    def read(self, size: int = 1) -> bytes:
        if self._buf:
            data = bytes(self._buf[:size])
            del self._buf[:size]
            return data
        time.sleep(0.01)
        return b""

    def write(self, data: bytes) -> int:
        self.written += data
        self._buf += data
        return len(data)

    def flush(self) -> None:
        pass

    def close(self) -> None:
        self.is_open = False


def install_fake_serial() -> None:
    fake = types.SimpleNamespace(
        Serial=FakeSerial,
        STOPBITS_ONE=1, STOPBITS_ONE_POINT_FIVE=1.5, STOPBITS_TWO=2,
        FIVEBITS=5, SIXBITS=6, SEVENBITS=7, EIGHTBITS=8,
        PARITY_NONE="N", PARITY_ODD="O", PARITY_EVEN="E",
        PARITY_MARK="M", PARITY_SPACE="S",
    )
    sp.serial = fake  # type: ignore[assignment]
    sp.HAS_SERIAL = True


def main() -> int:
    print("\n[1] HEX 解析")
    check("空格分隔", sp.parse_hex("FF 11 22") == b"\xff\x11\x22")
    check("连续写法", sp.parse_hex("ff1122") == b"\xff\x11\x22")
    check("0x 前缀", sp.parse_hex("0x0A 0x0B") == b"\x0a\x0b")
    check("逗号分隔", sp.parse_hex("01,02,03") == b"\x01\x02\x03")
    check("单字符补零", sp.parse_hex("A B C") == b"\x0a\x0b\x0c")
    check("空串合法", sp.parse_hex("   ") == b"")
    try:
        sp.parse_hex("ABC")
        check("奇数位应报错", False)
    except ValueError:
        check("奇数位应报错", True)
    try:
        sp.parse_hex("ZZ")
        check("非法字符应报错", False)
    except ValueError:
        check("非法字符应报错", True)

    print("\n[2] 显示格式")
    check("format_hex", sp.format_hex(b"\x01\xab") == "01 AB")
    check("utf-8 解码", sp.decode_text("温度".encode()) == "温度")
    check("GBK 回退", sp.decode_text("温度".encode("gbk")) == "温度")

    print("\n[2b] 增量解码（跨包中文）")
    data = "温度 26.5℃".encode("utf-8")
    dec = sp.IncrementalTextDecoder()
    out = "".join(dec.feed(data[i:i + 1]) for i in range(len(data)))
    check("逐字节喂入不乱码", out == "温度 26.5℃", repr(out))
    dec = sp.IncrementalTextDecoder()
    gbk = "你好".encode("gbk")
    out = dec.feed(gbk[:1]) + dec.feed(gbk[1:3]) + dec.feed(gbk[3:])
    check("GBK 拆包不乱码", out == "你好", repr(out))
    dec = sp.IncrementalTextDecoder()
    out = dec.feed(b"abc") + dec.feed("\u4e2d".encode("utf-8")[:2]) + dec.feed("\u4e2d".encode("utf-8")[2:])
    check("ASCII 与多字节混排", out == "abc中", repr(out))

    print("\n[3] 流控与控制线")
    install_fake_serial()
    link = sp.SerialLink()
    link.open("COM9", 115200, 8, "N", "1", flow="rtscts")
    check("RTS/CTS 流控生效", link._ser.rtscts is True)
    link.close()
    link.open("COM9", 115200, 8, "N", "1", flow="xonxoff")
    check("XON/XOFF 流控生效", link._ser.xonxoff is True)
    link.set_dtr(False)
    link.set_rts(False)
    check("DTR 可拉低", link._ser.dtr is False)
    check("RTS 可拉低", link._ser.rts is False)
    link.pulse_dtr(0.01)
    check("DTR 脉冲后释放", link._ser.dtr is True)
    check("复位方式齐全", set(sp.RESET_MODES) == {"DTR 脉冲", "RTS 脉冲", "DTR+RTS 脉冲"})
    link.close()

    print("\n[4] 打开 / 写入 / 后台读取 / 关闭")
    install_fake_serial()
    link = sp.SerialLink()
    check("初始未打开", not link.is_open)
    try:
        link.write(b"x")
        check("未打开时写入应抛错", False)
    except RuntimeError:
        check("未打开时写入应抛错", True)

    link.open("COM7", 115200, 8, "N", "1")
    check("打开成功", link.is_open)
    check("tx 计数", link.write(b"AT\r\n") == 4 and link.tx_bytes == 4)

    link.set_dtr(False)
    link.set_rts(False)
    check("DTR/RTS 可拉低", link._ser.dtr is False and link._ser.rts is False)
    link.pulse_dtr(0.01)
    check("一键复位后 DTR 回高", link._ser.dtr is True)

    deadline = time.time() + 1.0
    got = bytearray()
    while time.time() < deadline and not got:
        link.drain(lambda chunk: got.extend(chunk))
        time.sleep(0.02)
    check("读线程收到回环数据", bytes(got) == b"AT\r\n", repr(bytes(got)))
    check("rx 计数", link.rx_bytes == 4, str(link.rx_bytes))

    link.close()
    check("关闭后 is_open False", not link.is_open)

    print("\n[5] 打开被占用端口应抛错")
    try:
        link.open("COM404", 9600)
        check("占用端口应抛错", False)
    except OSError as exc:
        check("占用端口应抛错", "占用" in str(exc), str(exc))

    print("\n[6] 空端口名")
    try:
        link.open("", 9600)
        check("空端口名应报错", False)
    except ValueError:
        check("空端口名应报错", True)

    print(f"\n结果：{PASS} 通过 / {FAIL} 失败")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
