# -*- coding: utf-8 -*-
"""[INPUT] 配置（radar_config.py）+ 原始快照/<日期>/ 的 trendradar-*.txt、intel-radar.json、x-raw.json、channels-raw.json
[OUTPUT] 数据目录 topics-<日期>.json —— 每日选题清单（AI/科技热题 + 小白在问 + 知乎 Top10 + B站热门AI视频 + B站 AI热词 + X/推特热帖；已去掉今日头条与抖音板块）
[POS] 每日选题自动整理器：代替人工从原始热榜里一条条抄；主 Bot 可直接用它，再视情况补切口
[PROTOCOL] 变更时更新本头部，然后检查 AGENTS.md；只读原始快照，不改原始数据
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from radar_config import CFG  # noqa: E402
from render_dashboard import anchor_key, heat_score, norm, sim  # noqa: E402

BASE = Path(CFG["data_dir"])
TREND_FALLBACK = Path(CFG["trendradar_dir"]) / "output" / "txt"

AI_RE = re.compile(
    r"AI|人工智能|大模型|模型|Agent|智能体|DeepSeek|Claude|OpenAI|Anthropic|GPT|Sora|Seedance|可灵|即梦|"
    r"算力|芯片|Token|token|机器人|短剧|视频生成|生成式|Grok|Gemini|维普|勒索病毒|生成率", re.I)

CAT = {"ai": "AI/科技", "questions": "小白在问", "xhs_questions": "小红书提问", "zhihu_questions": "知乎提问",
       "bili_comments": "B站评论", "xiaobai_watch": "小白在看", "benchmarks": "对标池", "zhihu": "知乎", "bilibili": "B站热门",
       "ai_video": "AI视频", "x": "X/推特", "x_zh": "X/推特", "x_en": "X/推特"}


def fmt_count(n):
    n = int(n or 0)
    if n >= 100000000:
        return f"{n / 100000000:.1f}亿"
    if n >= 10000:
        return f"{n / 10000:.1f}万"
    return str(n)


def num_value(s):
    """把“赞”里的 1.2万 / 5461 / 赞 等字符串转成整数。"""
    m = re.match(r"^\s*([\d.]+)\s*([万wWkK千]?)", str(s or ""))
    if not m:
        return 0
    n = float(m.group(1))
    u = m.group(2).lower()
    if u in ("万", "w"):
        n *= 10000
    elif u in ("千", "k"):
        n *= 1000
    return int(n)


def median_value(vals):
    vs = sorted(v for v in vals if v is not None)
    if not vs:
        return 0
    n = len(vs)
    return vs[n // 2] if n % 2 else (vs[n // 2 - 1] + vs[n // 2]) / 2


def boom_text(vals):
    """爆款倍数 = 最高 ÷ 中位数（借鉴懒大王实验室的“爆款倍数”口径）。"""
    if not vals:
        return ""
    mx = max(vals)
    med = median_value(vals)
    if med <= 0:
        return f"最高 {fmt_count(mx)}"
    return f"最高 {fmt_count(mx)} / 中位 {fmt_count(med)}（{mx / med:.1f}×）"


# 规则版“拆爆款”：只看标题特征（不调模型、不花钱）；有命中就给“可写切口”提示
TITLE_RULES = [
    ("数字清单", r"(?:\d+|[一二三四五六七八九十]+)\s*(?:个|款|招|步|种|天|分钟|页|张|条|套|大|年|周|小时)"),
    ("疑问钩子", r"[?？]|怎么|为什么|如何|哪个|哪些|到底|凭什么|是什么"),
    ("对比反差", r"VS|vs|对比|还是|不如|竟然|居然|反而|别再|这才是|原来"),
    ("避坑警告", r"别|不要|避坑|小心|翻车|坑|错了|劝退|割|停止|千万别"),
    ("教程保姆级", r"教程|保姆级|手把手|从0|零基础|入门|完整版|全流程|攻略|吃透"),
    ("结果承诺", r"搞定|学会|提高|翻倍|拿捏|玩转|一键|直接|轻松|效率|快速"),
    ("身份代入", r"小白|新手|普通人|打工人|学生|宝妈|程序员|文科生|零基础|上班族"),
    ("好奇悬念", r"原来|居然|终于|真相|秘密|隐藏|亲测|实测|我如何|被.*了|选错"),
    ("资源合集", r"合集|盘点|清单|大全|必备|收藏|推荐|工具|热榜|十大|好用"),
]
HOOK_TEXT = {
    "数字清单": "数字清单式（先给数量，降低阅读门槛）",
    "疑问钩子": "痛点提问式（先把问题抛出来）",
    "对比反差": "对比/反差式（先制造冲突）",
    "避坑警告": "避坑警告式（先给损失感）",
    "教程保姆级": "教程承诺式（强调零基础也能学会）",
    "结果承诺": "结果承诺式（先给结果/效率）",
    "身份代入": "身份代入式（先喊对人群）",
    "好奇悬念": "悬念/实测式（让人想点开看）",
    "资源合集": "资源合集式（收藏向）",
}


def title_features(title):
    return [name for name, pat in TITLE_RULES if re.search(pat, title or "")]


def breakdown_text(title):
    feats = title_features(title)
    if not feats:
        return ""
    hooks = [HOOK_TEXT[f] for f in feats if f in HOOK_TEXT][:2]
    return f"标题特征：{' / '.join(feats[:3])}；钩子：{'；'.join(hooks)}。套用：换成你的实测场景，把数字/结果放标题前半句。"


def load_keyword_industries():
    """行业词表：数据目录 keyword-reference.json 优先，否则用脚本目录自带的；可自己改。"""
    for p in (BASE / "keyword-reference.json", Path(__file__).resolve().parent / "keyword-reference.json"):
        if p.exists():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                inds = d.get("industries") if isinstance(d, dict) else d
                out = []
                for g in inds or []:
                    if not isinstance(g, dict):
                        continue
                    name = str(g.get("name") or "").strip()
                    words = [str(w).strip() for w in (g.get("words") or []) if str(w).strip()]
                    if name and words:
                        out.append({"name": name, "words": words})
                if out:
                    return out
            except Exception as e:
                print("keyword-reference 读取失败:", e)
    return []
ANGLES = {
    "anthropic_books": "AI 公司为什么抢旧书？数据授权、版权与“销毁”到底怎么回事？写前先核 850/851 吨等数字和原始报道。",
    "anthropic_panama": "Anthropic 最新动作是什么、对中国 AI 公司有什么影响；先看原文，别只看标题。",
    "ai_math": "AI 攻克数学难题：专业门槛高，先找原始论文/专家解读；没有一手材料别硬写。",
    "ai_hackers": "AI 黑客/勒索攻击连上多榜：学生、小老板能做的几件事；写前核官方通报。",
    "weipu_detect": "AI 生成率检测忽高忽低：被误判怎么自证、怎么保留写作过程证据；不教人逃避检测。",
    "claude_research": "从删科研数据/停用争议：普通人用 AI Agent 的三条底线——备份、只读、删改前确认；注意核实各方说法。",
    "deepseek_harness": "我们自己每天在用的工具，最方便实测：新版改了什么、值不值得升；先看官方更新日志和实际界面。",
    "musk_ai": "马斯克 2027 预判/买芯片合集：哪些是事实、哪些是观点？做“别被预言带跑”的理性稿。",
    "memory_chips": "存储芯片涨价 300% 跟换电脑/手机有啥关系？适合 AI 省流局，但要读研报。",
    "ai_capex": "AI 巨头现金流/投资回报：高门槛财经题，读原文再写，不想碰可跳过。",
    "ai_invest": "AI 投资下半场：宏观财经题，非我们主线，可当背景不单独写。",
    "ai_video": "AI 视频/短剧赛道：爆款套路 + 平台红线 + 普通人能用的工具；先看原视频和规则。",
    "kejie_ai": "柯洁谈 AI 焦虑：观点/人文向，适合公众号评论，不是工具教程。",
    "ai_year_review": "年度 AI 思想盘点：观点/年度总结，需读原文。",
    "ai_market_review": "AI 行情/科技热词：适合年终盘点、AI 拆词局。",
    "ai_productivity": "“AI 工作效率被严重低估”：可接职场提效，但要落到你的真实用法，不喊口号。",
    "ai_security_jobs": "AI 安全岗位年薪近 460 万：AI 安全人才/就业方向，适合职场读者。",
    "ai_wild": "“美国 AI 失控结婚生女”：先核到底是什么产品/新闻；可能是猎奇标题，别急着跟。",
    "token_volume": "日均 Token 调用量 1200 万亿：数字意味着什么、口径怎么理解；适合数据解读。",
    "ai_ethics": "AI 安全与伦理话题：结合真实案例，不做恐怖化渲染。",
    "ai_chip_policy": "芯片法案/AI 算力政策：偏宏观国际，除非有明确切口，否则不必写。",
}
TAGS = {
    "anthropic_books": "AI巨头/数据", "anthropic_panama": "AI行业", "ai_math": "AI+科学", "ai_hackers": "AI安全",
    "weipu_detect": "学生/写作", "claude_research": "AI工具/安全", "deepseek_harness": "AI工具/我们能用",
    "musk_ai": "AI趋势", "memory_chips": "AI省流/算账", "ai_capex": "AI商业", "ai_invest": "AI商业",
    "ai_video": "AI视频", "kejie_ai": "观点/人文", "ai_year_review": "年度盘点", "ai_market_review": "年度盘点",
    "ai_productivity": "AI职场", "ai_security_jobs": "AI职场", "ai_wild": "AI猎奇/待核实",
    "token_volume": "AI数据", "ai_ethics": "AI伦理", "ai_chip_policy": "AI政策/芯片",
}


def daily_anchor(title):
    """按天清单的细粒度归并：只合并同一件事，不把“AI短剧/中式志怪/AI办婚礼”揉成一条。"""
    t = title.lower().replace(" ", "")
    if "deepseekharness" in t:
        return "deepseek_harness"
    if "维普" in t and ("生成率" in t or "ai" in t):
        return "weipu_detect"
    if "哥德巴赫" in t and "ai" in t:
        return "ai_math_goldbach"
    if "终极l" in t or "终极 l" in t:
        return "ai_math_L"
    if "bsd" in t and "猜想" in t:
        return "ai_math_bsd"
    if "千禧难题" in t:
        return "ai_math_millennium"
    if "同一猜想" in t and ("5分钟" in t or "10小时" in t):
        return "ai_math_proof"
    if ("书" in t or "二手书" in t or "焚书" in t) and ("anthropic" in t or "ai公司" in t or "ai巨头" in t or "训ai" in t or "焚书" in t):
        return "anthropic_books"
    if "anthropic" in t and "巴拿马" in t:
        return "anthropic_panama"
    if ("抵制" in t or "环球时报" in t) and "anthropic" in t:
        return "anthropic_boycott"
    if ("claude" in t or "anthropic" in t) and ("科研" in t or "删除" in t or "停用" in t or "偷" in t or "首尔大学" in t):
        return "claude_research"
    if "柯洁" in t and "ai" in t:
        return "kejie_ai"
    if "十大ai短剧" in t or "ai短剧" in t:
        return "ai_short_drama"
    if "中式志怪" in t:
        return "ai_zhiguai"
    if "ai" in t and "婚礼" in t:
        return "ai_wedding"
    if "古埃及" in t and ("ai" in t or "动画" in t):
        return "ai_egypt"
    if "勒索" in t and ("ai" in t or "病毒" in t):
        return "ai_ransomware"
    if ("支付账户" in t or "第三方支付" in t or "银企" in t or "金融系统" in t) and ("ai" in t or "黑客" in t):
        return "ai_pay_hack"
    if "ai黑客" in t or ("黑客" in t and "ai" in t and "海关" in t):
        return "ai_hack_customs"
    if "存储芯片" in t:
        return "memory_chips"
    if "付鹏" in t or "ai投资进入下半场" in t:
        return "ai_invest"
    if "ai巨头" in t and ("现金流" in t or "9300" in t):
        return "ai_capex"
    if "token" in t and ("1200" in t or "调用量" in t):
        return "token_volume"
    if "马斯克" in t and ("2027" in t or "预判" in t):
        return "musk_2027"
    if "马斯克" in t and ("2500" in t or "芯片" in t):
        return "musk_chips"
    if "马斯克" in t and "失控" in t:
        return "musk_warn"
    if "ai" in t and "失控" in t and ("结婚" in t or "生女" in t):
        return "ai_wild"
    if "ai" in t and ("工作效率" in t or "效率被" in t):
        return "ai_productivity"
    if "ai" in t and ("安全机构" in t or "年薪" in t):
        return "ai_security_jobs"
    if "ai" in t and ("思想事件" in t or "文化沉沦" in t):
        return "ai_year_review"
    if "ai" in t and ("行情" in t or "热词" in t or "科技热词" in t):
        return "ai_market_review"
    if "芯片法案" in t:
        return "ai_chip_policy"
    if "anthropic" in t and ("禁止ai杀害" in t or "ai伦理" in t):
        return "ai_ethics"
    if "抵制anthropic" in t or ("更多公司" in t and "anthropic" in t):
        return "anthropic_boycott"
    return None


# 细粒度 key → 现有的角度/标签 key
SEMANTIC = {
    "ai_math_goldbach": "ai_math", "ai_math_L": "ai_math", "ai_math_bsd": "ai_math",
    "ai_math_millennium": "ai_math", "ai_math_proof": "ai_math",
    "ai_short_drama": "ai_video", "ai_zhiguai": "ai_video", "ai_wedding": "ai_video", "ai_egypt": "ai_video",
    "ai_ransomware": "ai_hackers", "ai_pay_hack": "ai_hackers", "ai_hack_customs": "ai_hackers",
    "musk_2027": "musk_ai", "musk_chips": "musk_ai", "musk_warn": "musk_ai",
    "anthropic_boycott": "anthropic_books", "ai_chip_policy": "ai_chip_policy",
}


def parse_txt(path):
    secs = {}
    cur = None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([\w\-]+)\s+\|\s+(.+)$", line.strip())
        if m and "http" not in line:
            cur = m.group(2)
            secs[cur] = []
            continue
        m2 = re.match(r"^(\d+)\.\s+(.+?)\s+\[(?:MOBILE:)?URL:(https?://[^\]]+)\]", line.strip())
        if cur and m2:
            title = html.unescape(m2.group(2)).strip()
            url = html.unescape(m2.group(3)).split("]")[0].strip()
            secs[cur].append({"rank": int(m2.group(1)), "title": title, "url": url})
    return secs


def latest_txt(day):
    cand = []
    snap = BASE / "原始快照" / day
    if snap.exists():
        cand += list(snap.glob("trendradar-*.txt"))
    fb = TREND_FALLBACK / day
    if fb.exists():
        cand += list(fb.glob("*.txt"))
    if not cand:
        return None
    return max(cand, key=lambda p: p.stat().st_mtime)


def latest_intel(day):
    snap = BASE / "原始快照" / day / "intel-radar.json"
    if snap.exists():
        return snap
    alt = Path(CFG["intel_radar_dir"]) / "data" / "site" / "data" / f"{day}.json"
    return alt if alt.exists() else None


DATE_FILE_RE = re.compile(r"^topics-(\d{4}-\d{2}-\d{2})\.json$")


def _diff_key(sid, title):
    t = re.sub(r"[\s，,。.!！?？·\-—:：;；、]+", "", str(title or "").lower())
    return (sid or "", t)


def prev_topics_doc(day):
    """找 day 之前最近的一份 topics-*.json（没有就返回 (None, None)）。"""
    dates = []
    for p in BASE.glob("topics-*.json"):
        m = DATE_FILE_RE.match(p.name)
        if m and m.group(1) < day:
            dates.append(m.group(1))
    for d in sorted(dates, reverse=True):
        try:
            return d, json.loads((BASE / f"topics-{d}.json").read_text(encoding="utf-8"))
        except Exception:
            continue
    return None, None


def apply_daily_diff(day, sections):
    """每日新旧对比：今天有、昨天没有的标 new=True；昨天有、今天没有的收进 dropped_items。"""
    pdate, prev = prev_topics_doc(day)
    if not prev:
        return None
    prev_items, prev_keys = [], set()
    for sec in prev.get("sections") or []:
        sid = sec.get("id") or ""
        for it in sec.get("items") or []:
            if it.get("placeholder"):
                continue
            k = _diff_key(sid, it.get("title"))
            if k in prev_keys:
                continue
            prev_keys.add(k)
            prev_items.append((sid, it))
    today_keys = set()
    new_n = 0
    for sec in sections:
        sid = sec.get("id") or ""
        for it in sec.get("items") or []:
            if it.get("placeholder"):
                continue
            k = _diff_key(sid, it.get("title"))
            today_keys.add(k)
            if k not in prev_keys:
                it["new"] = True
                new_n += 1
    dropped = []
    for sid, it in prev_items:
        if _diff_key(sid, it.get("title")) not in today_keys:
            dropped.append({"title": it.get("title", ""), "link": it.get("link", ""), "section": sid})
    return {"prev_date": prev.get("date") or pdate or "", "new": new_n, "dropped": len(dropped),
            "dropped_items": dropped[:80]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    day = args.date
    txt = latest_txt(day)
    if not txt:
        raise SystemExit(f"找不到 {day} 的 TrendRadar TXT，先跑 run_daily_radar.py")
    secs = parse_txt(txt)
    intel_path = latest_intel(day)
    intel = json.loads(intel_path.read_text(encoding="utf-8")) if intel_path else {}
    hotwords = intel.get("sections", {}).get("hotwords", []) if intel else []
    x_path = BASE / "原始快照" / day / "x-raw.json"
    x_raw = {}
    if x_path.exists():
        try:
            x_raw = json.loads(x_path.read_text(encoding="utf-8"))
        except Exception as e:
            print("X raw 读取失败:", e)
    ch_path = BASE / "原始快照" / day / "channels-raw.json"
    ch_raw = {}
    if ch_path.exists():
        try:
            ch_raw = json.loads(ch_path.read_text(encoding="utf-8"))
        except Exception as e:
            print("channels-raw 读取失败:", e)
    q_path = BASE / "原始快照" / day / "questions-raw.json"
    q_raw = {}
    if q_path.exists():
        try:
            q_raw = json.loads(q_path.read_text(encoding="utf-8"))
        except Exception as e:
            print("questions-raw 读取失败:", e)
    xhs_path = BASE / "原始快照" / day / "xhs-raw.json"
    xhs_raw = {}
    if xhs_path.exists():
        try:
            xhs_raw = json.loads(xhs_path.read_text(encoding="utf-8"))
        except Exception as e:
            print("xhs-raw 读取失败:", e)
    zhihu_q_path = BASE / "原始快照" / day / "zhihu-questions-raw.json"
    zhihu_q_raw = {}
    if zhihu_q_path.exists():
        try:
            zhihu_q_raw = json.loads(zhihu_q_path.read_text(encoding="utf-8"))
        except Exception as e:
            print("zhihu-questions-raw 读取失败:", e)
    bili_c_path = BASE / "原始快照" / day / "bili-comments-raw.json"
    bili_c_raw = {}
    if bili_c_path.exists():
        try:
            bili_c_raw = json.loads(bili_c_path.read_text(encoding="utf-8"))
        except Exception as e:
            print("bili-comments-raw 读取失败:", e)
    bench_path = BASE / "原始快照" / day / "benchmarks-raw.json"
    bench_raw = {}
    if bench_path.exists():
        try:
            bench_raw = json.loads(bench_path.read_text(encoding="utf-8"))
        except Exception as e:
            print("benchmarks-raw 读取失败:", e)

    # 1) 收集所有 AI/科技相关条目（按用户要求：今日头条不进清单也不参与聚类）
    raw = []
    for plat, items in secs.items():
        if plat == "今日头条":
            continue
        for it in items:
            if AI_RE.search(it["title"]) or daily_anchor(it["title"]):
                raw.append({"plat": plat, **it})
    # 2) 合并成事件簇
    clusters = []
    for it in raw:
        k = daily_anchor(it["title"])
        nt = norm(it["title"])
        cl = None
        if k:
            cl = next((c for c in clusters if c["key"] == k), None)
        if cl is None:
            for c in clusters:
                if c["key"] is None and k is None and sim(nt, c["norm"]) >= 0.52:
                    cl = c
                    break
        if cl is None:
            cl = {"key": k, "norm": nt, "items": [], "hotwords": []}
            clusters.append(cl)
        cl["items"].append(it)
    # 3) 合并 B站热搜词
    hw_by_anchor = {}
    for hw in hotwords:
        k = daily_anchor(hw["word"])
        hw_by_anchor.setdefault(k or ("word:" + hw["word"]), []).append(hw)
    # 把热搜词能对上的放进簇；对不上的（若有 AI 关键词）单独建
    for hw in hotwords:
        k = daily_anchor(hw["word"])
        if not (k or AI_RE.search(hw["word"])):
            continue
        cl = next((c for c in clusters if k and c["key"] == k), None)
        if cl is None:
            # 没有对应簇就单独成条（都是 B站 AI 热词）
            cl = {"key": k or ("word:" + hw["word"]), "norm": norm(hw["word"]), "items": [], "hotwords": []}
            clusters.append(cl)
        cl["hotwords"].append(hw)

    ai_items = []
    for cl in clusters:
        plat_rank = []  # 每个平台取最高排名
        seen = {}
        for it in cl["items"]:
            if it["plat"] not in seen or it["rank"] < seen[it["plat"]]["rank"]:
                seen[it["plat"]] = it
        score = sum(max(1, 56 - it["rank"]) for it in seen.values())
        details = [f"{p} #{it['rank']}" for p, it in sorted(seen.items(), key=lambda kv: kv[1]["rank"])]
        for hw in cl["hotwords"]:
            score += max(1, 56 - hw["rank"])
            details.append(f"B站热搜 #{hw['rank']}")
        if not details:
            continue
        # 代表：得分最高的 TrendRadar 条目；没有就用第一个热词
        rep = max(cl["items"], key=lambda x: (56 - x["rank"], -x["rank"])) if cl["items"] else None
        if rep:
            title, link, plat = rep["title"], rep["url"], rep["plat"]
        else:
            hw = cl["hotwords"][0]
            title, link, plat = hw["word"], hw["url"], "bilibili 热搜"
        key = cl["key"] or ""
        ai_items.append({
            "title": title, "link": link,
            "heat": "；".join(details), "tag": TAGS.get(SEMANTIC.get(key, key), "AI/科技"),
            "angle": ANGLES.get(SEMANTIC.get(key, key), ""),
            "_score": score,
        })
    ai_items.sort(key=lambda x: x["_score"], reverse=True)
    # 去重（同 link）
    uniq = []
    seen_links = set()
    for x in ai_items:
        if x["link"] in seen_links:
            continue
        seen_links.add(x["link"])
        x.pop("_score", None)
        uniq.append(x)
    # 不截断：相关事件全部列出，用户自己看；只按热度排序，不替他砍掉冷门但可能有用的线索
    ai_items = uniq

    zhihu = {
        "id": "zhihu", "title": "知乎热题 Top 10（全量，按排名）",
        "note": "知乎今天前 10 个问题；哪些适合你答，自己点进去看。",
        "items": [{"title": x["title"], "link": x["url"], "heat": f"知乎 #{x['rank']}", "angle": "", "tag": ""} for x in secs.get("知乎", [])[:10]],
    }
    bili = {
        "id": "ai_video", "title": "B站 AI / AI视频热搜词（intel-radar 免费源）",
        "note": "AI 视频垂直线索；点在榜词的链接去看 B站搜索结果。",
        "items": [{"title": h["word"], "link": h["url"], "heat": f"B站热搜 #{h['rank']}", "angle": "", "tag": "AI视频"} for h in hotwords],
    }
    # 4) B站热门榜（Top 50 里筛 AI / 科技相关）
    BILI_AI_RE = re.compile(
        r"AI|人工智能|大模型|智能体|AIGC|可灵|即梦|Sora|Seedance|DeepSeek|Claude|OpenAI|Anthropic|GPT|Gemini|Grok|"
        r"机器人|算力|芯片|编程|代码|开发|软件|AI创造|MJ微电影|生成式", re.I)
    bili_ch = ch_raw.get("bilibili") or {}
    bili_hot_items = []
    for it in (bili_ch.get("items") or []):
        blob = (it.get("title") or "") + " " + (it.get("desc") or "")
        if not BILI_AI_RE.search(blob):
            continue
        bili_hot_items.append({
            "title": it.get("title", ""), "link": it.get("url", ""),
            "heat": f"B站热门 #{it['rank']} · UP主 {it.get('owner', '')} · 播放 {fmt_count(it.get('view'))} · 点赞 {fmt_count(it.get('like'))}",
            "angle": "", "tag": "AI/科技",
        })
    bili_match_count = len(bili_hot_items)
    bili_total = len(bili_ch.get("items") or [])
    bili_hot_section = None
    if bili_hot_items:
        bili_hot_section = {
            "id": "bilibili",
            "title": "哔哩哔哩热门视频（B站热门榜 Top 50 里筛 AI / 科技相关）",
            "note": f"B站公开热门榜接口，今天 {bili_total} 条里命中 {bili_match_count} 条 AI/科技相关；只列相关，避免掺入娱乐八卦。播放/点赞是抓取时数据；标题是线索，写前看原视频。",
            "items": bili_hot_items,
        }
    elif bili_ch.get("ok") or bili_ch.get("error"):
        bili_hot_section = {
            "id": "bilibili",
            "title": "哔哩哔哩热门视频（B站热门榜 Top 50 里筛 AI / 科技相关）",
            "note": "今天 B站热门榜里没有 AI/科技相关视频，或接口没抓到（详见页面顶部数据源自检）；每天自动重试。",
            "items": [{"title": "今天 B站热门榜里没有 AI / 科技相关视频（每天自动重试）", "link": "https://www.bilibili.com/popular",
                       "heat": f"B站热门榜 {bili_total} 条 · 0 命中" if bili_ch.get("ok") else "B站热门榜今天没抓到", "angle": "", "tag": "AI/科技", "placeholder": True}],
        }

    # X / 推特精选：AI 大佬 / 热门 / 应用落地 / 高互动（muse-xkit 搜索 + FxEmbed 核对）
    # 按语言分成两块：中文一块、英文一块（有 ≥2 个中文字符算中文）
    def x_lang(text):
        return "zh" if len(re.findall(r"[\u4e00-\u9fff]", text or "")) >= 2 else "en"

    x_pool = {"zh": [], "en": []}
    for it in (x_raw.get("items") or []):
        text = re.sub(r"\s+", " ", it.get("text") or "").strip()
        if not text:
            continue
        title = text if len(text) <= 90 else text[:90].rstrip() + "…"
        cats = it.get("categories") or []
        heat = f"X @{it.get('handle','')} · 赞 {fmt_count(it.get('likes', 0))} · 浏览 {fmt_count(it.get('views', 0))}"
        if it.get("followers"):
            heat += f" · 粉丝 {fmt_count(it.get('followers'))}"
        x_pool[x_lang(text)].append({
            "title": title, "link": it.get("url", ""),
            "heat": heat,
            "angle": breakdown_text(title) if cats and "应用落地" in cats else "",
            "tag": " · ".join(cats[:2]) if cats else "X/推特",
        })
    x_items = x_pool["zh"] + x_pool["en"]
    x_sections = []
    if x_items:
        th = x_raw.get("thresholds") or {}
        elite = x_raw.get("elite_handles") or []
        x_note = ("muse-xkit 搜索（话题词 + 应用向词）+ EGO 浏览器读 AI 大佬主页最近推文（无 EGO 时回退 muse-xkit `from:` 搜索）+ FxEmbed 核对。只收四类：①AI 大佬（白名单：" + "、".join("@" + h for h in elite[:10]) + ("…" if len(elite) > 10 else "") + "）；"
                  f"②AI 热门（赞 ≥ {th.get('high_likes', 2000)} 或浏览 ≥ {th.get('high_views', 300000)}）；"
                  f"③AI 应用与落地（正文含应用/教程/工作流/工具/Agent 等关键词；非大佬账号需赞 ≥ {th.get('app_min_likes', 80)} 且粉丝 ≥ {th.get('min_followers', 2000)}）；"
                  f"④高互动（非大佬账号需赞 ≥ {th.get('min_likes', 200)} 且粉丝 ≥ {th.get('min_followers', 2000)}）。"
                  f"已过滤纯链接、过短、非 AI 内容、营销/收藏向水文、黑名单账号；每个作者最多 {th.get('max_per_author', 2)} 条；只留近 7 天；按 赞 + 3×转发 + 浏览/200 排序。推文是第三方观点，不是事实。")
        for key, sid, suffix in (("zh", "x_zh", "中文"), ("en", "x_en", "英文")):
            if not x_pool[key]:
                continue
            x_sections.append({
                "id": sid,
                "title": f"X / 推特精选 · {suffix}",
                "note": x_note + f" 本板块只列{suffix}推文。",
                "items": x_pool[key],
            })
    # 6) 小白在问：百度 / B站 / 抖音 搜索下拉词聚合
    Q_PLAT = {"baidu": "百度", "bilibili": "B站", "douyin": "抖音"}
    q_items = []
    for qi, x in enumerate((q_raw.get("items") or [])[:25], 1):
        text = (x.get("text") or "").strip()
        if not text:
            continue
        plats = " / ".join(Q_PLAT.get(p, p) for p in (x.get("platforms") or []))
        n_seeds = len(x.get("seeds") or [])
        q_items.append({
            "title": text,
            "link": "",
            "heat": f"下拉词 #{qi} · {plats}" + (f" · 跨 {n_seeds} 个种子词" if n_seeds > 1 else ""),
            "angle": "", "tag": "小白在问",
        })
    q_match_count = len(q_items)
    q_section = None
    if q_items:
        q_section = {
            "id": "questions",
            "title": "小白在问",
            "note": f"百度 / B站 / 抖音 搜索下拉词聚合。用 {q_raw.get('seeds', 30)} 个种子词（{q_raw.get('seeds_base', 0)} 个固定场景词 + {q_raw.get('auto_seeds_used', 0)} 个自动新增；每天还会从高分下拉词里自动加最多 5 个新种子）"
                    f"去问三个平台的搜索下拉框，原始 {q_raw.get('total_suggestions', 0)} 条合并去重成 {q_raw.get('merged', 0)} 条，"
                    f"按“出现平台数 + 跨种子词数 + 下拉排名”取前 {q_match_count} 条。下拉词=大家正在搜什么、问什么，只是需求线索不是事实；点右侧“复制”可复制这个搜索词。",
            "items": q_items,
        }
    elif q_raw.get("errors") or q_path.exists():
        q_section = {
            "id": "questions",
            "title": "小白在问",
            "note": "今天搜索下拉词没抓到（详见页面顶部数据源自检）；每天自动重试。",
            "items": [{"title": "今天搜索下拉词没抓到（已计入源自检）", "link": "", "heat": "", "angle": "", "tag": "小白在问", "placeholder": True}],
        }
    # 7) 小红书·小白在问：AI 帖评论里的提问 + 问题式帖子标题 + 大家都在搜
    xhs_items = []
    xhs_questions = xhs_raw.get("questions") or []
    xhs_titles = xhs_raw.get("question_titles") or []
    xhs_related = xhs_raw.get("related_searches") or []
    for q in xhs_questions[:20]:
        text = re.sub(r"\s+", " ", q.get("text") or "").strip()
        if not text:
            continue
        title = text if len(text) <= 80 else text[:80].rstrip() + "…"
        like = int(q.get("like") or 0)
        heat = "小红书评论" + (f" · 赞 {like}" if like else "") + f" · 来自《{(q.get('note_title') or '')[:24]}》"
        xhs_items.append({"title": title, "link": q.get("note_url", ""), "heat": heat, "angle": "", "tag": "评论提问"})
    for t in xhs_titles[:4]:
        if (t.get("text") or "").strip():
            xhs_items.append({"title": t["text"], "link": t.get("url", ""),
                              "heat": f"小红书帖子 · {t.get('author', '')} · 赞 {t.get('like', 0)}", "angle": "", "tag": "帖子提问"})
    for w in sorted(xhs_related, key=lambda x: len(x.get("keywords") or []), reverse=True)[:10]:
        word = (w.get("word") or "").strip()
        if not word:
            continue
        xhs_items.append({
            "title": word,
            "link": "https://www.xiaohongshu.com/search_result?keyword=" + quote(word) + "&source=web_explore_feed&type=51",
            "heat": f"小红书大家都在搜 · 出现在 {len(w.get('keywords') or [])} 个关键词下", "angle": "", "tag": "热搜词",
        })
    xhs_section = None
    if xhs_items:
        xhs_section = {
            "id": "xhs_questions",
            "title": "小红书 · 小白在问",
            "note": f"小红书搜了 {len(xhs_raw.get('keywords_done') or [])}/{len(xhs_raw.get('keywords') or [])} 个 AI 关键词，点开 {xhs_raw.get('notes_total', 0)} 篇笔记读评论，"
                    f"共 {xhs_raw.get('comments_total', 0)} 条评论 → 筛出 {len(xhs_questions)} 条评论提问、{len(xhs_titles)} 条问题式帖子标题和 {len(xhs_related)} 个“大家都在搜”。"
                    f"已过滤玩梗/反问/附和，按“点赞 + 求助句式”排序（怎么用、求推荐、有没有、哪里找等权重更高）。"
                    f"评论是用户原话、不是事实；点标题回原帖/搜索结果核实。",
            "items": xhs_items,
        }
    elif xhs_path.exists():
        xhs_section = {
            "id": "xhs_questions",
            "title": "小红书 · 小白在问",
            "note": "今天小红书没抓到（可能浏览器未登录/被验证/空间被占用），详见页面顶部数据源自检；每天自动重试。",
            "items": [{"title": "今天小红书没抓到（已计入源自检）", "link": "https://www.xiaohongshu.com/", "heat": "", "angle": "", "tag": "小红书提问", "placeholder": True}],
        }
    # 7.5) 知乎提问：AI 相关问题（ego 浏览器登录态搜索）
    zhihu_q_items = []
    for q in (zhihu_q_raw.get("questions") or [])[:20]:
        title = re.sub(r"\s+", " ", q.get("title") or "").strip()
        if not title:
            continue
        votes = int(q.get("votes") or 0)
        nkw = len(q.get("keywords") or [])
        heat = "知乎搜索" + (f" · 赞同 {votes}" if votes else "") + (f" · 跨 {nkw} 个关键词" if nkw > 1 else "")
        zhihu_q_items.append({"title": title, "link": q.get("url", ""), "heat": heat, "angle": "", "tag": "知乎提问"})
    zhihu_q_section = None
    if zhihu_q_items:
        zhihu_q_section = {
            "id": "zhihu_questions",
            "title": "知乎 · 小白在问",
            "note": f"用 {len(zhihu_q_raw.get('keywords') or [])} 个 AI 关键词在知乎搜索（ego 浏览器登录态）：去重 {zhihu_q_raw.get('questions_total', 0)} 个问题，"
                    f"按“命中关键词数 + 赞同数”取前 {len(zhihu_q_items)} 条。问题是大家找答案的需求线索、不是事实；点标题回原问题核实。",
            "items": zhihu_q_items,
        }
    elif zhihu_q_path.exists():
        zhihu_q_section = {
            "id": "zhihu_questions",
            "title": "知乎 · 小白在问",
            "note": "今天知乎没抓到（可能浏览器未登录/被验证/空间被占用），详见页面顶部数据源自检；每天自动重试。",
            "items": [{"title": "今天知乎提问没抓到（已计入源自检）", "link": "https://www.zhihu.com/", "heat": "", "angle": "", "tag": "知乎提问", "placeholder": True}],
        }
    # 7.6) B站评论区提问：AI 教程视频评论里的提问（ego 浏览器登录态）
    bili_c_questions = bili_c_raw.get("questions") or []
    bili_c_items = []
    for q in bili_c_questions[:20]:
        text = re.sub(r"\s+", " ", q.get("text") or "").strip()
        if not text:
            continue
        title = text if len(text) <= 80 else text[:80].rstrip() + "…"
        like = int(q.get("like") or 0)
        heat = "B站评论" + (f" · 赞 {like}" if like else "") + f" · 来自《{(q.get('video_title') or '')[:24]}》"
        bili_c_items.append({"title": title, "link": q.get("video_url", ""), "heat": heat, "angle": "", "tag": "评论提问"})
    bili_c_section = None
    if bili_c_items:
        bili_c_section = {
            "id": "bili_comments",
            "title": "B站 · 小白在问",
            "note": f"B站搜了 {len(bili_c_raw.get('keywords_done') or [])}/{len(bili_c_raw.get('keywords') or [])} 个 AI 关键词，打开 {bili_c_raw.get('videos_total', 0)} 个视频，"
                    f"读 {bili_c_raw.get('comments_total', 0)} 条评论（含回复）→ 筛出 {len(bili_c_questions)} 条提问，取前 {len(bili_c_items)} 条。"
                    f"已过滤玩梗/反问/附和，按“点赞 + 求助句式”排序（怎么用、求推荐、有没有、哪里找等权重更高）。"
                    f"评论是用户原话、不是事实；点标题回视频页核实。",
            "items": bili_c_items,
        }
    elif bili_c_path.exists():
        bili_c_section = {
            "id": "bili_comments",
            "title": "B站 · 小白在问",
            "note": "今天B站评论没抓到（可能浏览器未登录/被验证/空间被占用），详见页面顶部数据源自检；每天自动重试。",
            "items": [{"title": "今天B站评论没抓到（已计入源自检）", "link": "https://www.bilibili.com/", "heat": "", "angle": "", "tag": "评论提问", "placeholder": True}],
        }
    # 7.7) 小白在看：各平台高赞内容（小红书高赞笔记 / 知乎高赞回答与文章 / B站高赞视频与高赞评论）
    watch_items = []
    watch_xhs_n = watch_zh_n = watch_bv_n = watch_bc_n = 0
    xhs_likes, zh_votes, bv_likes, bc_likes = [], [], [], []
    watch_seen = set()
    # 小红书高赞笔记
    for n in sorted(xhs_raw.get("notes") or [], key=lambda x: num_value(x.get("like")), reverse=True):
        title = re.sub(r"\s+", " ", n.get("title") or "").strip()
        like = num_value(n.get("like"))
        if not title or like <= 0 or title in watch_seen:
            continue
        watch_seen.add(title)
        watch_items.append({"title": title, "link": n.get("url", ""),
                            "heat": f"小红书 · 赞 {fmt_count(like)} · {n.get('author', '')}".strip(" ·"),
                            "angle": "", "tag": "高赞笔记", "_g": "xhs", "_m": like})
        watch_xhs_n += 1
        xhs_likes.append(like)
        if watch_xhs_n >= 8:
            break
    # 知乎高赞回答 / 高赞文章
    for a in (zhihu_q_raw.get("highlights") or []):
        title = re.sub(r"\s+", " ", a.get("title") or "").strip()
        if not title or title in watch_seen:
            continue
        watch_seen.add(title)
        is_article = (a.get("type") == "article")
        watch_items.append({"title": title, "link": a.get("url", ""),
                            "heat": f"知乎{'文章' if is_article else '回答'} · 赞同 {fmt_count(a.get('votes', 0))} · {a.get('author', '')}".strip(" ·"),
                            "angle": "", "tag": "高赞文章" if is_article else "高赞回答", "_g": "zh", "_m": int(a.get("votes") or 0)})
        watch_zh_n += 1
        zh_votes.append(int(a.get("votes") or 0))
        if watch_zh_n >= 8:
            break
    # B站高赞视频
    bv_seen = set()
    for v in sorted(bili_c_raw.get("videos") or [], key=lambda x: (int(x.get("like") or 0), int(x.get("view") or 0)), reverse=True):
        title = re.sub(r"\s+", " ", v.get("title") or "").strip()
        bvid = v.get("bvid") or ""
        if not title or not bvid or bvid in bv_seen:
            continue
        bv_seen.add(bvid)
        watch_items.append({"title": title, "link": v.get("url", ""),
                            "heat": f"B站视频 · 点赞 {fmt_count(v.get('like', 0))} · 播放 {fmt_count(v.get('view', 0))} · {v.get('owner', '')}".strip(" ·"),
                            "angle": "", "tag": "高赞视频", "_g": "bv", "_m": int(v.get("like") or 0)})
        watch_bv_n += 1
        bv_likes.append(int(v.get("like") or 0))
        if watch_bv_n >= 4:
            break
    # B站高赞评论（跳过带链接/广告和已经进了“评论提问”的原句）
    q_texts = {re.sub(r"\s+", " ", q.get("text") or "").strip() for q in bili_c_questions[:20]}
    bc_candidates = []
    for v in bili_c_raw.get("videos") or []:
        vtitle = re.sub(r"_哔哩哔哩_bilibili\s*$", "", v.get("title") or "").strip()
        for c in v.get("comments") or []:
            txt = re.sub(r"\s+", " ", re.sub(r"@\S+\s*", "", c.get("text") or "")).strip()
            txt = re.sub(r"\[[^\[\]]{1,8}\]", "", txt).strip()
            like = int(c.get("like") or 0)
            if like < 30 or len(txt) < 5 or "http" in txt or "www." in txt:
                continue
            if txt in q_texts:
                continue
            bc_candidates.append((like, txt, vtitle, v.get("url", "")))
    bc_candidates.sort(key=lambda x: x[0], reverse=True)
    bc_seen = set()
    for like, txt, vtitle, vurl in bc_candidates:
        if txt in bc_seen:
            continue
        bc_seen.add(txt)
        short = txt if len(txt) <= 80 else txt[:80].rstrip() + "…"
        watch_items.append({"title": short, "link": vurl,
                            "heat": f"B站评论 · 赞 {fmt_count(like)} · 来自《{vtitle[:24]}》",
                            "angle": "", "tag": "高赞评论", "_g": "bc", "_m": like})
        watch_bc_n += 1
        bc_likes.append(like)
        if watch_bc_n >= 6:
            break
    # 规则版拆爆款：给高赞内容打标题特征/钩子，并在高互动条目上加“爆款 N×”
    meds = {"xhs": median_value(xhs_likes), "zh": median_value(zh_votes), "bv": median_value(bv_likes), "bc": median_value(bc_likes)}
    for it in watch_items:
        g = it.pop("_g", None)
        m = it.pop("_m", None)
        med = meds.get(g, 0)
        if m and med and m / med >= 1.2:
            it["heat"] += f" · 爆款 {m / med:.1f}×"
        if g != "bc":
            it["angle"] = breakdown_text(it["title"])
    watch_section = None
    if watch_items:
        boom = "；".join(x for x in [
            f"小红书 {boom_text(xhs_likes)}" if xhs_likes else "",
            f"知乎 {boom_text(zh_votes)}" if zh_votes else "",
            f"B站视频 {boom_text(bv_likes)}" if bv_likes else "",
            f"B站评论 {boom_text(bc_likes)}" if bc_likes else "",
        ] if x)
        watch_section = {
            "id": "xiaobai_watch",
            "title": "小白在看",
            "note": f"各平台高赞内容（笔记 / 回答 / 视频 / 评论）。和“小白在问”（需求线索）分开：这里列 AI 领域已经拿到高赞的内容（供给/爆款参考）——"
                    f"小红书 {len(xhs_raw.get('notes') or [])} 篇 AI 笔记取赞最高 {watch_xhs_n} 条、知乎搜索高赞回答/文章取前 {watch_zh_n} 条、"
                    f"B站 {bili_c_raw.get('videos_total', 0)} 个视频取点赞最高 {watch_bv_n} 个 + 高赞评论 {watch_bc_n} 条。"
                    + (f"爆款倍数（最高 ÷ 中位数）：{boom}。" if boom else "")
                    +
                    f"规则拆解：每条下方的“可写切口”是按标题特征打的标签（数字清单/疑问/避坑/教程等，规则识别、不调模型），不是 AI 判断。"
                    f"高赞说明被传播过，不等于事实、也不一定适合你；点标题回原平台核实。可以拿这里的爆款写法，去回答“小白在问”里的问题。",
            "items": watch_items,
        }
    elif xhs_path.exists() or zhihu_q_path.exists() or bili_c_path.exists():
        watch_section = {
            "id": "xiaobai_watch",
            "title": "小白在看",
            "note": "今天高赞内容没抓到（可能浏览器未登录/被验证/空间被占用），详见页面顶部数据源自检；每天自动重试。",
            "items": [{"title": "今天小白在看没抓到（已计入源自检）", "link": "https://www.zhihu.com/", "heat": "", "angle": "", "tag": "小白在看", "placeholder": True}],
        }
    # 7.8) 对标池（可选）：按你在 benchmark-accounts.json / config 里加的博主主页抓最近作品；默认空 = 不出现
    bench_items = []
    bench_accounts = bench_raw.get("accounts") or []
    bench_per = max(1, min(20, int(CFG.get("benchmark_per_account", 6) or 6)))
    bench_max_age = max(0, int(CFG.get("benchmark_max_age_days", 0) or 0))
    today_date = dt.date.fromisoformat(day) if re.match(r"^\d{4}-\d{2}-\d{2}$", day or "") else dt.date.today()

    def bench_age_days(extra):
        """从 extra（如 “弹幕 123 · 3天前” / “2026-12-20”）里解析作品发布距今天数；解析不出返回 None。"""
        s = str(extra or "")
        m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
        if m:
            try:
                return (today_date - dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))).days
            except Exception:
                return None
        m = re.search(r"(\d+)\s*天前", s)
        if m:
            return int(m.group(1))
        if "昨天" in s:
            return 1
        if "前天" in s:
            return 2
        if "小时前" in s or "分钟前" in s or "刚刚" in s:
            return 0
        return None

    bench_dropped_age = 0
    for acc in bench_accounts:
        if not acc.get("ok"):
            continue
        plat = {"bilibili": "B站", "zhihu": "知乎", "xiaohongshu": "小红书", "x": "X"}.get(acc.get("platform"), acc.get("platform") or "")
        name = acc.get("name") or ""
        kept_n = 0
        for it in sorted(acc.get("items") or [], key=lambda x: int(x.get("metric") or 0), reverse=True):
            title = re.sub(r"\s+", " ", it.get("title") or "").strip()
            if not title:
                continue
            if bench_max_age > 0:
                age = bench_age_days(it.get("extra"))
                if age is not None and age > bench_max_age:
                    bench_dropped_age += 1
                    continue
            heat = f"{plat} · {name} · {it.get('metric_name') or '赞'} {fmt_count(it.get('metric', 0))}".strip(" ·")
            if it.get("extra"):
                heat += f" · {str(it.get('extra'))[:36]}"
            bench_items.append({"title": title if len(title) <= 100 else title[:100].rstrip() + "…",
                                "link": it.get("url", ""), "heat": heat,
                                "angle": breakdown_text(title), "tag": "对标作品"})
            kept_n += 1
            if kept_n >= bench_per:
                break
    bench_section = None
    if bench_items:
        ok_n = sum(1 for a in bench_accounts if a.get("ok"))
        win_txt = (f"只看最近 {bench_max_age} 天（有发布日期的平台才过滤，目前是 B站；超期已过滤 {bench_dropped_age} 条）"
                   if bench_max_age > 0 else "不限发布时间")
        bench_section = {
            "id": "benchmarks",
            "title": "对标池",
            "note": f"你在配置里加的博主最近作品（手动配置的对标账号，当前 {ok_n}/{len(bench_accounts)} 个账号抓到，按互动数排序，每个账号最多 {bench_per} 条，{win_txt}）。"
                    f"没配置账号时不显示这个板块；配置方法见 README 的“对标池”。标题特征/钩子为规则拆解。",
            "items": bench_items,
        }
    elif bench_raw.get("configured"):
        bench_section = {
            "id": "benchmarks",
            "title": "对标池",
            "note": "配置了对标账号，但今天没抓到（可能没登录 / 主页链接不对 / 被验证），详见页面顶部数据源自检。",
            "items": [{"title": "今天对标池没抓到（已计入源自检）", "link": "https://www.bilibili.com/", "heat": "",
                       "angle": "", "tag": "对标池", "placeholder": True}],
        }
    total_hits = sum(len(v) for k, v in secs.items() if k != "今日头条")
    # 板块顺序（2026-12-28 按用户要求重排）：
    # 小白在看 →（可选）对标池 → 小白在问 → X → 小红书/知乎·小白在问 → 知乎 Top10 → AI 科技热题 → B站 AI 热搜词（AI视频）→ B站热门 → B站·小白在问
    sections = []
    # 爆款选题（跨平台验证）：置顶板块，来自 AI 写好的 爆款选题-<日期>.json（最新一份）
    viral_section = None
    try:
        vfiles = sorted(BASE.glob("爆款选题-*.json"))
        if vfiles:
            vdoc = json.loads(vfiles[-1].read_text(encoding="utf-8"))
            vitems = []
            for x in vdoc.get("items") or []:
                if not str(x.get("title") or "").strip():
                    continue
                vitems.append({"title": x["title"], "link": x.get("link", ""), "heat": x.get("heat", ""),
                               "angle": x.get("angle", ""), "tag": x.get("tag") or "爆款选题",
                               "source": x.get("source", ""), "outputs": x.get("outputs") or [],
                               "copy_type": x.get("copy_type", "")})
            if vitems:
                viral_section = {"id": "viral", "title": "爆款选题",
                                 "note": vdoc.get("note") or "跨平台已验证的爆款选题（YouTube 上已经爆过、中文圈还没人写透的题）。只列题和依据，不替你选。",
                                 "items": vitems}
    except Exception as e:
        print("爆款选题读取失败:", e)
    if viral_section:
        sections.append(viral_section)
    if watch_section:
        sections.append(watch_section)
    if bench_section:
        sections.append(bench_section)
    if q_section:
        sections.append(q_section)
    for xs in x_sections:
        sections.append(xs)
    if xhs_section:
        sections.append(xhs_section)
    if zhihu_q_section:
        sections.append(zhihu_q_section)
    sections.append(zhihu)
    sections.append({"id": "ai", "title": "AI / 科技 / 内容热题（按热度自动排序，全部列出）", "note": "同一事件合并为一条，热度里保留各平台排名；条目标题与链接取热度最高的来源。今日头条已按要求去掉，不参与。你从里面选，不由 Bot 替你定。", "items": ai_items})
    sections.append(bili)
    if bili_hot_section:
        sections.append(bili_hot_section)
    if bili_c_section:
        sections.append(bili_c_section)
    # 每日新旧对比：和上一份 topics-*.json 比“新上榜 / 掉榜”
    diff_info = apply_daily_diff(day, sections)
    parts = [f"TrendRadar 10 平台（已去掉今日头条）{total_hits} 条榜单标题",
             f"intel-radar 免费源 {intel.get('stats', {}).get('items', 0)} 条"]
    if bili_ch.get("ok"):
        parts.append(f"B站热门榜 {bili_total} 条里筛出 {bili_match_count} 条 AI/科技")
    if q_match_count:
        parts.append(f"搜索下拉词 {q_raw.get('sources_ok', 0)} 平台合并去重 {q_raw.get('merged', 0)} 条取前 {q_match_count}")
    if xhs_questions:
        parts.append(f"小红书 {xhs_raw.get('notes_total', 0)} 篇笔记 {xhs_raw.get('comments_total', 0)} 条评论里筛出 {len(xhs_questions)} 条提问")
    if zhihu_q_items:
        parts.append(f"知乎 {zhihu_q_raw.get('questions_total', 0)} 个问题里取前 {len(zhihu_q_items)} 条")
    if bili_c_questions:
        parts.append(f"B站 {bili_c_raw.get('videos_total', 0)} 个视频 {bili_c_raw.get('comments_total', 0)} 条评论里筛出 {len(bili_c_questions)} 条提问")
    if watch_items:
        parts.append(f"各平台高赞内容 {len(watch_items)} 条（小红书笔记/知乎回答/B站视频与评论）")
    if bench_items:
        parts.append(f"对标池 {len(bench_items)} 条（手动配置的博主作品）")
    if x_items:
        parts.append(f"X/推特 {len(x_items)} 条热帖（中文 {len(x_pool['zh'])} / 英文 {len(x_pool['en'])}）")
    # 关键词参考：今日热词（下拉词前 12 + 今日内容高频词）+ 可改的行业词表
    kw_hot = [{"word": it["title"], "from": "下拉词"} for it in q_items[:12]]
    vocab = ["AI", "DeepSeek", "Claude", "ChatGPT", "GPT", "Agent", "PPT", "视频", "绘画", "论文", "副业", "提示词",
             "教程", "工具", "小白", "豆包", "即梦", "可灵", "小红书", "公众号", "工作", "学习", "面试", "Excel", "模型"]
    corpus = " ".join(str(it.get("title") or "") for it in (watch_items + zhihu_q_items + xhs_items[:30] + bili_c_items + bench_items))
    freq = sorted(((w, corpus.count(w)) for w in vocab if corpus.count(w) >= 2), key=lambda x: (-x[1], x[0]))[:8]
    for w, c in freq:
        kw_hot.append({"word": w, "from": f"今日内容出现 {c} 次"})
    keyword_ref = {"today_hot": kw_hot, "industries": load_keyword_industries()}
    doc = {
        "date": day,
        "updated": dt.datetime.now().strftime("%Y-%m-%d %H:%M（北京）自动生成"),
        "note": "这里只列热度和来源链接，不替你选、不写稿。原始快照：" + " + ".join(parts) + "；热榜标题不是事实，写前先点链接核实。",
        "sections": sections,
        "keyword_ref": keyword_ref,
        "source_meta": {
            "trendradar_txt": str(txt), "trendradar_titles": total_hits,
            "intel_json": str(intel_path) if intel_path else "", "intel_items": intel.get("stats", {}).get("items", 0),
            "channels_json": str(ch_path) if ch_path.exists() else "",
            "bilibili_total": bili_total, "bilibili_matches": bili_match_count,
            "questions_json": str(q_path) if q_path.exists() else "", "questions_items": q_match_count,
            "questions_total_suggestions": q_raw.get("total_suggestions", 0), "questions_merged": q_raw.get("merged", 0),
            "xhs_json": str(xhs_path) if xhs_path.exists() else "", "xhs_notes": xhs_raw.get("notes_total", 0),
            "xhs_comments": xhs_raw.get("comments_total", 0), "xhs_questions": len(xhs_questions),
            "zhihu_questions_json": str(zhihu_q_path) if zhihu_q_path.exists() else "",
            "zhihu_questions": len(zhihu_q_items), "zhihu_questions_total": zhihu_q_raw.get("questions_total", 0),
            "bili_comments_json": str(bili_c_path) if bili_c_path.exists() else "",
            "bili_videos": bili_c_raw.get("videos_total", 0), "bili_comments": bili_c_raw.get("comments_total", 0),
            "bili_questions": len(bili_c_questions),
            "xiaobai_watch": len(watch_items),
            "benchmarks": len(bench_items),
            "x_json": str(x_path) if x_path.exists() else "", "x_items": len(x_items),
        },
    }
    if diff_info:
        doc["diff"] = diff_info
    out = Path(args.out) if args.out else (BASE / f"topics-{day}.json")
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print("WROTE", out, "AI", len(ai_items), "questions", q_match_count, "xhs_questions", len(xhs_items),
          "zhihu_questions", len(zhihu_q_items), "bili_comments", len(bili_c_items),
          "xiaobai_watch", len(watch_items),
          "zhihu", len(zhihu["items"]), "bilibili", bili_match_count, "bili_hotwords", len(bili["items"]), "x", len(x_items))
    for i, it in enumerate(ai_items[:10], 1):
        print(f"{i}. {it['title'][:60]} | {it['heat'][:90]}")


if __name__ == "__main__":
    main()
