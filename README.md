# 每日选题雷达（daily-topic-radar）

<p>
  <img alt="license" src="https://img.shields.io/github/license/ZiOstudio/daily-topic-radar">
  <img alt="python" src="https://img.shields.io/badge/python-3.12%2B-blue">
  <img alt="api key" src="https://img.shields.io/badge/API%20Key-不需要-brightgreen">
</p>

把 10 个中文热榜、B站热门、AI 垂类源、百度/B站/抖音搜索下拉词、**小红书 AI 帖评论里的提问、知乎 AI 相关问题、B站 AI 教程视频评论里的提问、各平台 AI 领域高赞内容（笔记 / 回答 / 视频 / 评论）**（这几个可选，需本机 ego 浏览器登录）和 X/推特精选每天自动抓一遍，在本机生成一页按热度排好的完整选题清单。

**免费、不需要任何 API Key、数据只存在自己电脑；不替你挑题，只把清单、热度和原链接列出来，你自己选。**

> 给谁用：每天要找选题的自媒体 / 内容创作者、做 AI 工具的独立开发者、想追 AI 热点的人。
> 不适合谁：想要一键自动写稿、自动发布或自动赚钱的人（它只做采集和清单，不写稿、不发布）。

![每日选题雷达页面截图](assets/screenshot-daily.png)

<p align="center"><img src="assets/icon-256.png" width="96" alt="像素小鲸鱼图标"></p>

## 一眼看懂

9 张 4:5 图解卡片：它是什么、四个方向各看什么、为什么免费、在问和在看怎么分工、规则拆爆款、自检、顺手功能、它不做什么、怎么开始。全部原图在 [docs/explainer/](docs/explainer/)，附 `deck.json` 可重新生成。

![每日选题雷达 · 图解卡片封面](docs/explainer/page-01.png)

## 它有什么

- **爆款选题（置顶 · 金色标识）**：跨平台已验证的爆款选题——**YouTube 上已经爆过的视频**（播放 ≥10 万且 ≥同期 10 条块中位 2 倍、发布 3～180 天，中英双语搜索）＋ **X 上高赞长文**（近 180 天、点赞 ≥100、正文 ≥400 字）＋ **知乎高赞回答/文章**（关键词搜索、赞同 ≥100，经本机 EGO 浏览器在 EDGE 配置的后台新空间读搜索页、不占用你正在用的空间，免费；只当补充源），由 Bot 读标题/简介/节选写成中文选题卡：中文可写题目、原视频/原文数据、来源（视频/长文/知乎回答 + 中英文）、可产出（公众号长稿 / 短视频 / 短文）、**可抄性（谁都能抄 / 需要独有资产）**、可写切口与增量建议、P0/P1 推荐级别。它是页面第一个板块、默认选中，每条也能点“已采纳”；配了 `pool_path` 时，点“已采纳”会自动按《选题池.md》标准格式追加一条候选，取消采纳就撤回。数据源脚本 `fetch_viral_topics.py`（YouTube）、`fetch_viral_articles.py`（X 长文，muse-xkit 搜索 + FxEmbed 读全文，免费）与 `fetch_viral_zhihu.py`（知乎高赞，EGO 浏览器在 EDGE 配置的后台新空间，不占用正在用的空间），卡片文件是数据目录的 `爆款选题-YYYY-MM-DD.json`。往期 `爆款选题-*.json` 里出现过的链接与已采纳（`adopted.json`，section=viral）的链接由 `viral_history.py` 自动去重，不再跨周重复推；`pool_status.py` 统计《选题池.md》的 候选/已定/已发，每周一任务末尾会报数并在已定 <6 时提醒补池。
- **一份完整清单（页面顺序）**：**小白在看** → **小白在问**（百度/B站/抖音搜索下拉词）→ **X/推特精选** → 小红书 / 知乎 · 小白在问 → 知乎 Top10 → **AI/科技热题 + B站 AI 热搜词（AI视频）** 相邻 → **B站热门视频 + B站评论提问** 相邻；分板块列出来，不截断、不替你砍成一条。页面筛选按钮和周榜分类也按这个顺序排。
- **小白在问**：52 个固定场景种子词（入门 / 办公 / 图片视频 / 副业变现 / 学业 / 求职 / 编程 Agent / 11 个工具名）+ **每天自动从高分下拉词里新增最多 5 个新种子**（存量上限 30），去查百度 / B站 / 抖音的搜索下拉框；今天 57 个种子拿到 1,635 条原始词、合并去重 1,195 条，按“出现平台数 + 跨种子词数 + 下拉排名”取前 25 条——从“大家正在问什么”反推视频选题。
- **小红书 · 小白在问**（可选，需本机 ego 浏览器登录小红书并开启 `xhs_enabled`）：用 6 个 AI 关键词在小红书搜索，按真人点击步进去点开 12 篇笔记、读 142 条评论，筛出 24 条真实提问（例：“国内怎么注册”“水印怎么去掉”“生成的 PPT 插图可控吗”），加 4 条问题式帖子标题和 69 个“大家都在搜”。走本机登录态、不直连深链、遇验证即停。
- **知乎 · 小白在问**（可选，需本机 ego 浏览器登录知乎并开启 `zhihu_enabled`）：用 6 个 AI 关键词搜索知乎，去重拿到 47 个问题，按“命中关键词数 + 赞同数”取前 20 条（例：“如何自学人工智能？”“作为小白，怎样才能真正学会使用AI工具？”）。不是知乎下拉词，是搜索页里的真实问题链接。
- **B站 · 小白在问**（可选，需本机 ego 浏览器登录B站并开启 `bili_comments_enabled`）：用 6 个 AI 关键词搜 B站，打开 12 个 AI 教程视频，用页面登录态读 467 条评论（含回复），筛出 20 条提问（例：“千问豆包这种算什么，也算agent吗”“Qoder不充会员的话能一直用吗？”）。
- **小白在看**（可选，和上面三个登录态源一起出现）：各平台 AI 领域已经拿到高赞的内容，和“小白在问”（需求线索）分开列——小红书笔记按赞取前 8（例：“AI做PPT又丑又假？别再一键生成了”5946 赞）、知乎高赞回答/文章取前 8（例：“掌握人工智能，从基础知识开始”9661 赞同）、B站视频按点赞取前 4（最高 21 万赞 / 444 万播放）+ 高赞评论 6 条；板块说明里给出各平台**爆款倍数（最高 ÷ 中位数）**。高赞说明被传播过、不等于事实；可以拿这里的爆款写法去回答“小白在问”里的问题。
- **关键词参考**：页面顶部可展开“今日热词 + 12 个行业词表”，**点词直接复制到剪贴板**（不再跳转必应搜索）；今日热词按当天数据生成，行业词表可自己改（`keyword-reference.json`，放数据目录可覆盖默认）。
- **规则版拆爆款**：小白在看 / 对标池每条下方有“可写切口”，按标题特征（数字清单 / 疑问钩子 / 避坑警告 / 教程保姆级 / 对比反差等）+ 钩子 + 套用建议；高互动条目显示“爆款 N×”（高于平台中位数）。纯规则、不调模型、不花钱。
- **评论提问去水**：小红书 / B站评论提问会过滤玩梗、反问、附和（“真的假的？”“笑死”“同问”等），并按“点赞 + 求助句式”排序（命中“求推荐 / 怎么用 / 有没有 / 哪里找”等越多越靠前）。
- **每日新旧对比**：每天生成清单时和上一份 `topics-*.json` 对比，今天新出现的条目标“新上榜”，昨天有今天没的收进“看昨天掉榜的 N 条”折叠列表；顶部显示“较昨日：新上榜 N 条 · 掉榜 M 条”。
- **对标池（可选，默认空）**：在数据目录建 `benchmark-accounts.json`（示例见 `benchmark-accounts.example.json`）或在 config 填 `benchmark_accounts`，按平台填博主主页（B站 / 知乎 / 小红书；X 对标暂未支持），每天抓最近作品按互动排序；每个账号最多显示 `benchmark_per_account` 条（默认 6），`benchmark_max_age_days` 可设只看最近 N 天（默认 0 不限；目前 B站主页有发布日期才会过滤）。不配账号就不显示这个板块。
- **“已采纳”标记**：小白在问 + 小白在看这一族每条带一个“已采纳”按钮，未采纳为白底细描边；点一下变纯黑底白字并把采纳时间记在本机 `data/adopted.json`，旁边显示“刚刚采纳 / 3 分钟前采纳 / 2 小时前采纳”，每天重新生成清单也不会丢；再点一次取消采纳。
- **“已采纳”列表**：页面顶部多一个“已采纳”视图（带数量角标，`#adopted` 可直达），按采纳时间从新到旧列出已采纳的选题：标题（可点原链接）、来源板块、热度/标签、采纳的精确时间 + “多久之前采纳”，每行可“取消采纳”；记录仍只存本机 `data/adopted.json`。
- **本地网页**：搜索框、板块筛选（没有“全部板块”总开关，默认选中第一个“小白在看”，想看哪个板块自己点）、近 7 天热门聚合（上榜天数 + 累计热度）与 Top8 条形图；周一、周日默认打开周榜；每 30 秒检查更新，每天 08:30 后自动刷新。
- **数据源自检**：基础 8 项检查（TrendRadar / intel-radar / B站热门榜 / 搜索下拉词 / muse-xkit / FxEmbed / 本地页面服务 / 本机定时更新）+ 开了小红书 / 知乎 / B站评论后每多一项（全开共 11 项）。自检是页面顶部 5 个概览方块里的第 5 块；哪项失效，该方块变黑底白字直接点名，点一下弹出明细，每天早报也会提醒。
- **复制方便**：每条有“复制”按钮（标题 + 原链接）；“复制当天清单”一键把整天清单复制成 Markdown，方便丢给 AI 或存档。
- **Agent 可直接读**：本地 API（`/api/topics`、`/api/dates`、`/api/adopted`、`/api/health`）与 RSS（`/feed.xml`），免费、免 Key、只读。
- **版本提示 + 一键更新**：页面右上角显示当前版本（`v1.5.0`）；GitHub 上发了新版本时，右上角会出现“发现新版本 vX.Y.Z · 点此更新”，点一下自动拉新代码、重新渲染页面并重启本地服务，页面自动刷新。
- **零手工**：一条命令跑完采集 → 整理清单 → 自检 → 渲染页面；Windows 安装器自动建每日计划任务和桌面像素小鲸鱼图标。

