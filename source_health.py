# -*- coding: utf-8 -*-
"""[INPUT] 原始快照/<日期>/ 的 trendradar-*.txt、intel-radar.json、x-raw.json、questions-raw.json、xhs-raw.json、zhihu-questions-raw.json、bili-comments-raw.json、benchmarks-raw.json（可选，配了对标账号时）；FxEmbed 实时探测；本地页面服务
[OUTPUT] 每日选题雷达/health-latest.json（各数据源是否正常）；控制台 [OK]/[FAIL] 与 ALERT 行
[POS] 每日选题雷达的“源自检”：哪个上游/API 失效就在页头和聊天里点名，不假装全部正常
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md；只读检查，不改原始数据
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path

from radar_config import CFG  # noqa: E402

BASE = Path(CFG["data_dir"])
FX_STATUS = "https://api.fxtwitter.com/2/status/2136307682923761918"
UA = "TopicRadarX/1.0 (local daily topic radar; read-only)"
NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))
PAGE = f"http://127.0.0.1:{int(CFG.get('port', 8765))}/api/version"


def check_trendradar(day, snap):
    files = sorted(snap.glob("trendradar-*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        return False, "今天的 TrendRadar 快照不存在"
    txt = files[0].read_text(encoding="utf-8", errors="replace")
    plats, items, skip = 0, 0, False
    for line in txt.splitlines():
        s = line.strip()
        m = re.match(r"^([\w\-]+)\s+\|\s+(.+)$", s)
        if m and "http" not in s:
            skip = ("今日头条" in m.group(2))
            if not skip:
                plats += 1
        elif not skip and re.match(r"^\d+\.\s+", s):
            items += 1
    ok = plats >= 5 and items > 0
    return ok, f"{plats} 个平台 · {items} 条榜单标题" if ok else f"输出不完整：{plats} 个平台 {items} 条"


def check_intel(day, snap):
    p = snap / "intel-radar.json"
    if not p.exists():
        return False, "今天的 intel-radar 快照不存在"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        return False, f"JSON 解析失败: {e}"
    n = (d.get("stats") or {}).get("items", 0)
    hw = len((d.get("sections") or {}).get("hotwords") or [])
    return (n > 0), (f"{n} 条原始条目 · {hw} 个 B站热词" if n > 0 else "条目数为 0")


def check_x(day, snap):
    p = snap / "x-raw.json"
    if not p.exists():
        return False, "今天的 x-raw.json 不存在（X 采集没跑或全失败）"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        return False, f"JSON 解析失败: {e}"
    n = len(d.get("items") or [])
    qok, qn = d.get("queries_ok", 0), len(d.get("queries") or [])
    fx = d.get("fxembed") or {}
    if n > 0:
        return True, f"muse-xkit 搜到 {n} 条热帖（关键词 {qok}/{qn} 成功；FxEmbed 核对 {fx.get('ok', 0)} 成功 / {fx.get('failed', 0)} 失败）"
    err = "；".join((d.get("errors") or [])[:2])
    return False, f"没抓到帖子（关键词 {qok}/{qn} 成功）{('：' + err) if err else ''}"


def check_fxembed():
    started = time.time()
    req = urllib.request.Request(FX_STATUS, headers={"User-Agent": UA})
    proxy = (CFG.get("proxy") or "").strip()
    openers = []
    if proxy:
        openers.append(urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})))
    openers.append(NO_PROXY)
    last = None
    for op in openers:
        try:
            with op.open(req, timeout=10) as r:
                body = r.read().decode("utf-8", "replace")
                code = r.status
            d = json.loads(body)
            if code == 200 and isinstance(d.get("status"), dict):
                return True, f"HTTP {code} · {time.time() - started:.1f}s"
            last = f"HTTP {code} 但返回里没有 status"
        except Exception as e:
            last = f"{type(e).__name__}: {str(e)[:100]}"
    return False, last or "unknown"


def check_page():
    try:
        with NO_PROXY.open(PAGE, timeout=2) as r:
            if r.status == 200:
                return True, "本地页面服务在线"
    except Exception:
        pass
    return False, "本地页面服务没在跑（双击桌面启动器即可打开；不影响清单文件）"


def check_schedule():
    """每天自动更新有没有人触发：Windows 看计划任务 DailyTopicRadar + 数据目录的 run-daily.cmd。
    只管本机自动更新（不往聊天里发早报）；非 Windows 由用户自己的 cron 负责，这里不判失败。"""
    if os.name != "nt":
        return True, "非 Windows：请自己用 cron 每天跑 run_pipeline.py"
    cmd = BASE / "run-daily.cmd"
    task_ok = False
    try:
        r = subprocess.run(["schtasks", "/Query", "/TN", "DailyTopicRadar"], capture_output=True, text=True, timeout=10)
        task_ok = r.returncode == 0
    except Exception:
        task_ok = False
    parts = []
    if cmd.exists():
        parts.append("run-daily.cmd 存在")
    else:
        parts.append("缺 run-daily.cmd")
    if task_ok:
        parts.append("计划任务 DailyTopicRadar 存在（每天 08:30 自动跑）")
    else:
        parts.append("找不到计划任务 DailyTopicRadar")
    ok = cmd.exists() and task_ok
    if not ok:
        parts.append("每天不会自动更新：重跑 python install.py --update 或跟我说一声重建")
    return ok, " · ".join(parts)


def _channels(day, snap):
    p = snap / "channels-raw.json"
    if not p.exists():
        return None, "今天的 channels-raw.json 不存在（B站采集没跑）"
    try:
        return json.loads(p.read_text(encoding="utf-8")), ""
    except Exception as e:
        return None, f"JSON 解析失败: {e}"


def check_bilibili(day, snap):
    d, err = _channels(day, snap)
    if d is None:
        return False, err
    b = d.get("bilibili") or {}
    if b.get("ok"):
        return True, f"B站热门榜 {len(b.get('items') or [])} 条（AI/科技相关在清单里筛）"
    return False, b.get("error") or "B站热门榜没抓到"


def check_questions(day, snap):
    p = snap / "questions-raw.json"
    if not p.exists():
        return False, "今天的 questions-raw.json 不存在（搜索下拉词采集没跑）"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        return False, f"JSON 解析失败: {e}"
    if d.get("ok"):
        return True, (f"{d.get('sources_ok')}/3 个平台可用 · {d.get('seeds')} 个种子词 · "
                      f"原始 {d.get('total_suggestions')} 条 → 合并去重 {d.get('merged')} 条 · {d.get('secs')}s")
    errs = d.get("errors") or []
    return False, f"只有 {d.get('sources_ok')}/3 个平台可用，合并 {d.get('merged')} 条" + (f"；{errs[0]}" if errs else "")


def check_xhs(day, snap):
    p = snap / "xhs-raw.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        return False, f"JSON 解析失败: {e}"
    if d.get("blocked"):
        return False, "触发小红书验证/登录墙，本轮已停止"
    if d.get("ok"):
        return True, (f"关键词 {len(d.get('keywords_done') or [])}/{len(d.get('keywords') or [])} · 笔记 {d.get('notes_total')} 篇 · "
                      f"评论 {d.get('comments_total')} 条 → 提问 {len(d.get('questions') or [])} 条")
    errs = d.get("errors") or []
    return False, f"没抓到：{errs[0] if errs else '未知原因'}"


def check_zhihu(day, snap):
    p = snap / "zhihu-questions-raw.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        return False, f"JSON 解析失败: {e}"
    if d.get("blocked"):
        return False, "触发知乎验证/登录墙，本轮已停止"
    if d.get("ok"):
        return True, (f"关键词 {len(d.get('keywords_done') or [])}/{len(d.get('keywords') or [])} · "
                      f"去重问题 {d.get('questions_total', 0)} 个 → 取前 {len(d.get('questions') or [])} 条")
    errs = d.get("errors") or []
    return False, f"没抓到：{errs[0] if errs else '未知原因'}"


def check_bili_comments(day, snap):
    p = snap / "bili-comments-raw.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        return False, f"JSON 解析失败: {e}"
    if d.get("blocked"):
        return False, "触发B站验证/登录墙，本轮已停止"
    if d.get("ok"):
        return True, (f"关键词 {len(d.get('keywords_done') or [])}/{len(d.get('keywords') or [])} · 视频 {d.get('videos_total', 0)} 个 · "
                      f"评论 {d.get('comments_total', 0)} 条 → 提问 {len(d.get('questions') or [])} 条")
    errs = d.get("errors") or []
    return False, f"没抓到：{errs[0] if errs else '未知原因'}"


def check_benchmarks(day, snap):
    p = snap / "benchmarks-raw.json"
    if not p.exists():
        return False, "没生成 benchmarks-raw.json（对标池采集没跑或没配账号）"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        return False, f"JSON 解析失败: {e}"
    if not d.get("configured"):
        return True, "未配置对标账号（可选，跳过）"
    accs = d.get("accounts") or []
    ok_n = sum(1 for a in accs if a.get("ok"))
    items_n = sum(len(a.get("items") or []) for a in accs)
    if ok_n > 0:
        return True, f"账号 {ok_n}/{d.get('configured', len(accs))} 成功 · 作品 {items_n} 条"
    errs = d.get("errors") or []
    return False, "全部账号没抓到：" + ("；".join(errs[:2]) if errs else "未知原因")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now().strftime("%Y-%m-%d"))
    args = ap.parse_args()
    day = args.date
    snap = BASE / "原始快照" / day
    checks = []

    def add(cid, name, fn):
        try:
            ok, detail = fn()
        except Exception as e:
            ok, detail = False, f"{type(e).__name__}: {str(e)[:100]}"
        checks.append({"id": cid, "name": name, "ok": bool(ok), "detail": detail})

    add("trendradar", "TrendRadar（10 平台热榜，已去今日头条）", lambda: check_trendradar(day, snap))
    add("intel", "intel-radar（AI 垂类源）", lambda: check_intel(day, snap))
    add("bilibili", "B站热门榜（bilibili.com）", lambda: check_bilibili(day, snap))
    add("questions", "搜索下拉词（小白在问：百度 / B站 / 抖音）", lambda: check_questions(day, snap))
    if (snap / "xhs-raw.json").exists():
        add("xhs", "小红书·小白在问（ego 浏览器）", lambda: check_xhs(day, snap))
    if (snap / "zhihu-questions-raw.json").exists():
        add("zhihu_questions", "知乎提问（ego 浏览器）", lambda: check_zhihu(day, snap))
    if (snap / "bili-comments-raw.json").exists():
        add("bili_comments", "B站评论区提问（ego 浏览器）", lambda: check_bili_comments(day, snap))
    bench_configured = bool(CFG.get("benchmark_accounts"))
    try:
        bp = snap / "benchmarks-raw.json"
        if bp.exists():
            bench_configured = bench_configured or bool(json.loads(bp.read_text(encoding="utf-8")).get("configured"))
    except Exception:
        pass
    if bench_configured:
        add("benchmarks", "对标池（手动配置的博主主页）", lambda: check_benchmarks(day, snap))
    add("muse-xkit", "muse-xkit（X 搜帖）", lambda: check_x(day, snap))
    add("fxembed", "FxEmbed（X 单帖接口）", check_fxembed)
    add("page", "本地页面服务", check_page)
    add("schedule", "本机定时更新（每天 08:30）", check_schedule)

    failed = [c["name"] for c in checks if not c["ok"]]
    doc = {
        "date": day,
        "checked_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "overall": "ok" if not failed else "warn",
        "failed": failed,
        "checks": checks,
    }
    out = BASE / "health-latest.json"
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    (snap / "health.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    for c in checks:
        print(f"[{'OK' if c['ok'] else 'FAIL'}] {c['name']} — {c['detail']}")
    if failed:
        print("ALERT: 有 " + str(len(failed)) + " 项失效 — " + "、".join(failed))
    else:
        print(f"ALL OK: {len(checks)} 项全部正常")


if __name__ == "__main__":
    main()
