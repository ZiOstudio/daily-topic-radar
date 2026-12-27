# -*- coding: utf-8 -*-
"""[INPUT] 配置 radar_config.CFG：zhihu_enabled / zhihu_keywords / zhihu_max_items / zhihu_space_id / ego 浏览器已登录知乎（EDGE 空间）
[OUTPUT] 数据目录 原始快照\\<日期>\\zhihu-questions-raw.json —— 知乎搜索到的 AI 相关问题（标题、链接、赞同数、评论数、命中关键词）
[POS] 每日选题雷达的“知乎提问”源：经 ego-browser 真人式打开知乎搜索页，收集问题链接；不绕验证，失败只降级
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md；问题标题只是需求线索，不是事实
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

DEFAULT_KEYWORDS = ["AI怎么用", "零基础学AI", "AI工具推荐", "AI做PPT", "AI副业", "DeepSeek怎么用"]

# 由 Python 生成、交给 ego-browser nodejs 执行（打开知乎搜索页 → 读问题链接 + 赞同/评论数）
NODE_TEMPLATE = r"""
const CFG = __CFG__;
const fs = await import("node:fs/promises");
const result = { ok: false, blocked: false, keywords: [], items: [], errors: [], started: new Date().toISOString() };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let task, page;
try {
  const spaces = await listTaskSpaces();
  const entry = spaces.find((s) => s.id === CFG.spaceId) || spaces.find((s) => s.profileName === CFG.profileHint);
  if (!entry) throw new Error("未找到 ego 空间 id=" + CFG.spaceId);
  task = entry.ownership === "user" ? await claimTaskSpace(entry.id) : await useTaskSpace(entry.id);
  page = await task.newPage();
  for (const kw of CFG.keywords) {
    const url = "https://www.zhihu.com/search?type=content&q=" + encodeURIComponent(kw);
    try {
      try { await page.goto(url); } catch (e) { await sleep(1200); try { await page.goto(url); } catch (e2) {} }
      await page.waitForFunction(() => document.querySelectorAll("a[href*='/question/']").length > 2, undefined, { timeout: 15000 }).catch(() => {});
      await sleep(900 + Math.random() * 700);
      const snap = await page.evaluate(() => {
        const body = (document.body.innerText || "").slice(0, 600);
        const seen = new Map();
        for (const c of document.querySelectorAll(".SearchResult-Card, .ContentItem")) {
          const a = c.querySelector("a[href*='/question/']");
          if (!a) continue;
          const m = (a.getAttribute("href") || "").match(/\/question\/(\d+)/);
          if (!m) continue;
          const title = (a.innerText || "").replace(/\s+/g, " ").trim();
          if (!title) continue;
          const text = (c.innerText || "").replace(/\s+/g, " ");
          const mv = text.match(/赞同\s*(\d+)/);
          const old = seen.get(m[1]);
          const votes = mv ? parseInt(mv[1], 10) : (old ? old.votes : 0);
          if (!old || votes > old.votes) seen.set(m[1], { qid: m[1], title, votes });
        }
        for (const a of document.querySelectorAll("a[href*='/question/']")) {
          const m = (a.getAttribute("href") || "").match(/\/question\/(\d+)/);
          if (!m || seen.has(m[1])) continue;
          const t = (a.innerText || "").replace(/\s+/g, " ").trim();
          if (t && t.length >= 4) seen.set(m[1], { qid: m[1], title: t, votes: 0 });
        }
        return { body, items: [...seen.values()].slice(0, 30) };
      });
      if (snap.items.length === 0) {
        if (/验证|安全验证|请登录|登录后/.test(snap.body)) { result.blocked = true; result.errors.push(kw + ": 触发验证/登录墙"); break; }
        result.errors.push(kw + ": 没加载出知乎问题");
        continue;
      }
      result.keywords.push(kw);
      for (const it of snap.items) result.items.push(Object.assign({ keyword: kw }, it));
    } catch (e) {
      result.errors.push(kw + ": " + String(e).slice(0, 160));
    }
  }
  result.ok = result.items.length > 0;
} catch (e) {
  result.errors.push("FATAL: " + String(e).slice(0, 300));
} finally {
  try { if (page) await page.close(); } catch (e) {}
  try { if (task) await task.finish({ keep: [] }); } catch (e) {}
  result.finished = new Date().toISOString();
  await fs.writeFile(CFG.outPath, JSON.stringify(result, null, 1), "utf8");
  console.log("ZHIHU_DONE items=" + result.items.length + " errors=" + result.errors.length + " blocked=" + result.blocked);
}
"""


def aggregate(hits, keywords):
    by_qid = {}
    for h in hits:
        qid = str(h.get("qid") or "")
        title = re.sub(r"\s+", " ", h.get("title") or "").strip()
        if not qid or not title:
            continue
        kw = h.get("keyword") or ""
        cur = by_qid.setdefault(qid, {"qid": qid, "title": title, "votes": 0, "keywords": []})
        cur["votes"] = max(cur["votes"], int(h.get("votes") or 0))
        if kw and kw not in cur["keywords"]:
            cur["keywords"].append(kw)
        if len(title) < len(cur["title"]):
            cur["title"] = title
    out = []
    for q in by_qid.values():
        q["url"] = "https://www.zhihu.com/question/" + q["qid"]
        out.append(q)
    out.sort(key=lambda x: (-len(x["keywords"]), -x["votes"]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=dt.datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--reuse", action="store_true", help="复用已有 zhihu-questions-raw.json 的命中，只重新聚合，不开浏览器")
    args = ap.parse_args()
    day = args.day
    snap = Path(CFG["data_dir"]) / "原始快照" / day
    snap.mkdir(parents=True, exist_ok=True)
    out_json = snap / "zhihu-questions-raw.json"

    keywords = list(CFG.get("zhihu_keywords") or DEFAULT_KEYWORDS)
    started = time.time()
    if args.reuse and out_json.exists():
        prev = json.loads(out_json.read_text(encoding="utf-8"))
        scraper = {"ok": prev.get("ok", False), "blocked": prev.get("blocked", False),
                   "keywords": prev.get("keywords_done") or [], "items": prev.get("hits") or [],
                   "errors": prev.get("errors") or []}
    else:
        cfg = {
            "keywords": keywords,
            "spaceId": int(CFG.get("zhihu_space_id", 2)),
            "profileHint": CFG.get("zhihu_profile_hint", "EDGE"),
            "outPath": str(out_json).replace("\\", "/"),
        }
        js_path = snap / "_zhihu_run.mjs"
        js_path.write_text(NODE_TEMPLATE.replace("__CFG__", json.dumps(cfg, ensure_ascii=False)), encoding="utf-8")
        try:
            p = subprocess.run(["ego-browser", "nodejs", "-e", "await import('file:///" + str(js_path).replace("\\", "/") + "')"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=420)
            slog = ((p.stdout or "") + "\n" + (p.stderr or "")).strip()
        except Exception as e:
            slog = f"ERROR {type(e).__name__}: {e}"
        (snap / "zhihu-fetch.log").write_text(slog, encoding="utf-8")
        scraper = {}
        if out_json.exists():
            try:
                scraper = json.loads(out_json.read_text(encoding="utf-8"))
            except Exception:
                scraper = {}

    hits = scraper.get("items") or []
    questions = aggregate(hits, keywords)
    doc = {
        "day": day,
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "ok": bool(scraper.get("ok")) and len(questions) > 0,
        "blocked": bool(scraper.get("blocked")),
        "keywords": keywords,
        "keywords_done": scraper.get("keywords") or [],
        "questions_total": len(questions),
        "questions": questions[: int(CFG.get("zhihu_max_items", 20))],
        "hits": hits,
        "errors": scraper.get("errors") or [],
        "secs": round(time.time() - started, 1),
    }
    out_json.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[zhihu] ok={doc['ok']} blocked={doc['blocked']} kw={len(doc['keywords_done'])}/{len(keywords)} "
          f"questions={len(doc['questions'])} total={doc['questions_total']} secs={doc['secs']}")
    for q in doc["questions"][:10]:
        print(f"  Q: {q['title'][:60]} | 赞同{q['votes']} | 跨{len(q['keywords'])}个关键词 | {q['url']}")
    if doc["errors"]:
        print("  errors:", "; ".join(doc["errors"][:4]))


if __name__ == "__main__":
    main()
