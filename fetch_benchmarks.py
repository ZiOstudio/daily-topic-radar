# -*- coding: utf-8 -*-
"""[INPUT] 对标账号：数据目录 benchmark-accounts.json（优先）或配置 radar_config.CFG["benchmark_accounts"]；EGO 浏览器登录态（B站/知乎/小红书）；X 走 muse-xkit
[OUTPUT] 原始快照/<日期>/benchmarks-raw.json —— 每个对标账号最近作品（标题、链接、平台、账号、互动数）
[POS] 可选的“对标池”源：默认不配账号就不产生数据；按平台抓博主最近作品，与“小白在看”互补；失败只降级
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md；标题/数据只是线索，不是事实
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import time
from pathlib import Path

from radar_config import CFG, proxy_env

PLAT_ALIASES = {
    "bilibili": "bilibili", "b站": "bilibili", "bili": "bilibili",
    "zhihu": "zhihu", "知乎": "zhihu",
    "xiaohongshu": "xiaohongshu", "小红书": "xiaohongshu", "xhs": "xiaohongshu",
    "x": "x", "twitter": "x", "推特": "x",
}
PLAT_LABEL = {"bilibili": "B站", "zhihu": "知乎", "xiaohongshu": "小红书", "x": "X"}

NODE_TEMPLATE = r"""
const CFG = __CFG__;
const fs = await import("node:fs/promises");
const result = { ok: false, accounts: [], errors: [], started: new Date().toISOString() };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const cap = Math.max(1, Math.min(20, Number(CFG.perAccount) || 8));   // 每个账号最多取几条（配置 benchmark_per_account）
let currentTask = null, currentPage = null;
function siteRe(platform) {
  if (platform === "zhihu") return /知乎|zhihu/i;
  if (platform === "bilibili") return /哔哩哔哩|B站/i;
  if (platform === "xiaohongshu") return /小红书|xiaohongshu/i;
  return /./;
}
async function openFor(platform) {
  const spaces = await listTaskSpaces();
  const re = siteRe(platform);
  const byTabs = spaces.find((s) => (s.recentTabTitles || []).some((t) => re.test(t)));
  const entry = byTabs || spaces.find((s) => s.id === CFG.spaceId) || spaces.find((s) => s.profileName === CFG.profileHint);
  if (!entry) throw new Error("未找到 ego 空间");
  currentTask = entry.ownership === "user" ? await claimTaskSpace(entry.id) : await useTaskSpace(entry.id);
  currentPage = await currentTask.newPage();
}
async function closeCurrent() {
  try { if (currentPage) await currentPage.close(); } catch (e) {}
  try { if (currentTask) await currentTask.finish({ keep: [] }); } catch (e) {}
  currentPage = null; currentTask = null;
}
async function go(url, tries) {
  for (let i = 0; i < (tries || 2); i++) {
    try { await currentPage.goto(url); return true; } catch (e) { await sleep(1400); }
  }
  return false;
}
async function getBili(acc) {
  const m = (acc.url || "").match(/space\.bilibili\.com\/(\d+)/);
  if (!m) throw new Error("B站主页链接里没有 space.bilibili.com/<数字ID>");
  await go("https://space.bilibili.com/" + m[1] + "/upload/video");
  await sleep(2500);
  for (let t = 0; t < 3; t++) {
    await currentPage.waitForFunction(() => document.querySelectorAll(".bili-video-card__title").length > 0, undefined, { timeout: 7000 }).catch(() => {});
    const n = await currentPage.evaluate(() => document.querySelectorAll(".bili-video-card__title").length);
    if (n > 0) break;
    await sleep(1800);
  }
  await sleep(800);
  for (let i = 0; i < 2; i++) { try { await currentPage.mouse.wheel(0, 1100); } catch (e) {} await sleep(700); }
  const raw = await currentPage.evaluate(() => {
    const out = [], seen = new Set();
    for (const te of document.querySelectorAll(".bili-video-card__title")) {
      const card = te.closest(".bili-video-card") || te.parentElement;
      const a = card && (card.querySelector('a[href*="/video/BV"]') || card.querySelector('a[href*="/video/bv"]'));
      if (!a) continue;
      const bv = ((a.getAttribute("href") || "").match(/BV[0-9A-Za-z]+/) || [""])[0];
      if (!bv || seen.has(bv)) continue;
      const title = ((te.innerText || te.textContent || "").replace(/\s+/g, " ").trim());
      if (!title) continue;
      seen.add(bv);
      const stats = [...card.querySelectorAll(".bili-cover-card__stat span")].map((e) => (e.innerText || "").trim());
      const dateEl = card.querySelector(".bili-video-card__subtitle");
      out.push({ title: title.slice(0, 120), url: "https://www.bilibili.com/video/" + bv, play_text: stats[0] || "", danmaku_text: stats[1] || "", duration: stats[2] || "", date_text: dateEl ? dateEl.innerText.trim() : "" });
    }
    return out.slice(0, cap);
  });
  return raw.map((x) => ({ title: x.title, url: x.url, metric_name: "播放", metric_text: x.play_text, extra: [x.danmaku_text ? "弹幕 " + x.danmaku_text : "", x.date_text || ""].filter(Boolean).join(" · ") }));
}
async function getZhihu(acc) {
  const m = (acc.url || "").match(/zhihu\.com\/people\/([^/?#]+)/);
  if (!m) throw new Error("知乎主页链接里没有 zhihu.com/people/<ID>");
  const tab = (acc.tab === "posts" ? "posts" : "answers");
  await go("https://www.zhihu.com/people/" + m[1] + "/" + tab);
  await currentPage.waitForTimeout(2600);
  try { await currentPage.mouse.wheel(0, 900); } catch (e) {}
  await sleep(900);
  const body = await currentPage.evaluate(() => (document.body.innerText || "").slice(0, 400));
  const raw = await currentPage.evaluate((tab) => {
    const seen = new Map();
    const links = tab === "posts" ? document.querySelectorAll('a[href*="/p/"]') : document.querySelectorAll('a[href*="/answer/"]');
    for (const a of links) {
      const href = a.getAttribute("href") || "";
      const title = (a.innerText || "").replace(/\s+/g, " ").trim();
      if (!title || title.length < 3) continue;
      const url = href.startsWith("http") ? href : "https:" + (href.startsWith("//") ? href : "//www.zhihu.com" + href);
      if (seen.has(url)) continue;
      const box = a.closest(".List-item, .ContentItem, .ContentItem-answer, article") || a.parentElement;
      const text = box ? (box.innerText || "") : "";
      const mv = text.match(/赞同\s*(\d+)/);
      seen.set(url, { title: title.slice(0, 120), url, votes_text: mv ? mv[1] : "" });
    }
    return [...seen.values()].slice(0, Math.max(cap, 12));
  }, tab);
  if (raw.length === 0 && /安全验证|验证码|登录|注册/.test(body)) throw new Error("知乎主页触发验证/登录墙");
  if (raw.length === 0) throw new Error("知乎主页没读到作品（没有回答/文章或需要登录）");
  const sorted = raw.slice().sort((a, b) => (parseInt(b.votes_text || "0", 10) || 0) - (parseInt(a.votes_text || "0", 10) || 0));
  return sorted.slice(0, cap).map((x) => ({ title: x.title, url: x.url, metric_name: "赞同", metric_text: x.votes_text, extra: tab === "posts" ? "文章" : "回答" }));
}
async function getXhs(acc) {
  const m = (acc.url || "").match(/xiaohongshu\.com\/user\/profile\/([^/?#]+)/);
  if (!m) throw new Error("小红书主页链接里没有 xiaohongshu.com/user/profile/<ID>");
  await go("https://www.xiaohongshu.com/user/profile/" + m[1]);
  await currentPage.waitForTimeout(3200);
  for (let i = 0; i < 2; i++) { try { await currentPage.mouse.wheel(0, 1000); } catch (e) {} await sleep(700); }
  const body = await currentPage.evaluate(() => (document.body.innerText || "").slice(0, 500));
  const raw = await currentPage.evaluate(() => {
    const out = [], seen = new Set();
    const cards = [...document.querySelectorAll("section.note-item")].filter((c) => c.getClientRects().length > 0);
    for (const c of cards) {
      const tEl = c.querySelector(".footer .title span") || c.querySelector(".title");
      const title = tEl ? (tEl.innerText || "").replace(/\s+/g, " ").trim() : "";
      if (!title || seen.has(title)) continue;
      const a = c.querySelector('a[href*="/explore/"]') || c.querySelector('a[href*="/search_result/"]');
      let href = a ? (a.getAttribute("href") || "") : "";
      let url = "";
      if (/\/explore\//.test(href)) url = "https://www.xiaohongshu.com" + href.split("?")[0];
      else if (/\/search_result\//.test(href)) url = "https://www.xiaohongshu.com" + href.split("?")[0].replace("/search_result/", "/explore/");
      if (!url) continue;
      seen.add(title);
      const likeEl = c.querySelector(".like-wrapper .count") || c.querySelector(".like-wrapper");
      out.push({ title: title.slice(0, 120), url, like_text: likeEl ? likeEl.innerText.trim() : "" });
    }
    return out.slice(0, Math.max(cap, 12));
  });
  if (raw.length === 0) {
    if (/登录|验证|安全验证/.test(body)) throw new Error("小红书主页触发验证/登录墙");
    throw new Error("小红书主页没读到笔记（可能未登录/页面结构变了）");
  }
  const num = (s) => { const m = String(s || "").match(/([\d.]+)\s*([万wW])?/); return m ? Math.round(parseFloat(m[1]) * (m[2] ? 10000 : 1)) : 0; };
  const sorted = raw.slice().sort((a, b) => num(b.like_text) - num(a.like_text));
  return sorted.slice(0, cap).map((x) => ({ title: x.title, url: x.url, metric_name: "赞", metric_text: x.like_text, extra: "" }));
}
try {
  const byPlatform = {};
  for (const acc of CFG.accounts) {
    if (acc.platform === "x") continue;
    (byPlatform[acc.platform] = byPlatform[acc.platform] || []).push(acc);
  }
  for (const platform of Object.keys(byPlatform)) {
    try { await openFor(platform); } catch (e) { for (const acc of byPlatform[platform]) result.accounts.push({ platform, name: acc.name || "", url: acc.url || "", ok: false, error: String(e).slice(0, 160), items: [] }); continue; }
    for (const acc of byPlatform[platform]) {
      const rec = { platform, name: acc.name || "", url: acc.url || "", ok: false, error: "", items: [] };
      try {
        if (platform === "bilibili") rec.items = await getBili(acc);
        else if (platform === "zhihu") rec.items = await getZhihu(acc);
        else if (platform === "xiaohongshu") rec.items = await getXhs(acc);
        else throw new Error("暂不支持这个平台: " + platform);
        rec.ok = rec.items.length > 0;
        if (!rec.ok) rec.error = "没读到作品";
      } catch (e) { rec.error = String(e).slice(0, 180); }
      result.accounts.push(rec);
      await sleep(600 + Math.random() * 500);
    }
    await closeCurrent();
  }
  result.ok = result.accounts.some((a) => a.ok);
} catch (e) {
  result.errors.push("FATAL " + String(e).slice(0, 200));
} finally {
  await closeCurrent();
  result.finished = new Date().toISOString();
  await fs.writeFile(CFG.outPath, JSON.stringify(result, null, 1), "utf8");
  console.log("BENCH_DONE accounts=" + result.accounts.length + " ok=" + result.ok);
}
"""


def load_accounts():
    p = Path(CFG["data_dir"]) / "benchmark-accounts.json"
    raw = None
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                raw = raw.get("accounts") or []
        except Exception as e:
            print("[benchmarks] benchmark-accounts.json 读取失败:", e)
            raw = None
    if raw is None:
        raw = list(CFG.get("benchmark_accounts") or [])
    out = []
    for a in raw if isinstance(raw, list) else []:
        if not isinstance(a, dict):
            continue
        plat = PLAT_ALIASES.get(str(a.get("platform") or "").strip().lower()) or PLAT_ALIASES.get(str(a.get("platform") or "").strip())
        if not plat:
            continue
        url = str(a.get("url") or "").strip()
        handle = str(a.get("handle") or "").strip().lstrip("@")
        if plat == "x" and not handle and url:
            m = re.search(r"(?:x|twitter)\.com/@?([A-Za-z0-9_]+)", url)
            handle = m.group(1) if m else ""
        out.append({"platform": plat, "name": str(a.get("name") or handle or url)[:40], "url": url,
                    "handle": handle, "tab": str(a.get("tab") or "answers"), "note": str(a.get("note") or "")[:60]})
    return out


def parse_count(s):
    m = re.match(r"^\s*([\d.]+)\s*([万千wWkK]?)", str(s or ""))
    if not m:
        return 0
    n = float(m.group(1))
    u = m.group(2).lower()
    if u in ("万", "w"):
        n *= 10000
    elif u in ("千", "k"):
        n *= 1000
    return int(n)


def fetch_x_accounts(accounts):
    """X 对标抓取 v1 暂未支持（muse-xkit 抓主页作品不稳定），直接给出明确提示。"""
    outs = []
    for acc in accounts:
        outs.append({"platform": "x", "name": acc.get("name", ""), "url": acc.get("url", ""), "ok": False,
                     "error": "X 对标暂未支持（v1 支持 B站 / 知乎 / 小红书主页）", "items": []})
    return outs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=dt.datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--reuse", action="store_true", help="复用已有 benchmarks-raw.json，不重新抓")
    args = ap.parse_args()
    day = args.day
    snap = Path(CFG["data_dir"]) / "原始快照" / day
    snap.mkdir(parents=True, exist_ok=True)
    out_json = snap / "benchmarks-raw.json"
    accounts = load_accounts()
    started = time.time()
    if args.reuse and out_json.exists():
        prev = json.loads(out_json.read_text(encoding="utf-8"))
        print("[benchmarks] reuse", out_json)
        return
    if not accounts:
        doc = {"day": day, "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
               "configured": 0, "ok": True, "accounts": [], "errors": [], "secs": 0.0}
        out_json.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
        print("[benchmarks] 未配置对标账号（benchmark_accounts / benchmark-accounts.json 都是空），跳过")
        return

    ego_accounts = [a for a in accounts if a["platform"] != "x"]
    x_accounts = [a for a in accounts if a["platform"] == "x"]
    recs = []
    if ego_accounts:
        per = max(1, min(20, int(CFG.get("benchmark_per_account", 6) or 6)))
        cfg = {"accounts": ego_accounts, "spaceId": int(CFG.get("xhs_space_id", 3)), "perAccount": per,
               "profileHint": CFG.get("xhs_profile_hint", "EDGE"), "outPath": str(out_json).replace("\\", "/")}
        js_path = snap / "_benchmarks_run.mjs"
        js_path.write_text(NODE_TEMPLATE.replace("__CFG__", json.dumps(cfg, ensure_ascii=False)), encoding="utf-8")
        try:
            p = subprocess.run(["ego-browser", "nodejs", "-e", "await import('file:///" + str(js_path).replace("\\", "/") + "')"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
            (snap / "benchmarks-fetch.log").write_text(((p.stdout or "") + "\n" + (p.stderr or "")).strip(), encoding="utf-8")
        except Exception as e:
            (snap / "benchmarks-fetch.log").write_text(f"ERROR {type(e).__name__}: {e}", encoding="utf-8")
        if out_json.exists():
            try:
                ego_doc = json.loads(out_json.read_text(encoding="utf-8"))
                recs.extend(ego_doc.get("accounts") or [])
            except Exception:
                pass
    if x_accounts:
        recs.extend(fetch_x_accounts(x_accounts))

    # 归一化：算数值 metric、过滤空项
    per = max(1, min(20, int(CFG.get("benchmark_per_account", 6) or 6)))
    for r in recs:
        items = []
        for it in r.get("items") or []:
            it["metric"] = int(it.get("metric") if it.get("metric") is not None else parse_count(it.get("metric_text")))
            if it.get("title") and it.get("url"):
                items.append(it)
        r["items"] = items[:per]
        r["ok"] = bool(r.get("ok") and items)
    ok_any = any(r.get("ok") for r in recs)
    doc = {"day": day, "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
           "configured": len(accounts), "ok": ok_any, "accounts": recs,
           "errors": [f"{r.get('name') or r.get('url')}: {r.get('error')}" for r in recs if not r.get("ok") and r.get("error")],
           "secs": round(time.time() - started, 1)}
    out_json.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[benchmarks] accounts={len(recs)} ok={sum(1 for r in recs if r.get('ok'))} items={sum(len(r.get('items') or []) for r in recs)} secs={doc['secs']}")
    for r in recs:
        print(f"  - {r.get('platform')} {r.get('name')}: ok={r.get('ok')} items={len(r.get('items') or [])} {r.get('error','')[:60]}")


if __name__ == "__main__":
    main()
