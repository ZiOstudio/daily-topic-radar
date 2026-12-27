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
    "x_queries": ["AI 工具", "AI 视频", "Claude"],
    "x_count": 10,
    "x_window_days": 7,
    "x_max_items": 15,
    "x_fx_max": 12,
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
