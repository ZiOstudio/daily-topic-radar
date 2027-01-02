# -*- coding: utf-8 -*-
"""[INPUT] 数据目录：爆款选题-*.json（往期卡片）、adopted.json（已采纳记录）、日期 day
[OUTPUT] seen_links(base, day) -> 集合：往期（文件名日期早于 day）出现过的链接 + 已采纳（section=viral）的链接，均已归一化
[POS] 爆款选题去重：fetch_viral_topics / fetch_viral_articles / fetch_viral_zhihu 在出候选前调用，重复的不再推给用户
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md
"""
from __future__ import annotations

import json
import re
from pathlib import Path

DATE_FILE_RE = re.compile(r"^爆款选题-(\d{4}-\d{2}-\d{2})\.json$")


def normalize_link(url):
    """把 YouTube / X / 知乎链接归一成短 key；不认识的链接去掉 query 和 # 后用原文。"""
    u = str(url or "").strip()
    if not u:
        return ""
    m = re.search(r"(?:youtube\.com/watch\?[^#]*?\bv=|youtu\.be/)([A-Za-z0-9_-]{6,})", u)
    if m:
        return "yt:" + m.group(1)
    m = re.search(r"(?:x\.com|twitter\.com)/[^/]+/status/(\d+)", u)
    if m:
        return "x:" + m.group(1)
    m = re.search(r"zhihu\.com/question/(\d+)/answer/(\d+)", u)
    if m:
        return "zhihu:answer:%s:%s" % (m.group(1), m.group(2))
    m = re.search(r"zhuanlan\.zhihu\.com/p/(\d+)", u)
    if m:
        return "zhihu:article:" + m.group(1)
    return u.split("#")[0].split("?")[0]


def past_viral_links(base, day):
    """文件名日期早于 day 的爆款选题-*.json 里的全部链接。"""
    links = set()
    for f in Path(base).glob("爆款选题-*.json"):
        m = DATE_FILE_RE.match(f.name)
        if not m or m.group(1) >= str(day):
            continue
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        for it in doc.get("items") or []:
            n = normalize_link(it.get("link"))
            if n:
                links.add(n)
    return links


def adopted_links(base):
    """adopted.json 里已采纳的爆款选题（section=viral）链接；已采纳的以后不再推。"""
    p = Path(base) / "adopted.json"
    links = set()
    if not p.exists():
        return links
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return links
    if not isinstance(data, dict):
        return links
    for v in data.values():
        if isinstance(v, dict) and str(v.get("section") or "") == "viral":
            n = normalize_link(v.get("link"))
            if n:
                links.add(n)
    return links


def seen_links(base, day):
    return past_viral_links(base, day) | adopted_links(base)
