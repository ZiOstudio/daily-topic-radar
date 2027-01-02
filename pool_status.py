# -*- coding: utf-8 -*-
"""[INPUT] radar_config.CFG 的 pool_path（《选题池.md》路径）
[OUTPUT] 标准输出一行 JSON：{"path","exists","candidate","decided","published","need_refill","min_decided"}
[POS] 每周一爆款选题任务末尾：报选题池状态，已定 < 6 时提醒“先补池、停开新题”
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from radar_config import CFG

MIN_DECIDED = 6


def main():
    raw = str(CFG.get("pool_path") or "").strip()
    p = Path(raw).expanduser() if raw else None
    out = {"path": str(p) if p else "", "exists": bool(p and p.exists()), "candidate": 0, "decided": 0,
           "published": 0, "need_refill": True, "min_decided": MIN_DECIDED}
    if out["exists"]:
        text = p.read_text(encoding="utf-8")
        counts = {"候选": 0, "已定": 0, "已发": 0}
        for line in text.splitlines():
            s = line.strip()
            if not s.startswith("-"):
                continue
            body = s.lstrip("-").strip()
            m = re.match(r"^状态[：:]\s*(候选|已定|已发)", body)
            if not m:
                continue
            # 模板行“状态：候选 / 已定 / 已发”用 / 分隔多个状态，跳过；但“候选（支线，配额 ≤1/3）”里的 / 不是分隔状态
            if re.search(r"候选\s*[/／]\s*已定|已定\s*[/／]\s*已发", body):
                continue
            counts[m.group(1)] += 1
        out["candidate"] = counts["候选"]
        out["decided"] = counts["已定"]
        out["published"] = counts["已发"]
        out["need_refill"] = out["decided"] < MIN_DECIDED
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
