# -*- coding: utf-8 -*-
"""[INPUT] 配置 radar_config.CFG：viral_zhihu_* 搜索词与门槛；EGO 浏览器 EDGE 空间（已登录知乎）
[OUTPUT] 数据目录 原始快照\\<日期>\\viral-zhihu-raw.json —— 知乎搜索到的高赞回答/文章（标题、链接、作者、赞同数、摘要、命中关键词）
[POS] “爆款选题”的知乎高赞源：经 ego-browser 真人式打开知乎搜索页，收集高赞回答，供 AI 写成中文选题卡（可转视频/短文/公众号稿）
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md；只读公开页面，不登录任何新账号，不绕验证，失败只降级
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import time
from pathlib import Path

from radar_config import CFG
from viral_history import seen_links, normalize_link

DEFAULT_KEYWORDS = ["AI工具推荐", "AI副业", "AI做PPT", "Claude Code", "AI写作", "DeepSeek怎么用"]

# 由 Python 生成、交给 ego-browser nodejs 执行：打开知乎搜索页 → 读回答/文章卡片（标题、作者、赞同、摘要、链接）
NODE_TEMPLATE = r"""
const CFG = __CFG__;
const fs = await import("node:fs/promises");
const result = { ok: false, blocked: false, keywords: [], answers: [], errors: [], started: new Date().toISOString() };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let task, page;
try {
  // 不碰用户正在用的空间：在指定的浏览器配置里另开一个后台专属空间跑完就关
  const ps = await profiles();
  const prof = ps.find((p) => p.name === CFG.profileHint) || ps.find((p) => p.isDefault) || ps[0];
  if (!prof) throw new Error("找不到可用的 ego 浏览器配置");
  task = await createTaskSpace("radar-zhihu-viral-" + Date.now(), { profileId: prof.id });
  page = task.page("p1");
  for (const kw of CFG.keywords) {
    const url = "https://www.zhihu.com/search?type=content&q=" + encodeURIComponent(kw);
    try {
      try { await page.goto(url); } catch (e) { await sleep(1200); try { await page.goto(url); } catch (e2) {} }
      await page.waitForFunction(() => document.querySelectorAll(".SearchResult-Card, .ContentItem").length > 0, undefined, { timeout: 15000 }).catch(() => {});
      await sleep(900 + Math.random() * 700);
      const snap = await page.evaluate(() => {
        const body = (document.body.innerText || "").slice(0, 500);
        const answers = [];
        for (const card of document.querySelectorAll(".SearchResult-Card")) {
          const rawText = card.innerText || "";
          const flat = rawText.replace(/\s+/g, " ").trim();
          const mv = flat.match(/赞同\s*(\d+)/);
          if (!mv) continue;
          const a = card.querySelector('a[href*="/answer/"]') || card.querySelector('a[href*="zhuanlan.zhihu.com/p/"]');
          if (!a) continue;
          const href = a.getAttribute("href") || "";
          let url = "";
          if (/\/answer\//.test(href)) {
            const m = href.match(/\/question\/(\d+)\/answer\/(\d+)/);
            if (!m) continue;
            url = "https://www.zhihu.com/question/" + m[1] + "/answer/" + m[2];
          } else {
            const m = href.match(/zhuanlan\.zhihu\.com\/p\/(\d+)/);
            if (!m) continue;
            url = "https://zhuanlan.zhihu.com/p/" + m[1];
          }
          const h2 = card.querySelector("h2.ContentItem-title");
          const segs = rawText.split(/\n+/).map((s) => s.replace(/\s+/g, " ").trim()).filter(Boolean);
          let title = h2 ? (h2.innerText || "").replace(/\s+/g, " ").trim() : "";
          let author = "";
          for (const s of segs.slice(h2 ? 1 : 0)) {
            const ma = s.match(/^([^：:]{1,24})[：:]/);
            if (ma && !/赞同|评论|阅读全文|添加评论/.test(ma[1])) { author = ma[1].trim(); break; }
          }
          if (!title) title = segs[0] && segs[0].length <= 60 && !/：/.test(segs[0]) ? segs[0] : flat.slice(0, 60);
          const snippet = flat.replace(title, "").slice(0, 360);
          answers.push({ type: /zhuanlan/.test(url) ? "article" : "answer", title, author, votes: parseInt(mv[1], 10), url, snippet });
        }
        return { body, answers };
      });
      if (snap.answers.length === 0) {
        if (/验证|安全验证|请登录|登录后/.test(snap.body)) { result.blocked = true; result.errors.push(kw + ": 触发验证/登录墙（EDGE 配置空间可能未登录知乎）"); break; }
        result.errors.push(kw + ": 没读到知乎高赞回答卡片");
        continue;
      }
      result.keywords.push(kw);
      for (const an of snap.answers) result.answers.push(Object.assign({ keyword: kw }, an));
    } catch (e) {
      result.errors.push(kw + ": " + String(e).slice(0, 160));
    }
  }
  result.ok = result.answers.length > 0;
} catch (e) {
  result.errors.push("FATAL: " + String(e).slice(0, 300));
} finally {
  try { if (page) await page.close(); } catch (e) {}
  try { if (task) await task.finish({ keep: [] }); } catch (e) {}
  result.finished = new Date().toISOString();
  await fs.writeFile(CFG.outPath, JSON.stringify(result, null, 1), "utf8");
  console.log("ZHIHU_VIRAL_DONE answers=" + result.answers.length + " errors=" + result.errors.length + " blocked=" + result.blocked);
}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=dt.datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--reuse", action="store_true", help="复用已有 viral-zhihu-raw.json，不开浏览器")
    args = ap.parse_args()
    day = args.day
    snap = Path(CFG["data_dir"]) / "原始快照" / day
    snap.mkdir(parents=True, exist_ok=True)
    out_json = snap / "viral-zhihu-raw.json"

    keywords = list(CFG.get("viral_zhihu_keywords") or DEFAULT_KEYWORDS)
    min_votes = int(CFG.get("viral_zhihu_min_votes", 300))
    started = time.time()

    if args.reuse and out_json.exists():
        scraper = json.loads(out_json.read_text(encoding="utf-8"))
        answers = scraper.get("answers") or []
        errs = scraper.get("errors") or []
        blocked = bool(scraper.get("blocked"))
        done = scraper.get("keywords_done") or []
    else:
        cfg = {
            "keywords": keywords,
            "spaceId": int(CFG.get("zhihu_space_id", 2)),
            "profileHint": CFG.get("zhihu_profile_hint", "EDGE"),
            "sitePattern": "知乎|zhihu",
            "outPath": str(out_json).replace("\\", "/"),
        }
        js_path = snap / "_zhihu_viral_run.mjs"
        js_path.write_text(NODE_TEMPLATE.replace("__CFG__", json.dumps(cfg, ensure_ascii=False)), encoding="utf-8")
        try:
            p = subprocess.run(["ego-browser", "nodejs", "-e", "await import('file:///" + str(js_path).replace("\\", "/") + "')"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=420)
            slog = ((p.stdout or "") + "\n" + (p.stderr or "")).strip()
        except Exception as e:  # noqa: BLE001
            slog = f"ERROR {type(e).__name__}: {e}"
        (snap / "zhihu-viral-fetch.log").write_text(slog, encoding="utf-8")
        scraper = {}
        if out_json.exists():
            try:
                scraper = json.loads(out_json.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                scraper = {}
        answers = scraper.get("answers") or []
        errs = scraper.get("errors") or []
        blocked = bool(scraper.get("blocked"))
        done = scraper.get("keywords") or []

    # 去重聚合：同一链接取最高赞同，合并关键词
    by_url = {}
    for a in answers:
        url = (a.get("url") or "").strip()
        if not url:
            continue
        cur = by_url.setdefault(url, {"type": a.get("type") or "answer", "title": a.get("title") or "",
                                      "author": a.get("author") or "", "votes": 0, "url": url,
                                      "snippet": a.get("snippet") or "", "keywords": []})
        cur["votes"] = max(cur["votes"], int(a.get("votes") or 0))
        if not cur["snippet"] and a.get("snippet"):
            cur["snippet"] = a["snippet"]
        kw = a.get("keyword") or ""
        if kw and kw not in cur["keywords"]:
            cur["keywords"].append(kw)
    items = sorted([v for v in by_url.values() if v["votes"] >= min_votes], key=lambda x: -x["votes"])
    # 跨周去重：往期卡片出现过的 + 已采纳的链接不再推
    seen = seen_links(Path(CFG["data_dir"]), day)
    before = len(items)
    items = [it for it in items if normalize_link(it.get("url")) not in seen]
    skipped_repeat = before - len(items)
    doc = {
        "day": day,
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "ok": bool(items) and not blocked,
        "blocked": blocked,
        "keywords": keywords,
        "keywords_done": done,
        "thresholds": {"min_votes": min_votes},
        "answers_total": len(by_url),
        "kept": len(items),
        "skipped_repeat": skipped_repeat,
        "items": items,
        "answers": answers[:300],
        "errors": errs,
        "secs": round(time.time() - started, 1),
    }
    out_json.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[zhihu-viral] ok={doc['ok']} blocked={blocked} kw={len(done)}/{len(keywords)} answers={len(by_url)} kept={len(items)} skipped_repeat={skipped_repeat} secs={doc['secs']}")
    for it in items[:20]:
        print(f"  {it['votes']}赞 | {it['type']} | {it['author']} | {it['title'][:50]} | {it['url']}")
    if errs:
        print("  errors:", "; ".join(errs[:4]))


if __name__ == "__main__":
    main()
