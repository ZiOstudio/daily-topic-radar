# -*- coding: utf-8 -*-
"""[INPUT] 配置（radar_config.py：tools 目录里的 TrendRadar / intel-radar / muse-xkit + 可选 FxEmbed）、当天日期
[OUTPUT] 数据目录 原始快照\\<日期>\\ 下的原始热榜、intel JSON、x-raw.json、channels-raw.json（B站热门）、questions-raw.json（搜索下拉词）、xhs-raw.json（小红书·小白在问，可选）、zhihu-questions-raw.json（知乎提问，可选）、bili-comments-raw.json（B站评论提问，可选）、benchmarks-raw.json（对标池，可选）、日志与 daily-raw.md
[POS] 每日选题雷达只做“采集+整理原始信号”；选题筛选/写文件由主 Bot 按当日快照完成
[PROTOCOL] 变更时更新本头部，然后检查 AGENTS.md；路径一律从 radar_config 取，不写死本机
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from radar_config import CFG, proxy_env, trendradar_python  # noqa: E402

PY = Path(sys.executable)
TREND = Path(CFG["trendradar_dir"])
TREND_PY = Path(trendradar_python())
INTEL = Path(CFG["intel_radar_dir"])
INTEL_DATA = INTEL / "data"
DESKTOP = Path(CFG["data_dir"])
AI_RE = re.compile(r"AI|人工智能|大模型|模型|Agent|智能体|DeepSeek|Claude|OpenAI|Anthropic|GPT|Sora|Seedance|可灵|即梦|算力|芯片|Token|token|机器人|短剧|视频生成|生成式|数据标注|Grok|Gemini", re.I)


def run(cmd, cwd, env_extra, log_name, snap_dir, timeout):
    env = os.environ.copy()
    env.update(env_extra)
    started = dt.datetime.now()
    log_path = snap_dir / log_name
    try:
        p = subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        out = (p.stdout or "") + "\n" + (p.stderr or "")
        log_path.write_text(out, encoding="utf-8")
        print(f"[{log_name}] rc={p.returncode} secs={int((dt.datetime.now()-started).total_seconds())}")
        return p.returncode, out
    except subprocess.TimeoutExpired as e:
        out = f"TIMEOUT after {timeout}s\n" + str(e)[:500]
        log_path.write_text(out, encoding="utf-8")
        print(f"[{log_name}] TIMEOUT")
        return 124, out
    except Exception as e:
        out = f"ERROR {type(e).__name__}: {e}"
        log_path.write_text(out, encoding="utf-8")
        print(f"[{log_name}] ERROR {e}")
        return 1, out


def latest_file(folder: Path, pattern: str):
    files = sorted(folder.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def parse_trend_txt(txt: str):
    sections = {}
    cur = None
    for line in txt.splitlines():
        m = re.match(r"^([\w\-]+)\s+\|\s+(.+)$", line.strip())
        if m and "http" not in line:
            cur = (m.group(1), m.group(2))
            sections.setdefault(cur, [])
            continue
        if cur and re.match(r"^\d+\.\s+", line.strip()):
            sections[cur].append(line.strip())
    return sections


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=dt.datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--reuse", action="store_true", help="复用今天已经跑出的源文件，不重新联网采集")
    args = ap.parse_args()
    day = args.day
    snap = DESKTOP / "原始快照" / day
    snap.mkdir(parents=True, exist_ok=True)
    # DOCKER_CONTAINER=true 是给 TrendRadar 的“无人值守”开关：不弹浏览器报告（本地无头也照跑；存储已在配置里写死 local）
    env_extra = {"PYTHONIOENCODING": "utf-8", "DOCKER_CONTAINER": "true"}
    env_extra.update(proxy_env())

    # 1) TrendRadar
    trend_txt = latest_file(TREND / "output" / "txt" / day, "*.txt")
    trend_html = latest_file(TREND / "output" / "html" / day, "*.html")
    need_trend = not args.reuse or trend_txt is None
    if need_trend:
        rc, _ = run([str(TREND_PY), "-X", "utf8", "-m", "trendradar"], TREND, env_extra, "trendradar.log", snap, 420)
        trend_txt = latest_file(TREND / "output" / "txt" / day, "*.txt")
        trend_html = latest_file(TREND / "output" / "html" / day, "*.html")
    else:
        print("[trendradar] reuse", trend_txt)
    if trend_txt:
        shutil.copy2(trend_txt, snap / ("trendradar-" + trend_txt.stem + ".txt"))
    if trend_html:
        shutil.copy2(trend_html, snap / ("trendradar-" + trend_html.stem + ".html"))

    # 2) intel-radar（免费源、不调模型；TikHub/LLM 未配置）
    intel_json = INTEL_DATA / "site" / "data" / f"{day}.json"
    need_intel = not args.reuse or not intel_json.exists()
    if need_intel:
        env_extra2 = dict(env_extra)
        env_extra2["RADAR_DATA_DIR"] = str(INTEL_DATA)
        cmd = [str(PY), "-X", "utf8", "-m", "radar", "run", "--only",
               "bili_hot,bili_search,bili_popular,github_trending,hn,hf,news", "--skip-llm"]
        run(cmd, INTEL, env_extra2, "intel-radar.log", snap, 420)
        intel_json = INTEL_DATA / "site" / "data" / f"{day}.json"
    else:
        print("[intel-radar] reuse", intel_json)
    if intel_json.exists():
        shutil.copy2(intel_json, snap / "intel-radar.json")

    # 3) X/推特（muse-xkit 搜帖 + FxEmbed 核对；失效只降级，不阻塞主流程）
    x_json = snap / "x-raw.json"
    need_x = not args.reuse or not x_json.exists()
    if need_x:
        started_x = dt.datetime.now()
        try:
            env_x = os.environ.copy()
            env_x.update(env_extra)
            p = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).resolve().parent / "fetch_x.py"), "--day", day],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=480, env=env_x)
            (snap / "x-fetch.log").write_text((p.stdout or "") + "\n" + (p.stderr or ""), encoding="utf-8")
            print(f"[fetch_x] rc={p.returncode} secs={int((dt.datetime.now()-started_x).total_seconds())}")
        except Exception as e:
            (snap / "x-fetch.log").write_text(f"ERROR {type(e).__name__}: {e}", encoding="utf-8")
            print("[fetch_x] ERROR", e)
    else:
        print("[fetch_x] reuse", x_json)

    # 4) B站热门榜（公开接口、免登录；失败只降级）
    ch_json = snap / "channels-raw.json"
    need_ch = not args.reuse or not ch_json.exists()
    if need_ch:
        started_ch = dt.datetime.now()
        try:
            env_ch = os.environ.copy()
            env_ch.update(env_extra)
            p = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).resolve().parent / "fetch_channels.py"), "--day", day],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, env=env_ch)
            (snap / "channels-fetch.log").write_text((p.stdout or "") + "\n" + (p.stderr or ""), encoding="utf-8")
            print(f"[fetch_channels] rc={p.returncode} secs={int((dt.datetime.now()-started_ch).total_seconds())}")
        except Exception as e:
            (snap / "channels-fetch.log").write_text(f"ERROR {type(e).__name__}: {e}", encoding="utf-8")
            print("[fetch_channels] ERROR", e)
    else:
        print("[fetch_channels] reuse", ch_json)

    # 5) 搜索下拉词（小白在问）：百度 / B站 / 抖音下拉词，失败只降级
    q_json = snap / "questions-raw.json"
    need_q = not args.reuse or not q_json.exists()
    if need_q:
        started_q = dt.datetime.now()
        try:
            env_q = os.environ.copy()
            env_q.update(env_extra)
            p = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).resolve().parent / "fetch_questions.py"), "--day", day],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, env=env_q)
            (snap / "questions-fetch.log").write_text((p.stdout or "") + "\n" + (p.stderr or ""), encoding="utf-8")
            print(f"[fetch_questions] rc={p.returncode} secs={int((dt.datetime.now()-started_q).total_seconds())}")
        except Exception as e:
            (snap / "questions-fetch.log").write_text(f"ERROR {type(e).__name__}: {e}", encoding="utf-8")
            print("[fetch_questions] ERROR", e)
    else:
        print("[fetch_questions] reuse", q_json)

    # 5.5) 小红书·小白在问（可选：xhs_enabled=true 且本机 ego 浏览器已登录小红书；失败只降级）
    if CFG.get("xhs_enabled"):
        xhs_json = snap / "xhs-raw.json"
        need_xhs = not args.reuse or not xhs_json.exists()
        if need_xhs:
            started_xhs = dt.datetime.now()
            try:
                env_xhs = os.environ.copy()
                env_xhs.update(env_extra)
                p = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).resolve().parent / "fetch_xhs_questions.py"), "--day", day],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600, env=env_xhs)
                (snap / "xhs-run.log").write_text((p.stdout or "") + "\n" + (p.stderr or ""), encoding="utf-8")
                print(f"[fetch_xhs] rc={p.returncode} secs={int((dt.datetime.now()-started_xhs).total_seconds())}")
            except Exception as e:
                (snap / "xhs-run.log").write_text(f"ERROR {type(e).__name__}: {e}", encoding="utf-8")
                print("[fetch_xhs] ERROR", e)
    else:
        print("[fetch_xhs] reuse", xhs_json)

    # 5.6) 知乎提问（可选：zhihu_enabled=true 且本机 ego 浏览器已登录知乎；失败只降级）
    if CFG.get("zhihu_enabled"):
        zhihu_json = snap / "zhihu-questions-raw.json"
        need_zhihu = not args.reuse or not zhihu_json.exists()
        if need_zhihu:
            started_zh = dt.datetime.now()
            try:
                env_zh = os.environ.copy()
                env_zh.update(env_extra)
                p = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).resolve().parent / "fetch_zhihu_questions.py"), "--day", day],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=480, env=env_zh)
                (snap / "zhihu-run.log").write_text((p.stdout or "") + "\n" + (p.stderr or ""), encoding="utf-8")
                print(f"[fetch_zhihu] rc={p.returncode} secs={int((dt.datetime.now()-started_zh).total_seconds())}")
            except Exception as e:
                (snap / "zhihu-run.log").write_text(f"ERROR {type(e).__name__}: {e}", encoding="utf-8")
                print("[fetch_zhihu] ERROR", e)
        else:
            print("[fetch_zhihu] reuse", zhihu_json)

    # 5.7) B站评论区提问（可选：bili_comments_enabled=true 且本机 ego 浏览器已登录B站；失败只降级）
    if CFG.get("bili_comments_enabled"):
        bili_c_json = snap / "bili-comments-raw.json"
        need_bc = not args.reuse or not bili_c_json.exists()
        if need_bc:
            started_bc = dt.datetime.now()
            try:
                env_bc = os.environ.copy()
                env_bc.update(env_extra)
                p = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).resolve().parent / "fetch_bili_comments.py"), "--day", day],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=660, env=env_bc)
                (snap / "bili-comments-run.log").write_text((p.stdout or "") + "\n" + (p.stderr or ""), encoding="utf-8")
                print(f"[fetch_bili_comments] rc={p.returncode} secs={int((dt.datetime.now()-started_bc).total_seconds())}")
            except Exception as e:
                (snap / "bili-comments-run.log").write_text(f"ERROR {type(e).__name__}: {e}", encoding="utf-8")
                print("[fetch_bili_comments] ERROR", e)
    else:
        print("[fetch_bili_comments] reuse", bili_c_json)

    # 5.8) 对标池（可选：只有配置了 benchmark_accounts / 数据目录 benchmark-accounts.json 才会有数据）
    bench_json = snap / "benchmarks-raw.json"
    need_bench = not args.reuse or not bench_json.exists()
    if need_bench:
        started_b = dt.datetime.now()
        try:
            env_b = os.environ.copy()
            env_b.update(env_extra)
            p = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).resolve().parent / "fetch_benchmarks.py"), "--day", day],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=660, env=env_b)
            (snap / "benchmarks-run.log").write_text((p.stdout or "") + "\n" + (p.stderr or ""), encoding="utf-8")
            print(f"[fetch_benchmarks] rc={p.returncode} secs={int((dt.datetime.now()-started_b).total_seconds())}")
        except Exception as e:
            (snap / "benchmarks-run.log").write_text(f"ERROR {type(e).__name__}: {e}", encoding="utf-8")
            print("[fetch_benchmarks] ERROR", e)
    else:
        print("[fetch_benchmarks] reuse", bench_json)

    # 6) daily-raw.md
    lines = [f"# 每日选题雷达·原始信号 {day}", ""]
    lines.append(f"生成时间：{dt.datetime.now():%Y-%m-%d %H:%M}（北京时间）")
    lines.append("说明：以下只是雷达采集的标题/热词，不等于事实，写前先点原链接核实。")
    lines.append("")
    lines.append("## 1. TrendRadar（百度/知乎/微博/B站等 10 平台，已去掉今日头条）")
    if trend_txt:
        txt = Path(trend_txt).read_text(encoding="utf-8", errors="replace")
        secs = parse_trend_txt(txt)
        total = sum(len(v) for v in secs.values())
        lines.append(f"- 快照：`{Path('trendradar-' + trend_txt.stem + '.txt').as_posix()}`；TXT 含各平台榜单标题（全量），HTML 是带关键词/版式的报告。")
        lines.append(f"- 本次 TXT 中的榜单标题数（共 {total} 条）：" + "；".join(f"{name} {len(items)}" for (pid, name), items in secs.items()))
        lines.append("")
        lines.append("### 与 AI / 科技 / 内容赛道相关的命中（自动摘录，去重前）")
        seen = set()
        for (pid, name), items in secs.items():
            for it in items:
                clean = re.sub(r"\s*\[(MOBILE:)?URL:.*?\]\s*$", "", it)
                if AI_RE.search(clean) and clean not in seen:
                    seen.add(clean)
                    # 去掉排名数字，保留平台
                    body = re.sub(r"^\d+\.\s*", "", clean)
                    lines.append(f"- [{name}] {body}")
        lines.append("")
    else:
        lines.append("- 未取得 TrendRadar 文本快照（检查趋势日志）。")
        lines.append("")

    lines.append("## 2. intel-radar（免费源，AI/AI视频垂直探测；未配 TikHub/LLM）")
    if intel_json.exists():
        d = json.loads(Path(intel_json).read_text(encoding="utf-8"))
        st = d.get("stats", {})
        lines.append(f"- 原始条目：{st.get('items')}；来源分布：{json.dumps(st.get('by_source', {}), ensure_ascii=False)}")
        lines.append("- 本机免费模式没有模型归类，headline/video/x/tools 为空是正常的；以下为 B 站热搜词，可当题材信号。")
        for hw in (d.get("sections", {}).get("hotwords") or []):
            lines.append(f"- [B站热搜#{hw.get('rank')}] {hw.get('word')} — {hw.get('url')}")
        lines.append("- JSON 副本：`intel-radar.json`")
    else:
        lines.append("- 未取得 intel-radar JSON（检查 intel-radar.log）。")
    lines.append("")
    lines.append("## 3. X / 推特（muse-xkit 搜索 + FxEmbed 核对；第三方文字只是线索，不是事实）")
    if x_json.exists():
        try:
            xd = json.loads(x_json.read_text(encoding="utf-8"))
        except Exception:
            xd = {}
        if xd.get("items"):
            lines.append(f"- 搜到 {len(xd['items'])} 条（关键词 {xd.get('queries_ok', 0)}/{len(xd.get('queries') or [])} 成功；FxEmbed 核对 {xd.get('fxembed', {}).get('ok', 0)} 成功）；按点赞+转发排序，只留近 {xd.get('window_days', 7)} 天。")
            for i, it in enumerate(xd["items"], 1):
                lines.append(f"- {i}. [@{it['handle']}]({it['url']}) 赞{it['likes']} 浏览{it['views']}：{it['text'][:120]}")
        else:
            lines.append("- 今天没抓到 X 帖子（muse-xkit 搜索或 FxEmbed 失效，详见 x-fetch.log 与 x-raw.json）。")
    else:
        lines.append("- 未取得 x-raw.json。")
    lines.append("")
    lines.append("## 4. B站热门榜（公开接口，免登录；AI 相关在整理阶段筛）")
    if ch_json.exists():
        try:
            cd = json.loads(ch_json.read_text(encoding="utf-8"))
        except Exception:
            cd = {}
        b = cd.get("bilibili") or {}
        if b.get("ok"):
            bi = b.get("items") or []
            bai = [x for x in bi if AI_RE.search((x.get("title") or "") + " " + (x.get("desc") or ""))]
            lines.append(f"- B站热门榜 {len(bi)} 条（AI/科技命中 {len(bai)} 条）：" + "；".join(f"#{x['rank']} {x['title'][:40]}" for x in bai[:6]))
        else:
            lines.append(f"- B站热门榜没抓到：{b.get('error', '未知原因')}")
    else:
        lines.append("- 未取得 channels-raw.json。")
    lines.append("")
    lines.append("## 5. 搜索下拉词（小白在问：百度 / B站 / 抖音）")
    if q_json.exists():
        try:
            qd = json.loads(q_json.read_text(encoding="utf-8"))
        except Exception:
            qd = {}
        if qd.get("items"):
            lines.append(f"- {qd.get('sources_ok')}/3 个平台可用 · {qd.get('seeds')} 个种子词 · 原始 {qd.get('total_suggestions')} 条 → 合并去重 {qd.get('merged')} 条；靠前的：")
            for i, x in enumerate(qd["items"][:12], 1):
                lines.append(f"- {i}. {x['text']}（{'/'.join(x['platforms'])}，种子 {len(x['seeds'])}）")
        else:
            lines.append("- 今天没抓到搜索下拉词（详见 questions-fetch.log）。")
    else:
        lines.append("- 未取得 questions-raw.json。")
    if CFG.get("xhs_enabled") or (snap / "xhs-raw.json").exists():
        lines.append("")
        lines.append("## 6. 小红书·小白在问（帖子评论里的提问，ego 浏览器真人式操作）")
        if (snap / "xhs-raw.json").exists():
            try:
                xd = json.loads((snap / "xhs-raw.json").read_text(encoding="utf-8"))
            except Exception:
                xd = {}
            if xd.get("ok"):
                lines.append(f"- {len(xd.get('keywords_done') or [])}/{len(xd.get('keywords') or [])} 个关键词 · {xd.get('notes_total')} 篇笔记 · {xd.get('comments_total')} 条评论 → 筛出 {len(xd.get('questions') or [])} 条评论提问")
                for i, q in enumerate((xd.get("questions") or [])[:10], 1):
                    lines.append(f"- {i}. {q['text'][:90]}（赞 {q.get('like', 0)}，来自《{(q.get('note_title') or '')[:26]}》）")
            else:
                lines.append(f"- 今天小红书没抓到：{'; '.join((xd.get('errors') or [])[:2]) or '未知原因'}")
        else:
            lines.append("- 未取得 xhs-raw.json。")
    if CFG.get("zhihu_enabled") or (snap / "zhihu-questions-raw.json").exists():
        lines.append("")
        lines.append("## 7. 知乎提问（搜索页问题链接，ego 浏览器）")
        zhp = snap / "zhihu-questions-raw.json"
        if zhp.exists():
            try:
                zd = json.loads(zhp.read_text(encoding="utf-8"))
            except Exception:
                zd = {}
            if zd.get("ok"):
                lines.append(f"- {len(zd.get('keywords_done') or [])}/{len(zd.get('keywords') or [])} 个关键词 · 去重问题 {zd.get('questions_total', 0)} 个，取前 {len(zd.get('questions') or [])} 条")
                for i, q in enumerate((zd.get("questions") or [])[:10], 1):
                    lines.append(f"- {i}. {q['title'][:80]}（赞同 {q.get('votes', 0)}，跨 {len(q.get('keywords') or [])} 个关键词）{q.get('url', '')}")
            else:
                lines.append(f"- 今天知乎没抓到：{'; '.join((zd.get('errors') or [])[:2]) or '未知原因'}")
        else:
            lines.append("- 未取得 zhihu-questions-raw.json。")
    if CFG.get("bili_comments_enabled") or (snap / "bili-comments-raw.json").exists():
        lines.append("")
        lines.append("## 8. B站评论区提问（AI 教程视频评论，ego 浏览器）")
        bcp = snap / "bili-comments-raw.json"
        if bcp.exists():
            try:
                bd = json.loads(bcp.read_text(encoding="utf-8"))
            except Exception:
                bd = {}
            if bd.get("ok"):
                lines.append(f"- {len(bd.get('keywords_done') or [])}/{len(bd.get('keywords') or [])} 个关键词 · {bd.get('videos_total', 0)} 个视频 · {bd.get('comments_total', 0)} 条评论 → 筛出 {len(bd.get('questions') or [])} 条提问")
                for i, q in enumerate((bd.get("questions") or [])[:10], 1):
                    lines.append(f"- {i}. {q['text'][:90]}（赞 {q.get('like', 0)}，来自《{(q.get('video_title') or '')[:26]}》）")
            else:
                lines.append(f"- 今天B站评论没抓到：{'; '.join((bd.get('errors') or [])[:2]) or '未知原因'}")
        else:
            lines.append("- 未取得 bili-comments-raw.json。")
    if (snap / "benchmarks-raw.json").exists():
        try:
            bnd = json.loads((snap / "benchmarks-raw.json").read_text(encoding="utf-8"))
        except Exception:
            bnd = {}
        if bnd.get("configured"):
            lines.append("")
            lines.append("## 9. 对标池（手动配置的博主最近作品）")
            lines.append(f"- 配置 {bnd.get('configured')} 个账号，成功 {sum(1 for a in bnd.get('accounts') or [] if a.get('ok'))} 个")
            for acc in bnd.get("accounts") or []:
                if acc.get("ok"):
                    lines.append(f"- {acc.get('platform')} · {acc.get('name')}：{len(acc.get('items') or [])} 条作品")
                else:
                    lines.append(f"- {acc.get('platform')} · {acc.get('name')}：没抓到（{acc.get('error', '')[:60]}）")
    (snap / "daily-raw.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("SNAP", snap)
    print("files", [p.name for p in snap.iterdir() if p.is_file()])


if __name__ == "__main__":
    main()
