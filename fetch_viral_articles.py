# -*- coding: utf-8 -*-
"""[INPUT] 配置 radar_config.CFG 的 viral_article_* 项；muse-xkit search 找帖；FxEmbed 公开 API /2/status/<id> 读 X 长文（article.content.blocks）
[OUTPUT] 数据目录/原始快照/<日期>/viral-articles-raw.json —— X 上已验证爆过的长文候选（标题、作者、点赞/浏览、发布日、正文节选、字数）
[POS] “爆款选题”的文章源：从 X 找近 N 天高赞长文，供 AI 写成中文选题卡（可转成视频/短文/公众号稿）
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md；只读公开数据、不登录 X、不写任何 key、不花积分
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from radar_config import CFG
from fetch_x import xkit_available, xkit_search, fx_status, parse_ts, intval
from viral_history import seen_links, normalize_link


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=dt.datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--limit", type=int, default=0, help="最多检查多少条候选（调试用）")
    args = ap.parse_args()
    day = args.day
    snap = Path(CFG["data_dir"]) / "原始快照" / day
    snap.mkdir(parents=True, exist_ok=True)
    today = dt.date.fromisoformat(day)

    queries = list(CFG.get("viral_article_queries") or [])
    per_q = int(CFG.get("viral_article_per_query", 12))
    window_days = int(CFG.get("viral_article_window_days", 180))
    min_likes = int(CFG.get("viral_article_min_likes", 100))
    max_check = int(CFG.get("viral_article_max_check", 40))

    errors: list[str] = []
    if not xkit_available():
        print(f"[viral-articles] 找不到 muse-xkit: {CFG.get('muse_xkit_dir')}")
        sys.exit(1)

    # 1) 搜索：多查询并发，按 id 去重
    all_posts: dict[str, dict] = {}
    ok = 0

    def run_search(q):
        try:
            posts, via = xkit_search(q, per_q)
            return q, posts, via, None
        except Exception as e:  # noqa: BLE001
            return q, [], "", f"{type(e).__name__}: {str(e)[:120]}"

    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(run_search, q) for q in queries]
        for f in as_completed(futs):
            q, posts, via, err = f.result()
            if err:
                errors.append(f"muse-xkit search “{q}” 失败: {err}")
                continue
            ok += 1
            for p in posts:
                pid = str(p.get("id") or "")
                if not pid:
                    continue
                cur = all_posts.get(pid)
                if cur is None or intval(p.get("stats", {}).get("likes")) > intval(cur.get("stats", {}).get("likes")):
                    all_posts[pid] = dict(p, query=q)

    # 2) 时间窗 + 预排：长文/高赞优先（X 长文正文长，搜索返回的 text 往往也长）
    cutoff = int(dt.datetime(today.year, today.month, today.day, tzinfo=dt.timezone.utc).timestamp()) - window_days * 86400
    cands = []
    for p in all_posts.values():
        ts = parse_ts(p)
        if ts is not None and ts < cutoff:
            continue
        p["_ts_parsed"] = ts
        cands.append(p)

    def prescore(p):
        st = p.get("stats") or {}
        return intval(st.get("likes")) + 3 * intval(st.get("reposts")) + intval(st.get("views")) // 200 + min(len(p.get("text") or ""), 800)

    cands.sort(key=prescore, reverse=True)
    if args.limit:
        cands = cands[: args.limit]
    to_check = cands[:max_check] if max_check else cands
    print(f"[viral-articles] 搜索 {ok}/{len(queries)} 成功，去重 {len(all_posts)} 条，时间窗内 {len(cands)} 条，检查前 {len(to_check)} 条")

    # 3) FxEmbed 核对 + 读 article
    kept = []
    for i, p in enumerate(to_check, 1):
        try:
            st = fx_status(p["id"], timeout=20)
        except Exception as e:  # noqa: BLE001
            errors.append(f"FxEmbed {p['id']} 失败: {type(e).__name__}: {str(e)[:80]}")
            continue
        try:
            article = st.get("article") or None
            if not article:
                continue
            blocks = ((article.get("content") or {}).get("blocks") or [])
            text = "\n".join(str(b.get("text") or "") for b in blocks if isinstance(b, dict) and b.get("text"))
            if len(text) < 400:
                continue
            likes = intval(st.get("likes"))
            if likes < min_likes:
                continue
            au = st.get("author") or {}
            ts = intval(st.get("created_timestamp")) or p.get("_ts_parsed") or 0
            age = (today - dt.datetime.fromtimestamp(ts, dt.timezone.utc).date()).days if ts else None
            handle = au.get("screen_name") or p.get("handle") or ""
            kept.append({
                "id": str(st.get("id") or p["id"]),
                "url": f"https://x.com/{handle}/status/{st.get('id') or p['id']}",
                "handle": handle,
                "author_name": au.get("name") or p.get("author_name") or "",
                "followers": intval(au.get("followers")),
                "article_title": article.get("title") or "",
                "likes": likes,
                "reposts": intval(st.get("reposts")),
                "views": intval(st.get("views")),
                "bookmarks": intval(st.get("bookmarks")),
                "publish_date": dt.datetime.fromtimestamp(ts, dt.timezone.utc).date().isoformat() if ts else "",
                "age_days": age,
                "words": len(text.replace("\n", "")),
                "excerpt": text[:1400],
                "query": p.get("query", ""),
            })
            print(f"  [{i}] {handle} | likes={likes} views={intval(st.get('views'))} | {len(text)}字 | {article.get('title') or ''}")
        except Exception as e:  # noqa: BLE001
            errors.append(f"解析 {p['id']} 失败: {type(e).__name__}: {str(e)[:80]}")
        time.sleep(0.08)

    # 跨周去重：往期卡片出现过的 + 已采纳的链接不再推
    seen = seen_links(Path(CFG["data_dir"]), day)
    before = len(kept)
    kept = [it for it in kept if normalize_link(it.get("url")) not in seen]
    skipped_repeat = before - len(kept)
    kept.sort(key=lambda x: (x["likes"], x["views"]), reverse=True)
    outp = snap / "viral-articles-raw.json"
    outp.write_text(json.dumps({
        "day": day,
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "queries": queries,
        "thresholds": {"min_likes": min_likes, "window_days": window_days},
        "searched": len(all_posts),
        "kept": len(kept),
        "skipped_repeat": skipped_repeat,
        "errors": errors[:20],
        "items": kept,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[viral-articles] 保留 {len(kept)} 篇（往期/已采纳去重跳过 {skipped_repeat} 篇）-> {outp}")
    for it in kept:
        print(f"  {it['likes']}赞 | {it['views']}浏览 | {it['age_days']}天 | @{it['handle']} | {it['article_title'][:60]}")


if __name__ == "__main__":
    main()
