# 每日选题雷达（daily-topic-radar）

<p>
  <img alt="license" src="https://img.shields.io/github/license/ZiOstudio/daily-topic-radar">
  <img alt="python" src="https://img.shields.io/badge/python-3.12%2B-blue">
  <img alt="api key" src="https://img.shields.io/badge/API%20Key-不需要-brightgreen">
</p>

把 10 个中文热榜、B站热门、AI 垂类源、百度/B站/抖音搜索下拉词、**小红书 AI 帖评论里的提问**（可选，需本机登录）和 X/推特热帖每天自动抓一遍，在本机生成一页按热度排好的完整选题清单。

**免费、不需要任何 API Key、数据只存在自己电脑；不替你挑题，只把清单、热度和原链接列出来，你自己选。**

> 给谁用：每天要找选题的自媒体 / 内容创作者、做 AI 工具的独立开发者、想追 AI 热点的人。
> 不适合谁：想要一键自动写稿、自动发布或自动赚钱的人（它只做采集和清单，不写稿、不发布）。

![每日选题雷达页面截图](assets/screenshot-daily.png)

<p align="center"><img src="assets/icon-256.png" width="96" alt="像素小鲸鱼图标"></p>

## 它有什么

- **一份完整清单**：AI/科技/内容热题按跨平台热度自动合并排序；**小白都在问**（百度/B站/抖音搜索下拉词聚合）、知乎 Top10、B站热门视频（热门榜 Top50 里筛 AI/科技相关）、B站 AI 热搜词、X/推特热帖分板块列出来，不截断、不替你砍成一条。
- **小白都在问**：52 个固定场景种子词（入门 / 办公 / 图片视频 / 副业变现 / 学业 / 求职 / 编程 Agent / 11 个工具名）+ **每天自动从高分下拉词里新增最多 5 个新种子**（存量上限 30），去查百度 / B站 / 抖音的搜索下拉框；今天 57 个种子拿到 1,635 条原始词、合并去重 1,195 条，按“出现平台数 + 跨种子词数 + 下拉排名”取前 25 条——从“大家正在问什么”反推视频选题。
- **小红书 · 小白都在问**（可选，需本机 ego 浏览器登录小红书并开启 `xhs_enabled`）：用 6 个 AI 关键词在小红书搜索，按真人点击步进去点开 12 篇笔记、读 142 条评论，筛出 24 条真实提问（例：“国内怎么注册”“水印怎么去掉”“生成的 PPT 插图可控吗”），加 4 条问题式帖子标题和 69 个“大家都在搜”。走本机登录态、不直连深链、遇验证即停。
- **本地网页**：搜索框、板块筛选、近 7 天热门聚合（上榜天数 + 累计热度）与 Top8 条形图；周一、周日默认打开周榜；每 30 秒检查更新，每天 08:30 后自动刷新。
- **数据源自检**：基础 7 项检查（TrendRadar / intel-radar / B站热门榜 / 搜索下拉词 / muse-xkit / FxEmbed / 本地页面服务）+ 开了小红书后多 1 项（共 8 项）。哪项失效，页面顶部橙色条直接点名，每天早报也会提醒。
- **复制方便**：每条有“复制”按钮（标题 + 原链接）；“复制当天清单”一键把整天清单复制成 Markdown，方便丢给 AI 或存档。
- **零手工**：一条命令跑完采集 → 整理清单 → 自检 → 渲染页面；Windows 安装器自动建每日计划任务和桌面像素小鲸鱼图标。

> 不做：今日头条（按要求去掉）、抖音（免登录只有 50 条总热榜、几乎筛不出 AI 话题，且搜索/热点宝需登录，未接入）。

## 数据从哪来

