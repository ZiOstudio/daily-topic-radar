# -*- coding: utf-8 -*-
"""[INPUT] 配置 radar_config.CFG 的 viral_* 项；yt-dlp（本机已装）搜 YouTube；YouTube 公开页面 HTML（走代理）
[OUTPUT] 数据目录/原始快照/<日期>/viral-topics-raw.json —— 跨平台爆款候选视频（标题、播放、同期10条块中位数、倍数、发布日、简介）
[POS] “爆款选题”的数据源：从 YouTube 找已经爆过、且远超频道平时水平的视频，供 AI 写成中文选题卡（爆款选题-<日期>.json）
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md；不下载视频、不抓字幕（YouTube 反爬限制），只用搜索 + 公开页信息
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import statistics
import subprocess
import sys
import urllib.request
from pathlib import Path

from radar_config import CFG
from viral_history import seen_links, normalize_link

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
BASE = Path(CFG["data_dir"])


def _openers():
    proxy = (CFG.get("proxy") or "").strip()
    ops = []
    if proxy:
        ops.append(urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})))
    ops.append(urllib.request.build_opener())
    return ops


def fetch_html(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    last = None
    for op in _openers():
        try:
            with op.open(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            last = e
    raise RuntimeError(str(last)[:160])


def get_initial_data(html):
    i = html.find("var ytInitialData = ")
    if i < 0:
        return None
    start = html.find("{", i)
    depth, in_str, esc = 0, False, False
    end = None
    for j in range(start, len(html)):
        ch = html[j]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = j + 1
                    break
    if not end:
        return None
    try:
        return json.loads(html[start:end])
    except Exception:
        return None


def find_key(obj, key):
    """深度优先找第一个 key 对应的值。"""
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            r = find_key(v, key)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = find_key(v, key)
            if r is not None:
                return r
    return None


def parse_views_text(s):
    """把 "83,856 views" / "400K views" / "400 thousand views" 转成整数。"""
    s = str(s or "")
    m = re.search(r"([\d.,]+)\s*(thousand|million|billion|thousand|万|亿|k|m|b)?", s, re.I)
    if not m:
        return 0
    try:
        n = float(m.group(1).replace(",", ""))
    except ValueError:
        return 0
    u = (m.group(2) or "").lower()
    mult = {"thousand": 1e3, "k": 1e3, "million": 1e6, "m": 1e6, "billion": 1e9, "b": 1e9, "万": 1e4, "亿": 1e8}.get(u, 1)
    return int(n * mult)


def parse_views_part(part):
    """频道页 lockup 的 views part：优先用 accessibilityLabel（"400 thousand views"）。"""
    if not isinstance(part, dict):
        return 0
    label = str(part.get("accessibilityLabel") or "")
    if "view" in label.lower():
        return parse_views_text(label)
    txt = str((part.get("text") or {}).get("content") or "")
    if "view" in txt.lower() or re.match(r"^[\d.,]+[KMB]?\s*$", txt):
        return parse_views_text(txt)
    return 0


def parse_date(s):
    s = str(s or "").strip()
    for fmt in ("%b %d, %Y", "%B %d, %Y"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def parse_age_days(s):
    """把 YouTube 频道的相对发布时间（"13h ago" / "2w ago" / "1mo ago"）换成约几天。"""
    s = str(s or "").lower()
    m = re.search(r"(\d+)\s*(second|sec|minute|min|month|mo|hour|hr|week|day|year|s|m|h|d|w|y)", s)
    if not m:
        return None
    n = float(m.group(1))
    unit = m.group(2)
    mult = {"second": 1 / 86400, "sec": 1 / 86400, "s": 1 / 86400,
            "minute": 1 / 1440, "min": 1 / 1440, "m": 1 / 1440,
            "hour": 1 / 24, "hr": 1 / 24, "h": 1 / 24,
            "day": 1, "d": 1, "week": 7, "w": 7,
            "month": 30, "mo": 30, "year": 365, "y": 365}.get(unit)
    return round(n * mult, 1) if mult else None


def yt_dlp_search(queries, per_query, min_views, timeout=90):
    """yt-dlp 搜索（flat 模式快、带 view_count）：返回去重后的候选列表。"""
    exe = Path(sys.executable).parent / "Scripts" / "yt-dlp.exe"
    if not exe.exists():
        exe = Path("D:/Python/Python3146/Scripts/yt-dlp.exe")
    out, seen = [], set()
    proxy = (CFG.get("proxy") or "").strip()
    for q in queries:
        cmd = [str(exe), "--flat-playlist", "--dump-single-json", "--no-warnings"]
        if proxy:
            cmd += ["--proxy", proxy]
        cmd += [f"ytsearch{int(per_query)}:{q}"]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
            d = json.loads(p.stdout) if p.returncode == 0 and p.stdout.strip() else {}
        except Exception as e:
            print(f"  [q] {q} 失败: {str(e)[:80]}")
            continue
        for e in d.get("entries") or []:
            vid = str(e.get("id") or "")
            v = int(e.get("view_count") or 0)
            if not vid or vid in seen or v < min_views:
                continue
            seen.add(vid)
            out.append({"id": vid, "title": e.get("title") or "", "views": v, "channel": e.get("channel") or "",
                        "channel_id": e.get("channel_id") or "", "query": q, "duration": e.get("duration")})
        print(f"  [q] {q}: {len(d.get('entries') or [])} 条")
    return out


def watch_info(vid, timeout=20):
    """取单个视频公开页信息：播放、频道、发布日期、简介。"""
    html = fetch_html(f"https://www.youtube.com/watch?v={vid}&hl=en", timeout=timeout)
    data = get_initial_data(html) or {}
    vdh = find_key(data, "videoDescriptionHeaderRenderer") or {}
    views_txt = (vdh.get("views") or {}).get("simpleText") or ""
    date_txt = (vdh.get("publishDate") or {}).get("simpleText") or ""
    channel = (vdh.get("channel") or {}).get("simpleText") or ""
    desc = find_key(data, "attributedDescription") or {}
    desc_txt = str((desc.get("content") if isinstance(desc, dict) else "") or "")
    title = ""
    m = re.search(r'<meta name="title" content="([^"]+)"', html) or re.search(r"<title>([^<]+) - YouTube</title>", html)
    if m:
        title = m.group(1).replace("&amp;", "&")
    date = parse_date(date_txt)
    return {"watch_title": title, "watch_views": parse_views_text(views_txt) or None, "publish_date": date.isoformat() if date else "",
            "channel": channel, "description": desc_txt[:1600]}


def channel_baseline(channel_id, cache, block_size=10):
    """频道 /videos 页最近约 30 条视频：按发布时间从新到旧、每 10 条划一块，各算同期播放中位数。
    返回 {"median_views": 整体中位, "n": 总数, "items": [{id, views, age_days}], "blocks": [{index,start,n,median_views,age_median}]}。
    """
    if not channel_id:
        return None
    if channel_id in cache:
        return cache[channel_id]
    try:
        html = fetch_html(f"https://www.youtube.com/channel/{channel_id}/videos", timeout=20)
    except Exception:
        cache[channel_id] = None
        return None
    data = get_initial_data(html) or {}
    lockups = []

    def walk(o):
        if isinstance(o, dict):
            if isinstance(o.get("lockupViewModel"), dict):
                lockups.append(o["lockupViewModel"])
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(data)
    items = []
    for lk in lockups:
        try:
            cid = str(lk.get("contentId") or "")
            parts = ((lk.get("metadata") or {}).get("lockupMetadataViewModel") or {}).get("metadata") \
                .get("contentMetadataViewModel").get("metadataRows")[0].get("metadataParts") or []
            vv = 0
            for p in parts:
                vv = parse_views_part(p)
                if vv:
                    break
            age_txt = ""
            for p in parts[1:]:
                t = str((p.get("text") or {}).get("content") or "") if isinstance(p, dict) else ""
                if t:
                    age_txt = t
                    break
            if cid and vv:
                items.append({"id": cid, "views": vv, "age_days": parse_age_days(age_txt)})
        except Exception:
            continue
    if len(items) < 3:
        cache[channel_id] = None
        return None
    chunks = [items[i:i + block_size] for i in range(0, len(items), block_size)]
    if len(chunks) > 1 and len(chunks[-1]) < 3:
        chunks[-2] = chunks[-2] + chunks[-1]
        chunks.pop()
    blocks, block_of_pos = [], {}
    pos = 0
    for bi, ch in enumerate(chunks, 1):
        for k in range(len(ch)):
            block_of_pos[pos + k] = bi
        ages = [x["age_days"] for x in ch if x.get("age_days") is not None]
        blocks.append({"index": bi, "start": pos + 1, "n": len(ch),
                       "median_views": int(statistics.median([x["views"] for x in ch])),
                       "age_median": round(statistics.median(ages), 1) if ages else None})
        pos += len(ch)
    med_all = int(statistics.median([x["views"] for x in items]))
    cache[channel_id] = {"median_views": med_all, "n": len(items), "items": items,
                         "blocks": blocks, "block_of_pos": block_of_pos}
    return cache[channel_id]


def pick_time_block(bl, video_id, age_days):
    """给候选视频选同期块：能在频道近期列表里找到就用它所在的那块；否则按发布时间找最近的块。"""
    if not bl:
        return None, None
    items = bl.get("items") or []
    pos = next((i for i, x in enumerate(items) if x.get("id") == video_id), None)
    blocks = bl.get("blocks") or []
    if pos is not None:
        bi = bl.get("block_of_pos", {}).get(pos)
        for b in blocks:
            if b["index"] == bi:
                return b, "time_block_same_block"
    if age_days is not None and blocks:
        valid = [b for b in blocks if b.get("age_median") is not None]
        if valid:
            b = min(valid, key=lambda x: abs((x.get("age_median") or 0) - age_days))
            return b, "time_block_by_age"
    if blocks:
        return blocks[-1], "time_block_oldest"
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=dt.datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--limit", type=int, default=0, help="最多检查多少条候选（调试用）")
    args = ap.parse_args()
    day = args.day
    snap = BASE / "原始快照" / day
    snap.mkdir(parents=True, exist_ok=True)

    queries = list(CFG.get("viral_queries") or [])
    min_views = int(CFG.get("viral_min_views", 100000))
    min_mult = float(CFG.get("viral_channel_multiple", 2))
    min_age = int(CFG.get("viral_min_age_days", 3))
    max_age = int(CFG.get("viral_max_age_days", 180))
    per_q = int(CFG.get("viral_per_query", 10))
    top_n = int(CFG.get("viral_candidates_out", 12))
    today = dt.date.fromisoformat(day) if re.match(r"^\d{4}-\d{2}-\d{2}$", day or "") else dt.date.today()

    print(f"[viral] queries={len(queries)} min_views={min_views} multiple≥{min_mult}×（同期每10条一块的中位） age={min_age}~{max_age}天")
    cands = yt_dlp_search(queries, per_q, min_views)
    print(f"[viral] search 去重候选 {len(cands)} 条")
    cands.sort(key=lambda x: x["views"], reverse=True)
    if args.limit:
        cands = cands[:args.limit]

    kept, cache = [], {}
    for i, c in enumerate(cands, 1):
        info = {}
        try:
            info = watch_info(c["id"])
        except Exception as e:
            print(f"  [{i}] {c['id']} 详情失败: {str(e)[:60]}")
            continue
        pub = info.get("publish_date") or ""
        age = None
        if pub:
            age = (today - dt.date.fromisoformat(pub)).days
        views = info.get("watch_views") or c["views"]
        c.update({"views": views, "publish_date": pub, "age_days": age, "channel": info.get("channel") or c["channel"],
                  "title": info.get("watch_title") or c["title"], "description": info.get("description") or ""})
        if age is None or age < min_age or age > max_age:
            continue
        base = c["channel_id"]
        bl = channel_baseline(base, cache) if base else None
        block, baseline_method = pick_time_block(bl, c["id"], age)
        med = block["median_views"] if block else (bl or {}).get("median_views")
        c["channel_median_views"] = med                  # 兼容旧字段：现在是同期块（每10条一块）的中位数
        c["channel_median_all"] = (bl or {}).get("median_views")
        c["channel_recent_n"] = (bl or {}).get("n")
        c["time_block_index"] = block["index"] if block else None
        c["time_block_n"] = block["n"] if block else None
        c["time_block_age_median"] = block.get("age_median") if block else None
        c["baseline_method"] = baseline_method or ("overall_small_channel" if med else None)
        c["multiple"] = round(views / med, 1) if med else None
        if med and c["multiple"] is not None and c["multiple"] >= min_mult:
            kept.append(c)
        print(f"  [{i}] {c['id']} views={views} age={age}d block={c['time_block_index']}(n={c['time_block_n']}) med={med} mult={c['multiple']} method={c['baseline_method']}")

    kept.sort(key=lambda x: ((x.get("multiple") or 0), x["views"]), reverse=True)
    # 跨周去重：往期卡片出现过的 + 已采纳的链接不再推
    seen = seen_links(BASE, day)
    skipped_repeat = 0
    fresh = []
    for it in kept:
        n = normalize_link("https://www.youtube.com/watch?v=" + str(it.get("id") or ""))
        if n and n in seen:
            skipped_repeat += 1
            continue
        fresh.append(it)
    kept = fresh
    kept = kept[:top_n] if top_n else kept
    out = {"day": day, "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "queries": queries,
           "thresholds": {"min_views": min_views, "min_multiple": min_mult, "min_age_days": min_age, "max_age_days": max_age, "time_block_size": 10, "baseline": "频道最近视频按发布顺序每10条一块，算同期中位；候选同块=同块中位，不在近期列表=按发布时间最接近的块"},
           "checked": len(cands), "kept": len(kept), "skipped_repeat": skipped_repeat, "items": kept}
    outp = snap / "viral-topics-raw.json"
    outp.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[viral] 通过过滤 {len(kept)} 条（往期/已采纳去重跳过 {skipped_repeat} 条）-> {outp}")
    for it in kept:
        print(f"  {it.get('multiple')}× | {it['views']} views | {it.get('age_days')}天 | {it['channel']} | {it['title'][:80]}")


if __name__ == "__main__":
    main()
