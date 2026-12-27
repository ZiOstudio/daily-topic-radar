#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""[INPUT] 本仓库脚本 + 网络（GitHub 上游 TrendRadar / intel-radar / muse-xkit）+ 本机 Python 3.12+
[OUTPUT] tools 目录（三个上游）、data 目录（配置/首日数据/日志）、桌面快捷方式、可选每天 08:30 计划任务
[POS] 一键安装：别人（或别的 Agent）拿到本仓库后跑 `python install.py`，把整套每日选题雷达装到本机
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md；不写死任何机器路径，所有路径来自参数或默认值
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
UPSTREAMS = {
    "TrendRadar": {"repo": "sansan0/TrendRadar", "branch": "master", "license": "GPL-3.0"},
    "intel-radar": {"repo": "garycaogan/gary-intel-radar", "branch": "main", "license": "MIT"},
    "muse-xkit": {"repo": "Jonnyhlkw/muse-xkit", "branch": "main", "license": "MIT"},
}
IS_WIN = os.name == "nt"


def say(msg):
    print(msg, flush=True)


def run(cmd, cwd=None, env=None, timeout=1800):
    say("  $ " + " ".join(str(c) for c in cmd))
    p = subprocess.run([str(c) for c in cmd], cwd=str(cwd) if cwd else None, env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if p.returncode != 0:
        tail = ((p.stdout or "") + "\n" + (p.stderr or "")).strip()[-1500:]
        say("  [失败] 退出码 " + str(p.returncode) + "\n" + tail)
    return p.returncode


def version_of(exe):
    try:
        r = subprocess.run([exe, "-c", "import sys;print('%d.%d.%d' % sys.version_info[:3])"],
                           capture_output=True, text=True, timeout=20)
        if r.returncode == 0:
            return tuple(int(x) for x in r.stdout.strip().split("."))
    except Exception:
        pass
    return None


def find_py312():
    """找一个 >=3.12 的 Python 给 TrendRadar 建 venv；当前解释器够就返回它。"""
    if sys.version_info >= (3, 12):
        return sys.executable
    cands = []
    for name in ("python3.14", "python3.13", "python3.12", "python"):
        w = shutil.which(name)
        if w:
            cands.append(w)
    if IS_WIN and shutil.which("py"):
        for ver in ("-3.14", "-3.13", "-3.12"):
            try:
                r = subprocess.run(["py", ver, "-c", "import sys;print(sys.executable)"],
                                   capture_output=True, text=True, timeout=20)
                if r.returncode == 0 and r.stdout.strip():
                    cands.append(r.stdout.strip())
            except Exception:
                pass
    for c in cands:
        v = version_of(c)
        if v and v >= (3, 12):
            return c
    return None


def _openers(proxy):
    ops = []
    if proxy:
        ops.append(urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})))
    ops.append(urllib.request.build_opener())
    ops.append(urllib.request.build_opener(urllib.request.ProxyHandler({})))
    return ops


def download(url, dest, proxy, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": "daily-topic-radar-installer/1.0"})
    last = None
    for op in _openers(proxy):
        try:
            with op.open(req, timeout=timeout) as r, open(dest, "wb") as f:
                total = 0
                while True:
                    chunk = r.read(1024 * 256)
                    if not chunk:
                        break
                    f.write(chunk)
                    total += len(chunk)
            return total
        except Exception as e:
            last = e
    raise RuntimeError(f"下载失败 {url}: {last}")


def fetch_upstream(name, tools_dir, proxy, update=False):
    info = UPSTREAMS[name]
    dest = tools_dir / name
    if dest.exists() and any(dest.iterdir()) and not update:
        say(f"[{name}] 已存在，跳过下载（要更新加 --update）：{dest}")
        return dest
    say(f"[{name}] 下载 {info['repo']}（{info['license']}）...")
    url = f"https://github.com/{info['repo']}/archive/refs/heads/{info['branch']}.zip"
    tmp = Path(tempfile.mkdtemp(prefix="dtr-"))
    try:
        zpath = tmp / f"{name}.zip"
        size = download(url, zpath, proxy)
        say(f"  已下载 {size / 1024 / 1024:.1f} MB，解压中 ...")
        with zipfile.ZipFile(zpath) as z:
            z.extractall(tmp / "x")
        roots = [p for p in (tmp / "x").iterdir() if p.is_dir()]
        if not roots:
            raise RuntimeError("压缩包里没有目录")
        src = roots[0]
        if dest.exists():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dest))
        (dest / ".installed_at").write_text(dt.datetime.now().isoformat(timespec="seconds"), encoding="utf-8")
        say(f"  安装到 {dest}")
        return dest
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def ensure_trend_venv(trend_dir):
    venv = trend_dir / ".venv"
    vpy = venv / ("Scripts/python.exe" if IS_WIN else "bin/python")
    if vpy.exists():
        say("[TrendRadar] 虚拟环境已存在，跳过依赖安装")
        return vpy
    py312 = find_py312()
    if not py312:
        say("[TrendRadar] 需要 Python 3.12 或更高版本（当前 " + sys.version.split()[0] + "）。")
        say("  请先装 Python 3.12+（https://www.python.org/downloads/ ，Windows 勾选 Add to PATH），再重新运行 install.py。")
        raise SystemExit(2)
    say(f"[TrendRadar] 用 {py312} 建虚拟环境 ...")
    if run([py312, "-m", "venv", venv]) != 0:
        raise SystemExit(3)
    run([vpy, "-m", "pip", "install", "--upgrade", "pip"], timeout=600)
    say("[TrendRadar] 安装依赖（pip install .，首次约 1～3 分钟）...")
    if run([vpy, "-m", "pip", "install", "."], cwd=trend_dir, timeout=2400) != 0:
        say("[TrendRadar] 依赖安装失败。可重试: " + f'"{vpy}" -m pip install "{trend_dir}"')
        raise SystemExit(3)
    return vpy


