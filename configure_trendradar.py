# -*- coding: utf-8 -*-
"""[INPUT] TrendRadar 目录（默认取 radar_config 的 trendradar_dir；可用 --root 指定）
[OUTPUT] 改写其 config/config.yaml：关通知、关 AI 分析/翻译、关联网搜索、关内置定时、只留本地存储与 txt 输出、RSS 只留 Hacker News、去掉今日头条源；原文件首次备份为 config.yaml.orig
[POS] 安装/配置步骤：让 TrendRadar 只做“抓热榜 + 写本地文件”，不推送、不调用模型、不需要任何 key
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md；只改 config.yaml，不改上游代码
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import yaml

from radar_config import CFG


def configure(root: Path):
    cfg_path = root / "config" / "config.yaml"
    orig = root / "config" / "config.yaml.orig"
    if not cfg_path.exists():
        raise SystemExit(f"找不到 TrendRadar 配置: {cfg_path}")
    if not orig.exists():
        shutil.copy2(cfg_path, orig)
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}

    cfg.setdefault("schedule", {})["enabled"] = False
    cfg.setdefault("notification", {})["enabled"] = False
    cfg.setdefault("ai_analysis", {})["enabled"] = False
    cfg.setdefault("ai_translation", {})["enabled"] = False
    cfg.setdefault("web_search", {})["enabled"] = False

    report = cfg.setdefault("report", {})
    report["mode"] = "current"

    storage = cfg.setdefault("storage", {})
    storage["backend"] = "local"
    formats = storage.setdefault("formats", {})
    formats["txt"] = True
    formats["html"] = True
    formats["sqlite"] = True

    rss = cfg.setdefault("rss", {})
    feeds = rss.get("feeds") or []
    hn = [f for f in feeds if isinstance(f, dict) and f.get("id") == "hacker-news"]
    if hn:
        rss["feeds"] = hn

    # 按要求去掉今日头条：不再从 TrendRadar 抓它（少抓一个源，清单也不掺头条内容）
    platforms = cfg.setdefault("platforms", {})
    srcs = platforms.get("sources") or []
    if srcs:
        platforms["sources"] = [s for s in srcs if isinstance(s, dict) and s.get("id") != "toutiao"]

    cfg_path.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"[configure_trendradar] 已写入 {cfg_path}（原配置备份 {orig.name}）")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=CFG["trendradar_dir"])
    args = ap.parse_args()
    configure(Path(args.root))


if __name__ == "__main__":
    main()
