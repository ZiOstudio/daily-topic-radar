# -*- coding: utf-8 -*-
"""[INPUT] 配置（radar_config.py）里的 data_dir/port；数据目录下的 index.html、topics-*.json 与 health-latest.json
[OUTPUT] 本机 http://127.0.0.1:<port>/ 只读页面服务；/api/version 给页面轮询自动刷新；/api/health 返回数据源自检
[POS] 桌面快捷方式调起的本地服务；只监听 127.0.0.1、不修改数据；端口被占用时自动换下一个可用端口
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md
"""
from __future__ import annotations

import datetime as dt
import json
import os
import threading
import urllib.request
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from radar_config import CFG

BASE = Path(CFG["data_dir"])
HOST = "127.0.0.1"
PREFERRED_PORT = int(CFG.get("port", 8765))
NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def build_version():
    # 必须与 render_dashboard.py 写入页面的 BUILD_VERSION 完全一致：只看 topics-*.json。
    # 不能把 index.html 的 mtime 混进来，否则页面会误判“有新数据”无限刷新。
    files = list(BASE.glob("topics-*.json"))
    return str(max((p.stat().st_mtime_ns for p in files if p.exists()), default=0))


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, max-age=0")
        super().end_headers()

    def _send_json(self, code, body):
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/version":
            body = json.dumps({
                "version": build_version(),
                "time": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }, ensure_ascii=False).encode("utf-8")
            self._send_json(200, body)
            return
        if path == "/api/health":
            try:
                body = (BASE / "health-latest.json").read_bytes()
            except Exception:
                body = b'{"overall":"unknown","failed":[],"checks":[]}'
            self._send_json(200, body)
            return
        super().do_GET()

    def log_message(self, fmt, *args):
        try:
            with (BASE / "server.log").open("a", encoding="utf-8") as f:
                f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {fmt % args}\n")
        except Exception:
            pass


def url_of(port):
    return f"http://{HOST}:{port}/"


def server_alive(port):
    try:
        with NO_PROXY.open(url_of(port) + "api/version", timeout=1.0) as r:
            return r.status == 200
    except Exception:
        return False


def main():
    if server_alive(PREFERRED_PORT):
        webbrowser.open(url_of(PREFERRED_PORT))
        return
    os.chdir(BASE)
    httpd, port = None, None
    for p in range(PREFERRED_PORT, PREFERRED_PORT + 20):
        try:
            httpd = ThreadingHTTPServer((HOST, p), Handler)
            port = p
            break
        except OSError:
            continue
    if httpd is None:
        try:
            with (BASE / "server.log").open("a", encoding="utf-8") as f:
                f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} ports {PREFERRED_PORT}-{PREFERRED_PORT + 19} all in use; cannot start\n")
        except Exception:
            pass
        webbrowser.open(url_of(PREFERRED_PORT))
        return
    url = url_of(port)
    threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
