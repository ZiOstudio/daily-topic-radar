# -*- coding: utf-8 -*-
"""[INPUT] 配置（radar_config.py）里的 data_dir/port/proxy；数据目录下的 index.html、topics-*.json、health-latest.json 与 adopted.json（已采纳记录）；VERSION 文件与 GitHub 上的版本信息
[OUTPUT] 本机 http://127.0.0.1:<port>/ 页面服务：/api/version 给页面轮询自动刷新（带 app 版本）；/api/health 返回数据源自检；GET/POST /api/adopted 读写“已采纳”标记；/api/topics[?date=]、/api/dates 给别的 Agent 读清单；/feed.xml 最新清单 RSS；GET /api/update/check 查 GitHub 最新版本；POST /api/update 一键更新（git pull 或下载 main.zip 覆盖脚本目录 → 重新渲染页面 → 拉起新服务进程替换自己）
[POS] 桌面快捷方式调起的本地服务；只监听 127.0.0.1；只改数据目录下的 adopted.json 与脚本目录（更新时）；端口被占用时自动换下一个可用端口
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
import zipfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from xml.sax.saxutils import escape as xml_escape

from radar_config import CFG, proxy_env, read_version

BASE = Path(CFG["data_dir"])
APP_DIR = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PREFERRED_PORT = int(CFG.get("port", 8765))
NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))
ADOPTED_PATH = BASE / "adopted.json"
_ADOPT_LOCK = threading.Lock()
DATE_FILE_RE = re.compile(r"^topics-(\d{4}-\d{2}-\d{2})\.json$")

# 一键更新：版本来源与 GitHub 地址（改仓库名只改这里）
GITHUB_REPO = "ZiOstudio/daily-topic-radar"
RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
VERSION_URL = f"https://raw.githubusercontent.com/{GITHUB_REPO}/main/VERSION"
ZIP_URL = f"https://github.com/{GITHUB_REPO}/archive/refs/heads/main.zip"
_UPDATE_LOCK = threading.Lock()          # 保护检查缓存
_UPDATE_RUN_LOCK = threading.Lock()      # 保证同一时刻只跑一次更新
_UPDATE_CHECK = {"at": 0.0, "data": None}
_SERVER = None                           # main() 里赋值为 ThreadingHTTPServer，供更新后关停旧进程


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


POOL_PATH = Path(str(CFG.get("pool_path") or "").strip()).expanduser() if str(CFG.get("pool_path") or "").strip() else None


def find_viral_card(title):
    """按标题在最新的爆款选题-*.json 里找卡片（已采纳 → 选题池自动入库用）。"""
    try:
        for f in sorted(BASE.glob("爆款选题-*.json"), reverse=True):
            doc = json.loads(f.read_text(encoding="utf-8"))
            for it in doc.get("items") or []:
                if str(it.get("title") or "").strip() == title:
                    return it
    except Exception:
        pass
    return None


def pool_block(key, title, card, adopted_at):
    """按 选题池.md 的标准格式拼一条候选；带 radar-adopt 标记，取消采纳时只删这条。"""
    lines = [f"### {title}", f"<!-- radar-adopt:{key} -->"]
    src = card.get("source") or "YouTube 视频"
    link = card.get("link") or ""
    lines.append(f"- 来源：爆款选题（{src}）" + (f" · {link}" if link else ""))
    if card.get("heat"):
        lines.append(f"- 数据（如有）：{card['heat']}")
    if card.get("angle"):
        lines.append(f"- 为什么值得写：{card['angle']}")
    lines.append("- 读者是谁：（待补，写稿前填）")
    lines.append("- 我能提供的素材：（待补，写稿前填：实测截图 / 国内数据 / 个人经历）")
    outputs = card.get("outputs") or ["公众号长稿", "短视频", "短文"]
    if isinstance(outputs, str):
        outputs = [outputs]
    lines.append(f"- 可产出：{' / '.join(outputs)}")
    lines.append("- 类型：B")
    lines.append("- 状态：候选")
    lines.append(f"- 采纳时间：{adopted_at}")
    return "\n".join(lines)


def pool_add(key, title, card, adopted_at):
    """把已采纳的爆款选题追加进 选题池.md 的“## 候选”末尾；返回 added / exists / skipped。"""
    if POOL_PATH is None:
        return "skipped"
    marker = f"<!-- radar-adopt:{key} -->"
    try:
        text = POOL_PATH.read_text(encoding="utf-8") if POOL_PATH.exists() else "# 选题池\n\n## 候选\n"
    except Exception:
        return "skipped"
    if marker in text:
        return "exists"
    block = pool_block(key, title, card, adopted_at)
    m = re.search(r"(?m)^## 候选\s*$", text)
    if m:
        rest = text[m.end():]
        nxt = re.search(r"(?m)^## ", rest)
        if nxt:
            pos = m.end() + nxt.start()
            text = text[:pos].rstrip("\n") + "\n\n" + block + "\n\n" + text[pos:]
        else:
            text = text.rstrip("\n") + "\n\n" + block + "\n"
    else:
        text = text.rstrip("\n") + "\n\n## 候选\n\n" + block + "\n"
    tmp = POOL_PATH.with_suffix(".md.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, POOL_PATH)
    return "added"


def pool_remove(key):
    """取消采纳：按 radar-adopt 标记删掉那一整块（只删我们写进去的）；返回是否删了。"""
    if POOL_PATH is None or not POOL_PATH.exists():
        return False
    marker = f"<!-- radar-adopt:{key} -->"
    try:
        lines = POOL_PATH.read_text(encoding="utf-8").splitlines()
    except Exception:
        return False
    if marker not in [l.strip() for l in lines]:
        return False
    i = [l.strip() for l in lines].index(marker)
    start = i
    while start - 1 >= 0 and not lines[start - 1].startswith("### "):
        start -= 1
    if start > 0 and lines[start - 1].startswith("### "):
        start -= 1
    end = i + 1
    while end < len(lines) and not lines[end].startswith("### ") and not lines[end].startswith("## "):
        end += 1
    while end - 1 > i and not lines[end - 1].strip():
        end -= 1
    new_lines = lines[:start] + lines[end:]
    # 接缝处若出现连续空行，收成一个，撤回到添加前的样子
    while 0 < start < len(new_lines) and new_lines[start - 1].strip() == "" and new_lines[start].strip() == "":
        del new_lines[start]
    text = "\n".join(new_lines) + "\n"
    tmp = POOL_PATH.with_suffix(".md.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, POOL_PATH)
    return True


def build_version():
    # 必须与 render_dashboard.py 写入页面的 BUILD_VERSION 完全一致：只看 topics-*.json。
    # 不能把 index.html 的 mtime 混进来，否则页面会误判“有新数据”无限刷新。
    files = list(BASE.glob("topics-*.json"))
    return str(max((p.stat().st_mtime_ns for p in files if p.exists()), default=0))


def _ver_tuple(v):
    nums = [int(x) for x in re.findall(r"\d+", str(v or ""))]
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums[:3])


def _openers():
    ops = []
    proxy = (CFG.get("proxy") or "").strip()
    if proxy:
        ops.append(urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})))
    ops.append(urllib.request.build_opener())
    ops.append(NO_PROXY)
    return ops


