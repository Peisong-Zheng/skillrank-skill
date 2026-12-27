[![SkillRank — Find and compare AI agent skills](assets/skillrank.svg)](https://getskillrank.com/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=banner)

[![Python 3.9+](assets/python.svg)](docs/cli.md) [![MIT license](assets/mit.svg)](LICENSE) · [Agent skill rankings](https://getskillrank.com/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=rankings) · [Compare three skills](https://getskillrank.com/skills/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=compare#compare=frontend-design,interface-design,better-interface) · [CLI reference](docs/cli.md) · [中文指南](README.zh-CN.md)

**SkillRank helps you choose an agent skill for Codex or Claude Code.** Compare what each skill does, check its requirements and follow the evidence back to the original SKILL.md.

**Try it in your browser** · [Browse by task](https://getskillrank.com/skills/tasks/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=tasks) · [See which repositories gained the most stars in 7 days](https://getskillrank.com/trending/all/7d/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=weekly)

For example, [extracting tables from a text PDF](https://getskillrank.com/skills/tasks/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=pdf-tables#pdf-tables) calls for different tools than working with scans. Check the task requirements first. GitHub stars measure interest in the whole repository.

## Quick start

From your project folder, run one command for your agent. The [installer](https://github.com/vercel-labs/skills#quick-start) needs Node.js 22.20+ and Git. The read-only search client uses Python 3.9+ with no extra packages or API key.

**Codex**

```sh
npx skills add Peisong-Zheng/skillrank-skill --skill skillrank --agent codex
```

**Claude Code**

```sh
npx skills add Peisong-Zheng/skillrank-skill --skill skillrank --agent claude-code
```

Choose the project scope if prompted. Start a new session in that project. In Codex, try the prompt below. In Claude Code, start it with `/skillrank` in place of `$skillrank`.

> $skillrank I'm building an admin dashboard in Codex. Compare frontend-design, interface-design and better-interface. Which one fits? Cite its SKILL.md and flag unknown requirements.

## Evidence for a task

From a clone of this repository, run `python -I -B skills/skillrank/scripts/advise.py --task "UX review"`. The advisor checks the published snapshots and explains the conditions, sources and limits for each suggestion. Your task stays local. For offline use, see the [CLI and read-only MCP guide](docs/cli.md#conditional-advice).

The advisor and both MCP tools can show [benchmark evidence](docs/cli.md#benchmark-evidence) beside a recommendation or comparison. Scores apply only to the cited revision and reviewed task scope. They never change the order of suggestions.

## What a useful answer looks like

For this dashboard, start with **[interface-design](https://getskillrank.com/skill/interface-design/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=example)**. It covers admin panels and interactive controls, and its entry lists Codex. The snapshot leaves API key and network requirements unknown. Check the [pinned SKILL.md](https://github.com/Dammyjay93/interface-design/blob/2f9be3206855bcb2d1d0af262c8bae25cba6658d/.claude/skills/interface-design/SKILL.md) and [compatibility evidence](https://github.com/Dammyjay93/interface-design/blob/2f9be3206855bcb2d1d0af262c8bae25cba6658d/README.md) before adopting it.

| Skill | When to choose it | Indexed agent support |
| --- | --- | --- |
| frontend-design | Define the look of a new site | Claude Code |
| **interface-design** | Lay out a dashboard | Claude Code, Codex |
| better-interface | Prioritize fixes on an existing page | Unknown |

This example uses the 15 December 2026 snapshot. [Open the live comparison](https://getskillrank.com/skills/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=compare#compare=frontend-design,interface-design,better-interface) or [explore the web design guide](https://getskillrank.com/skills/guides/web-design/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=guide).

<details>
<summary>Watch the guide open a side-by-side comparison</summary>

[![Web design guide opening a comparison of requirements, licenses and source links](assets/walkthrough.gif)](https://getskillrank.com/skills/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=compare#compare=frontend-design,interface-design,better-interface)

</details>

## More prompts to try

| Goal | Ask your agent |
| --- | --- |
| Find a workflow | Find Codex skills that collect arXiv papers and save notes in Obsidian. Link the source files. |
| Check constraints | Which academic writing skills explicitly support Codex without a network connection or API key? |
| Pick by task | Use the automated testing guide. What would you pick for Python unit tests versus a browser check? |
| Find rising projects | Which paper-reading repositories gained the most stars in 7 days? Give the dates and coverage. |
| Inspect a trend | Show the last 30 days of stars for anthropics/skills. Flag gaps and separate partial changes from full-window growth. |

[![SkillRank leaderboard showing ten repositories ranked by GitHub stars, captured on 15 December 2026](assets/leaderboard.png)](https://getskillrank.com/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=leaderboard)

Stars belong to **repositories**. Several skills can share one count. Use task fit and source evidence to choose a skill. When the history is too short for a 7, 30 or 90 day ranking, SkillRank reports the missing baseline.

## Run without an agent

From a clone of this repository, try the same workflow with Python. Each command prints JSON.

```sh
python skills/skillrank/scripts/search.py --guides
python skills/skillrank/scripts/search.py --guide web-design --agent codex
python skills/skillrank/scripts/search.py --compare frontend-design interface-design better-interface
```

A complete comparison returns `status: "ok"`, three `items` and a `comparisonUrl` that opens the same selection. See the [command reference](docs/cli.md) for filters, local snapshots and growth statuses, or use the [public JSON feeds](https://getskillrank.com/agents/?utm_source=github&utm_medium=referral&utm_campaign=skillrank_skill&utm_content=api) directly.

### Match a task locally

```sh
python skills/skillrank/scripts/search.py --task "Design an admin dashboard" --agent codex --limit 3 --fixture path/to/search.json
```

`--task` needs the combined search snapshot and the bundled `scripts/task_search.py`. Without `--fixture` it makes one GET request to `/api/v1/search.json`. Your description and filters stay local. Set hard constraints with `--agent`, `--category`, `--api-key` and `--network`. Read `decision` and `message` before recommending a result. Each `match` gives a reason and a limitation. A missing or inconsistent snapshot produces an error. Keyword searches, guides, comparisons and rankings still work separately.

## FAQ

**What does SkillRank send?** The Python client reads public HTTPS snapshots from `getskillrank.com`. It filters keywords and constraints locally. Guide and history lookups send the published guide slug or repository name in the URL. The client never downloads or executes suggested skills. The [installer](https://github.com/vercel-labs/skills#telemetry) has its own telemetry settings.

**What if a requirement is unknown?** Keep it open until you verify the source. `--no-api-key` only matches an explicit `none`. If `needsReview` is true, the indexed file changed or disappeared upstream. Check the current file and note the pinned verification date.

**Can I install manually?** Download the [ZIP](https://github.com/Peisong-Zheng/skillrank-skill/archive/refs/heads/main.zip) or clone this repository. Copy the complete [skillrank folder](skills/skillrank/) into `.agents/skills/` for Codex or `.claude/skills/` for Claude Code. Other agents can use the [instructions](skills/skillrank/SKILL.md) and the Python client.

**How do I update or fix a missing skill?** Rerun the same command in the project, or replace the whole skill folder for a manual install. Check for `skillrank/SKILL.md`, `skillrank/scripts/search.py` and `skillrank/scripts/task_search.py` under your agent's skills directory. Then start a new session.

## License

[MIT](LICENSE) covers the client and instructions. Indexed projects, logos and avatars retain their respective licenses and rights.
