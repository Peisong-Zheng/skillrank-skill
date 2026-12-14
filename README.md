# SkillRank for AI agents

Find an agent skill for a task, check its requirements and compare the evidence. Ask which repositories gained the most GitHub stars over 7, 30 or 90 days.

[SkillRank](https://getskillrank.com/) · [Agent guide](https://getskillrank.com/agents/) · [Skill instructions](skills/skillrank/SKILL.md) · [中文快速上手](#中文快速上手)

## Install for Codex

Run this from your project directory with [Node.js](https://nodejs.org/) 22.20+ and Git installed.

```sh
npx skills add Peisong-Zheng/skillrank-skill --skill skillrank --agent codex --project
```

Start a new Codex session and try this prompt.

> Use $skillrank to compare pptx, nature-paper2ppt and codex-ppt. Link each SkillRank page and its source file. Flag any uncertain requirements.

[See the same three skills on SkillRank](https://getskillrank.com/skills/?compare=pptx,nature-paper2ppt,codex-ppt). The Python client requires Python 3.9+ and no API key.

**Updating an existing copy** — Run the install command again in the same project, or replace the complete `skillrank` folder for a manual installation. Versions from before the domain change can return empty detail links. The current client reads [getskillrank.com](https://getskillrank.com/) and recognizes links in older snapshots.

## Manual installation and other agents

1. Clone this repository or download and extract its ZIP archive.
2. Copy the complete [skills/skillrank](skills/skillrank/) folder into your agent's skills directory. For a single Codex project the resulting entry point should be `.agents/skills/skillrank/SKILL.md` under the project root. Keep the sibling `scripts/` and `agents/` directories.
3. In Codex, invoke `$skillrank`. Restart Codex if the skill has not appeared. See the [Codex skills guide](https://learn.chatgpt.com/docs/build-skills) for other locations. Other agents can load the instructions or call the Python client directly.

> Use $skillrank to find a Codex skill for collecting arXiv papers and saving notes in Obsidian. Cite the source and flag any API key requirements.

> Compare two skills for making presentations. Which one can I use without an external API key?

> Which paper-reading repositories gained the most stars in the last 7 days? Include the dates and coverage.

> Show the last 30 days of stars for anthropics/skills. Which dates are covered, and are there gaps?

## Run the client directly

Use Python 3.9 or newer. The client uses only the standard library. From the repository root, try these examples.

```sh
cd skills/skillrank
python scripts/search.py "arxiv obsidian" --agent codex
python scripts/search.py "PPT" --limit 3
python scripts/search.py --category design --no-api-key
python scripts/search.py --compare pptx nature-paper2ppt codex-ppt
python scripts/search.py --repos --category reading --sort growth-7d
python scripts/search.py --repos --sort stars --limit 10
python scripts/search.py --history anthropics/skills
python scripts/search.py --history anthropics/skills --window 30d --points
python scripts/search.py --help
```

| Goal | Option |
| --- | --- |
| Compare specific matches | `--compare ID1 ID2` or `--compare "pptx, nature-paper2ppt"`. The output keeps input order and reports missing IDs. |
| Match an agent | `--agent codex` or another indexed identifier such as `claude-code` or `cursor` |
| Require explicitly documented key-free use | `--no-api-key`. Check `--api-key optional` separately. Unknown requirements stay unknown. |
| Require a skill documented to work offline | `--network none` |
| Rank repositories | `--repos --sort stars` or `--repos --sort forks` |
| Find the largest net star gains | `--growth 7d`, `--growth 30d` or `--growth 90d`. Each selects repository mode. |

Search combines keywords using AND. Try shorter terms if a full sentence produces no results. A skill result includes its indexed source file, verification date, evidence, dependencies and license where available. Multiple skills may belong to the same repository. All GitHub counts are repository totals.

If `needsReview` is true, the file changed or disappeared upstream. The evidence describes the pinned version at `verifiedAt`. Check the current file before relying on its requirements.

When filtering by key requirement, `apiKeyCountsBeforeFilter` shows how many candidates have each label. If none are confirmed key-free, check the coverage before changing your criteria.

### Read the results

The client prints JSON. Look at `scope`, `updatedAt`, `sources` and `status` first. Search and comparison results appear in `items`. For growth rankings, `tracked` counts matching repositories, `compared` counts those observed at both endpoints and `gainers` counts positive net changes before the result limit. Cite `baselineAt` and `updatedAt` to make the actual interval clear.

| Status | Meaning |
| --- | --- |
| `ok` / `partial` | Results available / some compared IDs are missing |
| `no_matches` | No indexed entry meets the query |
| `missing_baseline` | No qualifying earlier snapshot for the requested window |
| `missing_observation` | The site has a baseline but this repository lacks a count at one or both endpoints |
| `no_comparable_data` | A baseline exists but the matching repositories lack comparable observations |
| `no_positive_growth` | Comparable results exist and none gained stars |

A connection, validation or usage error exits with a nonzero code. An empty result with a valid status exits successfully.

### Read one repository's history

Pass a public repository name from the index to `--history OWNER/REPO`. The default window is `7d`. Select `--window 30d` or `--window 90d` for a longer interval. This mode accepts only `--window`, `--points` and `--fixture`.

- `netStars` is the signed change between `baselineAt` and `updatedAt`. The site allows a baseline up to eight hours before the target time. Missing either count leaves the full-window change null.
- `observedDelta` uses the first and last available counts in the selected interval. Cite `observedFrom` and `observedTo` if reporting this number. With only two days available in a seven-day query, this describes just those two days. A single count cannot establish a change.
- `sampleCount` counts available readings. `missingCount` counts site snapshots where this repository has a null value. `longGapCount` counts intervals longer than eight hours between site snapshots. `maxGapHours` reports the longest interval. A long gap alone cannot identify its cause.
- Add `--points` for timestamped counts from the baseline (or the requested start if there is no baseline) through the latest snapshot. Missing observations remain null. The client never fills in missing runs.

### Data and privacy

The client fetches HTTPS snapshots from `getskillrank.com`. Keyword searches and filters run locally. A history lookup sends the lowercased repository name in the URL path. The client uses no API keys, follows no redirects and limits each response to 5 MiB. It never downloads or runs the skills it finds. Review each source before use. Indexed claims may change after verification.

- [Individual skills](https://getskillrank.com/api/v1/skills.json) cover a curated subset with task-level evidence.
- [Repository ranking](https://getskillrank.com/data/ranking.json) and [growth](https://getskillrank.com/data/growth.json) cover the broader tracked collection. Growth queries check timestamps and totals across both snapshots.
- [Example repository history](https://getskillrank.com/api/v1/history/anthropics/skills.json) shows the v1 timeline. The client checks the requested repository, timestamps and endpoint arithmetic before reporting a net change.

### Offline testing

From the repository root, run the synthetic test suite. It requires no network or credentials.

```sh
python -B -m unittest discover -s tests -v
```

Use `--fixture PATH` to read the matching skills, ranking or history JSON file directly, or specify a local site directory. For example, `--history anthropics/skills --fixture public` reads `public/api/v1/history/anthropics/skills.json`. A standalone ranking file supplies its own growth values. A site directory also checks the separate growth feed for rankings. Fixture output is labeled as local data.

## 中文快速上手

在项目目录运行上方的 `npx skills add` 命令即可安装到当前 Codex 项目。重新打开会话，试着问「用 $skillrank 对比 pptx、nature-paper2ppt 和 codex-ppt，列出详情页和源文件，标明哪些依赖尚不确定」。[查看对比示例](https://getskillrank.com/skills/?compare=pptx,nature-paper2ppt,codex-ppt)。

若旧版本的详情链接为空，请在同一目录重新安装，或手动更新整个技能目录。新版使用正式域名 [getskillrank.com](https://getskillrank.com/)，也能识别旧快照中的链接。

下载并解压仓库，将完整的 `skills/skillrank` 文件夹复制到目标项目的 `.agents/skills/` 下，确保入口是 `.agents/skills/skillrank/SKILL.md`。在 Codex 中使用 `$skillrank`。也可以从本仓库根目录直接运行 Python 客户端，无需配置密钥。

```sh
python skills/skillrank/scripts/search.py "幻灯片"
python skills/skillrank/scripts/search.py --category design --no-api-key
python skills/skillrank/scripts/search.py --category reading --growth 7d
python skills/skillrank/scripts/search.py --history anthropics/skills --window 30d --points
```

查具体技能时，请核对来源、适用代理、外部依赖和核验日期。若 `needsReview` 为真，上游文件已变更或移除，证据仅适用于引用的历史版本。用搜索返回的两个技能 ID 替换 `--compare ID1 ID2` 中的占位符即可比较。增长榜按仓库净增星数排序。缺少历史基线时会返回 `missing_baseline`，此时无法判断哪个仓库增长最快。

单仓库历史查询会把仓库名放入请求网址，默认查询 7 天，也可选择 30 或 90 天。完整区间的净增看 `netStars`。若它为空，`observedDelta` 只能描述实际有记录的起止时间内的变化。加 `--points` 可查看原始记录。星数为空表示该仓库当次缺测，超过 8 小时的采样间隔另计入 `longGapCount`。

## License

[MIT](LICENSE) covers this client and its instructions. Indexed projects retain their own licenses.
