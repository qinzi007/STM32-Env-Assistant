"""串口通信封装：pyserial + 后台读线程 + 线程安全接收队列。"""
from __future__ import annotations

import queue
import threading
import time
from typing import Callable

try:
    import serial
    from serial.tools import list_ports

    HAS_SERIAL = True
    IMPORT_ERROR = ""
except Exception as exc:  # pragma: no cover - 仅在缺少 pyserial 时触发
    serial = None  # type: ignore[assignment]
    list_ports = None  # type: ignore[assignment]
    HAS_SERIAL = False
    IMPORT_ERROR = str(exc)

BAUD_RATES = [
    "1200", "2400", "4800", "9600", "14400", "19200", "38400", "57600",
    "115200", "128000", "230400", "256000", "460800", "921600",
    "1000000", "1500000", "2000000",
]

PARITIES = {"无校验": "N", "奇校验": "O", "偶校验": "E", "标记校验": "M", "空格校验": "S"}
PARITY_CODES = {v: k for k, v in PARITIES.items()}

STOP_BITS = ["1", "1.5", "2"]
DATA_BITS = ["8", "7", "6", "5"]

# 界面文字 -> pyserial 选项
FLOW_MODES = {"无": "none", "RTS/CTS": "rtscts", "XON/XOFF": "xonxoff"}
# 界面文字 -> 复位时拉低的控制线
RESET_MODES = {"DTR": "dtr", "RTS": "rts", "DTR+RTS": "both"}

# 旧版 profile 里存的是「DTR 脉冲」这种长文案，读回来时归一成短名
RESET_ALIASES = {"DTR 脉冲": "DTR", "RTS 脉冲": "RTS", "DTR+RTS 脉冲": "DTR+RTS"}


def available_ports() -> list[tuple[str, str]]:
    """返回 [(COM3, 描述)]"""
    if not HAS_SERIAL:
        return []
    result: list[tuple[str, str]] = []
    try:
        for info in list_ports.comports():
            desc = info.description or "未知设备"
            result.append((info.device, desc))
    except Exception:
        return []
    result.sort(key=lambda x: (len(x[0]), x[0]))
    return result


def parse_hex(text: str) -> bytes:
    """把 "FF 11 22" / "FF1122" 解析成字节；非法输入抛 ValueError。"""
    cleaned = text.replace(",", " ").replace("0x", " ").replace("0X", " ")
    tokens = [t for t in cleaned.replace("\r", " ").replace("\n", " ").split(" ") if t]
    if not tokens:
        return b""
    compact = "".join(tokens)
    if all(len(t) == 2 for t in tokens):
        compact = "".join(tokens)
    elif all(len(t) == 1 for t in tokens):
        compact = "".join(f"0{t}" for t in tokens)
    if len(compact) % 2 != 0:
        raise ValueError("十六进制位数不是偶数")
    try:
        return bytes.fromhex(compact)
    except ValueError as exc:
        raise ValueError(f"含非法十六进制字符：{exc}") from exc


def format_hex(data: bytes) -> str:
    return " ".join(f"{b:02X}" for b in data)


