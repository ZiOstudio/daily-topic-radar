# -*- coding: utf-8 -*-
"""[INPUT] 环境变量 RADAR_CONFIG，或默认 ~/daily-topic-radar/config.json（不存在就用默认值）
[OUTPUT] CFG 字典：所有脚本统一从这里取数据目录、工具目录、端口、代理、X 查询词
[POS] 可移植配置层：所有脚本从这里取路径/端口/代理，不再写死本机绝对路径
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

DEFAULTS = {
    "data_dir": str(Path.home() / "daily-topic-radar" / "data"),
    "tools_dir": str(Path.home() / "daily-topic-radar" / "tools"),
    "trendradar_dir": "",
    "intel_radar_dir": "",
    "muse_xkit_dir": "",
    "xkit_cmd": "",
    "proxy": "",
    "socks_proxy": "",
    "port": 8765,
    "mirror_dir": "",
    "x_queries": ["OpenAI", "Claude", "Gemini", "DeepSeek"],
    "x_app_queries": ["AI 工具", "AI 视频", "AI workflow", "Claude Code"],
    "x_count": 15,
    "x_window_days": 7,
    "x_max_items": 15,
    "x_fx_max": 60,
    # X 精选：AI 大佬白名单 + 热度/粉丝门槛（不登录 X，用 muse-xkit 搜索 + FxEmbed 核对）
    "x_elite_handles": ["OpenAI", "AnthropicAI", "claudeai", "GoogleDeepMind", "AIatMeta", "deepseek_ai",
                        "karpathy", "sama", "DrJimFan", "simonw", "dotey", "op7418"],
    "x_elite_count": 6,
    "x_min_likes": 200,
    "x_elite_min_likes": 30,
    "x_min_followers": 2000,
    "x_max_per_author": 2,
    "x_high_likes": 2000,
    "x_high_views": 300000,
    "x_app_min_likes": 80,
    # X 黑名单：这些账号（不写 @、不分大小写）的推文一律不进 X / 推特精选
    "x_block_handles": [],
    # 有 ego-browser 且 X 空间已登录时，优先用 EGO 读大佬主页最近推文；没有就回退 muse-xkit from: 搜索
    "x_elite_via_ego": True,
    # EGO 浏览器里已登录 X 的配置名（在后台另开专属空间时用，不占用用户正在看的空间）
    "x_profile_hint": "X",
    # 可选：小红书“小白在问”（需要本机 ego 浏览器已登录小红书；依赖 ego-browser CLI）
    "xhs_enabled": False,
    "xhs_keywords": [],
    "xhs_notes_per_keyword": 2,
    "xhs_max_comments": 15,
    "xhs_space_id": 2,
    "xhs_profile_hint": "EDGE",
    # 可选：知乎提问（需要本机 ego 浏览器已登录知乎；依赖 ego-browser CLI）
    "zhihu_enabled": False,
    "zhihu_keywords": [],
    "zhihu_max_items": 20,
    "zhihu_space_id": 2,
    "zhihu_profile_hint": "EDGE",
    # 可选：B站评论区提问（需要本机 ego 浏览器已登录B站；依赖 ego-browser CLI）
    "bili_comments_enabled": False,
    "bili_comment_keywords": [],
    "bili_videos_per_keyword": 2,
    "bili_comments_pages": 1,
    "bili_max_comments_per_video": 40,
    "bili_space_id": 2,
    "bili_profile_hint": "EDGE",
    # 可选：对标池（博主主页列表；留空 = 不启用）。也可在数据目录放 benchmark-accounts.json 覆盖
    # 每项：{"platform": "bilibili|zhihu|xiaohongshu", "name": "显示名", "url": "博主主页链接", "tab": "answers|posts"}
    "benchmark_accounts": [],
    # 对标池展示：每个账号最多显示几条、只看最近几天（0 = 不限；只对有发布日期的平台生效，目前是 B站）
    "benchmark_per_account": 6,
    "benchmark_max_age_days": 0,
    # 爆款选题（跨平台验证）：YouTube 搜索词（英文 + 中文双语源）+ 三条筛选（播放≥10万、≥同期10条块中位 2 倍、发布 3~180 天）
    "viral_queries": ["AI tools for work", "AI workflow automation", "AI side hustle", "ChatGPT for Excel",
                      "Claude Code tutorial", "AI presentation slides", "AI for students", "AI video generation tutorial",
                      "AI productivity tools", "AI agents tutorial", "ChatGPT tutorial for beginners", "AI for teachers",
                      "AI 工具 教程", "AI 副业", "AI 办公 效率", "Claude Code 教程", "AI 提效", "DeepSeek 教程"],
    "viral_min_views": 100000,
    "viral_channel_multiple": 2,
    "viral_min_age_days": 3,
    "viral_max_age_days": 180,
    "viral_per_query": 15,
    "viral_candidates_out": 30,
    # 爆款选题 · 文章源（X 长文，免费：muse-xkit 搜索 + FxEmbed 读 article）：近 N 天、点赞 ≥ min_likes 的 X 长文
    "viral_article_queries": ["Claude Code", "AI workflow", "AI agent", "ChatGPT tutorial", "AI side hustle",
                              "AI 工具", "AI 副业", "AI 教程"],
    "viral_article_per_query": 12,
    "viral_article_window_days": 180,
    "viral_article_min_likes": 100,
    "viral_article_max_check": 40,
    # 爆款选题 · 知乎高赞源（EGO 浏览器 EDGE 空间已登录知乎）：关键词 + 赞同下限
    "viral_zhihu_keywords": ["AI工具推荐", "AI副业", "AI做PPT", "Claude Code", "AI写作", "DeepSeek怎么用"],
    "viral_zhihu_min_votes": 100,
    # 选题池.md 路径（可选）：在页面点“已采纳”（爆款选题）时，自动按选题池标准格式追加一条候选；取消采纳则撤回。留空 = 不写
    "pool_path": "",
    # 每日选题简报目录（可选）：该目录下的 YYYY-MM-DD.md 会在雷达页面“今日简报”弹窗里按日期显示（如 Obsidian 的 每日选题简报 工作区）。留空 = 不显示简报
    "brief_dir": "",
}


def config_path():
    p = os.environ.get("RADAR_CONFIG", "").strip()
    return Path(p) if p else (Path.home() / "daily-topic-radar" / "config.json")


def load_config():
    p = config_path()
    raw = {}
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:  # 配置坏了不要静默，打印后走默认
            print(f"[radar_config] 配置文件读不了，用默认值: {p} ({e})", file=sys.stderr)
    cfg = dict(DEFAULTS)
    for k, v in raw.items():
        if k in ("proxy", "socks_proxy", "xkit_cmd", "mirror_dir", "trendradar_dir", "intel_radar_dir", "muse_xkit_dir"):
            cfg[k] = "" if v is None else str(v)
        elif v not in (None, "", [], {}):
            cfg[k] = v
    tools = Path(cfg["tools_dir"]).expanduser()
    cfg["tools_dir"] = str(tools)
    cfg["data_dir"] = str(Path(cfg["data_dir"]).expanduser())
    if not cfg["trendradar_dir"]:
        cfg["trendradar_dir"] = str(tools / "TrendRadar")
    if not cfg["intel_radar_dir"]:
        cfg["intel_radar_dir"] = str(tools / "intel-radar")
    if not cfg["muse_xkit_dir"]:
        cfg["muse_xkit_dir"] = str(tools / "muse-xkit")
    cfg["port"] = int(cfg["port"])
    cfg["config_path"] = str(p)
    return cfg


CFG = load_config()


def read_version():
    """应用版本号：脚本目录的 VERSION 文件（每次现读，更新后不用重启也能取到新值）。"""
    p = Path(__file__).resolve().parent / "VERSION"
    try:
        v = p.read_text(encoding="utf-8").strip().splitlines()[0].strip()
        return v or "0.0.0"
    except Exception:
        return "0.0.0"


def trendradar_python():
    tr = Path(CFG["trendradar_dir"])
    for rel in ("Scripts/python.exe", "bin/python", "bin/python3"):
        p = tr / ".venv" / rel
        if p.exists():
            return str(p)
    return sys.executable


def proxy_env(cfg=None):
    """有配置代理就返回给子进程用的环境变量；没配就空字典（直连）。"""
    cfg = cfg or CFG
    proxy = (cfg.get("proxy") or "").strip()
    if not proxy:
        return {}
    env = {"HTTP_PROXY": proxy, "HTTPS_PROXY": proxy, "http_proxy": proxy, "https_proxy": proxy}
    socks = (cfg.get("socks_proxy") or "").strip()
    if not socks:
        socks = "socks5h://" + proxy.split("://", 1)[-1]
    env["all_proxy"] = socks
    return env
