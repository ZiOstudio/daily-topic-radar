# -*- coding: utf-8 -*-
"""[INPUT] 配置 radar_config.CFG（代理、question_seeds 可选）；百度 / B站 / 抖音的搜索下拉词公开接口（免登录、免 Key）
[OUTPUT] 数据目录 原始快照\\<日期>\\questions-raw.json —— 三个平台对 30 个 AI 入门种子词的搜索下拉词，合并去重后按跨平台/跨种子命中排序
[POS] 每日选题雷达的“小白都在问”源：用搜索下拉词反映大家当下在搜什么、问什么；只读公开接口，不做登录、不绕风控
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md；下拉词是需求线索，不代表事实
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

from radar_config import CFG

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36")
SEEDS = [
    # 入门 / 通用（9）
    "AI怎么用", "AI是什么", "AI工具", "AI软件", "AI教程", "AI入门", "AI提示词", "AI怎么下载", "AI哪个好用",
    # 办公 / 职场（7）
    "AI做PPT", "AI办公", "AI表格", "AI写周报", "AI写简历", "AI面试", "AI会议记录",
    # 图片 / 视频（10）
    "AI绘画", "AI修图", "AI写真", "AI证件照", "AI视频", "AI剪辑", "AI配音", "AI短剧", "AI数字人", "AI换脸",
    # 变现 / 自媒体（6）
    "AI副业", "AI赚钱", "AI接单", "AI电商", "AI带货", "AI小红书",
    # 学业（4）
    "AI写论文", "AI写作业", "AI学英语", "AI复习",
    # 编程 / Agent（5）
    "AI编程", "AI写代码", "AI Agent", "Claude Code", "Cursor",
    # 工具名（11）
    "ChatGPT", "DeepSeek", "豆包AI", "即梦AI", "可灵AI", "Midjourney", "Kimi", "通义千问", "文心一言", "Gemini", "Grok",
]
AI_TOKEN_RE = re.compile(
    r"ai|人工智能|大模型|大语言|智能体|chatgpt|gpt|deepseek|claude|midjourney|豆包|即梦|可灵|seedance|sora|agent|aigc|绘画|换脸|数字人",
    re.I)


def openers():
    proxy = (CFG.get("proxy") or "").strip()
    ops = []
    if proxy:
        ops.append(urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})))
    ops.append(urllib.request.build_opener(urllib.request.ProxyHandler({})))
    return ops


def get_text(url, headers=None, timeout=12):
    last = None
    for op in openers():
        h = {"User-Agent": UA}
        h.update(headers or {})
        req = urllib.request.Request(url, headers=h)
        try:
            with op.open(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            last = e
    raise last if last else RuntimeError("no opener")


def fetch_baidu(seed):
    url = "https://www.baidu.com/sugrec?prod=pc&wd=" + urllib.parse.quote(seed)
    d = json.loads(get_text(url))
    return [x.get("q", "") for x in (d.get("g") or []) if isinstance(x, dict)]


def fetch_bilibili(seed):
    url = "https://s.search.bilibili.com/main/suggest?term=" + urllib.parse.quote(seed) + "&main_ver=v1"
    d = json.loads(get_text(url, {"Referer": "https://search.bilibili.com/"}))
    tag = ((d.get("result") or {}).get("tag")) or []
    return [x.get("term") or x.get("value") or "" for x in tag if isinstance(x, dict)]


def fetch_douyin(seed):
    url = ("https://www.douyin.com/aweme/v1/web/search/sug/?keyword=" + urllib.parse.quote(seed)
           + "&device_platform=webapp&aid=6383&channel=channel_pc_web")
    d = json.loads(get_text(url, {"Referer": "https://www.douyin.com/"}))
    return [x.get("content", "") for x in (d.get("sug_list") or []) if isinstance(x, dict)]


SOURCES = {"baidu": ("百度", fetch_baidu), "bilibili": ("B站", fetch_bilibili), "douyin": ("抖音", fetch_douyin)}


def norm_key(s):
    return re.sub(r"[\s\-_·,，。.?？!！、:：\"“”'‘’()（）\[\]【】]+", "", (s or "").lower())


ORDER = ["baidu", "bilibili", "douyin"]


def aggregate(raw, exclude_keys=None):
    """raw: [(source, seed, text, idx)] -> 去重排序后的条目；平台越多、命中种子越多、下拉越靠前越靠前。"""
    exclude_keys = exclude_keys or set()
    agg = {}
    for src, seed, txt, idx in raw:
        t = re.sub(r"\s+", " ", (txt or "").strip())
        if len(t) < 3 or len(t) > 36:
            continue
        k = norm_key(t)
        if not k or k in exclude_keys:
            continue
        if re.search(r"\.(ai|com|cn|net|org)\b|https?://", t, re.I):
            continue
        if not AI_TOKEN_RE.search(t):
            continue
        a = agg.setdefault(k, {"text": t, "platforms": {}, "seeds": set()})
        prev = a["platforms"].get(src)
        if prev is None or idx < prev:
            a["platforms"][src] = idx
        a["seeds"].add(seed)
    out = []
    for a in agg.values():
        plats = [p for p in ORDER if p in a["platforms"]]
        rank_bonus = sum(max(1, 10 - min(i, 9)) for i in a["platforms"].values())
        out.append({
            "text": a["text"], "platforms": plats, "seeds": sorted(a["seeds"]),
            "score": len(plats) * 100 + len(a["seeds"]) * 10 + rank_bonus,
        })
    out.sort(key=lambda x: (x["score"], -len(x["text"])), reverse=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=dt.datetime.now().strftime("%Y-%m-%d"))
    args = ap.parse_args()
    base_seeds = list(CFG.get("question_seeds") or SEEDS)
    auto_path = Path(CFG["data_dir"]) / "question-auto-seeds.json"
    auto_prev = []
    if auto_path.exists():
        try:
            auto_prev = json.loads(auto_path.read_text(encoding="utf-8")).get("seeds", []) or []
        except Exception:
            auto_prev = []
    auto_prev = [s for s in auto_prev if s not in base_seeds]
    seeds = base_seeds + auto_prev
    snap = Path(CFG["data_dir"]) / "原始快照" / args.day
    snap.mkdir(parents=True, exist_ok=True)
    started = time.time()

    raw, errors = [], []
    stats = {k: {"ok": 0, "fail": 0} for k in SOURCES}

    def one(src, seed):
        last = None
        for attempt in range(2):
            try:
                vals = SOURCES[src][1](seed)
                return src, seed, [(i, v) for i, v in enumerate(vals) if v], None
            except Exception as e:
                last = e
                time.sleep(0.5)
        return src, seed, [], f"{type(last).__name__}: {str(last)[:100]}"

    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(one, src, seed) for seed in seeds for src in SOURCES]
        for f in cf.as_completed(futs):
            src, seed, vals, err = f.result()
            if err:
                stats[src]["fail"] += 1
                if len(errors) < 12:
                    errors.append(f"{src}/{seed}: {err}")
            else:
                stats[src]["ok"] += 1
                for idx, v in vals:
                    raw.append((src, seed, v, idx))

    # 只过滤掉“固定种子词本身”的自我回声；自动新增的种子词本身仍留在结果里，不会上榜一次就消失
    merged = aggregate(raw, {norm_key(s) for s in base_seeds})
    sources_ok = sum(1 for s in stats.values() if s["ok"] > 0)

    # 自动长新种子：从今天“3 平台都出现、够短、不是问句、还不认识”的高分下拉词里挑，最多 +5/天、存量 30
    seed_keys_now = {norm_key(s) for s in seeds}
    fresh = []
    for it in merged:
        if len(it["platforms"]) < 3:
            continue
        if not (4 <= len(it["text"]) <= 12):
            continue
        if re.search(r"[?？!！]", it["text"]):
            continue
        k = norm_key(it["text"])
        if k in seed_keys_now:
            continue
        fresh.append(it["text"])
        seed_keys_now.add(k)
        if len(fresh) >= 5:
            break
    auto_new = (auto_prev + fresh)[-30:]
    auto_path.write_text(json.dumps({"updated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "seeds": auto_new},
                                    ensure_ascii=False, indent=2), encoding="utf-8")

    doc = {
        "day": args.day,
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "ok": sources_ok >= 2 and len(merged) > 0,
        "sources_ok": sources_ok,
        "seeds": len(seeds),
        "seeds_base": len(base_seeds),
        "auto_seeds_used": len(auto_prev),
        "auto_added": fresh,
        "auto_pool": auto_new,
        "stats": stats,
        "total_suggestions": len(raw),
        "merged": len(merged),
        "errors": errors,
        "items": merged[:40],
        "secs": round(time.time() - started, 1),
    }
    out = snap / "questions-raw.json"
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[questions] sources_ok={sources_ok}/3 seeds={len(seeds)}(fixed {len(base_seeds)} + auto {len(auto_prev)}) "
          f"raw={len(raw)} merged={len(merged)} secs={doc['secs']} auto_added={fresh}")
    for s, name, _ in [(k, v[0], v[1]) for k, v in SOURCES.items()]:
        st = stats[s]
        print(f"  {name}: ok={st['ok']}/{len(seeds)} fail={st['fail']}")
    for i, it in enumerate(merged[:10], 1):
        print(f"  {i}. {it['text']} | {'/'.join(SOURCES[p][0] for p in it['platforms'])} | 种子 {len(it['seeds'])}")
    if errors:
        print("  errors sample:", "; ".join(errors[:3]))


if __name__ == "__main__":
    main()
