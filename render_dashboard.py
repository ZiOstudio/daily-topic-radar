# -*- coding: utf-8 -*-
"""[INPUT] 桌面 02-选题库/每日选题雷达/topics-YYYY-MM-DD.json（每日完整清单）与 health-latest.json（数据源自检）
[OUTPUT] 同目录 index.html（可双击/可本地服务；按天+过去7天热门两种视图 + 源自检条）+ YYYY-MM-DD.md + weekly-YYYY-MM-DD.json + workspace 副本 index.html
[POS] 每日选题雷达展示层：自动汇总近7天最热，不替用户挑题
[PROTOCOL] 变更时更新本头部，然后检查 AGENTS.md；不联网、不加载外部脚本
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import html
import json
import re
import urllib.parse
from pathlib import Path

from radar_config import CFG, read_version

BASE = Path(CFG["data_dir"])
MIRROR_DIR = (CFG.get("mirror_dir") or "").strip()
CAT = {"ai": "AI/科技", "questions": "小白在问", "xhs_questions": "小红书提问", "zhihu_questions": "知乎提问",
       "bili_comments": "B站评论", "xiaobai_watch": "小白在看", "benchmarks": "对标池", "zhihu": "知乎", "bilibili": "B站热门",
       "ai_video": "AI视频", "x": "X/推特", "x_zh": "X/推特", "x_en": "X/推特", "viral": "爆款选题"}
# 哪些板块的选题带“已采纳”按钮（小白在看/小白在问 + 可选对标池）
ADOPT_SECTIONS = {"questions", "xhs_questions", "zhihu_questions", "bili_comments", "xiaobai_watch", "benchmarks", "viral"}
# 按钮图标（内联 SVG，用 currentColor 跟着文字变色）
ICON_CHECK = ('<svg viewBox="0 0 16 16" aria-hidden="true">'
              '<circle cx="8" cy="8" r="6.25" fill="none" stroke="currentColor" stroke-width="1.4"/>'
              '<path d="M5.1 8.25l1.95 1.95 3.9-4.2" fill="none" stroke="currentColor" stroke-width="1.5" '
              'stroke-linecap="round" stroke-linejoin="round"/></svg>')
ICON_COPY = ('<svg viewBox="0 0 16 16" aria-hidden="true">'
             '<rect x="5.6" y="5.6" width="7.4" height="7.4" rx="2" fill="none" stroke="currentColor" stroke-width="1.3"/>'
             '<path d="M10.4 3.4H4.8A1.8 1.8 0 0 0 3 5.2v5.6" fill="none" stroke="currentColor" stroke-width="1.3" '
             'stroke-linecap="round"/></svg>')


def load_health():
    p = BASE / "health-latest.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def render_health_strip(h):
    if not h:
        return ('<div id="healthStrip" class="stat stat-health" onclick="toggleHealth()" title="点击展开/收起源自检明细">'
                '<div class="stat-label">数据源自检</div><div class="stat-value small">暂无记录</div>'
                '<div class="stat-sub">运行 source_health.py 后显示</div></div>')
    failed = h.get("failed") or []
    checks = h.get("checks") or []
    n = len(checks)
    t = (h.get("checked_at") or "")[5:16]
    cls = "warn" if failed else "ok"
    if failed:
        value = f'{len(failed)} 项失效'
        sub = f'检查于 {esc(t)} · 点看哪项失效'
    else:
        value = f'全部 {n} 项正常'
        sub = f'检查于 {esc(t)} · 点看明细'
    rows = "".join(
        f'<li class="{"ok" if c.get("ok") else "warn"}"><span class="hm {"ok" if c.get("ok") else "warn"}"></span>'
        f'{esc(c.get("name", ""))} — {esc(c.get("detail", ""))}</li>'
        for c in checks
    )
    return (f'<div id="healthStrip" class="stat stat-health {cls}" onclick="toggleHealth()" title="点击展开/收起源自检明细">'
            f'<div class="stat-label">数据源自检</div><div class="stat-value small">{esc(value)}</div>'
            f'<div class="stat-sub">{sub}</div><ul class="health-detail">{rows}</ul></div>')


def favicon_uri():
    assets = Path(__file__).resolve().parent / "assets"
    png = assets / "favicon.png"
    if png.exists():
        return "data:image/png;base64," + base64.b64encode(png.read_bytes()).decode()
    svg = assets / "icon.svg"
    if not svg.exists():
        return ""
    return "data:image/svg+xml," + urllib.parse.quote(svg.read_text(encoding="utf-8").strip(), safe="")


def esc(x):
    return html.escape(str(x or ""), quote=True)


def render_md(doc):
    lines = [f"# 每日选题雷达｜{doc.get('date','')}", ""]
    if doc.get("updated"):
        lines.append(f"> 更新：{doc['updated']}。{doc.get('note','')}")
        lines.append("")
    for sec in doc.get("sections", []):
        lines.append(f"## {sec.get('title','')}")
        if sec.get("note"):
            lines.append("")
            lines.append(f"_{sec['note']}_")
        lines.append("")
        for i, it in enumerate(sec.get("items", []), 1):
            title = it.get("title", "")
            link = it.get("link", "")
            lines.append(f"{i}. **{title}**" + (f" — [打开原链接]({link})" if link else ""))
            meta = []
            if it.get("heat"):
                meta.append(f"热度：{it['heat']}")
            if it.get("tag"):
                meta.append(f"标签：{it['tag']}")
            if meta:
                lines.append("   - " + "；".join(meta))
            if it.get("angle"):
                lines.append(f"   - 可写切口：{it['angle']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def norm(s):
    s = re.sub(r"\[(MOBILE:)?URL:[^\]]+\]", "", s or "")
    return re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]+", "", s).lower()


def bigrams(s):
    if len(s) < 2:
        return {s} if s else set()
    return {s[i:i + 2] for i in range(len(s) - 1)}


def sim(a, b):
    if not a or not b:
        return 0.0
    A, B = bigrams(a), bigrams(b)
    return 2 * len(A & B) / (len(A) + len(B))


def anchor_key(title):
    t = title.lower().replace(" ", "")
    if "deepseekharness" in t:
        return "deepseek_harness"
    if "维普" in t and ("生成率" in t or "ai" in t):
        return "weipu_detect"
    if ("哥德巴赫" in t or "终极l" in t or "千禧难题" in t or "bsd" in t) and ("ai" in t or "猜想" in t or "证" in t):
        return "ai_math"
    if "anthropic" in t and ("书" in t or "扫" in t or "二手书" in t or "焚书" in t):
        return "anthropic_books"
    if "anthropic" in t and "巴拿马" in t:
        return "anthropic_panama"
    if ("claude" in t or "anthropic" in t) and ("科研" in t or "删除" in t or "停用" in t or "偷" in t):
        return "claude_research"
    if "柯洁" in t and "ai" in t:
        return "kejie_ai"
    if "ai短剧" in t or "ai短片" in t or "中式志怪" in t or "ai动画" in t or ("ai" in t and "婚礼" in t):
        return "ai_video"
    if ("勒索" in t or "黑客" in t or "支付账户" in t or "银企" in t) and ("ai" in t or "攻击" in t or "入侵" in t or "被盗" in t):
        return "ai_hackers"
    if "存储芯片" in t:
        return "memory_chips"
    if "付鹏" in t or "ai投资进入下半场" in t:
        return "ai_invest"
    if "ai巨头" in t and ("现金流" in t or "9300" in t):
        return "ai_capex"
    if "token" in t and ("1200" in t or "调用量" in t):
        return "token_volume"
    if "马斯克" in t and ("2027" in t or "预判" in t or "明年" in t or "芯片" in t or "失控" in t):
        return "musk_ai"
    if "ai" in t and ("失控" in t and ("结婚" in t or "生女" in t)):
        return "ai_wild"
    if "ai" in t and ("工作效率" in t or "效率被" in t):
        return "ai_productivity"
    if "ai" in t and ("安全机构" in t or "年薪" in t):
        return "ai_security_jobs"
    if "ai" in t and ("思想事件" in t or "文化沉沦" in t):
        return "ai_year_review"
    if "ai" in t and ("行情" in t or "热词" in t or "科技热词" in t):
        return "ai_market_review"
    if "ai" in t and "高校" in t and ("勒索" in t or "攻击" in t):
        return "ai_hackers"
    return None


def heat_score(heat):
    h = heat or ""
    ranks = [int(x) for x in re.findall(r"#(\d+)", h)]
    if ranks:
        return sum(max(1, 56 - r) for r in ranks)
    if "X @" in h:  # X 互动量跟中文热榜不同源，不折算进排名分
        return 1
    m = re.search(r"赞\s*([\d.]+)\s*([万wW])?", h)
    if m:
        n = float(m.group(1)) * (10000 if m.group(2) else 1)
        return max(1, min(120, int(n)))
    return 1


def build_weekly(docs, latest_date):
    """把最近 7 天（含最新一天）所有天的 sections 聚成周榜。"""
    end = dt.date.fromisoformat(latest_date)
    start = end - dt.timedelta(days=6)
    in_range = [d for d in docs if start.isoformat() <= d.get("date", "") <= end.isoformat()]
    clusters = []
    for doc in sorted(in_range, key=lambda x: x.get("date", ""), reverse=True):
        day = doc["date"]
        for sec in doc.get("sections", []):
            cat = CAT.get(sec.get("id", ""), sec.get("id", "其他"))
            for it in sec.get("items", []):
                if it.get("placeholder"):
                    continue  # “今天没命中”的占位提示不进周榜
                title = it.get("title", "")
                if not title:
                    continue
                k = anchor_key(title)
                score = heat_score(it.get("heat", ""))
                cl = None
                if k:
                    cl = next((c for c in clusters if c["key"] == k), None)
                if cl is None:
                    nt = norm(title)
                    for c in clusters:
                        if c["key"] is None and k is None and sim(nt, c["norm"]) >= 0.52:
                            cl = c
                            break
                if cl is None:
                    cl = {"key": k, "norm": norm(title), "day_scores": {}, "cats": [], "items": []}
                    clusters.append(cl)
                prev = cl["day_scores"].get(day, 0)
                if score > prev:
                    cl["day_scores"][day] = score
                if cat not in cl["cats"]:
                    cl["cats"].append(cat)
                cl["items"].append({"day": day, "score": score, "title": title, "link": it.get("link", ""),
                                    "heat": it.get("heat", ""), "angle": it.get("angle", ""), "tag": it.get("tag", "")})
    out = []
    for cl in clusters:
        best = max(cl["items"], key=lambda x: x["score"])
        days = len(cl["day_scores"])
        total = sum(cl["day_scores"].values())
        angle = best.get("angle", "") or next((x["angle"] for x in cl["items"] if x.get("angle")), "")
        out.append({
            "title": best["title"], "link": best.get("link", ""),
            "heat": f"近7天上榜 {days} 天 · 累计热度 {total}",
            "tag": " / ".join(cl["cats"]),
            "cats": cl["cats"],
            "angle": angle,
            "days": days, "score": total,
        })
    out.sort(key=lambda x: (x["score"], x["days"]), reverse=True)
    return {
        "date": latest_date,
        "range_start": start.isoformat(),
        "range_end": end.isoformat(),
        "days_available": len({d.get("date") for d in in_range}),
        "dates": sorted({d.get("date") for d in in_range}),
        "items": out,
    }


def render_keyword_ref(doc):
    """页面顶部可展开的“关键词参考”：今日热词 + 行业词表（点词复制到剪贴板）。"""
    kr = (doc or {}).get("keyword_ref") or {}
    hot = kr.get("today_hot") or []
    inds = kr.get("industries") or []
    if not hot and not inds:
        return ""

    def chip(item):
        if isinstance(item, dict):
            word, frm = item.get("word") or "", item.get("from") or ""
        else:
            word, frm = str(item), ""
        word = str(word).strip()
        if not word:
            return ""
        tip = f"{frm} · 点击复制" if frm else "点击复制"
        return f'<button class="kw-chip" type="button" data-word="{esc(word)}" title="{esc(tip)}">{esc(word)}</button>'

    hot_html = "".join(chip(x) for x in hot[:24])
    groups = []
    for g in inds:
        chips = "".join(chip({"word": w}) for w in (g.get("words") or [])[:12])
        if not chips:
            continue
        groups.append(f'<div class="kw-group"><div class="kw-name">{esc(g.get("name", ""))}</div><div class="kw-chips">{chips}</div></div>')
    if not hot_html and not groups:
        return ""
    return (
        f'<details class="kwref"><summary>关键词参考 · 今日热词 {len(hot[:24])} 个 + {len(groups)} 个行业词表'
        f'<span class="kw-hint">点开看；点词复制</span></summary>'
        f'<div class="kwref-body">'
        + (f'<div class="kw-group kw-hot"><div class="kw-name">今日热词</div><div class="kw-chips">{hot_html}</div></div>' if hot_html else "")
        + f'<div class="kw-grid">{"".join(groups)}</div>'
        + '</div></details>'
    )


def render_html(docs, weekly):
    latest = docs[0]
    dates = [d["date"] for d in docs]
    # 统计条数时不计占位提示（某个源今天挂了时显示的 placeholder 不算一条选题）
    counts = {d["date"]: sum(1 for s in d.get("sections", []) for it in s.get("items", []) if not it.get("placeholder")) for d in docs}
    date_buttons = "".join(
        f'<button class="date-btn{" active" if i == 0 else ""}" data-date="{esc(d["date"])}">{esc(d["date"])} · {counts[d["date"]]} 条</button>'
        for i, d in enumerate(docs)
    )
    blocks = []
    for di, d in enumerate(docs):
        secs = []
        for sec in d.get("sections", []):
            sid = sec.get("id", "")
            items = []
            for i, it in enumerate(sec.get("items", []), 1):
                title = esc(it.get("title", ""))
                link = esc(it.get("link", ""))
                title_html = f'<a href="{link}" target="_blank" rel="noopener">{title}</a>' if link else title
                tags = []
                gold_cls = " gold" if sid == "viral" else ""
                if it.get("heat"):
                    tags.append(f'<span class="pill heat{gold_cls}">{esc(it["heat"])}</span>')
                if it.get("tag"):
                    tags.append(f'<span class="pill tag{gold_cls}">{esc(it["tag"])}</span>')
                if it.get("source"):
                    tags.append(f'<span class="pill tag{gold_cls}">来源：{esc(it["source"])}</span>')
                if it.get("outputs"):
                    out_txt = " / ".join(it["outputs"]) if isinstance(it.get("outputs"), list) else str(it["outputs"])
                    tags.append(f'<span class="pill tag{gold_cls}">可产出：{esc(out_txt)}</span>')
                if it.get("copy_type"):
                    tags.append(f'<span class="pill tag{gold_cls}">复制性：{esc(it["copy_type"])}</span>')
                if it.get("new"):
                    tags.append('<span class="pill new">新上榜</span>')
                if it.get("angle"):
                    # 爆款选题卡的 angle 本身已写“原视频：…可写切口：…”，不再加前缀，避免重复
                    angle_label = "" if sid == "viral" else "可写切口："
                    angle = f'<div class="angle">{angle_label}{esc(it["angle"])}</div>'
                else:
                    angle = ""
                adopt_html = ""
                if sid in ADOPT_SECTIONS and not it.get("placeholder"):
                    akey = hashlib.sha1((sid + "|" + (it.get("title") or "")).encode("utf-8")).hexdigest()[:16]
                    adopt_html = (
                        f'<button class="adopt-btn" type="button" data-key="{akey}" data-section="{esc(sid)}" '
                        f'data-title="{esc((it.get("title") or "")[:120])}" aria-pressed="false" '
                        f'title="点一下标记为已采纳；再点一次取消">{ICON_CHECK}<span>已采纳</span></button>'
                        f'<span class="adopt-time" data-key="{akey}"></span>'
                    )
                items.append(
                    f'<li class="item"><div class="num">{i}</div><div class="body">'
                    f'<div class="title-row"><div class="title">{title_html}</div>{adopt_html}'
                    f'<button class="copy-btn" type="button" title="复制标题和链接">{ICON_COPY}<span>复制</span></button></div>'
                    f'<div class="meta">{"".join(tags)}</div>{angle}</div></li>'
                )
            note = f'<p class="sec-note">{esc(sec["note"])}</p>' if sec.get("note") else ""
            if sid == "viral":
                secs.append(
                    f'<section class="block gold" data-section="viral">'
                    f'<h2><span class="gold-title">{esc(sec.get("title", ""))}</span><span class="gold-badge">★ 跨平台验证</span></h2>'
                    f'{note}<ol class="items">{"".join(items)}</ol></section>')
            else:
                secs.append(f'<section class="block" data-section="{esc(sec.get("id", ""))}"><h2>{esc(sec.get("title", ""))}</h2>{note}<ol class="items">{"".join(items)}</ol></section>')
        diff = d.get("diff") or {}
        diff_html = ""
        if diff:
            diff_html = (f'<div class="diff-note">较昨日（{esc(diff.get("prev_date", ""))}）：新上榜 <b>{int(diff.get("new", 0))}</b> 条'
                         f' · 掉榜 <b>{int(diff.get("dropped", 0))}</b> 条</div>')
            dropped = diff.get("dropped_items") or []
            if dropped:
                lis = "".join(
                    "<li>" + (f'<a href="{esc(x.get("link", ""))}" target="_blank" rel="noopener">{esc(x.get("title", ""))}</a>'
                             if x.get("link") else esc(x.get("title", ""))) + "</li>"
                    for x in dropped[:60]
                )
                diff_html += f'<details class="dropped"><summary>看昨天掉榜的 {len(dropped)} 条</summary><ol>{lis}</ol></details>'
        blocks.append(
            f'<div class="day" data-date="{esc(d["date"])}" style="display:{"block" if di == 0 else "none"}">'
            f'<div class="day-head"><h1>{esc(d["date"])} 选题清单</h1><div class="updated">{esc(d.get("updated", ""))}</div></div>'
            f'<p class="note">{esc(d.get("note", ""))}</p>{diff_html}{"".join(secs)}</div>'
        )
    # 周榜
    cats = []
    for it in weekly["items"]:
        for c in it.get("cats", []):
            if c not in cats:
                cats.append(c)
    # 周榜分类顺序与每日板块顺序一致：小白在看/在问 → 知乎 → AI 科技 + AI视频 → B站 → X
    cat_pref = ["爆款选题", "小白在看", "对标池", "小白在问", "X/推特", "小红书提问", "知乎提问", "知乎", "AI/科技", "AI视频", "B站热门", "B站评论"]
    cats.sort(key=lambda c: cat_pref.index(c) if c in cat_pref else len(cat_pref))
    # 不再放“全部”总开关：默认选中第一个分类，想看哪个自己点
    chips = "".join(
        f'<button class="chip{" active" if i == 0 else ""}" data-cat="{esc(c)}">{esc(c)}</button>'
        for i, c in enumerate(cats)
    )
    witems = []
    for i, it in enumerate(weekly["items"], 1):
        title = esc(it["title"])
        link = esc(it.get("link", ""))
        title_html = f'<a href="{link}" target="_blank" rel="noopener">{title}</a>' if link else title
        cats_attr = "|".join(it.get("cats", []))
        tagp = "".join(f'<span class="pill tag">{esc(c)}</span>' for c in it.get("cats", []))
        angle = f'<div class="angle">可写切口：{esc(it.get("angle", ""))}</div>' if it.get("angle") else ""
        witems.append(
            f'<li class="item weekly-item" data-cats="{esc(cats_attr)}"><div class="num">{i}</div><div class="body">'
            f'<div class="title-row"><div class="title">{title_html}</div><button class="copy-btn" type="button" title="复制标题和链接">{ICON_COPY}<span>复制</span></button></div><div class="meta"><span class="pill heat">{esc(it["heat"])}</span>{tagp}</div>{angle}</div></li>'
        )
    day_word = "近7天已累计 {} 天（{} ～ {}，已采到：{}）".format(
        weekly["days_available"], weekly["range_start"], weekly["range_end"], "、".join(weekly["dates"]) or "无"
    )
    wnote = f"{day_word}。每天自动累积；不足 7 天时只是阶段性榜单，满 7 天后才是完整过去一周。"
    if not witems:
        witems.append('<li class="item"><div class="body">还没有可汇总的每日清单。</div></li>')
    # 顶部概览卡
    total_daily = counts[latest["date"]]
    ai_count = len((latest.get("sections") or [{}])[0].get("items", []))
    sec_labels = {"viral": "★ 爆款选题", "ai": "AI / 科技热题", "questions": "小白在问", "xhs_questions": "小红书提问", "zhihu_questions": "知乎提问",
                  "bili_comments": "B站评论提问", "xiaobai_watch": "小白在看", "benchmarks": "对标池", "zhihu": "知乎 Top10", "bilibili": "B站热门",
                  "ai_video": "B站热搜词", "x": "X / 推特", "x_zh": "X · 中文", "x_en": "X · 英文"}
    sec_short = {"viral": "爆款选题", "ai": "AI科技", "questions": "小白在问", "xhs_questions": "小红书提问", "zhihu_questions": "知乎提问",
                 "bili_comments": "B站评论", "xiaobai_watch": "小白在看", "benchmarks": "对标池", "zhihu": "知乎", "bilibili": "B站热门",
                 "ai_video": "B站热搜", "x": "X推特", "x_zh": "X中文", "x_en": "X英文"}
    latest_secs = [s for s in latest.get("sections", []) if s.get("id")]
    plat_sub = " · ".join(sec_short.get(s.get("id"), s.get("title", "")) for s in latest_secs)
    stat_cards = (
        f'<div class="stat"><div class="stat-label">今日清单</div><div class="stat-value">{total_daily}<span>条</span></div><div class="stat-sub">全部列出，不替你选</div></div>'
        f'<div class="stat"><div class="stat-label">AI / 科技热题</div><div class="stat-value">{ai_count}<span>条</span></div><div class="stat-sub">按跨平台热度自动排序</div></div>'
        f'<div class="stat"><div class="stat-label">平台板块</div><div class="stat-value">{len(latest_secs)}<span>个</span></div><div class="stat-sub">{esc(plat_sub)}</div></div>'
        f'<div class="stat"><div class="stat-label">最近更新</div><div class="stat-value small">{esc((latest.get("updated") or "")[:16])}</div><div class="stat-sub">每天 08:30 自动刷新</div></div>'
    )
    # 不再放“全部板块”总开关：默认选中第一个板块，想看哪个自己点
    daily_pairs = []
    seen_secs = set()
    for d in docs:
        for sec in d.get("sections", []):
            sid = sec.get("id", "")
            if not sid or sid in seen_secs:
                continue
            seen_secs.add(sid)
            daily_pairs.append((sid, sec_labels.get(sid, sec.get("title", sid))))
    daily_chips = "".join(
        f'<button class="chip dchip{" active" if i == 0 else ""}" data-sec="{esc(sid)}">{esc(label)}</button>'
        for i, (sid, label) in enumerate(daily_pairs)
    )
    # 周榜 Top8 条形图（按当前周榜分数）
    top8 = weekly["items"][:8]
    max_score = max([x.get("score", 0) for x in top8] or [1]) or 1
    bars = []
    for i, it in enumerate(top8, 1):
        w = max(6, round(100 * it.get("score", 0) / max_score))
        link = esc(it.get("link", ""))
        title = esc(it["title"])
        t_html = f'<a href="{link}" target="_blank" rel="noopener">{title}</a>' if link else title
        bars.append(
            f'<div class="bar-row"><div class="bar-rank">{i}</div><div class="bar-main">'
            f'<div class="bar-title">{t_html}</div><div class="bar-track"><div class="bar-fill" style="width:{w}%"></div></div></div>'
            f'<div class="bar-val">{it.get("days", 0)} 天<br><span>{it.get("score", 0)}</span></div></div>'
        )
    weekly_chart = "".join(bars) if bars else '<div class="note">还没有周榜数据。</div>'

    template = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>每日选题雷达</title>
<style>
:root{--ink:#0b0b0d;--muted:#5c5c61;--line:rgba(0,0,0,.10);--bg:#f3f4f6;--card:#ffffff;--accent:#0b0b0d;--warm:#1d1d1f;--warmbg:#ececee;--tagbg:#f0f0f2;--tagink:#3a3a3c;--ok:#1d1d1f;--okbg:#f0f0f2}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif;line-height:1.65}
.wrap{max-width:1120px;margin:0 auto;padding:26px 18px 60px}
header{display:flex;flex-wrap:wrap;gap:12px;align-items:flex-end;justify-content:space-between;margin-bottom:10px}
header h1{margin:0;font-size:28px;letter-spacing:.02em}header .sub{color:var(--muted);font-size:14px;margin-top:2px}
.status{font-size:12px;color:var(--ok);background:var(--okbg);border-radius:999px;padding:4px 10px;display:inline-block}.status.off{color:var(--warm);background:var(--warmbg)}
.modebar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:10px 0 14px}
.mode-btn{border:1px solid var(--line);background:#fff;border-radius:10px;padding:9px 18px;font-size:15px;font-weight:600;cursor:pointer;color:var(--ink)}
.mode-btn.active{background:var(--ink);color:#fff;border-color:var(--ink)}
.mode-hint{color:var(--muted);font-size:12px;margin-left:4px}
.dates{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0 18px}
.date-btn{border:1px solid var(--line);background:#fff;color:var(--ink);border-radius:999px;padding:5px 14px;cursor:pointer;font-size:13px}
.date-btn.active{background:var(--ink);color:#fff;border-color:var(--ink)}
.rule{background:#fff;border:1px solid var(--line);border-left:4px solid var(--accent);border-radius:10px;padding:11px 15px;color:var(--muted);font-size:14px;margin-bottom:18px}
.day{display:none}.day-head{display:flex;flex-wrap:wrap;gap:8px;align-items:baseline;justify-content:space-between;margin-bottom:4px}
.day-head h1{font-size:22px;margin:0}.updated{color:var(--muted);font-size:13px}.note{color:var(--muted);font-size:14px;margin:0 0 16px}
.block{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 20px;margin:18px 0;box-shadow:0 1px 2px rgba(16,24,40,.03)}
.block h2{font-size:19px;margin:0 0 6px}.sec-note{color:var(--muted);font-size:13px;margin:0 0 8px}
ol.items{list-style:none;margin:0;padding:0}.item{display:flex;gap:12px;padding:12px 0;border-top:1px solid var(--line)}.item:first-child{border-top:0}
.num{flex:0 0 28px;height:28px;border-radius:8px;background:#f0f3f8;color:var(--muted);display:flex;align-items:center;justify-content:center;font-size:13px;font-weight:600;margin-top:2px}
.body{min-width:0;flex:1}.title{font-size:16px;font-weight:600}.title a{color:var(--ink);text-decoration:none}.title a:hover{color:var(--accent);text-decoration:underline}
.meta{display:flex;flex-wrap:wrap;gap:6px;margin-top:5px}.pill{display:inline-block;font-size:12px;border-radius:999px;padding:1px 9px}
.pill.heat{background:var(--warmbg);color:var(--warm)}.pill.tag{background:var(--tagbg);color:var(--tagink)}
.angle{color:var(--muted);font-size:14px;margin-top:4px}
.weekly-wrap{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 20px;margin:18px 0}
.filters{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 4px}.chip{border:1px solid var(--line);background:#fff;border-radius:999px;padding:4px 12px;font-size:13px;cursor:pointer;color:var(--muted)}
.chip.active{background:var(--accent);border-color:var(--accent);color:#fff}
footer{color:var(--muted);font-size:13px;margin-top:24px;border-top:1px solid var(--line);padding-top:14px}
@media(max-width:600px){.wrap{padding:18px 12px 40px}.block,.weekly-wrap{padding:14px 12px}.title{font-size:15px}.mode-btn{padding:8px 12px;font-size:14px}}
</style></head><body><div class="wrap">
<header><div><h1>每日选题雷达</h1><div class="sub">每天的热门选题都列在这里，自己从里面挑；点标题看原链接。周榜自动累计过去 7 天。</div></div>
<div><span id="refreshStatus" class="status">自动刷新：检查中…</span></div></header>
<div class="modebar">
  <button class="mode-btn" data-mode="daily" id="modeDaily">今天 / 某日选题</button>
  <button class="mode-btn" data-mode="weekly" id="modeWeekly">近 7 天热门</button>
  <span class="mode-hint">周一、周日默认打开“近7天热门”，随时可切换；页面每 30 秒检查更新。</span>
</div>
<div id="dailyView">
  <div class="dates">__DATE_BUTTONS__</div>
  __DAILY_BLOCKS__
</div>
<div id="weeklyView" style="display:none">
  <div class="day-head"><h1>过去 7 天最热选题</h1><div class="updated">__WEEKLY_RANGE__</div></div>
  <p class="note">__WEEKLY_NOTE__</p>
  <div class="filters">__CHIPS__</div>
  <div class="weekly-wrap"><ol class="items" id="weeklyList">__WEEKLY_ITEMS__</ol></div>
</div>
<footer>热榜标题只是线索，不是已核实事实；写之前先点原链接核实。筛选“近7天热门”是把最近 7 天每天清单里的事件按累计热度聚合，未满 7 天会显示已累计天数。</footer>
</div>
<script>
const BUILD_VERSION = "__BUILD_VERSION__";
const LATEST_DATE = "__LATEST_DATE__";
function activateMode(mode, save){
  const daily = document.getElementById('dailyView');
  const weekly = document.getElementById('weeklyView');
  document.querySelectorAll('.mode-btn').forEach(function(b){ b.classList.toggle('active', b.getAttribute('data-mode') === mode); });
  if (!daily || !weekly) return;
  daily.style.display = (mode === 'weekly') ? 'none' : 'block';
  weekly.style.display = (mode === 'weekly') ? 'block' : 'none';
  if (save) { try { localStorage.setItem('radarMode', mode); } catch(e) {} }
}
document.querySelectorAll('.mode-btn').forEach(function(btn){ btn.addEventListener('click', function(){ activateMode(btn.getAttribute('data-mode'), true); }); });
function activateDate(d, save){
  document.querySelectorAll('.date-btn').forEach(function(b){ b.classList.toggle('active', b.getAttribute('data-date') === d); });
  document.querySelectorAll('.day').forEach(function(el){ el.style.display = (el.getAttribute('data-date') === d) ? 'block' : 'none'; });
  if (save) { try { localStorage.setItem('radarDate', d); } catch(e) {} }
}
document.querySelectorAll('.date-btn').forEach(function(btn){ btn.addEventListener('click', function(){ activateDate(btn.getAttribute('data-date'), true); }); });
document.querySelectorAll('.chip').forEach(function(btn){ btn.addEventListener('click', function(){
  const cat = btn.getAttribute('data-cat');
  document.querySelectorAll('.chip').forEach(function(b){ b.classList.toggle('active', b === btn); });
  document.querySelectorAll('.weekly-item').forEach(function(el){
    const cats = (el.getAttribute('data-cats') || '').split('|');
    el.style.display = (cat === 'all' || cats.indexOf(cat) >= 0) ? '' : 'none';
  });
}); });
(function init(){
  let storedMode = null, storedDate = null;
  try { storedMode = localStorage.getItem('radarMode'); storedDate = localStorage.getItem('radarDate'); } catch(e) {}
  const day = new Date().getDay();
  const defaultMode = (day === 0 || day === 1) ? 'weekly' : 'daily';
  activateMode(storedMode || defaultMode, false);
  const hasStored = Array.from(document.querySelectorAll('.date-btn')).some(function(b){ return b.getAttribute('data-date') === storedDate; });
  activateDate(hasStored ? storedDate : LATEST_DATE, false);
})();
async function checkUpdate(){
  const el = document.getElementById('refreshStatus');
  if (!el) return;
  try {
    const res = await fetch('/api/version', { cache: 'no-store' });
    if (!res.ok) throw new Error('http');
    const data = await res.json();
    if (String(data.version) !== String(BUILD_VERSION)) {
      el.textContent = '发现新数据，正在刷新…';
      el.classList.remove('off');
      location.reload();
      return;
    }
    el.textContent = '自动刷新正常：每30秒检查；每天08:30后自动更新';
    el.classList.remove('off');
  } catch (e) {
    el.textContent = '离线打开：要每天自动刷新，请双击桌面“启动每日选题雷达.cmd”';
    el.classList.add('off');
  }
}
setInterval(checkUpdate, 30000);
document.addEventListener('visibilitychange', function(){ if (!document.hidden) checkUpdate(); });
checkUpdate();
</script></body></html>"""
    # 页面版式独立放在 dashboard_template.html，改样式不用动生成逻辑
    template = (Path(__file__).resolve().parent / "dashboard_template.html").read_text(encoding="utf-8")
    html_out = (template
                .replace("__DATE_BUTTONS__", date_buttons)
                .replace("__DAILY_BLOCKS__", "".join(blocks))
                .replace("__WEEKLY_RANGE__", f"{weekly['range_start']} ～ {weekly['range_end']}")
                .replace("__WEEKLY_NOTE__", esc(wnote))
                .replace("__CHIPS__", chips)
                .replace("__WEEKLY_ITEMS__", "".join(witems))
                .replace("__STAT_CARDS__", stat_cards)
                .replace("__HEALTH_STRIP__", render_health_strip(load_health()))
                .replace("__DAILY_CHIPS__", daily_chips)
                .replace("__WEEKLY_CHART__", weekly_chart)
                .replace("__KEYWORD_REF__", render_keyword_ref(latest))
                .replace("__FAVICON__", favicon_uri())
                .replace("__BUILD_VERSION__", str(build_version(docs)))
                .replace("__APP_VERSION__", esc(read_version()))
                .replace("__LATEST_DATE__", esc(latest["date"])))
    return html_out


