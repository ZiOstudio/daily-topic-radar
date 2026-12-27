# 第三方组件与许可证

本仓库**不打包**下面三个上游项目的源码；`install.py` 在用户机器上从各自 GitHub 仓库下载，它们保留各自的许可证：

| 项目 | 仓库 | 许可证 | 在本项目中的用途 |
|---|---|---|---|
| TrendRadar | https://github.com/sansan0/TrendRadar | GPL-3.0 | 抓 11 个中文平台热榜（今日头条、百度热搜、华尔街见闻、澎湃、B站、财联社、凤凰网、贴吧、微博、抖音、知乎） |
| intel-radar | https://github.com/garycaogan/gary-intel-radar | MIT | AI / AI 视频垂类免费源与 B站热搜词 |
| muse-xkit | https://github.com/Jonnyhlkw/muse-xkit | MIT | X/推特搜索找帖（免 Key） |

另外用到的公开接口：

- **FxEmbed / FxTwitter API**：`https://api.fxtwitter.com/2/status/<id>`，用于核对 X 单帖的点赞、转发、浏览、作者与时间；文档见 https://docs.fxembed.com/api/introduction 。本仓库不包含其代码。
- Muse-xkit 的搜索腿会用到若干公开搜索服务（Startpage、Tavily、Keenable、Exa 等），由 muse-xkit 自身调用，本仓库不直接调用。

本仓库自己的代码（`*.py`、`dashboard_template.html`、`assets/`）以 MIT 许可证发布，见 [LICENSE](LICENSE)。

## 免责声明

热榜标题、推文文本都是第三方内容，只是线索、不构成事实；引用或发布前请点原链接核实。本工具不提供 AI 写稿、发布或推送服务。
