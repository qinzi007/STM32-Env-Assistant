"""资源模块测试：清单完整性、本机状态判定、真实 HTTP 下载与取消（本地服务器）。"""
from __future__ import annotations

import hashlib
import http.server
import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core import resources as rc  # noqa: E402
from app.core.downloader import Downloader, human_size  # noqa: E402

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


class Handler(http.server.BaseHTTPRequestHandler):
    payload = b""
    delay = 0.0
    paths: set[str] = set()

    def do_GET(self) -> None:  # noqa: N802
        if self.path not in self.paths:
            self.send_response(404)
            self.end_headers()
            return
        start = 0
        rng = self.headers.get("Range", "")
        if rng.startswith("bytes="):
            try:
                start = int(rng.split("=", 1)[1].split("-")[0])
            except ValueError:
                start = 0
        body = self.payload[start:]
        self.send_response(206 if start else 200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        if start:
            self.send_header("Content-Range",
                             f"bytes {start}-{len(self.payload) - 1}/{len(self.payload)}")
        self.end_headers()
        step = 64 * 1024
        for i in range(0, len(body), step):
            self.wfile.write(body[i:i + step])
            if self.delay:
                time.sleep(self.delay)

    def log_message(self, *args) -> None:
        pass


def serve(payload: bytes, delay: float = 0.0,
          paths: set[str] | None = None) -> tuple[http.server.ThreadingHTTPServer, int]:
    Handler.payload = payload
    Handler.delay = delay
    Handler.paths = paths or {"/sample.bin"}
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1]


def wait_status(dl: Downloader, targets: set[str], timeout: float = 20.0) -> str:
    end = time.time() + timeout
    while time.time() < end:
        if dl.status in targets:
            return dl.status
        time.sleep(0.05)
    return dl.status


