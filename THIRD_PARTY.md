# 第三方组件、公开接口与许可证

本仓库**不打包**下面这些开源项目的源码；`install.py` 在用户机器上从各自 GitHub 仓库下载，它们保留各自的许可证：

| 项目 | 仓库 | 许可证 | 在本项目中的用途 |
|---|---|---|---|
| TrendRadar | https://github.com/sansan0/TrendRadar | GPL-3.0 | 抓 10 个中文平台热榜（百度热搜、华尔街见闻、澎湃、B站热搜、财联社、凤凰网、贴吧、微博、抖音、知乎；我们配置里去掉了今日头条） |
| intel-radar | https://github.com/garycaogan/gary-intel-radar | MIT | AI / AI 视频垂类免费源与 B站 AI 热搜词 |
| muse-xkit | https://github.com/Jonnyhlkw/muse-xkit | MIT | X/推特搜索找帖（免 Key） |

另外用到的公开项目与接口（不包含其代码）：

- **NewsNow**：https://github.com/ourongxing/newsnow —— TrendRadar 的热榜数据来自 NewsNow 的公开聚合接口，一并致谢。
- **FxEmbed / FxTwitter API**：`https://api.fxtwitter.com/2/status/<id>`，用于核对 X 单帖的点赞、转发、浏览、作者与时间；文档见 https://docs.fxembed.com/api/introduction 。本仓库不包含其代码。
- **哔哩哔哩热门榜公开接口**：`https://api.bilibili.com/x/web-interface/popular`，用于获取 B站热门视频的标题、UP主、播放、点赞与 BV 号链接；免登录、只读公开数据，数据版权归哔哩哔哩及原作者所有。
- **ego (lite) 浏览器**：https://github.com/citrolabs/ego-lite —— 可选的“小白都在问”登录态来源（小红书、知乎、B站评论）通过 `ego-browser` 驱动用户自己的 ego 浏览器完成；本仓库不打包其程序，也不包含账号信息。页面数据版权归原平台及原作者所有，只作本地选题参考，不绕过验证/登录墙。
- **Muse-xkit 的搜索腿**：会用到 Startpage、Tavily、Keenable、Exa 等公开搜索服务，由 muse-xkit 自身调用，本仓库不直接调用。
- **PyYAML**：https://pyyaml.org/ —— 本仓库自己唯一用到的第三方 Python 库（读/写 TrendRadar 的 YAML 配置）。MIT。

本仓库自己的代码（`*.py`、`dashboard_template.html`、`assets/` 图标与截图）以 MIT 许可证发布，见 [LICENSE](LICENSE)。

## 免责声明

热榜标题、推文文本、B站视频标题、知乎问题标题、小红书/知乎/B站评论都是第三方内容（评论是用户原话），只是线索、不构成事实；引用或发布前请点原链接核实，评论版权归原作者所有。本工具不提供 AI 写稿、发布或推送服务。