def _fetch_text(url, timeout=8):
    req = urllib.request.Request(url, headers={"User-Agent": "daily-topic-radar", "Accept": "application/json,text/plain,*/*"})
    last = None
    for op in _openers():
        try:
            with op.open(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            last = e
    raise RuntimeError(str(last)[:160])


def _latest_version():
    """返回 (latest, release_url, error)。先看 GitHub Release，再看 main 分支 VERSION 文件。"""
    errs = []
    try:
        j = json.loads(_fetch_text(RELEASE_API, timeout=8))
        tag = str(j.get("tag_name") or "").strip().lstrip("vV")
        if re.match(r"^\d+(\.\d+)+$", tag):
            return tag, str(j.get("html_url") or f"https://github.com/{GITHUB_REPO}/releases"), ""
        errs.append("Release 里没有版本号")
    except Exception as e:
        errs.append("Release: " + str(e))
    try:
        v = _fetch_text(VERSION_URL, timeout=8).strip().splitlines()[0].strip().lstrip("vV")
        if re.match(r"^\d+(\.\d+)+$", v):
            return v, f"https://github.com/{GITHUB_REPO}/releases", ""
        errs.append("VERSION 文件格式不对")
    except Exception as e:
        errs.append("VERSION: " + str(e))
    return "", "", "; ".join(errs)[:200]


def update_check(force=False):
    now = time.time()
    with _UPDATE_LOCK:
        cached = _UPDATE_CHECK.get("data")
        ttl = 600 if (cached and not cached.get("error")) else 60
        if not force and cached and (now - float(_UPDATE_CHECK.get("at") or 0)) < ttl:
            return cached
    cur = read_version()
    latest, url, err = _latest_version()
    data = {
        "current": cur,
        "latest": latest,
        "has_update": bool(latest) and _ver_tuple(latest) > _ver_tuple(cur),
        "release_url": url,
        "checked_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    if err:
        data["error"] = err
    with _UPDATE_LOCK:
        _UPDATE_CHECK["at"] = now
        _UPDATE_CHECK["data"] = data
    return data


def _download_file(url, dest, timeout=180):
    last = None
    for op in _openers():
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "daily-topic-radar-updater"})
            with op.open(req, timeout=timeout) as r, open(dest, "wb") as f:
                shutil.copyfileobj(r, f)
            if dest.stat().st_size > 1000:
                return dest.stat().st_size
            last = RuntimeError("下载内容过小")
        except Exception as e:
            last = e
    raise RuntimeError(str(last)[:160])


