# SkillRank for AI agents

Find an agent skill for a task, check its requirements and compare the evidence. Ask which repositories gained the most GitHub stars over 7, 30 or 90 days.

[SkillRank](https://skillrank-bh0.pages.dev/) · [Agent guide](https://skillrank-bh0.pages.dev/agents/) · [Skill instructions](skills/skillrank/SKILL.md) · [中文快速上手](#中文快速上手)

## Use with an agent

1. Clone this repository or download and extract its ZIP archive.
2. Copy the complete [skills/skillrank](skills/skillrank/) folder into your agent's skills directory. For a single Codex project the resulting entry point should be `.agents/skills/skillrank/SKILL.md` under the project root. Keep the sibling `scripts/` and `agents/` directories.
3. In Codex, invoke `$skillrank`. Restart Codex if the skill has not appeared. See the [Codex skills guide](https://learn.chatgpt.com/docs/build-skills) for other locations. Other agents can load the instructions or call the Python client directly.

> Use $skillrank to find a Codex skill for collecting arXiv papers and saving notes in Obsidian. Cite the source and flag any API key requirements.

> Compare two skills for making presentations. Which one can I use without an external API key?

> Which paper-reading repositories gained the most stars in the last 7 days? Include the dates and coverage.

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

The client prints JSON. Look at `scope`, `updatedAt`, `sources`, `status` and `items` first. For growth, `tracked` counts matching repositories, `compared` counts those observed at both endpoints and `gainers` counts positive net changes before the result limit. Cite `baselineAt` and `updatedAt` to make the actual interval clear.

| Status | Meaning |
| --- | --- |
| `ok` / `partial` | Results available / some compared IDs are missing |
| `no_matches` | No indexed entry meets the query |
| `missing_baseline` | No qualifying earlier snapshot for the requested window |
| `no_comparable_data` | A baseline exists but the matching repositories lack comparable observations |
| `no_positive_growth` | Comparable results exist and none gained stars |

A connection, validation or usage error exits with a nonzero code. An empty result with a valid status exits successfully.

### Data and privacy

The client fetches fixed HTTPS snapshots from `skillrank-bh0.pages.dev`. It sends no search terms or API keys, follows no redirects and limits each response to 5 MiB. Search is local. The client never downloads or runs the skills it finds. Review each source before use. Indexed claims may change after verification.

- [Individual skills](https://skillrank-bh0.pages.dev/api/v1/skills.json) cover a curated subset with task-level evidence.
- [Repository ranking](https://skillrank-bh0.pages.dev/data/ranking.json) and [growth](https://skillrank-bh0.pages.dev/data/growth.json) cover the broader tracked collection. Growth queries check timestamps and totals across both snapshots.

### Offline testing

From the repository root, run the synthetic test suite. It requires no network or credentials.

```sh
python -B -m unittest discover -s tests -v
```

Add `--fixture PATH` to a search to read a saved skills JSON file, a repository ranking JSON file in repository mode, or a local site directory containing the endpoint paths above. A standalone ranking file supplies its own growth values. A site directory also checks the separate growth feed. Fixture output is labeled as local data.

## 中文快速上手

下载并解压仓库，将完整的 `skills/skillrank` 文件夹复制到目标项目的 `.agents/skills/` 下，确保入口是 `.agents/skills/skillrank/SKILL.md`。在 Codex 中使用 `$skillrank`。也可以从本仓库根目录直接运行 Python 客户端，无需配置密钥。

```sh
python skills/skillrank/scripts/search.py "幻灯片"
python skills/skillrank/scripts/search.py --category design --no-api-key
python skills/skillrank/scripts/search.py --category reading --growth 7d
```

查具体技能时，请核对来源、适用代理、外部依赖和核验日期。若 `needsReview` 为真，上游文件已变更或移除，证据仅适用于引用的历史版本。用搜索返回的两个技能 ID 替换 `--compare ID1 ID2` 中的占位符即可比较。增长榜按仓库净增星数排序。缺少历史基线时会返回 `missing_baseline`，此时无法判断哪个仓库增长最快。

## License

[MIT](LICENSE) covers this client and its instructions. Indexed projects retain their own licenses.
