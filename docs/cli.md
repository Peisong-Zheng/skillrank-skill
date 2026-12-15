# SkillRank command reference

[Quick start](../README.md) · [Skill instructions](../skills/skillrank/SKILL.md) · [JSON feeds](https://getskillrank.com/agents/)

Use Python 3.9 or later. From the root of a **clone of this repository**, run any of these commands. When working from a project install, change into `.agents/skills/skillrank` (Codex) or `.claude/skills/skillrank` (Claude Code) instead of `skills/skillrank`.

```sh
cd skills/skillrank
python scripts/search.py --guides
python scripts/search.py --guide web-design --agent codex
python scripts/search.py --guide ai-search-visibility
python scripts/search.py --compare frontend-design interface-design better-interface
python scripts/search.py "arxiv obsidian" --agent codex
python scripts/search.py "幻灯片" --limit 3
python scripts/search.py --agent codex --category writing --no-api-key --network none
python scripts/search.py --repos --sort stars --limit 10
python scripts/search.py --category reading --growth 7d
python scripts/search.py --history anthropics/skills --window 30d --points
python scripts/search.py --help
```

## Choose a search

| Goal | Option |
| --- | --- |
| Browse tasks | `--guides` lists available slugs. `--guide web-design` searches that guide with optional keywords and skill filters. |
| Compare specific matches | `--compare ID1 ID2` or `--compare "pptx, nature-paper2ppt"`. Use 1–20 IDs. The output keeps input order and reports missing IDs. `--repos --compare` takes `OWNER/REPO` names. |
| Match an agent | `--agent codex` or another indexed identifier such as `claude-code` or `cursor` |
| Require explicitly documented key-free use | `--no-api-key`. Check `--api-key optional` separately. Unknown requirements stay unknown. |
| Require a skill documented to work offline | `--network none` |
| Rank repositories | `--repos --sort stars` or `--repos --sort forks` |
| Find the largest net star gains | `--growth 7d`, `--growth 30d` or `--growth 90d`. Each selects repository mode. |

Search combines keywords using AND. Try shorter terms if a full sentence produces no results. A skill result includes its indexed source file, verification date, evidence, dependencies and license where available. Multiple skills may belong to the same repository. All GitHub counts are repository totals.

If `needsReview` is true, the file changed or disappeared upstream. The evidence describes the pinned version at `verifiedAt`. Check the current file before relying on its requirements.

When filtering by key requirement, `apiKeyCountsBeforeFilter` shows how many candidates have each label. If none are confirmed key-free, check the coverage before changing your criteria.

By default a guide lists its suggested matches before other relevant candidates. Use `--sort stars` for raw repository popularity. The guide's `when` and `use` fields describe task fit. Try the `guide.verify` check on your own work. `--limit` defaults to five and accepts 1–50 for searches. Exact comparisons return every match. When two or three skills match a comparison, `comparisonUrl` opens them together in the browser.

## Read the results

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

## Read one repository's history

Pass a public repository name from the index to `--history OWNER/REPO`. The default window is `7d`. Select `--window 30d` or `--window 90d` for a longer interval. This mode accepts only `--window`, `--points` and `--fixture`.

- `netStars` is the signed change between `baselineAt` and `updatedAt`. The site allows a baseline up to eight hours before the target time. Missing either count leaves the full-window change null.
- `observedDelta` uses the first and last available counts in the selected interval. Cite `observedFrom` and `observedTo` if reporting this number. With only two days available in a seven-day query, this describes just those two days. A single count cannot establish a change.
- `sampleCount` counts available readings. `missingCount` counts site snapshots where this repository has a null value. `longGapCount` counts intervals longer than eight hours between site snapshots. `maxGapHours` reports the longest interval. A long gap alone cannot identify its cause.
- Add `--points` for timestamped counts from the baseline (or the requested start if there is no baseline) through the latest snapshot. Missing observations remain null. The client never fills in missing runs.

## Data and privacy

The client fetches HTTPS snapshots from `getskillrank.com`. Keyword searches and filters run locally. A guide lookup sends a published slug after checking the [guide index](https://getskillrank.com/api/v1/guides.json). A history lookup sends the lowercased repository name in the URL path. The client uses no API keys, follows no redirects and limits each response to 5 MiB. It never downloads or runs the skills it finds. Review each source before use. Indexed claims may change after verification. The Python client has no telemetry. The separate [skills installer](https://github.com/vercel-labs/skills#telemetry) has its own telemetry settings.

- [Individual skills](https://getskillrank.com/api/v1/skills.json) cover a curated subset with task-level evidence.
- [Repository ranking](https://getskillrank.com/data/ranking.json) and [growth](https://getskillrank.com/data/growth.json) cover the broader tracked collection. Growth queries check timestamps and totals across both snapshots.
- [Example repository history](https://getskillrank.com/api/v1/history/anthropics/skills.json) shows the v1 timeline. The client checks the requested repository, timestamps and endpoint arithmetic before reporting a net change.

## Offline testing

From the repository root, run the synthetic test suite. It requires no network or credentials.

```sh
python -B -m unittest discover -s tests -v
```

Use `--fixture PATH` to read the matching skills, ranking or history JSON file directly, or specify a local site directory. For example, `--history anthropics/skills --fixture public` reads `public/api/v1/history/anthropics/skills.json`. A standalone ranking file supplies its own growth values. A site directory also checks the separate growth feed for rankings. Fixture output is labeled as local data.

Guide queries need a site directory containing `api/v1/guides.json`, `api/v1/guides/<slug>.json` and `api/v1/skills.json` from the same snapshot. The client stops on a timestamp mismatch. Retry once after the next refresh if the live site was updating.
