# -*- coding: utf-8 -*-
"""[INPUT] 配置 radar_config.CFG（代理等）；B站热门榜公开接口、抖音热榜公开接口（均免登录）
[OUTPUT] 数据目录 原始快照\\<日期>\\channels-raw.json —— B站热门榜 50 条 + 抖音热榜 50 条
[POS] 每日选题雷达的 B站 / 抖音平台源：只抓公开榜单，不做登录、不绕风控；任一失败只标记，不阻塞主流程
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md；标题只是线索，不是事实
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import time
import urllib.request
from pathlib import Path

from radar_config import CFG

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36")
BILI_URL = "https://api.bilibili.com/x/web-interface/popular?ps=50&pn=1"
DOUYIN_URL = ("https://www.douyin.com/aweme/v1/web/hot/search/list/"
              "?device_platform=webapp&aid=6383&channel=channel_pc_web&detail_list=1")


def openers():
    proxy = (CFG.get("proxy") or "").strip()
    ops = []
    if proxy:
        ops.append(urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})))
    ops.append(urllib.request.build_opener(urllib.request.ProxyHandler({})))
    return ops


def get_json(url, headers, timeout=15):
    """依次尝试配置代理 / 直连；返回 (json, via)。"""
    last = None
    for i, op in enumerate(openers()):
        req = urllib.request.Request(url, headers=headers)
        try:
            with op.open(req, timeout=timeout) as r:
                raw = r.read().decode("utf-8", "replace")
            return json.loads(raw), ("proxy" if i == 0 and CFG.get("proxy") else "direct")
        except Exception as e:
            last = e
    raise last if last else RuntimeError("no opener")


def fetch_bilibili():
    headers = {"User-Agent": UA, "Referer": "https://www.bilibili.com/"}
    d, via = get_json(BILI_URL, headers)
    if d.get("code") != 0:
        raise RuntimeError(f"B站接口返回 code={d.get('code')} {d.get('message','')}")
    lst = (d.get("data") or {}).get("list") or []
    items = []
    for i, v in enumerate(lst, 1):
        stat = v.get("stat") or {}
        bvid = v.get("bvid", "")
        items.append({
            "rank": i, "title": v.get("title", ""), "bvid": bvid,
            "url": f"https://www.bilibili.com/video/{bvid}" if bvid else "",
            "owner": (v.get("owner") or {}).get("name", ""),
            "view": int(stat.get("view") or 0), "like": int(stat.get("like") or 0),
            "tname": v.get("tname", ""), "desc": (v.get("desc") or "")[:160],
        })
    return {"ok": len(items) > 0, "via": via, "items": items, "error": "" if items else "热门榜为空"}


def fetch_douyin():
    headers = {"User-Agent": UA, "Referer": "https://www.douyin.com/"}
    d, via = get_json(DOUYIN_URL, headers)
    data = d.get("data") or {}
    wl = data.get("word_list") or []
    if not wl:
        raise RuntimeError(f"抖音热榜为空（status_code={d.get('status_code')}）")
    words = []
    for w in wl:
        sid = w.get("sentence_id") or ""
        words.append({
            "rank": int(w.get("position") or 0), "word": w.get("word", ""),
            "hot_value": int(w.get("hot_value") or 0), "sentence_id": str(sid),
            "url": f"https://www.douyin.com/hot/{sid}" if sid else "https://www.douyin.com/hot",
        })
    return {"ok": True, "via": via, "words": words, "error": ""}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=dt.datetime.now().strftime("%Y-%m-%d"))
    args = ap.parse_args()
    snap = Path(CFG["data_dir"]) / "原始快照" / args.day
    snap.mkdir(parents=True, exist_ok=True)
    doc = {"day": args.day, "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    for name, fn in (("bilibili", fetch_bilibili), ("douyin", fetch_douyin)):
        started = time.time()
        try:
            res = fn()
        except Exception as e:
            res = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:160]}"}
        res["secs"] = round(time.time() - started, 1)
        doc[name] = res
    out = snap / "channels-raw.json"
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    b, d = doc["bilibili"], doc["douyin"]
    print(f"[channels] bilibili ok={b.get('ok')} items={len(b.get('items') or [])} via={b.get('via','')} err={b.get('error','')}")
    print(f"[channels] douyin ok={d.get('ok')} words={len(d.get('words') or [])} via={d.get('via','')} err={d.get('error','')}")


if __name__ == "__main__":
    main()
