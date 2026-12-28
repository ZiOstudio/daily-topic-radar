# -*- coding: utf-8 -*-
"""[INPUT] 配置（radar_config.py）里的 X 查询词/大佬白名单/热度门槛/代理/muse-xkit 路径；muse-xkit search 搜帖；FxEmbed 公开 API /2/status/<id> 核对单帖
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
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from radar_config import CFG, proxy_env  # noqa: E402

FX_STATUS = "https://api.fxtwitter.com/2/status/"
UA = "TopicRadarX/1.0 (local daily topic radar; read-only)"
QUERIES = list(CFG.get("x_queries") or ["AI 工具", "AI 视频", "Claude"])
ELITE_HANDLES = [str(h).strip().lstrip("@") for h in (CFG.get("x_elite_handles") or []) if str(h).strip()]
ELITE_SET = {h.lower() for h in ELITE_HANDLES}
BLOCK_HANDLES = {str(h).strip().lstrip("@").lower() for h in (CFG.get("x_block_handles") or []) if str(h).strip()}
APP_QUERIES = list(CFG.get("x_app_queries") or ["AI 工具", "AI 视频", "AI workflow", "Claude Code"])
COUNT = int(CFG.get("x_count", 15))
ELITE_COUNT = int(CFG.get("x_elite_count", 6))
WINDOW_DAYS = int(CFG.get("x_window_days", 7))
MAX_ITEMS = int(CFG.get("x_max_items", 15))
FX_MAX = int(CFG.get("x_fx_max", 40))
MIN_LIKES = int(CFG.get("x_min_likes", 200))
ELITE_MIN_LIKES = int(CFG.get("x_elite_min_likes", 30))
MIN_FOLLOWERS = int(CFG.get("x_min_followers", 2000))
MAX_PER_AUTHOR = int(CFG.get("x_max_per_author", 2))
HIGH_LIKES = int(CFG.get("x_high_likes", 2000))
HIGH_VIEWS = int(CFG.get("x_high_views", 300000))
APP_MIN_LIKES = int(CFG.get("x_app_min_likes", 80))
ELITE_VIA_EGO = str(CFG.get("x_elite_via_ego", True)).lower() not in ("0", "false", "no")
SPAM_RE = re.compile(
    r"必收藏|别再花冤枉钱|这\s*\d+\s*款|建议收藏|收藏起来|免费领|白嫖|关注我|私信我|评论领取|进群|加群|"
    r"AI\s*日报|每日\s*AI|一周\s*AI|本周\s*AI|热点汇总|新闻汇总|AI\s*汇总|giveaway|affiliate|"
    r"promo code|discount code|link in bio|follow me|dm me", re.I)
APP_RE = re.compile(
    r"use case|workflow|tutorial|how to|how i|building|built|agent|automation|template|prompt|coding|"
    r"vibe cod|shipped|launch|product|guide|step|demo|实操|教程|工作流|应用|落地|实战|案例|自动化|接入|部署|"
    r"上手|保姆级|用\s*AI|做了一个|做了个|一键|提示词|工具|程序员|开发者", re.I)
AI_RE = re.compile(
    r"(?<![A-Za-z])AI(?![A-Za-z])|OpenAI|Anthropic|Claude|GPT|Gemini|Grok|DeepSeek|LLM|大模型|模型|智能体|Agent|"
    r"人工智能|机器学习|token|算力|芯片|机器人|AIGC|prompt|提示词", re.I)

ELITE_NODE_TEMPLATE = r"""
const CFG = __CFG__;
const fs = await import("node:fs/promises");
const result = { ok: false, accounts: [], errors: [] };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let task = null, page = null;
try {
  const spaces = await listTaskSpaces();
  const xs = spaces.filter((s) => s.profileName === "X");
  const entry = xs.find((s) => (s.recentTabTitles || []).some((t) => /x\.com|推特|X/i.test(t))) || spaces.find((s) => (s.recentTabTitles || []).some((t) => /x\.com/i.test(t)));
  if (!entry) throw new Error("找不到已登录 X 的 ego 空间（profile X）");
  task = entry.ownership === "user" ? await claimTaskSpace(entry.id) : await useTaskSpace(entry.id);
  page = await task.newPage();
  for (const handle of CFG.handles) {
    const rec = { handle, ok: false, items: [], error: "" };
    try {
      try { await page.goto("https://x.com/" + handle); } catch (e) {}
      await page.waitForFunction(() => document.querySelectorAll('article[data-testid="tweet"]').length > 0, undefined, { timeout: 10000 }).catch(() => {});
      await sleep(900);
      rec.items = await page.evaluate(() => {
        const out = [];
        for (const a of document.querySelectorAll('article[data-testid="tweet"]')) {
          const txtEl = a.querySelector('[data-testid="tweetText"]');
          const timeEl = a.querySelector("time");
          const linkEl = (timeEl && timeEl.closest('a[href*="/status/"]')) || a.querySelector('a[href*="/status/"]');
          const likeEl = a.querySelector('[data-testid="like"]');
          const text = txtEl ? (txtEl.innerText || "").replace(/\s+/g, " ").trim() : "";
          const href = linkEl ? (linkEl.getAttribute("href") || "") : "";
          const m = href.match(/\/([A-Za-z0-9_]+)\/status\/(\d+)/);
          if (!text || !m) continue;
          out.push({ id: m[2], handle: m[1], text, url: "https://x.com/" + m[1] + "/status/" + m[2],
                     date: timeEl ? (timeEl.getAttribute("datetime") || "") : "",
                     likes_text: likeEl ? ((likeEl.innerText || likeEl.getAttribute("aria-label") || "").trim()) : "",
                     followers_text: "" });
        }
        return out.slice(0, 6);
      });
      rec.ok = rec.items.length > 0;
      if (!rec.ok) rec.error = "主页没读到推文（未登录/加载失败/账号不存在）";
    } catch (e) { rec.error = String(e).slice(0, 120); }
    result.accounts.push(rec);
    await sleep(350 + Math.random() * 250);
  }
  result.ok = result.accounts.some((a) => a.ok);
} catch (e) {
  result.errors.push(String(e).slice(0, 160));
} finally {
  try { if (page) await page.close(); } catch (e) {}
  try { if (task) await task.finish({ keep: [] }); } catch (e) {}
  await fs.writeFile(CFG.outPath, JSON.stringify(result, null, 1), "utf8").catch(() => {});
  console.log("X_ELITE_DONE ok=" + result.ok + " accounts=" + result.accounts.length);
}
"""


def fetch_elite_via_ego(snap):
    """用 EGO 浏览器里已登录 X 的空间读大佬主页最近推文；失败返回空列表（之后回退 from: 搜索）。"""
    if not ELITE_HANDLES or not ELITE_VIA_EGO:
        return [], "disabled"
    out_json = snap / "_x_elite_raw.json"
    cfg = {"handles": ELITE_HANDLES, "outPath": str(out_json).replace("\\", "/")}
    js_path = snap / "_x_elite_run.mjs"
    js_path.write_text(ELITE_NODE_TEMPLATE.replace("__CFG__", json.dumps(cfg, ensure_ascii=False)), encoding="utf-8")
    try:
        p = subprocess.run(["ego-browser", "nodejs", "-e", "await import('file:///" + str(js_path).replace("\\", "/") + "')"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
        (snap / "x-elite-ego.log").write_text(((p.stdout or "") + "\n" + (p.stderr or "")).strip(), encoding="utf-8")
    except Exception as e:
        try:
            (snap / "x-elite-ego.log").write_text(f"ERROR {type(e).__name__}: {e}", encoding="utf-8")
        except Exception:
            pass
    if not out_json.exists():
        return [], "no output"
    try:
        d = json.loads(out_json.read_text(encoding="utf-8"))
    except Exception:
        return [], "bad json"
    posts = []
    for acc in d.get("accounts") or []:
        for it in acc.get("items") or []:
            posts.append({"id": str(it.get("id")), "handle": it.get("handle") or acc.get("handle"), "text": it.get("text") or "",
                          "url": it.get("url") or "", "date": it.get("date") or "",
                          "stats": {"likes": intval(it.get("likes_text"))}, "via_ego": True})
    return posts, ("ego ok %d posts" % len(posts)) if posts else "ego empty"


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


def xkit_search(query, count=None, timeout=120):
    """调 muse-xkit search，返回 (posts, via)；失败抛异常。"""
    prefix, env = xkit_command()
    p = subprocess.run(prefix + ["search", query, "--count", str(count or COUNT), "--json"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=timeout)
    raw = (p.stdout or "").strip()
    a, b = raw.find("{"), raw.rfind("}")
    if a < 0 or b <= a:
        raise RuntimeError(f"xkit 无 JSON 返回 (rc={p.returncode}): {(p.stderr or raw)[:200]}")
    data = json.loads(raw[a:b + 1])
    return data.get("posts") or [], data.get("via") or ""


def fx_status(tweet_id, timeout=10):
    """FxEmbed 单帖：返回 status 字典；失败抛异常。配了代理先走代理、再直连；没配代理就直连。"""
    req = urllib.request.Request(FX_STATUS + str(tweet_id), headers={"User-Agent": UA})
    proxy = (CFG.get("proxy") or "").strip()
    openers = []
    if proxy:
        openers.append(urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})))
    openers.append(urllib.request.build_opener(urllib.request.ProxyHandler({})))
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
    elite_ok = 0
    if not xkit_available():
        errors.append(f"找不到 muse-xkit: {CFG['muse_xkit_dir']}（运行 install.py 安装）")
    else:
        # 大佬：优先用 EGO 登录的 X 空间读主页最近推文；失败才回退 muse-xkit from: 搜索
        elite_posts, elite_note = fetch_elite_via_ego(snap)
        elite_via = elite_note
        if elite_posts:
            for p in elite_posts:
                pid = str(p.get("id") or "")
                if pid and p.get("handle"):
                    all_posts[pid] = dict(p, query="ego-profile", query_kind="elite")
        tasks = [("general", q, COUNT) for q in QUERIES] + [("app", q, COUNT) for q in APP_QUERIES]
        if not elite_posts:
            tasks += [("elite", f"from:{h}", ELITE_COUNT) for h in ELITE_HANDLES]

        def run_search(kind, q, cnt):
            try:
                posts, via = xkit_search(q, cnt)
                return kind, q, posts, via, None
            except Exception as e:
                return kind, q, [], "", f"{type(e).__name__}: {str(e)[:120]}"

        with ThreadPoolExecutor(max_workers=4) as ex:
            futs = [ex.submit(run_search, kind, q, cnt) for kind, q, cnt in tasks]
            for f in as_completed(futs):
                kind, q, posts, via, err = f.result()
                if err:
                    errors.append(f"muse-xkit search 「{q}」失败: {err}")
                    continue
                if kind in ("general", "app"):
                    queries_ok += 1
                else:
                    elite_ok += 1
                vias[q] = via
                for p in posts:
                    pid = str(p.get("id") or "")
                    if not pid or not p.get("handle"):
                        continue
                    cur = all_posts.get(pid)
                    if cur is None or intval(p.get("stats", {}).get("likes")) > intval(cur.get("stats", {}).get("likes")):
                        all_posts[pid] = dict(p, query=q, query_kind=kind)
        if elite_posts:
            elite_ok = len({str(p.get("handle") or "").lower() for p in elite_posts})

    now = int(time.time())
    cutoff = now - WINDOW_DAYS * 86400
    cands = []
    for p in all_posts.values():
        ts = parse_ts(p)
        p["_ts_parsed"] = ts
        if ts is not None and ts < cutoff:
            continue
        cands.append(p)

    def prescore(p):
        st = p.get("stats") or {}
        return intval(st.get("likes")) + 3 * intval(st.get("reposts")) + intval(st.get("views")) // 200

    # 先用 FxEmbed 核对：大佬的帖子优先（取最新，每个大佬最多 2 条预选），其余按互动排，最多 FX_MAX 条
    elite_c = [p for p in cands if str(p.get("handle", "")).lower() in ELITE_SET]
    elite_c.sort(key=lambda p: (p.get("_ts_parsed") or 0, prescore(p)), reverse=True)
    picked, picked_ids, pre_per = [], set(), {}
    for p in elite_c:
        h = str(p.get("handle", "")).lower()
        if pre_per.get(h, 0) >= 2 or len(picked) >= max(1, FX_MAX // 2):
            continue
        pre_per[h] = pre_per.get(h, 0) + 1
        picked.append(p)
        picked_ids.add(str(p.get("id")))
    rest = sorted([p for p in cands if str(p.get("id")) not in picked_ids], key=prescore, reverse=True)
    for p in rest:
        if len(picked) >= FX_MAX:
            break
        picked.append(p)
        picked_ids.add(str(p.get("id")))

    fx_ok = fx_fail = 0
    for p in picked:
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
            p["author_name"] = au.get("name", "")
            p["followers"] = intval(au.get("followers"))
            ver = au.get("verification")
            p["verified"] = bool(ver.get("verified")) if isinstance(ver, dict) else False
            if st.get("text"):
                p["text"] = st["text"]
            p["date"] = st.get("created_at") or p.get("date", "")
        except Exception as e:
            fx_fail += 1
            p["stats_source"] = "xkit"
            errors.append(f"FxEmbed {p['id']} 失败: {type(e).__name__}: {str(e)[:80]}")
        time.sleep(0.1)

    def meaningful(text):
        return re.sub(r"https?://\S+", "", text or "").strip()

    # 质量过滤 + 分类：大佬（白名单）/ 热门（高互动）/ 应用落地（关键词）
    pool, seen_text = [], {}
    fstats = {"unverified": 0, "window": 0, "short": 0, "spam": 0, "offtopic": 0, "blocked": 0, "likes": 0, "followers": 0, "nocat": 0, "kept": 0}
    rejected = []
    for p in cands:
        ts = p.get("_ts_parsed")
        if ts is not None and ts < cutoff:
            fstats["window"] += 1
            continue
        if p.get("stats_source") != "fxembed":
            fstats["unverified"] += 1
            continue
        st = p.get("stats") or {}
        likes = intval(st.get("likes"))
        reposts = intval(st.get("reposts"))
        views = intval(st.get("views"))
        replies = intval(st.get("replies"))
        handle = str(p.get("handle") or "").lstrip("@")
        hl = handle.lower()
        if hl in BLOCK_HANDLES:
            fstats["blocked"] += 1
            continue
        elite = hl in ELITE_SET
        text = re.sub(r"\s+", " ", p.get("text") or "").strip()
        mt = meaningful(text)
        if not mt or len(mt) < (20 if elite else 40):
            fstats["short"] += 1
            continue
        if SPAM_RE.search(text):
            fstats["spam"] += 1
            continue
        if not AI_RE.search(text):
            fstats["offtopic"] += 1
            continue
        followers = intval(p.get("followers")) if p.get("followers") is not None else None
        hot = likes >= HIGH_LIKES or views >= HIGH_VIEWS
        app = bool(APP_RE.search(text))
        if elite:
            if likes < ELITE_MIN_LIKES:
                fstats["likes"] += 1
                continue
            cats = ["大佬"] + (["热门"] if hot else []) + (["应用落地"] if app else [])
        else:
            if followers is None or followers < MIN_FOLLOWERS:
                fstats["followers"] += 1
                rejected.append({"handle": handle, "likes": likes, "followers": followers, "reason": "followers", "text": text[:60]})
                continue
            if hot:
                cats = ["热门"] + (["应用落地"] if app else [])
            elif app and likes >= APP_MIN_LIKES:
                cats = ["应用落地"]
            else:
                fstats["likes"] += 1
                rejected.append({"handle": handle, "likes": likes, "followers": followers, "reason": "likes_or_nocat", "text": text[:60]})
                continue
        item = {
            "id": str(p.get("id")),
            "handle": handle,
            "name": p.get("author_name", ""),
            "text": text,
            "url": p.get("url") or f"https://x.com/{handle}/status/{p.get('id')}",
            "date": p.get("date", ""),
            "ts": ts,
            "likes": likes, "reposts": reposts, "replies": replies, "views": views,
            "bookmarks": intval(st.get("bookmarks")),
            "followers": intval(p.get("followers")),
            "verified": bool(p.get("verified")),
            "stats_source": p.get("stats_source", "xkit"),
            "query": p.get("query", ""),
            "categories": cats,
            "score": likes + 3 * reposts + views // 200,
        }
        key = re.sub(r"\s+", "", text).lower()[:80]
        if key not in seen_text or item["score"] > seen_text[key]["score"]:
            seen_text[key] = item
    pool = sorted(seen_text.values(), key=lambda x: x["score"], reverse=True)
    fstats["kept"] = len(pool)

    # 选品：大佬 4 条 → 热门 4 条 → 应用落地 4 条 → 其余按分数补满；每个作者最多 2 条
    chosen, chosen_ids, per_author = [], set(), {}

    def take(cands_list, n):
        c = 0
        for it in cands_list:
            if c >= n or len(chosen) >= MAX_ITEMS:
                return
            if it["id"] in chosen_ids:
                continue
            h = it["handle"].lower()
            if per_author.get(h, 0) >= MAX_PER_AUTHOR:
                continue
            chosen.append(it)
            chosen_ids.add(it["id"])
            per_author[h] = per_author.get(h, 0) + 1
            c += 1

    take([x for x in pool if "大佬" in x["categories"]], 4)
    take([x for x in pool if "热门" in x["categories"]], 4)
    take([x for x in pool if "应用落地" in x["categories"]], 4)
    if len(chosen) < MAX_ITEMS:
        take(pool, MAX_ITEMS - len(chosen))
    cat_order = {"大佬": 0, "热门": 1, "应用落地": 2}
    chosen.sort(key=lambda x: (min(cat_order.get(c, 9) for c in x["categories"]), -x["score"]))
    items = chosen

    doc = {
        "day": day,
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "ok": len(items) > 0,
        "queries": QUERIES + APP_QUERIES,
        "app_queries": APP_QUERIES,
        "queries_ok": queries_ok,
        "elite_handles": ELITE_HANDLES,
        "block_handles": sorted(BLOCK_HANDLES),
        "elite_ok": elite_ok,
        "elite_via": elite_via,
        "window_days": WINDOW_DAYS,
        "candidates": len(all_posts),
        "thresholds": {"min_likes": MIN_LIKES, "elite_min_likes": ELITE_MIN_LIKES, "app_min_likes": APP_MIN_LIKES,
                       "min_followers": MIN_FOLLOWERS, "high_likes": HIGH_LIKES, "high_views": HIGH_VIEWS,
                       "max_per_author": MAX_PER_AUTHOR},
        "filter_stats": fstats,
        "rejected_sample": sorted(rejected, key=lambda x: -int(x.get("likes") or 0))[:25],
        "fxembed": {"ok": fx_ok, "failed": fx_fail},
        "via": vias,
        "errors": errors,
        "items": items,
    }
    out = snap / "x-raw.json"
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[x] queries_ok={queries_ok}/{len(QUERIES) + len(APP_QUERIES)} elite_ok={elite_ok}/{len(ELITE_HANDLES)} ({elite_via}) candidates={len(all_posts)} "
          f"pool={len(pool)} kept={len(items)} fxembed_ok={fx_ok} fxembed_fail={fx_fail}")
    for i, it in enumerate(items[:8], 1):
        print(f"  {i}. @{it['handle']} [{'+'.join(it['categories'])}] 赞{it['likes']} 浏览{it['views']} | {it['text'][:48]}")
    if errors:
        print("  errors:", "; ".join(errors[:5]))


if __name__ == "__main__":
    main()
