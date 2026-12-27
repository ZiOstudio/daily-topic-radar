# -*- coding: utf-8 -*-
"""[INPUT] 配置（radar_config.py）+ --date/--reuse 等参数；依次调用采集、整理、自检、渲染四个脚本
[OUTPUT] 数据目录当天 topics/weekly/index/health；data_dir/logs/run-YYYY-MM-DD.log 运行日志
[POS] 一条命令跑完整个每日流程：给别人电脑建计划任务、或手动补跑时用
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import subprocess
import sys
from pathlib import Path

from radar_config import CFG

HERE = Path(__file__).resolve().parent


def run_step(name, args, log):
    cmd = [sys.executable, "-X", "utf8", str(HERE / name), *args]
    started = dt.datetime.now()
    p = subprocess.run(cmd, cwd=str(HERE), env=os.environ.copy(), capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    out = (p.stdout or "") + ("\n" + p.stderr if p.stderr else "")
    secs = int((dt.datetime.now() - started).total_seconds())
    header = f"\n===== {name} {' '.join(args)} | rc={p.returncode} | {secs}s ====="
    print(header)
    if out.strip():
        print(out.rstrip())
    log.append(header)
    log.append(out.rstrip())
    return p.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--reuse", action="store_true", help="采集步骤复用当天已有快照，不重新联网")
    ap.add_argument("--skip-collect", action="store_true", help="跳过采集，只用现有快照重新整理/自检/渲染")
    args = ap.parse_args()
    day = args.date

    log = [f"[run_pipeline] date={day} start={dt.datetime.now():%Y-%m-%d %H:%M:%S} python={sys.executable}"]
    rc = 0
    if not args.skip_collect:
        collect_args = ["--day", day] + (["--reuse"] if args.reuse else [])
        r = run_step("run_daily_radar.py", collect_args, log)
        rc = rc or r
    for name, nargs in (("build_daily_topics.py", ["--date", day]),
                        ("source_health.py", ["--date", day]),
                        ("render_dashboard.py", [])):
        r = run_step(name, nargs, log)
        rc = rc or r

    log_dir = Path(CFG["data_dir"]) / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"run-{day}.log"
    log.append(f"[run_pipeline] done rc={rc} end={dt.datetime.now():%Y-%m-%d %H:%M:%S}")
    try:
        with log_file.open("a", encoding="utf-8") as f:
            f.write("\n".join(log) + "\n")
    except Exception as e:
        print("[run_pipeline] 写日志失败:", e)
    print(f"\n[run_pipeline] 完成 rc={rc}；日志 {log_file}")
    print(f"[run_pipeline] 页面 http://127.0.0.1:{int(CFG.get('port', 8765))}/ （需先启动 radar_server.py）")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
