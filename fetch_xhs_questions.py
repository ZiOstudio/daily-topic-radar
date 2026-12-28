# -*- coding: utf-8 -*-
"""[INPUT] 配置 radar_config.CFG：xhs_enabled / xhs_keywords / xhs_notes_per_keyword / xhs_space_id / ego 浏览器已登录小红书（EDGE 空间）
[OUTPUT] 数据目录 原始快照\\<日期>\\xhs-raw.json —— 小红书 AI 相关笔记 + 评论（提取出评论里的提问和“大家都在搜”）
[POS] 每日选题雷达的“小红书·小白在问”源：经 ego-browser 真人式操作（搜索→点笔记→读评论），不直连深链、不绕验证；失败只降级
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md；评论/标题只是线索，不是事实
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import time
from pathlib import Path

from radar_config import CFG

DEFAULT_KEYWORDS = ["AI怎么用", "零基础学AI", "AI工具推荐", "AI做PPT", "AI副业", "DeepSeek怎么用"]

# 由 Python 生成、交给 ego-browser nodejs 执行（用真人点击：搜关键词 → 点笔记卡片 → 读评论区）
NODE_TEMPLATE = r"""
const CFG = __CFG__;
const fs = await import("node:fs/promises");
const result = { ok: false, blocked: false, keywords: [], notes: [], related: {}, errors: [], started: new Date().toISOString() };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let task, page;
try {
  const spaces = await listTaskSpaces();
  const siteRe = new RegExp(CFG.sitePattern, "i");
  const byTabs = spaces.find((s) => (s.recentTabTitles || []).some((t) => siteRe.test(t)));
  const entry = byTabs || spaces.find((s) => s.id === CFG.spaceId) || spaces.find((s) => s.profileName === CFG.profileHint);
  if (!entry) throw new Error("未找到 ego 空间 id=" + CFG.spaceId);
  task = entry.ownership === "user" ? await claimTaskSpace(entry.id) : await useTaskSpace(entry.id);
  page = await task.newPage();
  for (const kw of CFG.keywords) {
    const searchUrl = "https://www.xiaohongshu.com/search_result/?keyword=" + encodeURIComponent(kw) + "&source=web_explore_feed&type=51";
    try {
      await page.goto(searchUrl);
      await page.waitForFunction(() => document.querySelectorAll("section.note-item").length > 3, undefined, { timeout: 15000 }).catch(() => {});
      await sleep(900 + Math.random() * 700);
      const snap = await page.evaluate(() => {
        const cards = [...document.querySelectorAll("section.note-item")].filter((c) => c.getClientRects().length > 0);
        const related = [...document.querySelectorAll(".query-note-item")].map((e) => (e.innerText || "").trim()).filter(Boolean);
        return {
          body: (document.body.innerText || "").slice(0, 500),
          related,
          cards: cards.map((c, i) => ({
            i,
            title: (((c.querySelector(".footer .title span") || c.querySelector(".title") || {}).innerText) || "").trim(),
            author: (((c.querySelector(".author .name") || c.querySelector(".name") || {}).innerText) || "").trim(),
            like: (((c.querySelector(".like-wrapper .count") || c.querySelector(".like-wrapper") || {}).innerText) || "").trim(),
            noteId: c.getAttribute("data-note-id") || "",
          })),
        };
      });
      if (snap.cards.length === 0) {
        if (/验证|安全验证|请登录|登录后/.test(snap.body)) { result.blocked = true; result.errors.push(kw + ": 触发验证/登录墙"); break; }
        result.errors.push(kw + ": 没加载出笔记卡片");
        continue;
      }
      result.related[kw] = snap.related;
      result.keywords.push(kw);
      const nTake = Math.min(CFG.notesPerKeyword, snap.cards.length);
      for (let n = 0; n < nTake; n++) {
        const meta = snap.cards[n] || {};
        try {
          const tagged = await page.evaluate(({ idx }) => {
            const cards = [...document.querySelectorAll("section.note-item")].filter((c) => c.getClientRects().length > 0);
            const c = cards[idx];
            if (!c) return false;
            c.querySelectorAll("[data-xhs-pick]").forEach((e) => e.removeAttribute("data-xhs-pick"));
            const a = c.querySelector("a.title") || c.querySelector('a[href*="/search_result/"]');
            if (!a) return false;
            a.setAttribute("data-xhs-pick", "1");
            return true;
          }, { idx: n });
          if (!tagged) { result.errors.push(kw + " #" + n + ": 卡片没找到"); continue; }
          await page.click('[data-xhs-pick="1"]');
          await page.waitForFunction(() => location.href.includes("/explore/") || document.querySelectorAll(".comment-item").length > 0, undefined, { timeout: 9000 }).catch(() => {});
          await page.waitForFunction(() => document.querySelectorAll(".comment-item").length > 0, undefined, { timeout: 7000 }).catch(() => {});
          await sleep(1000 + Math.random() * 900);
          const detail = await page.evaluate(() => {
            const items = [...document.querySelectorAll(".comment-item")];
            const pickTxt = (root, sels) => { for (const s of sels) { const el = root.querySelector(s); if (el && (el.innerText || "").trim()) return el.innerText.replace(/\s+/g, " ").trim(); } return ""; };
            return {
              url: (location.href || "").slice(0, 220),
              noteTitle: (document.title || "").replace(/\s*-\s*小红书\s*$/, "").trim(),
              desc: pickTxt(document, ["#detail-desc", ".note-content .desc", ".note-content"]).slice(0, 300),
              comments: items.slice(0, window.__CFG_MAX_COMMENTS || 99).map((c) => ({
                author: pickTxt(c, [".name", ".author-wrapper .name"]),
                text: pickTxt(c, [".content .note-text", ".note-text", ".content"]).slice(0, 300),
                like: pickTxt(c, [".like-wrapper .count", ".like-wrapper"]),
                sub: c.classList.contains("comment-item-sub"),
              })),
            };
          });
          const cs = detail.comments.slice(0, CFG.maxCommentsPerNote);
          result.notes.push({ keyword: kw, title: detail.noteTitle || meta.title, author: meta.author, like: meta.like, noteId: meta.noteId, url: detail.url, desc: detail.desc, comments: cs });
          await page.goto(searchUrl);
          await page.waitForFunction(() => document.querySelectorAll("section.note-item").length > 3, undefined, { timeout: 12000 }).catch(() => {});
          await sleep(700 + Math.random() * 600);
        } catch (e) {
          result.errors.push(kw + " #" + n + ": " + String(e).slice(0, 160));
          try {
            await page.goto(searchUrl);
            await page.waitForFunction(() => document.querySelectorAll("section.note-item").length > 3, undefined, { timeout: 10000 }).catch(() => {});
          } catch (e2) {}
        }
      }
    } catch (e) {
      result.errors.push(kw + ": " + String(e).slice(0, 160));
    }
  }
  result.ok = result.notes.length > 0;
} catch (e) {
  result.errors.push("FATAL: " + String(e).slice(0, 300));
} finally {
  try { if (page) await page.close(); } catch (e) {}
  try { if (task) await task.finish({ keep: [] }); } catch (e) {}
  result.finished = new Date().toISOString();
  await fs.writeFile(CFG.outPath, JSON.stringify(result, null, 1), "utf8");
  console.log("XHS_DONE notes=" + result.notes.length + " errors=" + result.errors.length + " blocked=" + result.blocked);
}
"""

QUESTION_RE = re.compile(
    r"[?？]|怎么|为什么|如何|哪些|哪个|哪里|在哪|有没有|能不能|可不可以|可以吗|行不行|是不是|请问|求推荐|求问|求助|想问|问一下|多少|谁有|谁知道|吗(?:$|[，,。！!])")
BLACK_START = re.compile(r"^(?:我觉得|确实|作为|之前|一直|我也是|这个|它|那|可以|对|好|哈哈|有对应)")
NOISE_RE = re.compile(r"(这话|挺没|还有人在|怎么现在|笑死|真让人)")
# 求助/真问题信号：命中越多，排序权重越高（加在点赞数上）
HELP_RE = re.compile(
    r"求推荐|求问|求助|想问|问一下|请问|有没有|能不能|可不可以|可以吗|行不行|是不是|怎么|如何|为什么|咋|"
    r"哪些|哪个|哪里|在哪|多少|谁有|谁知道|推荐|哪款|好用吗|靠谱吗|值得|怎么买|怎么弄|怎么学|怎么用|"
    r"报错|失败|找不到|用不了|不行|教程|怎么选|区别|支持|能用吗|能吗|吗(?:$|[，,。！!])")
# 玩梗、反问、吐槽、附和：不是真提问，直接过滤
RHETORIC_RE = re.compile(
    r"真的假的|真的吗|假的吧|不会吧|不是吧|怎么可能|笑死|绷不住|典中典|就这|这也行|这也能|这都要|"
    r"你怎么不|谁不会|谁不知道|你猜|我笑了|啊这|呵呵|离谱|太离谱|同问|蹲一个|有人吗|怎么说呢|怎么说|"
    r"又在|还敢|谁还|不就|难道|不香吗|没有必要|不该|活该|我服了|绝了|哈哈")


def help_score(text):
    """求助句式命中数：用来给评论提问加权重（真的在问怎么用/求推荐/有没有/哪里找）。"""
    return len(set(HELP_RE.findall(text or "")))


def to_int(s):
    s = (s or "").strip()
    m = re.match(r"^([\d.]+)\s*([万千kKwW]?)", s)
    if not m:
        return 0
    n = float(m.group(1))
    u = m.group(2).lower()
    if u == "万":
        n *= 10000
    elif u == "千":
        n *= 1000
    elif u in ("k",):
        n *= 1000
    elif u == "w":
        n *= 10000
    return int(n)


def is_question(text):
    t = (text or "").strip()
    if len(t) < 5 or len(t) > 120:
        return False
    if len(re.sub(r"[\W_]+", "", t)) < 4:
        return False
    if NOISE_RE.search(t):
        return False
    if RHETORIC_RE.search(t):
        return False
    has_qmark = bool(re.search(r"[?？]", t))
    if has_qmark:
        return True
    if len(t) > 35 or BLACK_START.match(t):
        return False
    return bool(QUESTION_RE.search(t))


def clean_comment(text):
    t = re.sub(r"@\S+\s*", "", text or "")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=dt.datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--reuse", action="store_true", help="复用已有 xhs-raw.json 的 notes，只重新过滤提问，不开浏览器")
    args = ap.parse_args()
    day = args.day
    snap = Path(CFG["data_dir"]) / "原始快照" / day
    snap.mkdir(parents=True, exist_ok=True)
    out_json = snap / "xhs-raw.json"

    keywords = list(CFG.get("xhs_keywords") or DEFAULT_KEYWORDS)
    started = time.time()
    if args.reuse and out_json.exists():
        prev = json.loads(out_json.read_text(encoding="utf-8"))
        scraper = {"ok": prev.get("ok", bool(prev.get("notes"))), "blocked": prev.get("blocked", False),
                   "keywords": prev.get("keywords_done") or [], "notes": prev.get("notes") or [],
                   "errors": prev.get("errors") or [], "related": {}}
        for it in prev.get("related_searches") or []:
            w = it.get("word", "")
            for kw in (it.get("keywords") or []):
                scraper["related"].setdefault(kw, []).append(w)
    else:
        cfg = {
            "keywords": keywords,
            "notesPerKeyword": int(CFG.get("xhs_notes_per_keyword", 2)),
            "maxCommentsPerNote": int(CFG.get("xhs_max_comments", 15)),
            "spaceId": int(CFG.get("xhs_space_id", 2)),
            "profileHint": CFG.get("xhs_profile_hint", "EDGE"),
            "sitePattern": "小红书|xiaohongshu",
            "outPath": str(out_json).replace("\\", "/"),
        }
        js_path = snap / "_xhs_run.mjs"
        js_path.write_text(NODE_TEMPLATE.replace("__CFG__", json.dumps(cfg, ensure_ascii=False)), encoding="utf-8")
        exe = "ego-browser"
        try:
            p = subprocess.run([exe, "nodejs", "-e", "await import('file:///" + str(js_path).replace("\\", "/") + "')"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
            slog = ((p.stdout or "") + "\n" + (p.stderr or "")).strip()
        except Exception as e:
            slog = f"ERROR {type(e).__name__}: {e}"
        (snap / "xhs-fetch.log").write_text(slog, encoding="utf-8")
        scraper = {}
        if out_json.exists():
            try:
                scraper = json.loads(out_json.read_text(encoding="utf-8"))
            except Exception:
                scraper = {}

    # 汇总：评论里的提问 + 问题式帖子标题 + 小红书“大家都在搜”
    questions, titles, rel_map = [], {}, {}
    notes = scraper.get("notes") or []
    for note in notes:
        t = (note.get("title") or "").strip()
        nt_like = to_int(note.get("like"))
        if t and QUESTION_RE.search(t):
            prev_t = titles.get(t)
            if not prev_t or nt_like > prev_t["like"]:
                titles[t] = {"text": t, "author": note.get("author", ""), "like": nt_like, "url": note.get("url", ""), "keyword": note.get("keyword", "")}
        for c in note.get("comments") or []:
            txt = clean_comment(c.get("text", ""))
            if not is_question(txt):
                continue
            help_n = help_score(txt)
            questions.append({
                "text": txt, "author": c.get("author", ""), "like": to_int(c.get("like")),
                "help": help_n,
                "note_title": t, "note_url": note.get("url", ""), "note_author": note.get("author", ""),
                "note_like": nt_like, "keyword": note.get("keyword", ""),
            })
    for kw, arr in (scraper.get("related") or {}).items():
        if isinstance(arr, list):
            for w in arr:
                w = (w or "").strip()
                if w:
                    rel_map.setdefault(w, set()).add(kw)
    # 去重评论提问
    seen, q_uniq = set(), []
    for q in sorted(questions, key=lambda x: (x["like"] + 15 * x.get("help", 0), x["like"], x["note_like"]), reverse=True):
        k = re.sub(r"[\s，,。.?？!！]+", "", q["text"].lower())
        if k in seen:
            continue
        seen.add(k)
        q_uniq.append(q)

    doc = {
        "day": day,
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "ok": bool(scraper.get("ok")) and len(notes) > 0,
        "blocked": bool(scraper.get("blocked")),
        "keywords": keywords,
        "keywords_done": scraper.get("keywords") or [],
        "notes_total": len(notes),
        "comments_total": sum(len(n.get("comments") or []) for n in notes),
        "questions": q_uniq[:40],
        "question_titles": sorted(titles.values(), key=lambda x: x["like"], reverse=True)[:20],
        "related_searches": [{"word": w, "keywords": sorted(ks)} for w, ks in rel_map.items()],
        "notes": notes,
        "errors": scraper.get("errors") or [],
        "secs": round(time.time() - started, 1),
    }
    out_json.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[xhs] ok={doc['ok']} blocked={doc['blocked']} kw={len(doc['keywords_done'])}/{len(keywords)} notes={doc['notes_total']} "
          f"comments={doc['comments_total']} questions={len(doc['questions'])} q_titles={len(doc['question_titles'])} "
          f"related={len(doc['related_searches'])} secs={doc['secs']}")
    for q in doc["questions"][:12]:
        print(f"  Q: {q['text'][:70]} | 赞{q['like']} | 来自《{q['note_title'][:26]}》")
    if doc["errors"]:
        print("  errors:", "; ".join(doc["errors"][:4]))


if __name__ == "__main__":
    main()
