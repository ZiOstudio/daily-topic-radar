# -*- coding: utf-8 -*-
"""[INPUT] 配置（radar_config.py）里的 X 查询词/代理/muse-xkit 路径；muse-xkit search 搜帖；FxEmbed 公开 API /2/status/<id> 核对单帖
[OUTPUT] 数据目录 原始快照\\<日期>\\x-raw.json
[POS] 每日选题雷达的 X/推特源：muse-xkit 找帖，FxEmbed 补全/核对点赞与浏览；任一失效只降级，不阻塞主流程
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md；只读公开数据，不登录 X、不写任何 key
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from radar_config import CFG, proxy_env  # noqa: E402

FX_STATUS = "https://api.fxtwitter.com/2/status/"
UA = "TopicRadarX/1.0 (local daily topic radar; read-only)"
QUERIES = list(CFG.get("x_queries") or ["AI 工具", "AI 视频", "Claude"])
COUNT = int(CFG.get("x_count", 10))
WINDOW_DAYS = int(CFG.get("x_window_days", 7))
MAX_ITEMS = int(CFG.get("x_max_items", 15))
FX_MAX = int(CFG.get("x_fx_max", 16))


def intval(v):
    if v is None:
        return 0
    if isinstance(v, (int, float)):
        return int(v)
    s = str(v).strip().replace(",", "")
    m = re.match(r"^([0-9.]+)\s*([kKmM万]?)", s)
    if not m:
        return 0
    n = float(m.group(1))
    suf = m.group(2).lower()
    if suf == "k":
        n *= 1000
    elif suf == "m":
        n *= 1_000_000
    elif suf == "万":
        n *= 10000
    return int(n)


def parse_ts(p):
    """尽量解析帖子时间戳；解析不了返回 None（再由 FxEmbed 补 created_timestamp）。"""
    ts = p.get("_ts")
    if isinstance(ts, (int, float)) and ts > 0:
        return int(ts)
    s = str(p.get("date") or "").strip()
    if not s:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        try:
            return int(dt.datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp())
        except ValueError:
            return None
    m = re.match(r"^([A-Z][a-z]{2} \d{1,2}, \d{4})(?: · (\d{1,2}:\d{2} [AP]M) UTC)?$", s)
    if m:
        base = m.group(1)
        tm = m.group(2) or "12:00 PM"
        try:
            t = dt.datetime.strptime(base + " " + tm, "%b %d, %Y %I:%M %p").replace(tzinfo=dt.timezone.utc)
            return int(t.timestamp())
        except ValueError:
            return None
    return None


def xkit_command():
    """返回 (前缀命令, 环境)：优先配置的 xkit.cmd；没配就用当前 Python 直跑 muse-xkit/scripts/xkit.py。"""
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env.update(proxy_env())
    env.setdefault("XKIT_KEENABLE", "1")
    env.setdefault("XKIT_STATUS_PROBE_CAP", "12")
    cmd = (CFG.get("xkit_cmd") or "").strip()
    if cmd:
        return ["cmd", "/c", cmd], env
    script = Path(CFG["muse_xkit_dir"]) / "scripts" / "xkit.py"
    return [sys.executable, "-X", "utf8", str(script)], env


def xkit_available():
    return bool((CFG.get("xkit_cmd") or "").strip()) or (Path(CFG["muse_xkit_dir"]) / "scripts" / "xkit.py").exists()


def xkit_search(query, timeout=120):
    """调 muse-xkit search，返回 (posts, via)；失败抛异常。"""
    prefix, env = xkit_command()
    p = subprocess.run(prefix + ["search", query, "--count", str(COUNT), "--json"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=timeout)
    raw = (p.stdout or "").strip()
    a, b = raw.find("{"), raw.rfind("}")
    if a < 0 or b <= a:
        raise RuntimeError(f"xkit 无 JSON 返回 (rc={p.returncode}): {(p.stderr or raw)[:200]}")
    data = json.loads(raw[a:b + 1])
    return data.get("posts") or [], data.get("via") or ""


def fx_status(tweet_id, timeout=15):
    """FxEmbed 单帖：返回 status 字典；失败抛异常。依次试：环境代理 → 直连 → 配置代理。"""
    req = urllib.request.Request(FX_STATUS + str(tweet_id), headers={"User-Agent": UA})
    openers = [urllib.request.build_opener(), urllib.request.build_opener(urllib.request.ProxyHandler({}))]
    proxy = (CFG.get("proxy") or "").strip()
    if proxy:
        openers.append(urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})))
    last = None
    for op in openers:
        try:
            with op.open(req, timeout=timeout) as r:
                d = json.loads(r.read().decode("utf-8", "replace"))
            st = d.get("status") or d.get("tweet") or {}
            if st:
                return st
            last = RuntimeError("FxEmbed 返回里没有 status")
        except Exception as e:
            last = e
    raise last if last else RuntimeError("FxEmbed failed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=dt.datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--snap", default=None)
    args = ap.parse_args()
    day = args.day
    snap = Path(args.snap) if args.snap else (Path(CFG["data_dir"]) / "原始快照" / day)
    snap.mkdir(parents=True, exist_ok=True)

    errors, vias = [], {}
    all_posts = {}
    queries_ok = 0
    if not xkit_available():
        errors.append(f"找不到 muse-xkit: {CFG['muse_xkit_dir']}（运行 install.py 安装）")
    else:
        for q in QUERIES:
            try:
                posts, via = xkit_search(q)
                queries_ok += 1
                vias[q] = via
                for p in posts:
                    pid = str(p.get("id") or "")
                    if not pid or not p.get("handle"):
                        continue
                    cur = all_posts.get(pid)
                    if cur is None or intval(p.get("stats", {}).get("likes")) > intval(cur.get("stats", {}).get("likes")):
                        all_posts[pid] = dict(p, query=q)
            except Exception as e:
                errors.append(f"muse-xkit search 「{q}」失败: {type(e).__name__}: {str(e)[:120]}")

    now = int(time.time())
    cutoff = now - WINDOW_DAYS * 86400
    cands = []
    for p in all_posts.values():
        ts = parse_ts(p)
        p["_ts_parsed"] = ts
        if ts is not None and ts < cutoff:
            continue
        cands.append(p)
    # 先按已有赞数排，取前 FX_MAX 个用 FxEmbed 核对/补全
    cands.sort(key=lambda x: (intval(x.get("stats", {}).get("likes")), intval(x.get("stats", {}).get("views"))), reverse=True)
    fx_ok = fx_fail = 0
    for p in cands[:FX_MAX]:
        try:
            st = fx_status(p["id"])
            fx_ok += 1
            stats = {
                "likes": intval(st.get("likes")), "reposts": intval(st.get("reposts")),
                "replies": intval(st.get("replies")), "views": intval(st.get("views")),
                "bookmarks": intval(st.get("bookmarks")),
            }
            p["stats"] = stats
            p["stats_source"] = "fxembed"
            p["_ts_parsed"] = intval(st.get("created_timestamp")) or p.get("_ts_parsed")
            au = st.get("author") or {}
            if au.get("screen_name"):
                p["handle"] = au["screen_name"]
            if st.get("text"):
                p["text"] = st["text"]
            p["date"] = st.get("created_at") or p.get("date", "")
        except Exception as e:
            fx_fail += 1
            p["stats_source"] = "xkit"
            errors.append(f"FxEmbed {p['id']} 失败: {type(e).__name__}: {str(e)[:80]}")
        time.sleep(0.15)

    items = []
    for p in cands:
        ts = p.get("_ts_parsed")
        if ts is not None and ts < cutoff:
            continue
        st = p.get("stats") or {}
        likes = intval(st.get("likes"))
        reposts = intval(st.get("reposts"))
        items.append({
            "id": str(p.get("id")),
            "handle": p.get("handle", ""),
            "text": re.sub(r"\s+", " ", p.get("text") or "").strip(),
            "url": p.get("url") or f"https://x.com/{p.get('handle','')}/status/{p.get('id')}",
            "date": p.get("date", ""),
            "ts": ts,
            "likes": likes, "reposts": reposts,
            "replies": intval(st.get("replies")), "views": intval(st.get("views")),
            "bookmarks": intval(st.get("bookmarks")),
            "stats_source": p.get("stats_source", "xkit"),
            "query": p.get("query", ""),
            "score": likes + 3 * reposts,
        })
    items.sort(key=lambda x: (x["score"], x["views"]), reverse=True)
    items = items[:MAX_ITEMS]

    doc = {
        "day": day,
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "ok": len(items) > 0,
        "queries": QUERIES,
        "queries_ok": queries_ok,
        "window_days": WINDOW_DAYS,
        "candidates": len(all_posts),
        "fxembed": {"ok": fx_ok, "failed": fx_fail},
        "via": vias,
        "errors": errors,
        "items": items,
    }
    out = snap / "x-raw.json"
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[x] queries_ok={queries_ok}/{len(QUERIES)} candidates={len(all_posts)} kept={len(items)} fxembed_ok={fx_ok} fxembed_fail={fx_fail}")
    for i, it in enumerate(items[:5], 1):
        print(f"  {i}. @{it['handle']} 赞{it['likes']} 浏览{it['views']} | {it['text'][:50]}")
    if errors:
        print("  errors:", "; ".join(errors[:5]))


if __name__ == "__main__":
    main()
