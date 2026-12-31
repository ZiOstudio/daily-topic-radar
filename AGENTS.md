# 给 Agent 的安装与验收指南（daily-topic-radar）

你被要求把这套“每日选题雷达”安装到用户的电脑。按下面顺序做，不要跳步，不要向用户索要任何 API Key。

## 目标与边界

- 目标：用户双击桌面图标就能打开本地网页，看到当天的选题清单；每天 08:30 自动更新。
- 基础板块全程只需要：Python 3.12+、能访问 GitHub。不需要任何账号、Key、付费服务。可选的“小红书 / 知乎 / B站评论”三个登录态源与“小白都在看”需要用户自己安装 ego-browser 并在 EGO 浏览器里登录对应网站（默认关闭；未登录就不要开，也不要在安装时替用户登录）。
- **不要**修改仓库以外的无关文件；**不要**覆盖用户已存在的数据目录（不确定就先问用户）。
- 安装器会下载三个上游到 tools 目录：TrendRadar（GPL-3.0）、intel-radar（MIT）、muse-xkit（MIT）。

## 步骤

1. 读 `README.md`，确认本机 `python --version`（或 `py -3 --version`）≥ 3.12。若不够，请用户安装 Python 3.12+ 后再继续；不要擅自装 Python。
2. 在仓库目录运行：

   ```bash
   python install.py
   ```

   - Windows 也可以双击 `install-windows.cmd`。
   - 需要代理才能访问 GitHub 或 X 时加 `--proxy http://127.0.0.1:7897`（按用户本机实际代理填）。
   - **如果 git clone 这一步直连 GitHub 失败**：改走代理克隆（`git -c http.proxy=http://127.0.0.1:7897 -c https.proxy=http://127.0.0.1:7897 clone https://github.com/ZiOstudio/daily-topic-radar.git`），或让用户下载仓库 ZIP 解压；之后 `install.py` 同样加 `--proxy`。
   - 只想先装不跑：加 `--no-run`。不想建桌面图标或计划任务：加 `--no-shortcut` / `--no-schedule`。
3. 安装器会依次：下载 TrendRadar / intel-radar / muse-xkit → 给 TrendRadar 建 `.venv` 并装依赖（首次 1～3 分钟）→ 写 `config.json` → 把 TrendRadar 调成“只抓本地、不推送、不调模型” → 生成启动脚本 → 建桌面小鲸鱼快捷方式 → 建每天 08:30 计划任务 `DailyTopicRadar` → 首次采集并渲染页面 → 自动打开 `http://127.0.0.1:8765/`。
4. 验证（必须真的跑一遍）：
   - 运行 `python source_health.py`（要带安装器的 `RADAR_CONFIG`，或默认配置路径）：应看到所有检查项（默认 8 项：TrendRadar / intel-radar / B站热门榜 / 搜索下拉词 / muse-xkit / FxEmbed / 本地页面服务 / 本机定时更新（Windows 计划任务 DailyTopicRadar + 数据目录 run-daily.cmd）；若用户自己开了 `xhs_enabled` / `zhihu_enabled` / `bili_comments_enabled` 并在 ego 浏览器登录了对应站点，则每开一项多一项，最多 11 项）`[OK]`；有 `FAIL` 就如实告诉用户是哪一项、什么原因。**「本机定时更新」FAIL = 每天 08:30 不会自动跑**（重跑 `install.py --update` 或手动跑 `run-daily.cmd`）；不要拿聊天里的定时早报当成本机自动更新。
   - 小红书 / 知乎提问 / B站评论提取是可选项：需要本机 ego-browser（ego 浏览器）并在对应空间登录对应站点；没登录时保持 `xhs_enabled=false` / `zhihu_enabled=false` / `bili_comments_enabled=false`，不要向用户索要账号密码或 cookie。页面上的“已采纳”只写本机 `data/adopted.json`。
   - 对标池（可选）：只有用户自己配置了 `benchmark_accounts` 或数据目录 `benchmark-accounts.json` 才会出现；没配置时不要主动加账号。配置后自检会多一项“对标池（手动配置的博主主页）”。
   - 浏览器打开 `http://127.0.0.1:8765/` 应能看到当天清单、概览卡、自检条。
   - 若 TrendRadar / intel-radar / muse-xkit 任一下载失败：检查网络/代理后重试；不要伪造数据。
5. 向用户汇报：
   - 装在哪（`data_dir`、`tools_dir`）、页面地址、桌面图标名“每日选题雷达”、自动更新时间（默认每天 08:30）、自检结果。
   - 如果某项失败：点名哪项 API/来源失效，以及降级情况（例如 FxEmbed 核对失败时用 muse-xkit 数据）。
   - 告诉用户怎么手动补跑：`"<data_dir>\run-daily.cmd"`；怎么停用计划任务：`schtasks /Delete /TN DailyTopicRadar /F`。

## 用户想要“每天在聊天里收到选题早报”

本工具只负责本地采集和页面。要每天在聊天里收到清单，请另外给用户设每日定时任务：每天读 `data/topics-YYYY-MM-DD.json` 的 `sections`，在聊天里列出热度前 10 条（标题 + 平台排名/热度 + 原链接），不要替用户挑题、不要写稿。

## 开发/扩展约定

- 路径、代理、端口一律走 `radar_config.py` 的 `CFG`，不要写死本机绝对路径。
- 改任何脚本时保留文件头部的 `[INPUT]/[OUTPUT]/[POS]/[PROTOCOL]` 四行说明。
- 数据源有效期检查在 `source_health.py`；新增来源请同步在这里加检查项与页面自检条。
- 页面模板在 `dashboard_template.html`，占位符统一用 `__NAME__` 形式，由 `render_dashboard.py` 替换。
- 当前版本号写在仓库根 `VERSION`（页面右上角显示；发新版时同时改它并打 tag / Release）；`radar_server.py` 的 `/api/update/check` 与 `/api/update` 负责查最新版和一键更新（更新只覆盖脚本目录，不动数据目录与 config）。
- 爆款选题（置顶 · 金色板块）：视频源 `fetch_viral_topics.py`（yt-dlp 搜 YouTube → 公开页取播放/发布日期/简介 → 频道页最近 30 条中位数算倍数，中英双语搜索词），原始候选在 `原始快照/<日期>/viral-topics-raw.json`；文章源 `fetch_viral_articles.py`（muse-xkit 搜 X → FxEmbed 读 article 全文/点赞/浏览，免费），原始候选在 `原始快照/<日期>/viral-articles-raw.json`；知乎高赞源 `fetch_viral_zhihu.py`（EGO 浏览器 EDGE 空间已登录知乎 → 搜索页读回答/文章的标题、作者、赞同、摘要、链接），原始候选在 `原始快照/<日期>/viral-zhihu-raw.json`。AI 整理成卡片的文件是数据目录 `爆款选题-YYYY-MM-DD.json`（字段 title/link/heat/angle/tag/source/outputs），`build_daily_topics.py` 自动取最新一份放进板块 `viral`（排第一个、默认选中），页面卡片显示“来源：视频/长文/知乎回答 + 中英文”与“可产出：公众号长稿 / 短视频 / 短文”。配了 `pool_path` 时，`radar_server.py` 的 `/api/adopted` 在爆款选题被点“已采纳”后自动按《选题池.md》标准格式追加候选（带 `<!-- radar-adopt:<key> -->` 标记），取消采纳撤回。标题/简介/节选未逐段核实，卡片里要写明“写前看原片/原文核实”。