def decode_text(data: bytes) -> str:
    for enc in ("utf-8", "gbk"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


class IncrementalTextDecoder:
    """按流解码，跨 chunk 的多字节字符会留到下一次再拼。

    串口按 1 字节/短块到达时，"你好" 这类多字节字符必定被拆开；
    逐块 decode 会各自失败并回退成 GBK/替换符，于是出现乱码。

    策略：优先 UTF-8；遇到"数据没读完"就只暂存尾部的半个字符；
    只有 UTF-8 明确非法时才换 GBK 重试整段（不提前锁定编码，
    否则 GBK 的首字节会被误判成 UTF-8 的半截）。
    """

    MAX_PENDING = 8192

    def __init__(self) -> None:
        self._buf = b""

    def reset(self) -> None:
        self._buf = b""

    @staticmethod
    def _probe(encoding: str, data: bytes) -> tuple[str, str, bytes]:
        """返回 (状态, 已解出的部分, 待续字节)；状态为 ok / incomplete / invalid。"""
        try:
            return "ok", data.decode(encoding), b""
        except UnicodeDecodeError as exc:
            if exc.reason in ("unexpected end of data", "incomplete multibyte sequence"):
                head = data[: exc.start].decode(encoding, errors="replace")
                return "incomplete", head, data[exc.start:]
            return "invalid", "", data

    def feed(self, data: bytes) -> str:
        if not data:
            return ""
        self._buf += data

        for enc in ("utf-8", "gbk"):
            status, text, pending = self._probe(enc, self._buf)
            if status == "ok":
                self._buf = b""
                return text
            if status == "incomplete":
                if len(pending) > self.MAX_PENDING:
                    # 长时间凑不齐的坏数据：不再死等，按替换符吐出
                    self._buf = b""
                    return text + pending.decode(enc, errors="replace")
                self._buf = pending
                return text
            # invalid：换下一种编码再试

        # 两种编码都不合法：不再死等，按 latin-1 吐出，保证界面有反馈
        text = self._buf.decode("latin-1", errors="replace")
        self._buf = b""
        return text


class SerialLink:
    """一个串口连接：打开/关闭/写/后台读，读到的东西塞进 rx 队列。"""

    def __init__(self) -> None:
        self._ser = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.rx: queue.Queue[bytes] = queue.Queue()
        self.rx_bytes = 0
        self.tx_bytes = 0
        self.error = ""

    @property
    def is_open(self) -> bool:
        return self._ser is not None and bool(getattr(self._ser, "is_open", False))

    def open(self, port: str, baud: int, databits: int = 8, parity: str = "N",
             stopbits: str = "1", flow: str = "none") -> None:
        if not HAS_SERIAL:
            raise RuntimeError("缺少 pyserial 组件，无法使用串口")
        self.close()
        if not port:
            raise ValueError("未选择串口号")

        stop_map = {"1": serial.STOPBITS_ONE, "1.5": serial.STOPBITS_ONE_POINT_FIVE,
                    "2": serial.STOPBITS_TWO}
        byte_map = {5: serial.FIVEBITS, 6: serial.SIXBITS, 7: serial.SEVENBITS,
                    8: serial.EIGHTBITS}
        parity_map = {"N": serial.PARITY_NONE, "O": serial.PARITY_ODD,
                      "E": serial.PARITY_EVEN, "M": serial.PARITY_MARK,
                      "S": serial.PARITY_SPACE}

        self._ser = serial.Serial(
            port=port,
            baudrate=baud,
            bytesize=byte_map.get(databits, serial.EIGHTBITS),
            parity=parity_map.get(parity, serial.PARITY_NONE),
            stopbits=stop_map.get(stopbits, serial.STOPBITS_ONE),
            timeout=0.05,
            write_timeout=1.0,
        )
        try:
            if flow == "rtscts":
                self._ser.rtscts = True
            elif flow == "xonxoff":
                self._ser.xonxoff = True
        except Exception:
            pass

        self._stop.clear()
        self.rx = queue.Queue()
        self.rx_bytes = 0
        self.tx_bytes = 0
        self._thread = threading.Thread(target=self._reader, daemon=True)
        self._thread.start()

    def _reader(self) -> None:
        assert self._ser is not None
        while not self._stop.is_set():
            try:
                waiting = self._ser.in_waiting
                chunk = self._ser.read(waiting if waiting else 1)
            except Exception as exc:
                self.error = str(exc)
                break
            if chunk:
                self.rx_bytes += len(chunk)
                self.rx.put(chunk)

    def write(self, data: bytes) -> int:
        if not self.is_open or self._ser is None:
            raise RuntimeError("串口未打开")
        if not data:
            return 0
        written = self._ser.write(data)
        self._ser.flush()
        self.tx_bytes += written
        return written

    def drain(self, handler: Callable[[bytes], None]) -> None:
        while True:
            try:
                chunk = self.rx.get_nowait()
            except queue.Empty:
                return
            handler(chunk)

    # ---------------------------------------------------------- 控制线

    def set_dtr(self, value: bool) -> None:
        if self._ser is None:
            return
        try:
            self._ser.dtr = bool(value)
        except Exception:
            pass

    def set_rts(self, value: bool) -> None:
        if self._ser is None:
            return
        try:
            self._ser.rts = bool(value)
        except Exception:
            pass

    def pulse_dtr(self, delay: float = 0.08) -> None:
        """拉低 DTR 再释放，常见于「复位进下载模式」的一键复位。"""
        if self._ser is None:
            return
        try:
            self._ser.dtr = False
            time.sleep(delay)
            self._ser.dtr = True
        except Exception:
            pass

    def modem_status(self) -> dict[str, bool]:
        """读四根输入线（CTS/DSR/RI/CD）；个别驱动不支持时按 False 返回。

        硬件流控下 CTS 是「对方允许发送」：一直是低电平说明对端没接这根线，
        发送就会卡到 write_timeout，界面上直接把电平露出来好定位。
        """
        status = {"cts": False, "dsr": False, "ri": False, "cd": False}
        if self._ser is None:
            return status
        for key in list(status):
            try:
                status[key] = bool(getattr(self._ser, key))
            except Exception:
                pass
        return status

    def close(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=0.6)
        self._thread = None
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
        self._ser = None