def make_shortcut(desktop, lnk_path, target, args, icon, workdir, desc):
    if not IS_WIN:
        return False
    ps = (
        "$sh = New-Object -ComObject WScript.Shell\n"
        f"$s = $sh.CreateShortcut('{lnk_path}')\n"
        f"$s.TargetPath = '{target}'\n"
        f"$s.Arguments = '{args}'\n"
        f"$s.IconLocation = '{icon}'\n"
        f"$s.WorkingDirectory = '{workdir}'\n"
        f"$s.Description = '{desc}'\n"
        "$s.Save()\n"
    )
    enc = base64.b64encode(ps.encode("utf-16le")).decode()
    r = subprocess.run(["powershell", "-NoProfile", "-EncodedCommand", enc], capture_output=True, text=True)
    return r.returncode == 0 and Path(lnk_path).exists()


def main():
    ap = argparse.ArgumentParser(description="每日选题雷达 一键安装")
    home = Path.home()
    ap.add_argument("--data-dir", default=str(home / "daily-topic-radar" / "data"), help="选题数据/页面/日志放这里")
    ap.add_argument("--tools-dir", default=str(home / "daily-topic-radar" / "tools"), help="三个上游工具放这里")
    ap.add_argument("--config", default=str(home / "daily-topic-radar" / "config.json"), help="配置文件路径")
    ap.add_argument("--proxy", default="", help="可选：网络代理，例如 http://127.0.0.1:7897")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--schedule-time", default="08:30", help="Windows 计划任务每天几点跑（默认 08:30）")
    ap.add_argument("--no-schedule", action="store_true", help="不建每天自动运行的计划任务")
    ap.add_argument("--no-shortcut", action="store_true", help="不建桌面快捷方式")
    ap.add_argument("--no-run", action="store_true", help="装完不马上采集一次")
    ap.add_argument("--no-open", action="store_true", help="装完不自动打开网页")
    ap.add_argument("--update", action="store_true", help="重新下载三个上游最新代码")
    ap.add_argument("--skip-x", action="store_true", help="不装 muse-xkit（X/推特源会缺省不可用）")
    args = ap.parse_args()

    data_dir = Path(args.data_dir).expanduser()
    tools_dir = Path(args.tools_dir).expanduser()
    config_path = Path(args.config).expanduser()
    data_dir.mkdir(parents=True, exist_ok=True)
    tools_dir.mkdir(parents=True, exist_ok=True)
    config_path.parent.mkdir(parents=True, exist_ok=True)

    say("=" * 56)
    say("每日选题雷达 · 一键安装")
    say(f"Python {sys.version.split()[0]} | 数据目录 {data_dir}")
    say(f"工具目录 {tools_dir} | 配置 {config_path}")
    say("=" * 56)

    if sys.version_info < (3, 9):
        say("需要 Python 3.9+（建议 3.12+）"); raise SystemExit(2)

    # 1) 上游源码
    trend_dir = fetch_upstream("TrendRadar", tools_dir, args.proxy, args.update)
    intel_dir = fetch_upstream("intel-radar", tools_dir, args.proxy, args.update)
    muse_dir = None if args.skip_x else fetch_upstream("muse-xkit", tools_dir, args.proxy, args.update)

    # 2) TrendRadar 虚拟环境
    ensure_trend_venv(trend_dir)

    # 3) 写配置（保留已有配置里的其他键）
    cfg = {}
    if config_path.exists():
        try:
            cfg = json.loads(config_path.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
    cfg.update({
        "data_dir": str(data_dir), "tools_dir": str(tools_dir),
        "trendradar_dir": str(trend_dir), "intel_radar_dir": str(intel_dir),
        "muse_xkit_dir": str(muse_dir) if muse_dir else "",
        "xkit_cmd": "", "proxy": args.proxy or cfg.get("proxy", ""), "port": args.port,
    })
    cfg.setdefault("x_queries", ["AI 工具", "AI 视频", "Claude"])
    cfg.setdefault("x_count", 10)
    cfg.setdefault("x_window_days", 7)
    cfg.setdefault("x_max_items", 15)
    config_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    say(f"[配置] 已写入 {config_path}")

    env = os.environ.copy()
    env["RADAR_CONFIG"] = str(config_path)

    # 4) 配置 TrendRadar：关通知 / 关 AI / 只写本地
    if run([sys.executable, "-X", "utf8", str(HERE / "configure_trendradar.py"), "--root", trend_dir], env=env) != 0:
        say("[警告] TrendRadar 配置写入失败，稍后可手动运行 configure_trendradar.py")

    # 5) 生成启动脚本（都带好本机路径与 RADAR_CONFIG）
    py = Path(sys.executable)
    pyw = py.with_name("pythonw.exe") if IS_WIN and py.with_name("pythonw.exe").exists() else py
    icons = HERE / "assets"
    # Windows 外壳对某些盘上的 ico 读取不稳定（实测 E 盘路径不显示），把图标放到 C 盘 AppData 再引用
    icon_home = Path(os.environ.get("LOCALAPPDATA") or (home / "AppData" / "Local")) / "daily-topic-radar"
    icon_home.mkdir(parents=True, exist_ok=True)
    ico = icon_home / "radar.ico"
    try:
        shutil.copy2(icons / "icon.ico", ico)
    except Exception as e:
        say("[警告] 复制图标到 AppData 失败: " + str(e))
        ico = icons / "icon.ico"
    vbs_path = data_dir / "launch-radar.vbs"
    vbs = (
        'Set sh = CreateObject("WScript.Shell")\r\n'
        f'sh.Environment("PROCESS")("RADAR_CONFIG") = "{config_path}"\r\n'
        f'sh.Run """{pyw}"" -X utf8 ""{HERE / "radar_server.py"}""", 0, False\r\n'
    )
    vbs_path.write_text(vbs, encoding="utf-16")
    run_daily = data_dir / "run-daily.cmd"
    run_daily.write_text(
        "@echo off\r\nchcp 65001>nul\r\n"
        f'set "RADAR_CONFIG={config_path}"\r\n'
        f'"{py}" -X utf8 "{HERE / "run_pipeline.py"}" %*\r\n',
        encoding="utf-8")
    say(f"[启动] 已生成 {vbs_path} 与 {run_daily}")

    desktop = Path(os.environ.get("USERPROFILE") or home) / "Desktop"
    default_config = home / "daily-topic-radar" / "config.json"
    if desktop.exists() and not args.no_shortcut and IS_WIN:
        lnk = desktop / "每日选题雷达.lnk"
        if config_path.resolve() == default_config.resolve():
            # 默认配置路径：快捷方式直接指向 pythonw 起服务，少一层脚本、不会弹脚本宿主错误
            ok = make_shortcut(desktop, lnk, str(pyw), f'-X utf8 "{HERE / "radar_server.py"}"',
                               str(ico), str(data_dir), "打开每日选题雷达（双击弹出选题网页）")
        else:
            # 自定义 --config 时靠 vbs 把 RADAR_CONFIG 带进服务进程
            ok = make_shortcut(desktop, lnk, str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "wscript.exe"),
                               f'"{vbs_path}"', str(ico), str(data_dir), "打开每日选题雷达（双击弹出选题网页）")
        say(f"[快捷方式] {'已创建 ' + str(lnk) if ok else '创建失败，可手动双击 ' + str(run_daily)}")
    elif not IS_WIN:
        say("[快捷方式] 非 Windows 跳过；手动启动: python radar_server.py")

    if IS_WIN and not args.no_schedule:
        r = subprocess.run(["schtasks", "/Create", "/F", "/TN", "DailyTopicRadar", "/SC", "DAILY",
                            "/ST", args.schedule_time, "/TR", f'"{run_daily}"'],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        say(f"[计划任务] {'已创建 DailyTopicRadar，每天 ' + args.schedule_time + ' 自动跑' if r.returncode == 0 else '创建失败: ' + (r.stderr or r.stdout).strip()[:200]}")

    # 6) 第一次跑通：采集 → 整理 → 自检 → 渲染
    if not args.no_run:
        say("[首次运行] 采集约 4～8 分钟（TrendRadar + intel-radar + X 搜索），请稍等 ...")
        rc = run([sys.executable, "-X", "utf8", str(HERE / "run_pipeline.py")], env=env, timeout=2400)
        say("[首次运行] 完成" if rc == 0 else "[首次运行] 有步骤失败，看上面的输出")

    say("")
    say("安装完成。")
    say(f"  打开页面：双击桌面「每日选题雷达」，或运行 python \"{HERE / 'radar_server.py'}\"")
    say(f"  数据目录：{data_dir}")
    say(f"  配置：{config_path}")
    if IS_WIN and not args.no_schedule:
        say(f"  每天 {args.schedule_time} 自动更新（Windows 计划任务 DailyTopicRadar；删除: schtasks /Delete /TN DailyTopicRadar /F）")

    if not args.no_run and not args.no_open:
        try:
            subprocess.Popen([str(pyw if IS_WIN else py), "-X", "utf8", str(HERE / "radar_server.py")], env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            say("  已启动本地页面服务（浏览器会自动弹出；没弹出就手动打开 http://127.0.0.1:%d/）" % args.port)
        except Exception as e:
            say("  自动打开失败（手动运行 radar_server.py）: " + str(e))


if __name__ == "__main__":
    main()