| 来源 | 是什么 | 许可证 | 说明 |
|---|---|---|---|
| [sansan0/TrendRadar](https://github.com/sansan0/TrendRadar) | 百度热搜、华尔街见闻、澎湃新闻、B站热搜、财联社热门、凤凰网、贴吧、微博、抖音、知乎共 10 个热榜（已去掉今日头条） | GPL-3.0 | 主力；安装时从上游下载，不打包进本仓库 |
| [garycaogan/gary-intel-radar](https://github.com/garycaogan/gary-intel-radar) | AI / AI 视频垂类源（B站搜索与热门、GitHub、Hugging Face、HN、量子位、Product Hunt）与 B站 AI 热搜词，免费源模式 | MIT | 只用免费源、不配任何 Key、不调用模型 |
| [哔哩哔哩热门榜](https://www.bilibili.com/popular) | B站热门榜 Top 50 里筛 AI / 科技相关视频，带 UP主、播放、点赞、原视频链接 | 公开接口（免登录） | 只列 AI/科技相关，避免掺入娱乐八卦 |
| 百度 / B站 / 抖音 搜索下拉词 | 52 个固定 AI 场景种子词（每天自动 +5 个新种子）在三个平台的下拉搜索建议，合并去重后按跨平台/跨种子/下拉排名排序 | 公开接口（免登录） | 代表“小白都在问”板块；知乎建议接口 403，未接入 |
| 小红书（可选） | 自己账号登录的 ego 浏览器：搜 AI 关键词 → 卡片真实点击进笔记 → 读评论区 → 筛出评论里的提问、问题式帖子标题、大家都在搜 | 本人登录态；不使用签名/绕过风控 | 代表“小红书·小白都在问”板块；默认关闭，需 `xhs_enabled=true` + ego-browser + 已登录小红书 |
| [Jonnyhlkw/muse-xkit](https://github.com/Jonnyhlkw/muse-xkit) + [FxEmbed](https://docs.fxembed.com/api/introduction) | X/推特：muse-xkit 搜索找帖，FxEmbed 公开接口核对点赞/转发/浏览 | MIT / 公开 API | 不需要 API Key、不登录 X；只留近 7 天，按“点赞 + 3×转发”排序 |
| 本仓库（我们写的整理层） | 跨平台合并去重、热度排序、近 7 天聚合、网页、源自检、安装器 | MIT | 见本文件与 [THIRD_PARTY.md](THIRD_PARTY.md) |

> 热榜标题只是线索，不是已核实事实；写之前先点原链接核实。

## 一键安装

### 方式 A：把这段话发给你的 Agent（推荐）

```text
请帮我把这个开源项目安装到我的电脑：https://github.com/ZiOstudio/daily-topic-radar
做法：先 git clone 这个仓库到本地（如果直连 GitHub 失败就加代理，例如
git -c http.proxy=http://127.0.0.1:7897 -c https.proxy=http://127.0.0.1:7897 clone https://github.com/ZiOstudio/daily-topic-radar.git ；
或者直接下载仓库 ZIP 解压），然后阅读仓库里的 README.md 和 AGENTS.md；
确认本机 Python 3.12+ 后，在仓库目录运行 python install.py（网络需要代理就加 --proxy 你的代理；Windows 可双击 install-windows.cmd）；
装完运行 python source_health.py 确认所有检查项都 OK，打开 http://127.0.0.1:8765/ 给我看，
并告诉我以后每天怎么自动更新、怎么手动补跑。不要动我电脑里已有的其他文件。
```

**为什么把链接丢给 Agent 就够了？**

- 仓库里带 `AGENTS.md` —— 专门写给 Agent 的安装与验收步骤（检查 Python → 运行安装器 → 跑自检 → 汇报什么）。
- `install.py` 会自己完成全部脏活：下载三个上游、建 TrendRadar 虚拟环境并装依赖、写配置、把 TrendRadar 调成“只抓本地、不推送、不调模型”、生成启动脚本、建桌面图标、建每天 08:30 的计划任务（Windows 计划任务 `DailyTopicRadar`）、首次采集并渲染网页、自动打开页面。
- 唯一的两个前提：电脑上有 **Python 3.12+**、能访问 GitHub 和 PyPI。网络需要代理时让 Agent 加 `--proxy http://127.0.0.1:7897`。如果 Agent 访问不了 GitHub，让它下载仓库 ZIP 解压后照样能装。

### 方式 B：自己动手（Windows 10/11）

前提：装好 **Python 3.12 或更高**（[python.org](https://www.python.org/downloads/)，安装时勾选 Add python.exe to PATH），能访问 GitHub。

1. 下载本仓库（`git clone https://github.com/ZiOstudio/daily-topic-radar.git`，或点 Code → Download ZIP 解压）
2. 在仓库目录双击 **`install-windows.cmd`**，或命令行运行：

   ```bash
   python install.py
   ```

3. 等它跑完（首次 5～10 分钟：下载三个上游、装 TrendRadar 依赖、首次采集约 3～8 分钟），桌面会出现 **每日选题雷达** 像素小鲸鱼图标，双击弹出网页：`http://127.0.0.1:8765/`

可选参数：

| 参数 | 作用 |
|---|---|
| `--proxy http://127.0.0.1:7897` | 下载与抓取走代理（部分网络下 X 源 / B站需要） |
| `--data-dir D:\radar\data` | 数据/页面/日志目录（默认 `~/daily-topic-radar/data`） |
| `--tools-dir D:\radar\tools` | 三个上游工具目录（默认 `~/daily-topic-radar/tools`） |
| `--port 8765` | 网页端口（默认 8765，被占用会自动换下一个） |
| `--schedule-time 08:30` | 每天自动运行的时间（Windows 计划任务 `DailyTopicRadar`） |
| `--no-schedule` / `--no-shortcut` / `--no-open` | 不建计划任务 / 不建桌面图标 / 装完不自动打开网页 |
| `--no-run` | 装完先不采集 |
| `--update` | 重新下载三个上游的最新代码 |
| `--skip-x` | 不装 muse-xkit（X/推特板块将缺省不可用） |

非 Windows：装好 Python 3.12+ 与三个上游后，`python run_pipeline.py` 跑数据、`python radar_server.py` 起网页，用 crontab 每天定时跑 `run_pipeline.py` 即可（安装器暂只自动建 Windows 计划任务和快捷方式）。

## 装完之后每天怎么用

- **看清单**：双击桌面“每日选题雷达”→ 浏览器打开 `http://127.0.0.1:8765/`。
  - “今天 / 某日选题”看当天完整清单，旧日期可切换；“近 7 天热门”看过去一周累计热度，可按“全部 / AI科技 / 小白在问 / 知乎 / B站热门 / AI视频 / X推特”筛。
  - 也可以直接用链接参数：`http://127.0.0.1:8765/#daily`、`http://127.0.0.1:8765/#weekly`。
- **每天自动更新**：Windows 安装器会建计划任务 `DailyTopicRadar`，每天 08:30 调 `run-daily.cmd`（采集 → 整理 → 自检 → 渲染），跑完页面自动刷新。删除：`schtasks /Delete /TN DailyTopicRadar /F`。
  - 想在聊天里每天收到早报？这一步交给你的 Agent 做即可：让它每天读 `data/topics-YYYY-MM-DD.json` 的 `sections` 并在对话里列出前 10 条。
- **手动补跑**：`"<数据目录>\run-daily.cmd"`；只看不采：`python run_pipeline.py --skip-collect`。
- **源自检**：页面顶部“数据源自检”绿色=全部正常，橙色=哪项挂了并点名；点一下可展开 7 项明细（也可看 `data/health-latest.json`）。

## 配置（config.json）

安装器写在 `~/daily-topic-radar/config.json`（项目里示例见 [config.example.json](config.example.json)），也可以用环境变量 `RADAR_CONFIG` 指定别的配置文件：

| 键 | 说明 |
|---|---|
| `data_dir` | 数据、页面、日志目录 |
| `tools_dir` | 三个上游根目录（`trendradar_dir` / `intel_radar_dir` / `muse_xkit_dir` 可单独覆盖） |
| `proxy` | 可选代理，例 `http://127.0.0.1:7897`；不填则直连 |
| `port` | 网页端口，默认 8765 |
| `x_queries` / `x_count` / `x_window_days` / `x_max_items` | X 搜索关键词、每词条数、只保留几天、最多展示几条 |
| `question_seeds` | 可选：替换“小白都在问”的 52 个固定种子词（入门 / 办公 / 图片视频 / 变现 / 学业 / 编程 Agent / 工具名）；每天自动新增的新种子另存在 `data/question-auto-seeds.json`，最多 30 个 |
| `xhs_enabled` / `xhs_keywords` / `xhs_notes_per_keyword` / `xhs_max_comments` | 可选：开启小红书评论提取（默认 `false`）。需要本机已装 ego-browser 并在对应空间登录小红书；关键词默认 6 个、每个关键词点开 2 篇笔记、每篇取前 15 条评论 |
| `xhs_space_id` / `xhs_profile_hint` | 可选：小红书登录所在的 ego 空间 id（本机是 2）或 profile 名（默认 `EDGE`） |
| `mirror_dir` | 可选：把生成好的 `index.html` 另复制一份到别的目录 |

## 目录结构

```
daily-topic-radar/
├─ install.py / install-windows.cmd   一键安装
├─ install.py 生成的（默认在 ~/daily-topic-radar/）
│  ├─ config.json                     本机配置
│  ├─ tools/                          TrendRadar / intel-radar / muse-xkit（安装时下载）
│  └─ data/                           topics-日.json、weekly-日.json、index.html、health-latest.json、原始快照/、logs/
├─ radar_config.py                    统一配置层
├─ run_daily_radar.py                 采集：TrendRadar + intel-radar + X + B站
├─ fetch_x.py                         X/推特：muse-xkit 搜帖 + FxEmbed 核对
├─ fetch_channels.py                  B站热门榜：Top 50 热门视频（整理时筛 AI/科技相关）
├─ fetch_questions.py                 搜索下拉词：百度 / B站 / 抖音对 52 个 AI 场景种子词的建议词 → 小白都在问
├─ fetch_xhs_questions.py             小红书·小白都在问（可选）：ego 浏览器搜 AI 关键词→点开笔记→读评论→筛提问
├─ build_daily_topics.py              生成当天清单（合并去重 + 热度排序）
├─ source_health.py                   数据源自检（7 项）
├─ render_dashboard.py                渲染 index.html / 日 md / 周榜 JSON
├─ dashboard_template.html            页面模板
├─ radar_server.py                    本地只读网页服务 + /api/version + /api/health
├─ configure_trendradar.py            把 TrendRadar 调成“只抓本地文件、不推送不调模型”，并去掉今日头条
├─ run_pipeline.py                    一条命令跑完整流程 + 写日志
└─ assets/                            像素小鲸鱼图标与截图
```

## 常见问题

- **小红书评论能抓吗？安全吗？** 能，但要提前在本机 ego 浏览器的一个空间里登录好小红书，并把它对应的 `xhs_profile_hint`（如 `EDGE`）或 `xhs_space_id` 填进 config、`xhs_enabled` 设为 `true`。脚本走真实搜索 → 卡片点击 → 读评论区（不直连深链、不绕验证），任何一步触发验证/登录墙就停止并在自检里标橙。抓的是公开可见的笔记与评论，只做本地选题参考，评论版权归原作者；如果账号或环境不方便，就保持默认关闭，只用免登录的“小白都在问”下拉词板块。
- **“小白都在问”是怎么来的？** 52 个固定种子词（入门 9 / 办公职场 7 / 图片视频 10 / 变现自媒体 6 / 学业 4 / 编程 Agent 5 / 工具名 11）+ 每天自动从“三平台都出现、够短、够热”的下拉词里挑最多 5 个新种子（存量上限 30，保存在 `data/question-auto-seeds.json`）；分别查百度、B站、抖音公开搜索下拉词，合并去重后按“出现平台数 + 跨种子词数 + 下拉排名”取前 25 条；点标题跳百度搜索结果。今天 57 个种子 → 1,635 条原始词 → 1,195 条去重 → 前 25 条入清单，约 27 秒。可在 config.json 的 `question_seeds` 换成自己的固定种子；自动新增的种子不会把热门问题挤出榜单。它是需求线索不是事实。知乎搜索建议接口 403、小红书和微信搜一搜需要登录，暂未接入。
- **要填 API Key 吗？** 不用。TrendRadar、intel-radar 免费源、B站热门榜公开接口、百度/B站/抖音搜索下拉词、muse-xkit、FxEmbed 全部免 Key；免费模式没有 AI 点评。
- **为什么 X 板块今天没有帖子？** X 源靠 muse-xkit 的搜索腿，偶尔会搜不到；页面自检条会标橙点名，第二天会自动重试。网络受限时安装加 `--proxy`，或在 config.json 里填 `proxy`。
- **为什么没有今日头条和抖音？** 今日头条按要求去掉了（不抓也不列）；抖音免登录只开放 50 条总热榜、基本筛不出 AI 话题，搜索接口要登录，所以没有接入。
- **B站板块怎么筛的？** 抓 B站热门榜 Top 50，标题或简介命中 AI/科技关键词的才留在板块里（今天命中 6 条）；B站 AI 热搜词单独一块。
- **TrendRadar 下载慢/失败？** 安装器会依次尝试配置的代理、系统代理、直连；公司网络请加 `--proxy`。
- **数据会上传吗？** 不会。页面服务只监听 `127.0.0.1`，只读本地文件；没有任何推送 webhook。

## 致谢 / Acknowledgements

这个项目是站在一堆开源项目和公开接口的肩膀上的，真诚感谢：

- **[sansan0/TrendRadar](https://github.com/sansan0/TrendRadar)** —— 10 个中文平台热榜的采集全部靠它，没有 TrendRadar 就没有这个雷达。GPL-3.0。
- **[garycaogan/gary-intel-radar](https://github.com/garycaogan/gary-intel-radar)** —— 提供 AI / AI 视频垂类源与 B站 AI 热搜词。MIT。
- **[Jonnyhlkw/muse-xkit](https://github.com/Jonnyhlkw/muse-xkit)** —— 免 Key 的 X 搜索与找帖工具，X 板块靠它找帖子。MIT。
- **[FxEmbed / FxTwitter](https://docs.fxembed.com/api/introduction)** —— 免登录、免 Key 的公开 JSON 接口，用来核对 X 单帖的点赞、转发、浏览与作者。
- **[ourongxing/newsnow](https://github.com/ourongxing/newsnow)** —— TrendRadar 的热榜数据来自 NewsNow 的公开聚合接口，一并感谢这个上游。
- **[哔哩哔哩](https://www.bilibili.com/popular)** —— 公开的热门榜接口，让我们能拿到 B站 热门视频的 UP主、播放与点赞。
- **百度、哔哩哔哩、抖音的公开搜索下拉词接口** —— “小白都在问”板块靠它们把“大家正在搜什么”聚出来，一并感谢。
- **[PyYAML](https://pyyaml.org/)** —— 我们这层的唯一第三方 Python 依赖；以及所有上游项目依赖的 [Python](https://www.python.org/) 生态。

以上项目各自保留自己的许可证和版权；本仓库只包含我们写的整理层，详见 [THIRD_PARTY.md](THIRD_PARTY.md)。

## 许可证

本仓库自己的脚本、页面模板、图标：MIT（见 [LICENSE](LICENSE)）。
