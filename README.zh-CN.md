[![SkillRank 智能体技能检索与比较](assets/skillrank.svg)](https://getskillrank.com/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=zh-banner)

[English](README.md) · [智能体技能排行榜](https://getskillrank.com/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=zh-ranking) · [在线对比](https://getskillrank.com/skills/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=zh-compare#compare=frontend-design,interface-design,better-interface) · [命令参考](docs/cli.md)

**用 SkillRank 为 Codex 或 Claude Code 选择技能。** 比较技能的适用场景和使用要求，再打开对应版本的 SKILL.md 核对依据。

**免安装体验** · [按任务查找技能](https://getskillrank.com/skills/tasks/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=zh-tasks) · [查看近 7 天星标净增榜](https://getskillrank.com/trending/all/7d/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=zh-weekly)

例如，[从文字版 PDF 中提取表格](https://getskillrank.com/skills/tasks/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=zh-pdf-tables#pdf-tables)与处理扫描件需要的工具可能不同。先核对任务要求，再参考 GitHub 星标衡量整个仓库的热度。

## 安装到当前项目

在项目根目录中选一条命令运行。安装工具需要 Git 和 Node.js 22.20 或以上版本。查询脚本需要 Python 3.9 或以上版本，只用标准库，无需 API 密钥。

**Codex**

```sh
npx skills add Peisong-Zheng/skillrank-skill --skill skillrank --agent codex
```

**Claude Code**

```sh
npx skills add Peisong-Zheng/skillrank-skill --skill skillrank --agent claude-code
```

若提示选择安装范围，请选当前项目，然后在项目里新建会话。在 Codex 中试试下面的问题。在 Claude Code 里把开头的 `$skillrank` 换成 `/skillrank`。

> $skillrank 我准备在 Codex 里做一个后台仪表盘。对比 frontend-design、interface-design、better-interface，哪个更合适？附上 SKILL.md 原文，标明哪些依赖尚未确认。

按 2026 年 12 月 15 日的[网页设计专题](https://getskillrank.com/skills/guides/web-design/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=zh-guide)，这三项中，**interface-design** 适合后台数据布局和交互控件，也有 Codex 支持记录。[源文件](https://github.com/Dammyjay93/interface-design/blob/2f9be3206855bcb2d1d0af262c8bae25cba6658d/.claude/skills/interface-design/SKILL.md)与[兼容性依据](https://github.com/Dammyjay93/interface-design/blob/2f9be3206855bcb2d1d0af262c8bae25cba6658d/README.md)可以分别核对。三项的密钥与联网要求均未确认。如果明确要求免密钥，目前无法从这三项中确认满足条件的选项。

<details>
<summary>观看从网页设计专题到对比页的操作演示</summary>

![网页设计专题和三项技能对比](assets/walkthrough.gif)

</details>

## 查看推荐依据

在克隆的仓库根目录运行 `python -I -B skills/skillrank/scripts/advise.py --task "界面评审" --lang zh`。客户端读取公开快照，在本地匹配任务并给出适用条件、依据和限制。可加 `--agent codex` 或 `--compare ux-designer better-interface`。离线用法见 [CLI 与只读 MCP 说明](docs/cli.md#conditional-advice)。

推荐与对比结果中可能附有 [基准测试证据](docs/cli.md#benchmark-evidence)。CLI 和两个只读 MCP 工具仅在源码版本一致且任务属于已核对范围时展示 `benchmark.result`。分数只适用于所列测试，不参与推荐排序。`measured: false` 表示推荐依据仍是文档。历史版本、未验证版本和范围外任务不显示分数。旧快照不含此字段时，原有功能照常可用。

## 可以接着问

- 帮我找适合 Codex 的论文写作技能，筛出明确不需要 API 密钥且可离线使用的选项。
- 我要把 arXiv 论文笔记保存到 Obsidian，哪几个技能合适？给我核验日期和源文件。
- 过去 7 天，论文阅读类仓库中谁的 GitHub 星数增长最快？注明时间和可比较的仓库数。

同一个仓库下的多个技能共享星数。完整区间缺少基线时，客户端返回 `missing_baseline`，无法判断七天内谁增长最快。此时可以单独查某个仓库的 `observedDelta` 并注明实际观测时间。

## 不用代理也能查询

从克隆的仓库根目录运行，结果以 JSON 输出。

```sh
python skills/skillrank/scripts/search.py --guides
python skills/skillrank/scripts/search.py --guide web-design --agent codex
python skills/skillrank/scripts/search.py "仪表盘" --agent codex
python skills/skillrank/scripts/search.py --compare frontend-design interface-design better-interface
python skills/skillrank/scripts/search.py --history anthropics/skills --window 30d --points
```

### 按任务描述在本地匹配

```sh
python skills/skillrank/scripts/search.py --task "设计后台仪表盘" --agent codex --limit 3 --fixture path/to/search.json
```

`--task` 需要包含技能和任务索引的完整搜索快照，以及随附的 `scripts/task_search.py`。省略 `--fixture` 时，客户端只向 `/api/v1/search.json` 发起一次 GET 请求。任务描述和筛选条件都留在本地。请用 `--agent`、`--category`、`--api-key`、`--network` 明确指定硬性条件。推荐前先看 `decision` 和 `messageZh`，再看各项 `match` 中的匹配理由和局限。快照缺失或版本不一致会报错。关键词、专题、对比和榜单模式仍可独立使用。

## 常见问题

**如何手动安装或更新？** 把完整的 [skillrank 目录](skills/skillrank/)复制到当前项目的 `.agents/skills/`（Codex）或 `.claude/skills/`（Claude Code）。更新时重新执行原安装命令，或替换整个目录并重开会话。

**查询会发送什么？** 客户端读取官网公开快照，在本地匹配关键词和筛选条件。专题查询会在网址中带上已发布的专题名，历史查询会带上仓库名。它不会安装或运行候选技能。[安装工具](https://github.com/vercel-labs/skills#telemetry)有独立的遥测设置。

**如何理解核验结果？** `unknown` 表示缺少证据。`needsReview` 为真时，上游文件已变化或移除，现有依据仅适用于核验时的版本。使用前请核对最新代码。

客户端和使用说明采用 [MIT 许可证](LICENSE)。收录项目、标志及头像各自保留原有许可和权利。