> 不做：今日头条（按要求去掉）、抖音（免登录只有 50 条总热榜、几乎筛不出 AI 话题，且搜索/热点宝需登录，未接入）。

## 数据从哪来

| 来源 | 是什么 | 许可证 | 说明 |
|---|---|---|---|
| [sansan0/TrendRadar](https://github.com/sansan0/TrendRadar) | 百度热搜、华尔街见闻、澎湃新闻、B站热搜、财联社热门、凤凰网、贴吧、微博、抖音、知乎共 10 个热榜（已去掉今日头条） | GPL-3.0 | 主力；安装时从上游下载，不打包进本仓库 |
| [garycaogan/gary-intel-radar](https://github.com/garycaogan/gary-intel-radar) | AI / AI 视频垂类源（B站搜索与热门、GitHub、Hugging Face、HN、量子位、Product Hunt）与 B站 AI 热搜词，免费源模式 | MIT | 只用免费源、不配任何 Key、不调用模型 |
| [哔哩哔哩热门榜](https://www.bilibili.com/popular) | B站热门榜 Top 50 里筛 AI / 科技相关视频，带 UP主、播放、点赞、原视频链接 | 公开接口（免登录） | 只列 AI/科技相关，避免掺入娱乐八卦 |
| 百度 / B站 / 抖音 搜索下拉词 | 52 个固定 AI 场景种子词（每天自动 +5 个新种子）在三个平台的下拉搜索建议，合并去重后按跨平台/跨种子/下拉排名排序 | 公开接口（免登录） | 代表“小白在问”板块；知乎下拉建议接口 403，未用（知乎提问另走 EGO 搜索页） |
| 小红书（可选） | 自己账号登录的 ego 浏览器：搜 AI 关键词 → 卡片真实点击进笔记 → 读评论区 → 筛出评论里的提问、问题式帖子标题、大家都在搜 | 本人登录态；不使用签名/绕过风控 | 代表“小红书·小白在问”板块；默认关闭，需 `xhs_enabled=true` + ego-browser + 已登录小红书 |
| 知乎（可选） | 自己账号登录的 ego 浏览器：打开知乎搜索页 → 读问题链接、标题、赞同数 → 按命中关键词数与赞同数排序 | 本人登录态 | 代表“知乎 · 小白在问”板块；默认关闭，需 `zhihu_enabled=true` + ego-browser + 已登录知乎 |
| B站评论（可选） | 自己账号登录的 ego 浏览器：搜 AI 关键词 → 打开 AI 教程视频页 → 用页面登录态读评论区接口（含回复）→ 筛出评论里的提问 | 本人登录态 | 代表“B站 · 小白在问”板块；默认关闭，需 `bili_comments_enabled=true` + ego-browser + 已登录B站 |
| 小白在看（高赞内容，可选） | 复用上面三个登录态源：小红书笔记按赞、知乎搜索高赞回答/文章、B站视频按点赞 + 高赞评论 | 本人登录态（同上） | 与“小白在问”分开：一个看需求（问什么），一个看已被验证的爆款供给（什么内容火了） |
| [Jonnyhlkw/muse-xkit](https://github.com/Jonnyhlkw/muse-xkit) + [FxEmbed](https://docs.fxembed.com/api/introduction) | X/推特精选：muse-xkit 搜索找帖（话题词 + AI 大佬白名单 `from:` 查询），FxEmbed 公开接口核对点赞/转发/浏览/粉丝 | MIT / 公开 API | 不需要 API Key、不登录 X；只收 AI 大佬 / 高互动热门 / 应用落地，过滤纯链接、过短、营销水文与低粉小号 |
| 对标池（可选） | 你自己配置的博主主页（B站 / 知乎 / 小红书；X 暂未支持）；用 EGO 浏览器抓最近作品，按互动排序；规则拆解标题特征 | 本人登录态 | 默认空、不启用；填 `benchmark_accounts` 或 `benchmark-accounts.json` 才出现 |
| 本仓库（我们写的整理层） | 跨平台合并去重、热度排序、近 7 天聚合、网页、源自检、安装器 | MIT | 见本文件与 [THIRD_PARTY.md](THIRD_PARTY.md) |

> 热榜标题只是线索，不是已核实事实；写之前先点原链接核实。

## 每个板块需要什么（一眼表）

> 说明：文中的“EGO 浏览器”指 **ego (lite)**（Citro Labs 出品、内置自动化 SDK 的 Chromium 浏览器，通过 `ego-browser` 驱动）。作者本机在 EGO 浏览器里用了一个叫 `EDGE` 的登录空间（空间 id=2，profile 名 `EDGE`——这只是配置里的空间名），知乎、小红书、B站都登录在里面。EGO 浏览器免费，见 [citrolabs/ego-lite](https://github.com/citrolabs/ego-lite)。

**一句话：基础板块装好就能用（不用登录、不要任何 API Key）；只有“小红书 / 知乎 / B站评论”三个源和“小白在看”需要 EGO 浏览器 + 你自己登录过对应网站，默认关闭，要自己开。**

| 板块 | 需要什么 | 要登录吗 | 默认状态 |
|---|---|---|---|
| AI / 科技热题 | TrendRadar 的 10 个中文热榜（安装器会自动下载） | 不要 | 装好就能用 |
| 小白在问（下拉词） | 百度 / B站 / 抖音公开搜索下拉词接口 | 不要 | 装好就能用 |
| 知乎 Top10 | TrendRadar 的知乎热榜 | 不要 | 装好就能用 |
| B站热门视频 | B站热门榜公开接口 | 不要 | 装好就能用 |
| B站 AI 热搜词 | intel-radar 免费源（安装器会自动下载） | 不要 | 装好就能用 |
| X / 推特精选 | muse-xkit（安装器自动下载，`--skip-x` 可跳过）+ FxEmbed 公开接口；部分网络需代理 | 不要（不登录 X、不要 API Key） | 装好就能用（需装 muse-xkit） |
| 小红书 · 小白在问 | **EGO 浏览器 + 已登录小红书**；`xhs_enabled: true` | 要（小红书） | 默认关闭；装了 EGO 并在空间里登录小红书后可开 |
| 知乎 · 小白在问 | **EGO 浏览器 + 已登录知乎**；`zhihu_enabled: true` | 要（知乎） | 默认关闭 |
| B站 · 小白在问（评论区） | **EGO 浏览器 + 已登录B站**；`bili_comments_enabled: true` | 要（B站） | 默认关闭 |
| 小白在看（高赞内容） | 复用上面三个登录态源：哪个开了就有哪个平台的高赞（小红书高赞笔记、知乎高赞回答/文章、B站高赞视频与高赞评论） | 同上（随三个开关） | 默认关闭；随三个开关出现 |
| 已采纳按钮 | 本机 `radar_server.py`（本地网页服务，只监听 127.0.0.1）+ `data/adopted.json` | 不要 | 装好就能用；要用 `http://127.0.0.1:8765/` 打开页面才能保存 |
| 数据源自检 | 本机文件 + 上面各来源；基础 8 项，三个登录态源各多 1 项（全开 11 项） | 不要 | 装好就能用 |

### 一、需要 EGO 浏览器登录的板块（可选，默认关闭）

| 功能 / 板块 | 登录态怎么用 | 配置开关 | 前提 |
|---|---|---|---|
| 小红书 · 小白在问 | EGO 浏览器搜 AI 关键词 → 真实点开笔记 → 读评论 → 筛提问；同时供“小白在看”的小红书高赞笔记 | `xhs_enabled` | 本机装了 `ego-browser`，并在空间里登录了小红书 |
| 知乎 · 小白在问 | EGO 浏览器打开知乎搜索页 → 读问题链接、赞同数、高赞回答/文章 | `zhihu_enabled` | 本机装了 `ego-browser`，并在空间里登录了知乎 |
| B站 · 小白在问（评论区） | EGO 浏览器搜 AI 关键词 → 打开 AI 视频页 → 带登录态读评论与回复、视频点赞/播放；同时供“小白在看”的高赞视频与评论 | `bili_comments_enabled` | 本机装了 `ego-browser`，并在空间里登录了B站 |
| 小白在看（高赞内容） | 不需要单独开关，上方三个登录态源哪个开着就取哪个平台的高赞内容 | 随上面三个 | 同上 |
| 遇到验证 / 登录墙 | 脚本停下并在源自检里标橙（不绕验证、不代填密码、不代发布，必要时由你本人在浏览器里处理） | — | 你自己登录一遍再重跑即可 |

- 作者本机（Windows）的这三项都开了：EGO 浏览器的 `EDGE` 空间（id=2，profile 名 `EDGE`，只是空间名）里已登录知乎、小红书、B站。
- 这三个登录态源同时喂两个板块：**“小白在问”**（需求线索）和**“小白在看”**（各平台高赞内容），在页面里分开列，方便对照“用什么写法回答什么问题”。
- 换电脑 / 换账号：先装 `ego-browser` 并在 EGO 里登录好这三个站，再把空间 id 或 profile 名填进 `config.json`（`xhs_space_id` / `zhihu_space_id` / `bili_space_id` 或对应的 `*_profile_hint`），并把三个开关设成 `true`。
- 脚本会优先用 EGO 浏览器里最近开着对应站点的那个空间（找不到才用 `*_space_id` / profile 名），所以换电脑/换账号后只要在 EGO 里登录好对应网站，一般不用改配置也能认到。
- 没装 `ego-browser` 或不想用登录态也没关系：这三个开关保持 `false`，其余板块照常工作；自检项数会自动少几项。

### 二、不需要登录、装好就能用的（公开接口 / 本机文件）

| 能力 / 板块 | 来源 | 需要登录吗 | 需要 API Key 吗 |
|---|---|---|---|
| AI / 科技热题、知乎 Top10 | TrendRadar 的 10 个中文热榜 | 不要 | 不要 |
| B站 AI 热搜词 / AI 垂类源 | intel-radar 免费源 | 不要 | 不要 |
| B站热门视频 | B站热门榜公开接口（Top 50 里筛 AI/科技） | 不要 | 不要 |
| 小白在问（下拉词） | 百度 / B站 / 抖音公开搜索下拉词 | 不要 | 不要 |
| X / 推特精选 | muse-xkit 搜索 + FxEmbed 公开接口（部分网络需代理） | 不要，不登录 X | 不要 |
| 本地网页 / 数据源自检 / 已采纳 | 本机文件与 `radar_server.py`（只监听 `127.0.0.1`） | 不要 | 不要 |

> EGO 浏览器不止用于这三个板块：按作者的使用规则，网页搜索、看原文、登录后页面、要真人点击的任务也优先走它；纯公开 API 的 JSON 直接走 HTTP 更快更稳。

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
  - “今天 / 某日选题”看当天清单，旧日期可切换，顶部板块按钮直接切换看哪个板块（默认选中“小白在看”，没有“全部板块”总开关）；“近 7 天热门”看过去一周累计热度，分类按钮默认选中第一个分类，想看哪类自己点。
  - 小白在问 + 小白在看一族每条有“已采纳”按钮（白底描边 → 黑底白字），点一下记录采纳时间并显示“几分钟前 / 几小时前采纳”；再点一次取消。记录存在 `data/adopted.json`，每天重新生成页面不会丢。
  - 也可以直接用链接参数：`http://127.0.0.1:8765/#daily`、`http://127.0.0.1:8765/#weekly`。
- **每天自动更新**：Windows 安装器会建计划任务 `DailyTopicRadar`，每天 08:30 调 `run-daily.cmd`（采集 → 整理 → 自检 → 渲染），跑完页面自动刷新。删除：`schtasks /Delete /TN DailyTopicRadar /F`。
  - 这个本机计划任务和“每天在聊天里收早报”是两回事：**不发早报只更新数据/页面**，停掉聊天早报不影响自动更新；反过来，如果这台机器上没有这个计划任务（或在数据目录看不到 `run-daily.cmd`），每天就不会自动更新——页面的自检「本机定时更新」会点名提示。
  - 电脑关机/睡眠/未登录时 08:30 不会跑，错过后手动双击数据目录 `run-daily.cmd` 补一下即可。
  - 想在聊天里每天收到早报？这一步交给你的 Agent 做即可：让它每天读 `data/topics-YYYY-MM-DD.json` 的 `sections` 并在对话里列出前 10 条。
- **手动补跑**：`"<数据目录>\run-daily.cmd"`；只看不采：`python run_pipeline.py --skip-collect`。
- **源自检**：页面顶部 5 个概览方块里的“数据源自检”一块——正常为白底显示“全部 N 项正常”，哪项挂了变黑底白字点名；点一下弹出明细（默认 8 项，开了三个登录态来源后最多 11 项；也可看 `data/health-latest.json`）。其中“本机定时更新”检查 `run-daily.cmd` 和 Windows 计划任务 `DailyTopicRadar` 在不在——这是每天 08:30 自动更新的唯一触发器；它 FAIL 说明当天不会有新清单，重跑 `python install.py --update` 或手动补跑 `run-daily.cmd`。

## 版本提示与一键更新

- **看版本**：页面右上角始终显示当前版本，例如 `v1.5.0`（版本号来自仓库根目录的 `VERSION` 文件）。
- **检查更新**：页面加载时和每 30 分钟会问一次本地服务 `/api/update/check`；服务去 GitHub 查最新 Release（查不到再读 main 分支的 `VERSION` 文件），比对版本号。连不上 GitHub 时不打扰，只保留本地版本号。
- **一键更新**：有新版本时右上角出现“发现新版本 · 点此更新”按钮。点一下 → 本地服务自动更新脚本目录 → 重新渲染页面 → 拉起新的服务进程替换旧的 → 页面自动刷新。
  - 用 `git clone` 装的：执行 `git pull --ff-only`（配置里有 `proxy` 会自动带上）。
  - 下载 ZIP 装的（目录里没有 `.git`）：下载 `main.zip` 解压后覆盖脚本目录，不删你的数据和配置。
  - 更新失败（网络不通、仓库有本地改动等）会在页面上提示原因；也可以手动更新：仓库目录 `git pull` 或重跑 `python install.py --update`。
- **接口**：`GET /api/update/check` 返回当前版本、最新版本、是否有更新；`POST /api/update`（带请求头 `X-Radar-Action: update`）执行更新。`GET /api/version` 里多了 `app` 字段（当前版本号）。

## Agent 接入（本地 API / RSS，免费）

当雷达服务在跑（桌面双击“每日选题雷达”或 `python radar_server.py`）时，别的 Agent 或脚本可以直接读（全部本机 `127.0.0.1`、只读、不要 Key）：

| 地址 | 作用 |
|---|---|
| `GET /api/topics` | 最新一天完整清单 JSON（原始 `topics-YYYY-MM-DD.json`） |
| `GET /api/topics?date=YYYY-MM-DD` | 指定某天的清单 |
| `GET /api/dates` | 已有清单的日期列表 |
| `GET /api/adopted` | 已采纳条目（key、采纳时间、标题） |
| `GET /api/health` / `GET /api/version` | 数据源自检 / 数据版本（含 `app` 当前版本号） |
| `GET /api/update/check` | 当前版本 `current`、GitHub 最新版本 `latest`、是否有更新 `has_update` |
| `POST /api/update` | 一键更新（需请求头 `X-Radar-Action: update`）：更新脚本 → 重渲染 → 重启服务 |
| `GET /feed.xml`（或 `/rss.xml`） | 最新一天清单的 RSS 2.0（标题 + 原链接 + 热度；最多 120 条） |

例：`curl http://127.0.0.1:8765/api/topics`；或把 `http://127.0.0.1:8765/feed.xml` 丢给 RSS 阅读器。

## 对标池（可选）

默认**为空、不启用**（页面不显示板块）。想加谁就选一种方式：

- **方式 1（推荐）**：在数据目录建 `benchmark-accounts.json`（格式照仓库里的 `benchmark-accounts.example.json`）：

  ```json
  {"accounts": [
    {"platform": "bilibili", "name": "某UP主", "url": "https://space.bilibili.com/123456789"},
    {"platform": "zhihu", "name": "某答主", "url": "https://www.zhihu.com/people/xxxx", "tab": "answers"},
    {"platform": "xiaohongshu", "name": "某博主", "url": "https://www.xiaohongshu.com/user/profile/xxxxxxxx"}
  ]}
  ```

- **方式 2**：在 `config.json` 里加 `"benchmark_accounts": [ ... 同上数组 ... ]`。

说明：
- 支持 `bilibili`（space.bilibili.com 数字 ID 主页）、`zhihu`（zhihu.com/people/ID，`tab` 可选 `answers` 回答 / `posts` 文章）、`xiaohongshu`（xiaohongshu.com/user/profile/ID）；**X 对标抓取暂未支持**（加了会明确报错，不影响其它账号）。
- 需要对应平台在 EGO 浏览器里已登录（和“小白都在问”用同一份登录态）；抓取失败（没登录/验证/主页链接不对）会在数据源自检里点名，并显示占位。
- 每个账号取最近作品按互动数排序，最多 6 条进“对标池”板块；和“小白在看”一样带“已采纳”、规则拆解。
- 条数 / 时间窗可配：`benchmark_per_account`（默认 6，1～20）每个账号最多显示几条；`benchmark_max_age_days`（默认 0 = 不限）只看最近 N 天——目前 B站主页能看到发布日期，知乎 / 小红书列表页没有日期，这两家按主页最近作品收。
- 数据目录的 `benchmark-accounts.json` 优先于 config；删掉文件/清空数组即可关闭。

## 爆款选题（置顶金色板块）实现细节

- **视频源** `fetch_viral_topics.py`：yt-dlp 搜 YouTube → 公开页取播放 / 发布日期 / 简介 → 频道页最近约 30 条按发布顺序**每 10 条划一块**，各算同期块中位数；候选的视频播放 ÷ 自己同期块中位数 = 倍数（默认 ≥2 倍才是异常爆款，不再跟整个频道 30 条的平均水准比，避免老视频靠时间滚出来的播放充数；找不到同块时按发布时间找最近的块，raw 里记 `time_block_index` / `time_block_n` / `baseline_method`，整体中位留在 `channel_median_all`）；中英双语搜索词；原始候选在 `原始快照/<日期>/viral-topics-raw.json`。
- **X 长文源** `fetch_viral_articles.py`：muse-xkit 搜 X → FxEmbed 读 article 全文 / 点赞 / 浏览（免费）；原始候选在 `原始快照/<日期>/viral-articles-raw.json`。
- **知乎高赞源** `fetch_viral_zhihu.py`：EGO 浏览器 EDGE 空间已登录知乎 → 搜索页读回答 / 文章的标题、作者、赞同、摘要、链接；原始候选在 `原始快照/<日期>/viral-zhihu-raw.json`。知乎只作补充（最多 2 条、排最后）。
- **卡片文件**：AI 整理成数据目录 `爆款选题-YYYY-MM-DD.json`（字段 title/link/heat/angle/tag/source/outputs/copy_type）；`build_daily_topics.py` 自动取最新一份放进板块 `viral`（排第一个、默认选中），页面卡片显示“来源：视频/长文/知乎回答 + 中英文”“可产出：公众号长稿 / 短视频 / 短文”与“复制性：谁都能抄 / 需要独有资产”。`copy_type` 的判断依据：爆是靠任何同行都能复制的标题/封面/切口→谁都能抄；靠作者独有的脸、名气、资金、实战经历或圈内资源→需要独有资产；拿不准一律写需要独有资产。
- **已采纳联动**：配了 `pool_path` 时，`radar_server.py` 的 `/api/adopted` 在爆款选题被点“已采纳”后自动按《选题池.md》标准格式追加候选（带 `<!-- radar-adopt:<key> -->` 标记），取消采纳撤回。
- **跨周去重**：三个抓取脚本出候选前用 `viral_history.seen_links(BASE, day)` 去掉往期 `爆款选题-*.json`（文件名日期早于 day）与 `adopted.json`（section=viral）里出现过的链接，raw 里记 `skipped_repeat`。
- **选题池提醒**：`pool_status.py` 统计《选题池.md》的 候选 / 已定 / 已发（`need_refill` = 已定 < 6），每周一任务末尾报数并提醒补池。
- **注意**：标题 / 简介 / 节选未逐段核实，卡片里要写明“写前看原片 / 原文核实”。

## 配置（config.json）

安装器写在 `~/daily-topic-radar/config.json`（项目里示例见 [config.example.json](config.example.json)），也可以用环境变量 `RADAR_CONFIG` 指定别的配置文件：

| 键 | 说明 |
|---|---|
| `data_dir` | 数据、页面、日志目录 |
| `tools_dir` | 三个上游根目录（`trendradar_dir` / `intel_radar_dir` / `muse_xkit_dir` 可单独覆盖） |
| `proxy` | 可选代理，例 `http://127.0.0.1:7897`；不填则直连 |
| `port` | 网页端口，默认 8765 |
| `x_queries` / `x_app_queries` / `x_count` / `x_window_days` / `x_max_items` | X 热搜词（默认 `OpenAI` / `Claude` / `Gemini` / `DeepSeek`）、应用向搜索词（默认 `AI 工具` / `AI 视频` / `AI workflow` / `Claude Code`）、每词条数、只保留几天、最多展示几条 |
| `x_elite_handles` / `x_elite_count` | AI 大佬白名单（默认 @OpenAI、@AnthropicAI、@claudeai、@GoogleDeepMind、@AIatMeta、@deepseek_ai、@karpathy、@sama、@DrJimFan、@simonw、@dotey、@op7418），每个大佬检索条数 | 
| `x_min_likes` / `x_elite_min_likes` / `x_min_followers` / `x_max_per_author` / `x_app_min_likes` | X 精选门槛：非大佬账号最少赞、大佬账号最少赞、非大佬账号最少粉丝、每个作者最多几条、应用落地帖最少赞（默认 80） |
| `x_high_likes` / `x_high_views` | 标“热门”的门槛：赞 ≥ 或浏览 ≥ |
| `x_elite_via_ego` | 默认 `true`：有 ego-browser 且已登录 X 时，先用 EGO 读大佬主页最近推文；失败自动回退 muse-xkit `from:` 搜索 |
| `x_block_handles` | 可选：X 黑名单账号数组（不写 @、不分大小写），这些账号的推文一律不进 X / 推特精选 |
| `benchmark_per_account` / `benchmark_max_age_days` | 对标池：每个账号最多显示几条（默认 6）、只看最近几天（默认 0 不限；目前只有 B站有发布日期会过滤） |
| `viral_queries` | 可选：爆款选题的 YouTube 搜索词，默认中英双语 18 个（12 个英文 + 6 个中文：AI 工具 教程 / AI 副业 / AI 办公 效率 / Claude Code 教程 / AI 提效 / DeepSeek 教程）；中英文频道都会进，卡片上标频道语种 |
| `viral_min_views` / `viral_channel_multiple` / `viral_min_age_days` / `viral_max_age_days` | 爆款选题三条门槛：播放下限（默认 10万）、≥同期块中位倍数（默认 2 倍；同期块 = 频道最近视频按发布顺序每 10 条一块，每块各算自己的中位数；候选不在近期列表时按发布时间找最近的块）、发布时间范围（默认 3～180 天） |
| `viral_per_query` / `viral_candidates_out` | 每个搜索词取前几条（默认 15）、最终留几条（默认 30） |
| `viral_article_queries` / `viral_article_per_query` | 爆款选题的 X 长文搜索词（默认 8 个中英词）、每个词取几条（默认 12） |
| `viral_article_window_days` / `viral_article_min_likes` / `viral_article_max_check` | X 长文门槛：近多少天（默认 180）、点赞下限（默认 100）、最多核对多少条候选（默认 40） |
| `viral_zhihu_keywords` / `viral_zhihu_min_votes` | 知乎高赞：搜索词（默认 6 个中英混合词）、赞同下限（默认 100）；需要本机 EGO 浏览器 EDGE 空间已登录知乎，失败只降级 |
| `pool_path` | 可选：《选题池.md》的完整路径；配了以后在爆款选题点“已采纳”会自动追加一条标准格式候选，取消采纳撤回。留空 = 不写 |
| `brief_dir` | 可选：每日选题简报目录（里面的 `YYYY-MM-DD.md`）；配了以后雷达页面顶栏出现“今日简报”按钮，点开弹窗按当前日期在线读当天简报（存 Obsidian 工作区也能看，读者不用装 Obsidian）。留空 = 不显示 |
| `question_seeds` | 可选：替换“小白在问”的 52 个固定种子词（入门 / 办公 / 图片视频 / 变现 / 学业 / 编程 Agent / 工具名）；每天自动新增的新种子另存在 `data/question-auto-seeds.json`，最多 30 个 |
| `xhs_enabled` / `xhs_keywords` / `xhs_notes_per_keyword` / `xhs_max_comments` | 可选：开启小红书评论提取（默认 `false`）。需要本机已装 ego-browser 并在对应空间登录小红书；关键词默认 6 个、每个关键词点开 2 篇笔记、每篇取前 15 条评论 |
| `xhs_space_id` / `xhs_profile_hint` | 可选：小红书登录所在的 ego 空间 id（本机是 2）或 profile 名（默认 `EDGE`） |
| `zhihu_enabled` / `zhihu_keywords` / `zhihu_max_items` | 可选：开启知乎提问（默认 `false`）。需要本机已装 ego-browser 并在对应空间登录知乎；关键词默认 6 个、最多列 20 条 |
| `zhihu_space_id` / `zhihu_profile_hint` | 可选：知乎登录所在的 ego 空间 id（本机是 2）或 profile 名（默认 `EDGE`） |
| `bili_comments_enabled` / `bili_comment_keywords` / `bili_videos_per_keyword` / `bili_comments_pages` / `bili_max_comments_per_video` | 可选：开启 B站评论区提问（默认 `false`）。需要本机已装 ego-browser 并在对应空间登录B站；关键词默认 6 个、每个关键词打开 2 个视频、每视频取前 40 条评论/回复 |
| `bili_space_id` / `bili_profile_hint` | 可选：B站登录所在的 ego 空间 id（本机是 2）或 profile 名（默认 `EDGE`） |
| `mirror_dir` | 可选：把生成好的 `index.html` 另复制一份到别的目录 |

## 目录结构

```
daily-topic-radar/
├─ install.py / install-windows.cmd   一键安装
├─ install.py 生成的（默认在 ~/daily-topic-radar/）
│  ├─ config.json                     本机配置
│  ├─ tools/                          TrendRadar / intel-radar / muse-xkit（安装时下载）
│  └─ data/                           topics-日.json、weekly-日.json、index.html、health-latest.json、adopted.json、原始快照/、logs/
├─ radar_config.py                    统一配置层
├─ run_daily_radar.py                 采集：TrendRadar + intel-radar + X + B站
├─ fetch_x.py                         X/推特精选：AI 大佬白名单 + 话题词搜索 + FxEmbed 核对 + 互动/粉丝/水文过滤
├─ fetch_channels.py                  B站热门榜：Top 50 热门视频（整理时筛 AI/科技相关）
├─ fetch_questions.py                 搜索下拉词：百度 / B站 / 抖音对 52 个 AI 场景种子词的建议词 → 小白在问
├─ fetch_xhs_questions.py             小红书·小白在问（可选）：ego 浏览器搜 AI 关键词→点开笔记→读评论→筛提问
├─ fetch_zhihu_questions.py           知乎 · 小白在问（可选）：ego 浏览器打开知乎搜索页→读问题链接与赞同数
├─ fetch_bili_comments.py             B站 · 小白在问（可选）：ego 浏览器搜 AI 关键词→打开视频→读评论→筛提问
├─ fetch_benchmarks.py                 对标池（可选）：按配置的博主主页抓 B站 / 知乎 / 小红书最近作品
├─ keyword-reference.json              关键词参考：12 个行业词表（可改；数据目录同名文件优先）
├─ benchmark-accounts.example.json     对标池配置示例（复制到数据目录改名即用，默认不启用）
├─ build_daily_topics.py              生成当天清单（合并去重 + 热度排序）
├─ source_health.py                   数据源自检（基础 8 项 + 可选登录态源最多 3 项）
├─ render_dashboard.py                渲染 index.html / 日 md / 周榜 JSON
├─ dashboard_template.html            页面模板
├─ VERSION                            当前版本号（页面右上角显示；一键更新时比对它和 GitHub 最新 Release）
├─ radar_server.py                    本地网页服务 + /api/version + /api/health + /api/adopted（读写已采纳）+ /api/update/check 与 /api/update（版本检查、一键更新）
├─ configure_trendradar.py            把 TrendRadar 调成“只抓本地文件、不推送不调模型”，并去掉今日头条
├─ run_pipeline.py                    一条命令跑完整流程 + 写日志
├─ docs/explainer/                    9 张 4:5 图解卡片 page-01…09.png + deck.json（README 开头“一眼看懂”的封面也在这里）
└─ assets/                            像素小鲸鱼图标与截图
```

## 常见问题

- **小红书评论能抓吗？安全吗？** 能，但要提前在本机 ego 浏览器的一个空间里登录好小红书，并把它对应的 `xhs_profile_hint`（如 `EDGE`）或 `xhs_space_id` 填进 config、`xhs_enabled` 设为 `true`。脚本走真实搜索 → 卡片点击 → 读评论区（不直连深链、不绕验证），任何一步触发验证/登录墙就停止并在自检里标橙。抓的是公开可见的笔记与评论，只做本地选题参考，评论版权归原作者；如果账号或环境不方便，就保持默认关闭，只用免登录的“小白在问”下拉词板块。
- **知乎提问、B站评论也要登录吗？** 要，和上面一样走本机 ego 浏览器已登录的 `EDGE` 空间：知乎是打开搜索页读问题链接与赞同数，B站是搜 AI 关键词后打开 AI 教程视频、带着页面登录态读评论区接口（含回复）。分别用 `zhihu_enabled`、`bili_comments_enabled` 开启；默认关闭。触发验证/登录墙会自动停并在自检里标橙；未登录时保持关闭即可，其他板块不受影响。
- **“小白在看”是什么？和“小白在问”要不要合在一起？** 建议分开、现在也是分开的两个板块：**问什么 = 需求线索**（下拉词、评论提问、知乎问题），**看什么 = 已被验证的高赞供给**（小红书高赞笔记、知乎高赞回答/文章、B站高赞视频与高赞评论）。前者告诉你“有人卡在哪”，后者告诉你“什么内容已经火了、怎么讲有人看”，合在一张榜单里会互相挤占；页面上相邻列出，便于拿“看什么”的写法去回答“问什么”。它开关跟三个登录态源走：没开登录态源时不会出现。
- **对标池怎么加人？** 按上文“对标池（可选）”：数据目录建 `benchmark-accounts.json` 或 config 填 `benchmark_accounts`，填 `platform` + `url`（+ `name`）。平台支持 B站 / 知乎 / 小红书，需要 EGO 浏览器登录对应网站；X 对标暂未支持。
- **关键词参考怎么改？** 改仓库/脚本目录的 `keyword-reference.json`，或在数据目录放一份同名文件覆盖（`{"industries":[{"name":"行业","words":["词1","词2"]}]}`）；今日热词每天自动从下拉词和当天内容生成，不用手改。
- **规则版拆爆款靠谱吗？** 它只是按标题字面特征打标签（数字清单、疑问、避坑、教程等）+ 钩子类型 + 套用建议，不调 AI、不判断“为什么火”，所以别把它当结论；爆款 N× = 该条数据 ÷ 同平台中位数，仅作相对热度参考。

- **“已采纳”列表在哪看？** 页面顶部视图切换里点“已采纳”（或打开 `http://127.0.0.1:8765/#adopted`）；按采纳时间倒序，显示标题、来源板块、热度与采纳时间（精确到分钟 + 多久之前），可逐条取消。- **“已采纳”存在哪？** 只存在本机数据目录的 `adopted.json`（含条目 key、采纳时间、标题、板块），不联网、不上传。每条采用“板块 + 标题”哈希做 key，所以第二天清单重新生成后同一个题目的采纳状态和“多久之前采纳”还在；点第二次可取消。页面由 `radar_server.py` 提供时才能保存（离线双击 `index.html` 打开会提示保存失败）。
- **“小白在问”是怎么来的？** 52 个固定种子词（入门 9 / 办公职场 7 / 图片视频 10 / 变现自媒体 6 / 学业 4 / 编程 Agent 5 / 工具名 11）+ 每天自动从“三平台都出现、够短、够热”的下拉词里挑最多 5 个新种子（存量上限 30，保存在 `data/question-auto-seeds.json`）；分别查百度、B站、抖音公开搜索下拉词，合并去重后按“出现平台数 + 跨种子词数 + 下拉排名”取前 25 条；点右侧“复制”可复制这个搜索词（不再跳必应）。今天 57 个种子 → 1,635 条原始词 → 1,195 条去重 → 前 25 条入清单，约 27 秒。可在 config.json 的 `question_seeds` 换成自己的固定种子；自动新增的种子不会把热门问题挤出榜单。它是需求线索不是事实。（这一板块只用公开下拉词接口；知乎建议接口 403、小红书和微信建议接口需要登录，未接入——但知乎/小红书/微信的登录态内容另走上方三个 EGO 源。）
- **要填 API Key 吗？** 不用。TrendRadar、intel-radar 免费源、B站热门榜公开接口、百度/B站/抖音搜索下拉词、muse-xkit、FxEmbed 全部免 Key；EGO 登录态来源也不需要 API Key，只需要你本机已登录的浏览器。免费模式没有 AI 点评。
- **X / 推特精选是怎么筛的？** 只留近 7 天。来源三条腿：①热搜词搜索 `x_queries`；②应用向搜索 `x_app_queries`；③AI 大佬白名单 `x_elite_handles`——有 ego-browser 且 X 空间已登录时优先用 EGO 读大佬主页最近推文（取最新，每个大佬最多预选 2 条），失败自动回退 muse-xkit `from:` 搜索。FxEmbed 核对后只收四类：①大佬白名单账号；②热门（赞 ≥ `x_high_likes` 或浏览 ≥ `x_high_views`）；③应用与落地（正文含教程/工作流/应用/工具/Agent 等关键词，非大佬账号赞 ≥ `x_app_min_likes` 且粉丝 ≥ `x_min_followers`）；④高互动（非大佬账号需粉丝 ≥ `x_min_followers`，且满足热门或应用门槛）。同时过滤：非 AI 内容、纯链接或正文太短、营销/收藏向水文（“必收藏”“这 10 款”“别再花冤枉钱”“AI 日报汇总”等）、低粉小号、`x_block_handles` 黑名单账号；每个作者最多 `x_max_per_author` 条。展示时按语言分成“X / 推特精选 · 中文”和“X / 推特精选 · 英文”两块。**不等于全部是事实或优质**，只是把明显的水帖挡掉；点原链接自己判断。
- **为什么 X 板块今天没有帖子？** X 源靠 muse-xkit 的搜索腿，偶尔会搜不到；页面顶部“数据源自检”方块会变黑底白字点名，第二天会自动重试。网络受限时安装加 `--proxy`，或在 config.json 里填 `proxy`。
- **为什么没有今日头条和抖音？** 今日头条按要求去掉了（不抓也不列）；抖音免登录只开放 50 条总热榜、基本筛不出 AI 话题，搜索接口要登录，所以没有接入。
- **B站板块怎么筛的？** 抓 B站热门榜 Top 50，标题或简介命中 AI/科技关键词的才留在板块里（今天命中 6 条）；B站 AI 热搜词单独一块。
- **TrendRadar 下载慢/失败？** 安装器会依次尝试配置的代理、系统代理、直连；公司网络请加 `--proxy`。
- **数据会上传吗？** 不会。页面服务只监听 `127.0.0.1`，只读本地文件；没有任何推送 webhook。
- **为什么今天没更新？** 看自检的“本机定时更新”项：如果 FAIL，说明这台机器没有每天 08:30 的触发源（Windows 计划任务 `DailyTopicRadar` 或数据目录 `run-daily.cmd` 缺了），每天就不会自动跑——重跑 `python install.py --update`，或在数据目录手动双击 `run-daily.cmd` 补一次；电脑当天关机/睡眠/没登录也会错过。注意：聊天里的“每日选题雷达早报”是本机计划任务之外另设的推送，停掉它不影响本机自动更新。

## 致谢 / Acknowledgements

这个项目是站在一堆开源项目和公开接口的肩膀上的，真诚感谢：

- **[zaz52/lazyking-viral-lab（懒大王爆款实验室）](https://github.com/zaz52/lazyking-viral-lab)** —— 站长 [@ailyy888](https://x.com/ailyy888)，MIT 开源，线上版 [topic.lyyhome.cv](https://topic.lyyhome.cv)。感谢他公开了“找对标 / 拆爆款 / 关键词参考 / Agent 接入”这套自媒体选题玩法：本项目的“对标池”“关键词参考（今日热词 + 行业词表）”“规则版拆爆款 + 爆款倍数”“本地 API + RSS”都是参考它的思路，用自己的方式免费重做了一遍。
- **[sansan0/TrendRadar](https://github.com/sansan0/TrendRadar)** —— 10 个中文平台热榜的采集全部靠它，没有 TrendRadar 就没有这个雷达。GPL-3.0。
- **[garycaogan/gary-intel-radar](https://github.com/garycaogan/gary-intel-radar)** —— 提供 AI / AI 视频垂类源与 B站 AI 热搜词。MIT。
- **[Jonnyhlkw/muse-xkit](https://github.com/Jonnyhlkw/muse-xkit)** —— 免 Key 的 X 搜索与找帖工具，X 板块靠它找帖子。MIT。
- **[FxEmbed / FxTwitter](https://docs.fxembed.com/api/introduction)** —— 免登录、免 Key 的公开 JSON 接口，用来核对 X 单帖的点赞、转发、浏览与作者。
- **[ourongxing/newsnow](https://github.com/ourongxing/newsnow)** —— TrendRadar 的热榜数据来自 NewsNow 的公开聚合接口，一并感谢这个上游。
- **[哔哩哔哩](https://www.bilibili.com/popular)** —— 公开的热门榜接口，让我们能拿到 B站 热门视频的 UP主、播放与点赞。
- **[ego (lite)](https://github.com/citrolabs/ego-lite)** —— 让 Agent 复用我们已登录的浏览器空间，小红书、知乎、B站评论区的“小白在问什么”才抓得到。
- **百度、哔哩哔哩、抖音的公开搜索下拉词接口** —— “小白在问”板块靠它们把“大家正在搜什么”聚出来，一并感谢。
- **[PyYAML](https://pyyaml.org/)** —— 我们这层的唯一第三方 Python 依赖；以及所有上游项目依赖的 [Python](https://www.python.org/) 生态。

以上项目各自保留自己的许可证和版权；本仓库只包含我们写的整理层，详见 [THIRD_PARTY.md](THIRD_PARTY.md)。

## 许可证

本仓库自己的脚本、页面模板、图标：MIT（见 [LICENSE](LICENSE)）。