def build_version(docs):
    # 与 radar_server.py 的 /api/version 对齐：所有 topics-*.json 的最大 mtime_ns
    try:
        return str(max(p.stat().st_mtime_ns for p in BASE.glob("topics-*.json")))
    except ValueError:
        return "0"


def main():
    docs = []
    for p in sorted(BASE.glob("topics-*.json")):
        try:
            docs.append(json.loads(p.read_text(encoding="utf-8")))
        except Exception as e:
            print("SKIP", p.name, e)
    if not docs:
        raise SystemExit("没有 topics-*.json")
    docs.sort(key=lambda d: d.get("date", ""), reverse=True)
    for d in docs:
        (BASE / (d["date"] + ".md")).write_text(render_md(d), encoding="utf-8")
    weekly = build_weekly(docs, docs[0]["date"])
    (BASE / ("weekly-" + docs[0]["date"] + ".json")).write_text(json.dumps(weekly, ensure_ascii=False, indent=2), encoding="utf-8")
    out = render_html(docs, weekly)
    (BASE / "index.html").write_text(out, encoding="utf-8")
    if MIRROR_DIR:
        mp = Path(MIRROR_DIR) / "index.html"
        mp.parent.mkdir(parents=True, exist_ok=True)
        mp.write_text(out, encoding="utf-8")
    print("RENDERED", len(docs), "days; latest", docs[0].get("date"), "; weekly clusters", len(weekly["items"]),
          "; available days", weekly["days_available"], "; bytes", len(out.encode("utf-8")))


if __name__ == "__main__":
    main()
