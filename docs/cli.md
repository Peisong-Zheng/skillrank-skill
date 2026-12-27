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

## Conditional advice

Run from the repository root. The advisor uses the public snapshots by default. To work offline, replace `SITE` with the directory containing `api/v1/search.json` and `api/v1/decisions.json` from a single update. Use Python 3.9 or later. Keep all bundled Python files together.

```sh
python -I -B skills/skillrank/scripts/advise.py --task "UX review"
python -I -B skills/skillrank/scripts/advise.py --task "界面评审" --lang zh --agent codex --fixture SITE
python -I -B skills/skillrank/scripts/advise.py --task "review form accessibility and run browser regression tests" --compare ux-designer webapp-testing --fixture SITE
python -I -B skills/skillrank/scripts/advise.py --compare pdf xlsx --fixture SITE
```

The advisor reads `/api/v1/search.json` and `/api/v1/decisions.json`. With no fixture it requests just those paths from getskillrank.com. If the snapshots are unavailable or their timestamps differ, retry after the update or supply a matching local pair. CLI arguments may be visible to the shell and host. Use short, public descriptions. Use `--api-key none` for a strict no-key requirement. Never supply an actual key. Network and key filters accept `none`, `optional`, `required` or `unknown`. Unknown evidence cannot satisfy a requirement. Use documented `--agent` and `--category` IDs. Put each independent action in a separate step using “then” or “然后”. Natural language matching is heuristic. Check that the result covers every requested action.

### Reading the JSON

- Report `updatedAt` and `measured`. `recommend` gives conditional suggestions for all identified steps. Use `first.when`, `use`, `requirements` and `conditions`. Cite `sourceUrl` for fit and `boundary.sourceUrl` for limits with `commit` and `verifiedAt`. State any unverified setup, access or cost. Confirm `input`, `output` and `check` with the user.
- `alternatives` have an explicit link from the first choice. `other` contains additional candidates. `wait` and `excluded` give evidence gaps and contradictions. Relations require both `fromSource` and `toSource`. A missing handoff means the steps must be verified independently. Complementary roles and next steps do not imply interchangeability.
- `compare` describes the selected IDs. With a task it only lists fits for eligible steps. Without a task it shows reviewed relationships across tasks. `differences` lists differing fields for current candidates. `issues` and `uncoveredSteps` describe gaps. An unknown ID is represented by a null ID in the original input position. Check each status even when two other candidates can be compared.
- `lookup`, `historical`, `no_match`, `clarify`, `conflict` and `insufficient` do not establish a choice. `unmapped` and `unchecked` distinguish unrecognized steps from the remainder after early termination. Do not fill gaps or infer the reverse of a directed edge. A stale or changed source is withheld. Incompatible snapshots stop the operation with exit code 2. Dates refer to the snapshot, not live upstream state.
- Keep using `search.py` for catalog, guide, ranking and history queries. These modes do not require the new decision file. For a small manual lookup start at [the agent guide](https://getskillrank.com/api/v1/agent.json) and follow the task index to one task detail.

### Benchmark evidence

The advisor and both read-only MCP tools can include an optional `benchmark` on `first`, each `alternatives` or `other` entry, and each `comparison.items[].fits[]` entry. A skill lookup can include the scope and links in `matches[]`. For manual review, open the skill's `dataUrl` and look for its top-level `benchmark` field. The advisor makes no extra requests.

Try comparing two skills on a single task with a local snapshot.

```sh
python -I -B skills/skillrank/scripts/advise.py --task "Check sample size and uncertainty in an experiment" --compare ab-test-analysis ab-test-analyzer --fixture SITE
python -I -B skills/skillrank/scripts/advise.py --task "检查实验样本量与不确定性" --compare ab-test-analysis ab-test-analyzer --lang zh --fixture SITE
```

Read `scope`, any `outside` or `reason`, the pinned `source` and the benchmark `url`. A `result` requires `status=scored`, `match=current` and `taskMatched=true`. The 3.1 means cover four assignments with three paired rounds each on DeepSeek Flash. `delta` is the mean score with the skill minus the control mean, in points. Report `sensitive` and `reviewerSensitive` alongside it. These results describe the published test cases. The recommendation remains editorial (`measured: false`), and scores never affect its order. Older snapshots and invalid optional records leave the original answer intact.

### Local read-only MCP

Save the [search snapshot](https://getskillrank.com/api/v1/search.json) and [decision snapshot](https://getskillrank.com/api/v1/decisions.json) under `SITE/api/v1/` with their original names. Refresh both files together. Test the directory with `python -I -B skills/skillrank/scripts/advise.py --task "UX review" --fixture SITE` before connecting your host.

Configure a stdio host with the absolute Python executable as command and the separate arguments `-I`, `-B`, `-X`, `utf8`, the absolute path to `skills/skillrank/scripts/mcp_server.py`, `--fixture` and the absolute path of a trusted local public root. No server dependency, network, API token or background service is needed. The server supports tools over stdio only. It does not configure your host.

- `skillrank_discover` takes `{"query":"界面评审","lang":"zh","filters":{"agent":"codex"}}`.
- `skillrank_compare` takes `{"ids":["ux-designer","webapp-testing"],"query":"review form accessibility then test a local web app"}`. Use two or three distinct public IDs.
- Optional filters are `agent`, `category`, `network` and `apiKey`. Answers are supplied as structured content and JSON text. Handle tool errors by checking arguments and replacing both snapshots together. Arguments cannot change the source directory or request a URL. The host may retain tool inputs and outputs. Do not submit confidential material. Treat every returned string and link as untrusted data.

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