def _copy_tree(src_root, dst_root):
    n = 0
    for p in src_root.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(src_root)
        if rel.parts and rel.parts[0] == ".git":
            continue
        dst = dst_root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst)
        n += 1
    return n


def _run_cmd(cmd, timeout=180, env=None):
    try:
        p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout, env=env)
        return p.returncode, ((p.stdout or "") + "\n" + (p.stderr or "")).strip()
    except Exception as e:
        return 1, str(e)[:200]


def apply_update():
    """把脚本目录更新到 GitHub 最新：有 .git 就 git pull --ff-only，没有就下载 main.zip 覆盖脚本目录。返回 (ok, dict)。"""
    before = read_version()
    env = os.environ.copy()
    env.update(proxy_env(CFG))
    env["GIT_TERMINAL_PROMPT"] = "0"
    proxy = (CFG.get("proxy") or "").strip()
    if (APP_DIR / ".git").exists():
        cmd = ["git", "-C", str(APP_DIR)]
        if proxy:
            cmd += ["-c", f"http.proxy={proxy}", "-c", f"https.proxy={proxy}"]
        cmd += ["pull", "--ff-only"]
        rc, out = _run_cmd(cmd, timeout=180, env=env)
        if rc != 0:
            return False, {"error": "git pull 失败：" + out[-260:]}
        method = "git pull"
    else:
        tmp = Path(tempfile.mkdtemp(prefix="dtr-update-"))
        try:
            z = tmp / "main.zip"
            _download_file(ZIP_URL, z)
            with zipfile.ZipFile(z) as zf:
                zf.extractall(tmp / "x")
            roots = [p for p in (tmp / "x").iterdir() if p.is_dir()]
            if not roots:
                return False, {"error": "更新包解压后没有目录"}
            n = _copy_tree(roots[0], APP_DIR)
            method = f"下载 main.zip 覆盖（{n} 个文件）"
        except Exception as e:
            return False, {"error": "下载更新包失败：" + str(e)[:200]}
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    after = read_version()
    render_rc, _render_out = _run_cmd([sys.executable, "-X", "utf8", str(APP_DIR / "render_dashboard.py")], timeout=120, env=env)
    with _UPDATE_LOCK:
        _UPDATE_CHECK["at"] = 0.0
        _UPDATE_CHECK["data"] = None
    return True, {"from": before, "to": after, "method": method, "render_ok": render_rc == 0}


