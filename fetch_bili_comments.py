# -*- coding: utf-8 -*-
"""[INPUT] 配置 radar_config.CFG：bili_comments_enabled / bili_comment_keywords / bili_videos_per_keyword / bili_comments_pages / bili_space_id / ego 浏览器已登录B站（EDGE 空间）
[OUTPUT] 数据目录 原始快照\\<日期>\\bili-comments-raw.json —— B站 AI 教程视频评论区（筛出的提问、视频信息）
[POS] 每日选题雷达的“B站·评论区在问”源：经 ego-browser 打开 B站搜索页 → 打开 AI 视频页 → 用页面登录态读评论接口（不绕验证，失败只降级）
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md；评论只是用户原话线索，不是事实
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

NODE_TEMPLATE = r"""
const CFG = __CFG__;
const fs = await import("node:fs/promises");
const result = { ok: false, blocked: false, keywords: [], videos: [], errors: [], started: new Date().toISOString() };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let task, page;
async function go(url) {
  for (let i = 0; i < 3; i++) {
    try { await page.goto(url); return true; } catch (e) { await sleep(1500 + i * 1200); }
  }
  return false;
}
try {
  const spaces = await listTaskSpaces();
  const siteRe = new RegExp(CFG.sitePattern, "i");
  const byTabs = spaces.find((s) => (s.recentTabTitles || []).some((t) => siteRe.test(t)));
  const entry = byTabs || spaces.find((s) => s.id === CFG.spaceId) || spaces.find((s) => s.profileName === CFG.profileHint);
  if (!entry) throw new Error("未找到 ego 空间 id=" + CFG.spaceId);
  task = entry.ownership === "user" ? await claimTaskSpace(entry.id) : await useTaskSpace(entry.id);
  page = await task.newPage();
  for (const kw of CFG.keywords) {
    const searchUrl = "https://search.bilibili.com/all?keyword=" + encodeURIComponent(kw);
    try {
      await go(searchUrl);
      await page.waitForFunction(() => document.querySelectorAll("a[href*='/video/BV']").length > 0, undefined, { timeout: 15000 }).catch(() => {});
      await sleep(1000 + Math.random() * 700);
      const snap = await page.evaluate(() => {
        const body = (document.body.innerText || "").slice(0, 500);
        const seen = new Map();
        for (const a of document.querySelectorAll("a[href*='/video/BV']")) {
          const m = (a.getAttribute("href") || "").match(/\/video\/(BV[0-9A-Za-z]+)/);
          if (!m) continue;
          const card = a.closest(".bili-video-card") || a.closest("[class*='video-card']") || a.parentElement;
          const tEl = card && (card.querySelector("h3") || card.querySelector(".bili-video-card__info--tit"));
          const title = (((tEl && tEl.innerText) || a.innerText || "")).replace(/\s+/g, " ").trim().slice(0, 100);
          if (m[1] && title && !seen.has(m[1])) seen.set(m[1], { bvid: m[1], title });
        }
        const all = [...seen.values()];
        // 只留 AI 相关标题（防止“AI副业”搜出的 Excel 教程混进小白在看/评论）
        const aiRe = /AI|人工智能|大模型|智能体|Agent|AIGC|DeepSeek|Claude|GPT|Gemini|Grok|Kimi|通义|文心|豆包|即梦|可灵|Cursor|Copilot|OpenAI|Anthropic|提示词/i;
        const rel = all.filter((v) => aiRe.test(v.title));
        return { body, videos: (rel.length ? rel : all).slice(0, 12), aiMatched: rel.length };
      });
      if (snap.videos.length === 0) {
        if (/验证|安全验证|请登录|异常|访问频繁/.test(snap.body)) { result.blocked = true; result.errors.push(kw + ": 触发验证/登录墙"); break; }
        result.errors.push(kw + ": 没加载出视频卡片");
        continue;
      }
      result.keywords.push(kw);
      const take = Math.min(CFG.videosPerKeyword, snap.videos.length);
      for (let n = 0; n < take; n++) {
        const v = snap.videos[n];
        const vurl = "https://www.bilibili.com/video/" + v.bvid;
        try {
          await go(vurl);
          await page.waitForFunction(() => window.__INITIAL_STATE__ && window.__INITIAL_STATE__.aid, undefined, { timeout: 15000 }).catch(() => {});
          await sleep(1200 + Math.random() * 900);
          const data = await page.evaluate(async ({ maxPages, maxComments }) => {
            const st = window.__INITIAL_STATE__ || {};
            const aid = st.aid;
            if (!aid) return { ok: false, error: "页面没拿到 aid" };
            const vd = st.videoData || {};
            const stat = vd.stat || {};
            const out = { ok: true, aid: String(aid), comments: [], codes: [], error: "",
              video: { title: (vd.title || document.title || "").replace(/_哔哩哔哩_bilibili\s*$/, ""),
                       owner: (vd.owner && vd.owner.name) || "", view: stat.view || 0, like: stat.like || 0,
                       reply: stat.reply || 0, favorite: stat.favorite || 0, pubdate: vd.pubdate || 0 } };
            let next = 0;
            for (let p = 0; p < maxPages; p++) {
              const resp = await fetch("https://api.bilibili.com/x/v2/reply/main?type=1&oid=" + aid + "&mode=3&next=" + next, { credentials: "include" });
              const j = await resp.json();
              out.codes.push(j.code);
              if (j.code !== 0 || !j.data) { if (p === 0) out.error = (j.message || ("code " + j.code)); break; }
              const replies = j.data.replies || [];
              for (const r of replies) {
                if (out.comments.length >= maxComments) break;
                out.comments.push({ rpid: String(r.rpid), text: (r.content && r.content.message) || "", like: r.like || 0, author: (r.member && r.member.uname) || "", is_sub: false });
                for (const sr of (r.replies || [])) {
                  if (out.comments.length >= maxComments) break;
                  out.comments.push({ rpid: String(sr.rpid), text: (sr.content && sr.content.message) || "", like: sr.like || 0, author: (sr.member && sr.member.uname) || "", is_sub: true });
                }
              }
              const cursor = j.data.cursor || {};
              if (cursor.is_end || !cursor.next || cursor.next <= next) break;
              next = cursor.next;
              await new Promise((r) => setTimeout(r, 500 + Math.random() * 600));
            }
            if (out.comments.length === 0 && !out.error) out.error = "接口返回 0 条评论（可能风控/未登录/视频关闭评论）";
            out.ok = out.comments.length > 0;
            return out;
          }, { maxPages: CFG.commentsPages, maxComments: CFG.maxCommentsPerVideo });
          if (data.ok) {
            const vinfo = data.video || {};
            result.videos.push({ keyword: kw, bvid: v.bvid, aid: data.aid, title: v.title, url: vurl,
              owner: vinfo.owner || "", view: vinfo.view || 0, like: vinfo.like || 0, reply: vinfo.reply || 0,
              favorite: vinfo.favorite || 0, comments: data.comments });
          } else {
            result.errors.push(kw + " " + v.bvid + ": " + (data.error || "没拿到评论"));
          }
          await sleep(500 + Math.random() * 500);
        } catch (e) {
          result.errors.push(kw + " " + v.bvid + ": " + String(e).slice(0, 140));
        }
        // 回到搜索结果，准备下一篇（从搜索页点进去更接近真人，但直接打开下一视频也更省时；这里回搜索页）
        try { await go(searchUrl); await sleep(600 + Math.random() * 500); } catch (e) {}
      }
    } catch (e) {
      result.errors.push(kw + ": " + String(e).slice(0, 160));
    }
  }
  result.ok = result.videos.length > 0;
} catch (e) {
  result.errors.push("FATAL: " + String(e).slice(0, 300));
} finally {
  try { if (page) await page.close(); } catch (e) {}
  try { if (task) await task.finish({ keep: [] }); } catch (e) {}
  result.finished = new Date().toISOString();
  await fs.writeFile(CFG.outPath, JSON.stringify(result, null, 1), "utf8");
  console.log("BILI_COMMENTS_DONE videos=" + result.videos.length + " errors=" + result.errors.length + " blocked=" + result.blocked);
}
"""

QUESTION_RE = re.compile(
    r"[?？]|怎么|为什么|如何|哪些|哪个|哪里|在哪|有没有|能不能|可不可以|可以吗|行不行|是不是|请问|求推荐|求问|求助|想问|问一下|多少|谁有|谁知道|吗(?:$|[，,。！!])")
BLACK_START = re.compile(r"^(?:我觉得|确实|作为|之前|一直|我也是|这个|它|那|可以|对|好|哈哈|有对应|看完|不是|学习过程中|AI不要太|这么好的|真假的|这很多|看看我|这评论区|会了吗|这么干|这类视频|你干了啥|自己破解|中转站|港卡|这说的)")
NOISE_RE = re.compile(r"(月入|月支出|考你|不开充电|活人|中转站|自营号池|https?://|www\.|加我|私信我|这很多吗|也就几毛钱)")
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


def is_question(text):
    t = (text or "").strip()
    if len(t) < 5 or len(t) > 120:
        return False
    if len(re.sub(r"[\W_]+", "", t)) < 4:
        return False
    if NOISE_RE.search(t) or BLACK_START.match(t):
        return False
    if RHETORIC_RE.search(t):
        return False
    has_qmark = bool(re.search(r"[?？]", t))
    if has_qmark:
        return True
    if len(t) > 35:
        return False
    return bool(QUESTION_RE.search(t))


def clean_comment(text):
    t = re.sub(r"@\S+\s*", "", text or "")
    t = re.sub(r"^\s*回复\s*[:：]\s*", "", t)
    t = re.sub(r"\[[^\[\]]{1,8}\]", "", t)  # B站表情标签，如 [支持]
    t = re.sub(r"\s+", " ", t).strip()
    return t


def build_doc(scraper, day, keywords, started):
    videos = scraper.get("videos") or []
    questions, seen = [], set()
    for v in videos:
        vtitle = re.sub(r"_哔哩哔哩_bilibili\s*$", "", v.get("title") or "").strip()
        for c in v.get("comments") or []:
            txt = clean_comment(c.get("text", ""))
            if not is_question(txt):
                continue
            k = re.sub(r"[\s，,。.?？!！]+", "", txt.lower())
            if k in seen:
                continue
            seen.add(k)
            help_n = help_score(txt)
            questions.append({
                "text": txt, "like": int(c.get("like") or 0), "author": c.get("author", ""),
                "help": help_n,
                "is_sub": bool(c.get("is_sub")), "video_title": vtitle,
                "video_url": v.get("url", ""), "bvid": v.get("bvid", ""), "keyword": v.get("keyword", ""),
            })
    questions.sort(key=lambda x: (x["like"] + 15 * x.get("help", 0), x["like"]), reverse=True)
    return {
        "day": day,
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "ok": bool(scraper.get("ok")) and len(videos) > 0,
        "blocked": bool(scraper.get("blocked")),
        "keywords": keywords,
        "keywords_done": scraper.get("keywords") or [],
        "videos_total": len(videos),
        "comments_total": sum(len(v.get("comments") or []) for v in videos),
        "questions": questions[:40],
        "videos": videos,
        "errors": scraper.get("errors") or [],
        "secs": round(time.time() - started, 1),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=dt.datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--reuse", action="store_true", help="复用已有 bili-comments-raw.json 的视频评论，只重新过滤提问，不开浏览器")
    args = ap.parse_args()
    day = args.day
    snap = Path(CFG["data_dir"]) / "原始快照" / day
    snap.mkdir(parents=True, exist_ok=True)
    out_json = snap / "bili-comments-raw.json"

    keywords = list(CFG.get("bili_comment_keywords") or DEFAULT_KEYWORDS)
    started = time.time()
    if args.reuse and out_json.exists():
        prev = json.loads(out_json.read_text(encoding="utf-8"))
        scraper = {"ok": prev.get("ok", False), "blocked": prev.get("blocked", False),
                   "keywords": prev.get("keywords_done") or [], "videos": prev.get("videos") or [],
                   "errors": prev.get("errors") or []}
    else:
        cfg = {
            "keywords": keywords,
            "videosPerKeyword": int(CFG.get("bili_videos_per_keyword", 2)),
            "commentsPages": int(CFG.get("bili_comments_pages", 1)),
            "maxCommentsPerVideo": int(CFG.get("bili_max_comments_per_video", 40)),
            "spaceId": int(CFG.get("bili_space_id", 2)),
            "profileHint": CFG.get("bili_profile_hint", "EDGE"),
            "sitePattern": "哔哩哔哩|B站",
            "outPath": str(out_json).replace("\\", "/"),
        }
        js_path = snap / "_bili_comments_run.mjs"
        js_path.write_text(NODE_TEMPLATE.replace("__CFG__", json.dumps(cfg, ensure_ascii=False)), encoding="utf-8")
        try:
            p = subprocess.run(["ego-browser", "nodejs", "-e", "await import('file:///" + str(js_path).replace("\\", "/") + "')"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
            slog = ((p.stdout or "") + "\n" + (p.stderr or "")).strip()
        except Exception as e:
            slog = f"ERROR {type(e).__name__}: {e}"
        (snap / "bili-comments-fetch.log").write_text(slog, encoding="utf-8")
        scraper = {}
        if out_json.exists():
            try:
                scraper = json.loads(out_json.read_text(encoding="utf-8"))
            except Exception:
                scraper = {}

    doc = build_doc(scraper, day, keywords, started)
    out_json.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[bili_comments] ok={doc['ok']} blocked={doc['blocked']} kw={len(doc['keywords_done'])}/{len(keywords)} "
          f"videos={doc['videos_total']} comments={doc['comments_total']} questions={len(doc['questions'])} secs={doc['secs']}")
    for q in doc["questions"][:10]:
        print(f"  Q: {q['text'][:66]} | 赞{q['like']} | 来自《{q['video_title'][:24]}》")
    if doc["errors"]:
        print("  errors:", "; ".join(doc["errors"][:4]))


if __name__ == "__main__":
    main()
