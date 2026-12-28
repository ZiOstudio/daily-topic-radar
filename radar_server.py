# -*- coding: utf-8 -*-
"""[INPUT] 配置（radar_config.py）里的 data_dir/port；数据目录下的 index.html、topics-*.json、health-latest.json 与 adopted.json（已采纳记录）
[OUTPUT] 本机 http://127.0.0.1:<port>/ 页面服务：/api/version 给页面轮询自动刷新；/api/health 返回数据源自检；GET/POST /api/adopted 读写“已采纳”标记；/api/topics[?date=]、/api/dates 给别的 Agent 读清单；/feed.xml 最新清单 RSS
[POS] 桌面快捷方式调起的本地服务；只监听 127.0.0.1、只改数据目录下的 adopted.json（记录采纳时间）；端口被占用时自动换下一个可用端口
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
import urllib.request
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from xml.sax.saxutils import escape as xml_escape

from radar_config import CFG

BASE = Path(CFG["data_dir"])
HOST = "127.0.0.1"
PREFERRED_PORT = int(CFG.get("port", 8765))
NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))
ADOPTED_PATH = BASE / "adopted.json"
_ADOPT_LOCK = threading.Lock()
DATE_FILE_RE = re.compile(r"^topics-(\d{4}-\d{2}-\d{2})\.json$")


def load_adopted():
    try:
        d = json.loads(ADOPTED_PATH.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save_adopted(d):
    tmp = ADOPTED_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, ADOPTED_PATH)


def build_version():
    # 必须与 render_dashboard.py 写入页面的 BUILD_VERSION 完全一致：只看 topics-*.json。
    # 不能把 index.html 的 mtime 混进来，否则页面会误判“有新数据”无限刷新。
    files = list(BASE.glob("topics-*.json"))
    return str(max((p.stat().st_mtime_ns for p in files if p.exists()), default=0))


def topics_files():
    return sorted([p for p in BASE.glob("topics-*.json") if DATE_FILE_RE.match(p.name)], reverse=True)


def load_topics(date=None):
    if date:
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", date):
            return None
        p = BASE / f"topics-{date}.json"
    else:
        files = topics_files()
        p = files[0] if files else None
    if not p or not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def rss_feed(port):
    """最新一天清单的 RSS 2.0：给别的 Agent / RSS 阅读器直接读。"""
    doc = load_topics()
    if not doc:
        return None
    link = f"http://{HOST}:{port}/"
    items = []
    for sec in doc.get("sections", []):
        for it in sec.get("items", []):
            if it.get("placeholder"):
                continue
            title = (it.get("title") or "").strip()
            if not title:
                continue
            ilink = (it.get("link") or link).strip()
            desc = " · ".join([x for x in (sec.get("title") or "", it.get("heat") or "", it.get("tag") or "") if x])
            items.append((title, ilink, desc))
    try:
        d = dt.datetime.strptime(doc.get("date") or "", "%Y-%m-%d")
        pub = d.replace(hour=8, minute=30, tzinfo=dt.timezone(dt.timedelta(hours=8)))
    except Exception:
        pub = dt.datetime.now().astimezone()
    rfc = pub.strftime("%a, %d %b %Y %H:%M:%S %z")
    out = ['<?xml version="1.0" encoding="UTF-8"?>', '<rss version="2.0"><channel>',
           f'<title>每日选题雷达 · {xml_escape(doc.get("date") or "")}</title>',
           f'<link>{xml_escape(link)}</link>',
           '<description>每日选题雷达最新清单（只列清单与链接，不替你挑题）</description>',
           '<language>zh-CN</language>', f'<lastBuildDate>{rfc}</lastBuildDate>']
    for title, ilink, desc in items[:120]:
        out.append('<item>')
        out.append(f'<title>{xml_escape(title)}</title>')
        out.append(f'<link>{xml_escape(ilink)}</link>')
        out.append(f'<guid isPermaLink="false">{xml_escape(ilink or title)}</guid>')
        out.append(f'<description>{xml_escape(desc)}</description>')
        out.append(f'<pubDate>{rfc}</pubDate>')
        out.append('</item>')
    out.append('</channel></rss>')
    return "\n".join(out)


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
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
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
        if path == "/api/adopted":
            with _ADOPT_LOCK:
                data = load_adopted()
            self._send_json(200, json.dumps({"items": data}, ensure_ascii=False).encode("utf-8"))
            return
        if path in ("/api/topics", "/api/topics/latest"):
            date = (qs.get("date") or [None])[0]
            doc = load_topics(date)
            if doc is None:
                self._send_json(404, b'{"error":"topics not found"}')
                return
            self._send_json(200, json.dumps(doc, ensure_ascii=False).encode("utf-8"))
            return
        if path == "/api/dates":
            dates = [{"date": DATE_FILE_RE.match(p.name).group(1)} for p in topics_files()]
            self._send_json(200, json.dumps({"dates": dates}, ensure_ascii=False).encode("utf-8"))
            return
        if path in ("/feed.xml", "/rss.xml"):
            port = self.server.server_address[1] if getattr(self, "server", None) and getattr(self.server, "server_address", None) else PREFERRED_PORT
            xml = rss_feed(port)
            if not xml:
                self._send_json(404, b'{"error":"no topics"}')
                return
            body = xml.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/rss+xml; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if path != "/api/adopted":
            self._send_json(404, b'{"error":"not found"}')
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
            payload = json.loads((self.rfile.read(n) if n > 0 else b"{}").decode("utf-8") or "{}")
        except Exception:
            self._send_json(400, b'{"error":"invalid json"}')
            return
        key = str(payload.get("key") or "").strip()
        if not key or len(key) > 64 or any(c not in "0123456789abcdef" for c in key):
            self._send_json(400, b'{"error":"invalid key"}')
            return
        want = bool(payload.get("adopted"))
        with _ADOPT_LOCK:
            data = load_adopted()
            if want:
                data[key] = {
                    "adoptedAt": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                    "title": str(payload.get("title") or "")[:160],
                    "section": str(payload.get("section") or "")[:40],
                    "sectionName": str(payload.get("sectionName") or "")[:60],
                    "link": str(payload.get("link") or "")[:600],
                    "heat": str(payload.get("heat") or "")[:240],
                    "tag": str(payload.get("tag") or "")[:80],
                }
            else:
                data.pop(key, None)
            try:
                save_adopted(data)
            except Exception as e:
                self._send_json(500, json.dumps({"error": str(e)[:120]}, ensure_ascii=False).encode("utf-8"))
                return
        body = json.dumps({"ok": True, "key": key, "adopted": want,
                           "adoptedAt": data[key]["adoptedAt"] if want else None}, ensure_ascii=False).encode("utf-8")
        self._send_json(200, body)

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
    if os.environ.get("RADAR_NO_OPEN") != "1":
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