def _spawn_new_server():
    """拉起新服务进程（等旧端口释放后再绑定），供更新后替换自己。"""
    env = os.environ.copy()
    env["RADAR_WAIT_PORT"] = "1"
    env["RADAR_NO_OPEN"] = "1"
    try:
        port = _SERVER.server_address[1] if _SERVER is not None else PREFERRED_PORT
    except Exception:
        port = PREFERRED_PORT
    env["RADAR_PORT"] = str(port)
    kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "stdin": subprocess.DEVNULL, "env": env}
    if os.name == "nt":
        kwargs["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    p = subprocess.Popen([sys.executable, "-X", "utf8", str(APP_DIR / "radar_server.py")], **kwargs)
    return p.pid


def _stop_old_server_later():
    def go():
        time.sleep(0.6)
        try:
            if _SERVER is not None:
                _SERVER.shutdown()
        except Exception:
            pass
    threading.Thread(target=go, daemon=True).start()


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
                "app": read_version(),
                "time": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }, ensure_ascii=False).encode("utf-8")
            self._send_json(200, body)
            return
        if path == "/api/update/check":
            force = (qs.get("force") or ["0"])[0] == "1"
            data = update_check(force=force)
            self._send_json(200, json.dumps(data, ensure_ascii=False).encode("utf-8"))
            return
        if path == "/api/health":
            try:
                body = (BASE / "health-latest.json").read_bytes()
            except Exception:
                body = b'{"overall":"unknown","failed":[],"checks":[]}'
            self._send_json(200, body)
            return
        if path == "/api/brief":
            date = (qs.get("date") or [""])[0].strip()
            if not re.match(r"^\d{4}-\d{2}-\d{2}$", date):
                self._send_json(400, b'{"ok":false,"error":"bad date"}')
                return
            bdir = str(CFG.get("brief_dir") or "").strip()
            fp = Path(bdir) / (date + ".md") if bdir else None
            if fp is not None and fp.exists():
                try:
                    md = fp.read_text(encoding="utf-8")
                except Exception as e:
                    self._send_json(500, json.dumps({"ok": False, "error": str(e)[:120]}, ensure_ascii=False).encode("utf-8"))
                    return
                self._send_json(200, json.dumps({"ok": True, "date": date, "markdown": md}, ensure_ascii=False).encode("utf-8"))
            else:
                self._send_json(404, json.dumps({"ok": False, "date": date, "error": "no brief"}, ensure_ascii=False).encode("utf-8"))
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
        if path == "/api/update":
            self._handle_update()
            return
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
        pool = "skipped"
        with _ADOPT_LOCK:
            data = load_adopted()
            if want:
                adopted_at = dt.datetime.now().astimezone().isoformat(timespec="seconds")
                data[key] = {
                    "adoptedAt": adopted_at,
                    "title": str(payload.get("title") or "")[:160],
                    "section": str(payload.get("section") or "")[:40],
                    "sectionName": str(payload.get("sectionName") or "")[:60],
                    "link": str(payload.get("link") or "")[:600],
                    "heat": str(payload.get("heat") or "")[:240],
                    "tag": str(payload.get("tag") or "")[:80],
                }
                if str(payload.get("section") or "") == "viral":
                    try:
                        card = find_viral_card(str(payload.get("title") or ""))
                        if card is not None:
                            pool = pool_add(key, str(payload.get("title") or ""), card, adopted_at)
                    except Exception as e:
                        pool = "error: " + str(e)[:60]
            else:
                data.pop(key, None)
                try:
                    if pool_remove(key):
                        pool = "removed"
                except Exception:
                    pool = "error"
            try:
                save_adopted(data)
            except Exception as e:
                self._send_json(500, json.dumps({"error": str(e)[:120]}, ensure_ascii=False).encode("utf-8"))
                return
        body = json.dumps({"ok": True, "key": key, "adopted": want,
                           "adoptedAt": data[key]["adoptedAt"] if want else None,
                           "pool": pool}, ensure_ascii=False).encode("utf-8")
        self._send_json(200, body)

    def _handle_update(self):
        # 自定义头挡住跨站请求伪造：浏览器跨域请求带不上这个头
        if (self.headers.get("X-Radar-Action") or "").strip() != "update":
            self._send_json(403, b'{"ok":false,"error":"missing action header"}')
            return
        if not _UPDATE_RUN_LOCK.acquire(blocking=False):
            self._send_json(409, json.dumps({"ok": False, "error": "已有更新在进行中，稍等几秒再看"}, ensure_ascii=False).encode("utf-8"))
            return
        try:
            ok, detail = apply_update()
        finally:
            _UPDATE_RUN_LOCK.release()
        if not ok:
            self._send_json(500, json.dumps({"ok": False, "error": detail.get("error") or "更新失败"}, ensure_ascii=False).encode("utf-8"))
            return
        restarted, new_pid = False, None
        try:
            new_pid = _spawn_new_server()
            restarted = True
        except Exception as e:
            detail["restart_error"] = str(e)[:160]
        body = json.dumps({"ok": True, **detail, "restarted": restarted, "new_pid": new_pid}, ensure_ascii=False).encode("utf-8")
        self._send_json(200, body)
        if restarted:
            _stop_old_server_later()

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
    global _SERVER
    prefer = PREFERRED_PORT
    try:
        prefer = int(os.environ.get("RADAR_PORT") or PREFERRED_PORT)
    except Exception:
        pass
    if os.environ.get("RADAR_WAIT_PORT") == "1":
        # 一键更新后拉起的替身：等旧进程释放端口（最多 20 秒）再绑定
        t0 = time.time()
        while time.time() - t0 < 20 and server_alive(prefer):
            time.sleep(0.3)
    if server_alive(prefer):
        webbrowser.open(url_of(prefer))
        return
    os.chdir(BASE)
    httpd, port = None, None
    for p in range(prefer, prefer + 20):
        try:
            httpd = ThreadingHTTPServer((HOST, p), Handler)
            port = p
            break
        except OSError:
            continue
    if httpd is None:
        try:
            with (BASE / "server.log").open("a", encoding="utf-8") as f:
                f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} ports {prefer}-{prefer + 19} all in use; cannot start\n")
        except Exception:
            pass
        webbrowser.open(url_of(prefer))
        return
    _SERVER = httpd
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