def main() -> int:
    print("\n[1] 清单完整性")
    keys = [r.key for r in rc.CATALOG]
    check("key 唯一", len(keys) == len(set(keys)))
    check("覆盖 4 类", {r.category for r in rc.CATALOG} == {"官方安装包",
                                                            "VS Code 插件", "工具链",
                                                            "在线工具"})
    check("所有链接是 https",
          all(r.url.startswith("https://") for r in rc.CATALOG if r.url))
    check("下载项都有文件名",
          all(r.filename for r in rc.CATALOG if r.kind == "download"))
    check("插件项都有扩展 id",
          all(r.ext_id.count(".") == 1 for r in rc.CATALOG if r.kind == "ext"))
    check("清单里没有网盘镜像项",
          not any(r.category == "网盘镜像" or r.kind == "netdisk" for r in rc.CATALOG))
    check("下载清单不含工具项", all(r.kind != "tool" for r in rc.DOWNLOADS),
          str([r.key for r in rc.DOWNLOADS]))
    check("工具清单 3 项", len(rc.TOOLS) == 3 and all(r.kind == "tool" for r in rc.TOOLS))
    check("两份合起来等于全量清单", len(rc.DOWNLOADS) + len(rc.TOOLS) == len(rc.CATALOG))
    led = {r.key: r for r in rc.CATALOG}.get("tool-ledfont")
    check("LED 字模助手是浏览器直达",
          led is not None and led.kind == "browser"
          and led.web_url == "https://led.baud-dance.com/",
          str(led.web_url if led else "缺失"))

    print("\n[2] 本机状态判定")
    st = rc.LocalState()
    st.openocd = None
    st.cmake, st.ninja, st.gcc = "", "", ""
    st.code = None
    st.extensions = None
    op = {r.key: r for r in rc.CATALOG}
    check("OpenOCD 未装 → 未安装", st.status_for(op["openocd"]) == ("未安装", "miss"),
          str(st.status_for(op["openocd"])))
    check("无 VS Code → 插件未装", st.status_for(op["ext-zh"]) == ("未装 VS Code", "miss"))
    check("工具链缺失 → 未检测到", st.status_for(op["tool-gcc"]) == ("未检测到", "miss"))

    st.openocd = {"exe": "x"}
    st.cmake = "C:/cmake/bin/cmake.exe"
    st.code = "code.cmd"
    st.extensions = {"ms-ceintl.vscode-language-pack-zh-hans", "other.ext"}
    check("OpenOCD 已装", st.status_for(op["openocd"]) == ("已安装", "ok"))
    check("CMake 已装", st.status_for(op["tool-cmake"])[1] == "ok")
    check("语言包已装", st.status_for(op["ext-zh"]) == ("已安装", "ok"))
    check("CubeIDE 插件未装", st.status_for(op["ext-stm32"]) == ("未安装", "miss"))
    tool_dir = st.tool_dir("tool-cmake").replace("\\", "/")
    check("工具目录可解析", tool_dir.endswith("/bin"), tool_dir)

    print("\n[3] 真实下载（本地 HTTP 服务器）")
    payload = os.urandom(1536 * 1024)
    digest = hashlib.sha256(payload).hexdigest()
    server, port = serve(payload, delay=0.0)
    tmp = Path(tempfile.mkdtemp(prefix="dl-"))
    try:
        dl = Downloader()
        dest = tmp / "sample.bin"
        t0 = time.time()
        check("启动下载", dl.start(f"http://127.0.0.1:{port}/sample.bin", dest))
        state = wait_status(dl, {"done", "error", "cancelled"})
        check("下载完成", state == "done", f"{state} {dl.error}")
        check("文件大小一致", dest.is_file() and dest.stat().st_size == len(payload),
              f"{dest.stat().st_size if dest.exists() else 'missing'}")
        check("内容一致", hashlib.sha256(dest.read_bytes()).hexdigest() == digest)
        check("进度比例 = 1.0", abs(dl.ratio - 1.0) < 1e-6, str(dl.ratio))
        check("速度为正", dl.speed > 0, str(dl.speed))
        check("没有残留 .part", not list(tmp.glob("*.part")))
        print(f"   1.5MB 用时 {time.time() - t0:.2f}s，速度 {human_size(dl.speed)}/s")

        print("\n[4] 取消下载")
        big = os.urandom(4 * 1024 * 1024)
        s2, p2 = serve(big, delay=0.04, paths={"/big.bin"})
        try:
            dest2 = tmp / "big.bin"
            dl2 = Downloader()
            dl2.start(f"http://127.0.0.1:{p2}/big.bin", dest2)
            time.sleep(0.5)
            mid = dl2.received
            dl2.cancel()
            state = wait_status(dl2, {"cancelled", "done", "error"}, timeout=8)
            check("取消生效", state == "cancelled", f"{state} received={mid}")
            check("未留下成品", not dest2.exists())
            check("未留下 .part", not list(tmp.glob("*.part")))
            check("取消前确实在下载", mid > 0, str(mid))
        finally:
            s2.shutdown()

        print("\n[5] 错误地址")
        dl3 = Downloader()
        dl3.start(f"http://127.0.0.1:{port}/missing-path-not-served", tmp / "bad.bin")
        state = wait_status(dl3, {"error", "done"}, timeout=10)
        check("404 记为 error", state != "done", state)

        print("\n[6] 其它")
        check("human_size KB", human_size(2048) == "2.0 KB")
        check("human_size 0", human_size(0) == "0 B")
        check("默认下载目录存在", rc.default_download_dir().is_dir())
    finally:
        server.shutdown()


    print("\n[7] 扩展目录解析（多安装位场景）")
    ext_root = Path(tempfile.mkdtemp(prefix="ext-"))
    for name in ("stmicroelectronics.stm32-vscode-extension-3.12.0",
                 "ms-vscode.cpptools-1.36.0-win32-x64",
                 "spencerwmiles.vscode-task-buttons-1.4.2"):
        (ext_root / name).mkdir(parents=True)
    (ext_root / "extensions.json").write_text("{}", encoding="utf-8")
    original_dirs = rc.extension_dirs
    rc.extension_dirs = lambda: [ext_root]  # type: ignore[assignment]
    try:
        ids = rc.scan_extension_dirs()
        check("解析出 3 个扩展 id", len(ids) == 3, str(ids))
        check("去掉版本号后缀", "stmicroelectronics.stm32-vscode-extension" in ids, str(ids))
        check("带平台后缀也能解析", "ms-vscode.cpptools" in ids, str(ids))
        st2 = rc.LocalState()
        st2.code = "code.cmd"
        st2.extensions = ids
        check("目录来源据也能判已安装",
              st2.status_for(op["ext-stm32"]) == ("已安装", "ok"))
        check("未装插件仍判未安装",
              st2.status_for(rc.Resource("x", "x", "c", "d", "ext", ext_id="a.b"))[0] == "未安装")
    finally:
        rc.extension_dirs = original_dirs  # type: ignore[assignment]
        shutil.rmtree(ext_root, ignore_errors=True)


    print("\n[8] 暂停 / 继续（断点续传）")
    payload2 = os.urandom(2 * 1024 * 1024)
    digest2 = hashlib.sha256(payload2).hexdigest()
    s3, p3 = serve(payload2, delay=0.02, paths={"/resume.bin"})
    try:
        dest3 = tmp / "resume.bin"
        dl4 = Downloader()
        dl4.start(f"http://127.0.0.1:{p3}/resume.bin", dest3)
        time.sleep(0.4)
        dl4.pause()
        state = wait_status(dl4, {"paused", "done", "error"}, timeout=10)
        check("暂停生效", state == "paused", state)
        part = dest3.with_suffix(dest3.suffix + ".part")
        got_at_pause = part.stat().st_size if part.is_file() else 0
        check("暂停后保留 .part", part.is_file() and got_at_pause > 0, str(got_at_pause))
        check("未生成成品", not dest3.exists())

        check("继续下载启动", dl4.resume())
        state = wait_status(dl4, {"done", "error", "cancelled"}, timeout=30)
        check("续传后完成", state == "done", f"{state} {dl4.error}")
        check("续传起点 > 0", dl4.resumed_from > 0, str(dl4.resumed_from))
        check("文件大小正确", dest3.is_file() and dest3.stat().st_size == len(payload2),
              str(dest3.stat().st_size if dest3.exists() else "missing"))
        check("续传后内容一致", dest3.is_file()
              and hashlib.sha256(dest3.read_bytes()).hexdigest() == digest2)
        check("续传后无 .part", not part.exists())

        print("\n[9] 暂停时取消")
        dest4 = tmp / "cancel2.bin"
        dl5 = Downloader()
        dl5.start(f"http://127.0.0.1:{p3}/resume.bin", dest4)
        time.sleep(0.3)
        dl5.pause()
        wait_status(dl5, {"paused"}, timeout=10)
        dl5.cancel()
        check("暂停中取消生效", dl5.status == "cancelled", dl5.status)
        part4 = dest4.with_suffix(dest4.suffix + ".part")
        check("取消后清理 .part", not part4.exists())
        check("取消后无成品", not dest4.exists())
    finally:
        s3.shutdown()


    print("\n[10] 插件安装与取消（假 code 命令）")
    fake_dir = Path(tempfile.mkdtemp(prefix="fakecode-"))
    ok_cmd = fake_dir / "code_ok.cmd"
    ok_cmd.write_text("@echo off\r\necho Extension installed.\r\nexit /b 0\r\n",
                      encoding="utf-8")
    slow_cmd = fake_dir / "code_slow.cmd"
    slow_cmd.write_text(
        '@echo off\r\npy -c "import time; time.sleep(30)"\r\nexit /b 0\r\n',
        encoding="utf-8")
    try:
        ok, text = rc.install_extension(str(ok_cmd), "demo.ext")
        check("正常安装返回成功", ok, text)
        check("返回输出可读", "installed" in text.lower(), text)

        result: list[tuple[bool, str]] = []
        th = threading.Thread(target=lambda: result.append(
            rc.install_extension(str(slow_cmd), "demo.ext")), daemon=True)
        th.start()
        time.sleep(1.0)
        check("安装中处于进行态", rc.is_installing())
        started = time.time()
        check("取消请求已接受", rc.cancel_install())
        th.join(15)
        elapsed = time.time() - started
        check("取消后迅速返回", elapsed < 8, f"{elapsed:.1f}s")
        check("返回标为已取消", bool(result) and not result[0][0] and "取消" in result[0][1],
              str(result))
        check("取消后不再占用", not rc.is_installing())
    finally:
        shutil.rmtree(fake_dir, ignore_errors=True)

    print(f"\n结果：{PASS} 通过 / {FAIL} 失败")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
