#!/usr/bin/env python3
"""Read public SkillRank snapshots and search them locally. Python 3.9+."""

import argparse
import http.client
import json
import re
import sys
import unicodedata
from contextlib import closing
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit


HOST = "skillrank-bh0.pages.dev"
SKILLS = "/api/v1/skills.json"
RANKING = "/data/ranking.json"
GROWTH = "/data/growth.json"
MAX_BYTES = 5 * 1024 * 1024
WINDOWS = ("7d", "30d", "90d")
REQUIREMENTS = ("none", "optional", "required", "unknown")
TOPICS = ("code", "content", "data", "design", "education", "finance", "marketing",
          "ml", "reading", "science", "security", "tools", "web", "writing")
ALIASES = (
    ("ppt", "pptx", "powerpoint", "presentation", "presentations", "slide",
     "slides", "slideshow", "deck", "幻灯片", "演示文稿", "演示稿"),
    ("arxiv", "预印本"),
    ("obsidian", "黑曜石"),
    ("design", "设计"),
    ("web", "网页"),
    ("reading", "论文阅读", "读论文"),
    ("writing", "论文写作", "学术写作"),
    ("code", "coding", "programming", "编程"),
    ("data", "数据"),
    ("marketing", "营销"),
    ("science", "科研"),
    ("security", "安全"),
    ("education", "教育"),
    ("finance", "金融"),
)
CANONICAL = {alias: group[0] for group in ALIASES for alias in group}
# Keep ASCII identifiers whole, even when adjacent to Chinese text.
CJK = "|".join(sorted((k for k in CANONICAL if not k.isascii()), key=len, reverse=True))
WORDS = re.compile(r"[a-z0-9]+|" + CJK + r"|[^\W_]", re.UNICODE)


class DataError(ValueError):
    """A public snapshot was unavailable or could not be trusted."""


def require(condition, message="Invalid SkillRank snapshot"):
    if not condition:
        raise DataError(message)


def read_json(path, fixture):
    require(path in (SKILLS, RANKING, GROWTH), "Unknown endpoint")
    if fixture is not None:
        require(not str(fixture).startswith(("//", "\\\\")), "Use a local fixture")
        filename = fixture / path.lstrip("/") if fixture.is_dir() else fixture
        require(filename.suffix.lower() == ".json" and filename.is_file(),
                "Expected a local JSON snapshot or a site directory")
        with filename.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
    else:
        with closing(http.client.HTTPSConnection(HOST, timeout=12)) as connection:
            connection.request("GET", path, headers={
                "Accept": "application/json", "User-Agent": "SkillRank-Skill/1"})
            with connection.getresponse() as response:
                require(response.status == 200, f"SkillRank returned HTTP {response.status}")
                require(response.headers.get_content_type() == "application/json",
                        "Expected JSON from SkillRank")
                raw = response.read(MAX_BYTES + 1)
    require(len(raw) <= MAX_BYTES, "Snapshot exceeds 5 MiB")
    data = json.loads(raw.decode("utf-8"))
    require(isinstance(data, dict))
    return data


def timestamp(value):
    require(isinstance(value, str) and value.endswith("Z"), "Expected UTC timestamp")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def safe_link(value):
    if not isinstance(value, str) or re.search(r"[\s\\\x00-\x1f]", value):
        return None
    url = urlsplit(value)
    if url.scheme == "https" and url.netloc in (HOST, "github.com", "raw.githubusercontent.com"):
        return value
    return None


def project(row, repos, baselines):
    """Limit output to public evidence fields. Unknown requirements stay unknown."""
    require(isinstance(row, dict))
    repo = row.get("repo")
    require(isinstance(repo, str) and re.fullmatch(r"[a-zA-Z0-9-]+/[\w.-]+", repo)
            and repo.split("/")[1] not in (".", ".."))
    result = {key: row.get(key) for key in
              ("repo", "name", "summary", "summaryZh", "categories", "stars", "forks", "pushedAt")}
    require(all(type(result[k]) is int and result[k] >= 0 for k in ("stars", "forks")))
    require(isinstance(result["categories"], list) and
            all(isinstance(x, str) for x in result["categories"]))
    require(isinstance(result["name"], str))
    result["url"] = f"https://github.com/{repo}"
    result["starGrowth"] = {}
    for window in WINDOWS:
        value = row.get("starGrowth", {}).get(window) if baselines.get(window) else None
        require(value is None or type(value) is int)
        result["starGrowth"][window] = value
    if repos:
        return result

    require(isinstance(row.get("id"), str) and re.fullmatch(r"[a-z0-9][a-z0-9._-]*", row["id"]))
    for key in ("id", "path", "commit", "license", "verifiedAt"):
        result[key] = row.get(key)
    if "needsReview" in row:
        require(type(row["needsReview"]) is bool)
        result["needsReview"] = row["needsReview"]
    for key in ("agents", "tags", "dependencies"):
        values = row.get(key)
        require(values is None or isinstance(values, list) and all(isinstance(v, str) for v in values))
        result[key] = values
    for key in ("network", "apiKey"):
        result[key] = row.get(key) if row.get(key) in REQUIREMENTS else "unknown"
    for key in ("sourceUrl", "evidenceUrl", "url"):
        result[key] = safe_link(row.get(key))
    return result


def words(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return {CANONICAL.get(word, word) for word in WORDS.findall(text)}


def score(row, query):
    title = words(" ".join((row["name"], row.get("id", ""))))
    metadata = words(" ".join((row.get("tags") or []) + row["categories"] +
                              (row.get("agents") or [])))
    # A collection name can refer to tasks that only a sibling skill performs.
    fields = ("summary", "summaryZh", "path") if "id" in row else ("summary", "summaryZh", "repo")
    full = title | metadata | words(" ".join(str(row.get(k) or "") for k in fields))
    if not query <= full:
        return None
    return 3 * len(query & title) + 2 * len(query & metadata)


def check_growth(feed, data, window, category, rows):
    """Avoid combining separate deployments during a refresh."""
    require(feed.get("updatedAt") == data["updatedAt"], "Snapshots changed during lookup. Retry.")
    period = feed["windows"][window]
    require(period["baselineAt"] == data["growthBaselines"][window], "Inconsistent baseline")
    group = period["categories"][category]
    deltas = {r["repo"]: r["starGrowth"][window] for r in rows
              if r["starGrowth"][window] is not None}
    require(group["compared"] == len(deltas) and
            {r["repo"]: r["netStars"] for r in group["gainers"]} ==
            {repo: gain for repo, gain in deltas.items() if gain > 0},
            "Inconsistent growth data. Retry.")


def lookup(args):
    path = RANKING if args.repos else SKILLS
    data = read_json(path, args.fixture)
    require(args.repos or data.get("version") == 1, "Expected SkillRank API v1")
    stamp = timestamp(data["updatedAt"])
    baselines = data.get("growthBaselines", {})
    require(isinstance(baselines, dict) and isinstance(data.get("items"), list))
    for window in WINDOWS:
        baseline = baselines.get(window)
        if baseline is not None:
            require((stamp - timestamp(baseline)).days >= int(window[:-1]), "Incomplete window")

    rows = [project(row, args.repos, baselines) for row in data["items"]]
    key = "repo" if args.repos else "id"
    by_id = {row[key].lower(): row for row in rows}
    require(len(by_id) == len(rows), "Duplicate snapshot entries")
    sources = [path]
    output = {
        "scope": "repositories" if args.repos else "skills",
        "updatedAt": data["updatedAt"], "growthBaselines": baselines,
        "metricScope": "GitHub repository", "sources": sources,
    }
    if args.compare:
        parts = (part.strip().lower() for group in args.compare for part in group.split(","))
        ids = list(dict.fromkeys(part for part in parts if part))
        require(1 <= len(ids) <= 20, "Compare 1 to 20 IDs")
        missing = [i for i in ids if i not in by_id]
        items = [by_id[i] for i in ids if i in by_id]
        output.update(status=("partial" if items else "no_matches") if missing else "ok",
                      missingIds=missing, items=items)
    else:
        if args.category != "all":
            rows = [r for r in rows if args.category in r["categories"]]
        window = args.sort.removeprefix("growth-") if args.sort.startswith("growth-") else None
        if window and (args.fixture is None or args.fixture.is_dir()):
            check_growth(read_json(GROWTH, args.fixture), data, window, args.category, rows)
            sources.append(GROWTH)

        query = words(" ".join(args.query))
        require(not args.query or query, "Use task keywords")
        matches = []
        key_counts = dict.fromkeys(REQUIREMENTS, 0)
        for row in rows:
            if args.agent and args.agent not in (row.get("agents") or []):
                continue
            if args.network and row["network"] != args.network:
                continue
            relevance = score(row, query)
            if relevance is None:
                continue
            if args.api_key:
                key_counts[row["apiKey"]] += 1
                if row["apiKey"] != args.api_key:
                    continue
            matches.append((row, relevance))
        if args.api_key:
            output.update(apiKeyFilter=args.api_key, apiKeyCountsBeforeFilter=key_counts)
        tracked = len(matches)
        output.update(tracked=tracked, sort=args.sort, category=args.category)
        status = "ok" if tracked else "no_matches"
        if window:
            baseline = baselines.get(window)
            comparable = [r for r, _ in matches if r["starGrowth"][window] is not None]
            ranked = [dict(r, netStars=r["starGrowth"][window])
                      for r in comparable if r["starGrowth"][window] > 0]
            ranked.sort(key=lambda r: (-r["netStars"], -r["stars"], r["repo"].lower()))
            output.update(baselineAt=baseline, compared=len(comparable), gainers=len(ranked))
            if tracked and not baseline:
                status = "missing_baseline"
            elif tracked and not comparable:
                status = "no_comparable_data"
            elif tracked and not ranked:
                status = "no_positive_growth"
        else:
            def order(pair):
                row, relevance = pair
                return (-(relevance if args.sort == "relevance" else row[args.sort]),
                        -row["stars"], row[key].lower())

            ranked = [r for r, _ in sorted(matches, key=order)]
        output.update(status=status, items=ranked[:args.limit])
    output["sources"] = ["fixture:" + p if args.fixture else "https://" + HOST + p for p in sources]
    return output


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="*", help="Task keywords, matched together")
    parser.add_argument("--repos", action="store_true", help="Search the broader repository ranking")
    parser.add_argument("--agent", type=str.lower, help="Exact indexed agent, e.g. codex")
    parser.add_argument("--category", choices=("all", *TOPICS), default="all")
    keys = parser.add_mutually_exclusive_group()
    keys.add_argument("--api-key", choices=REQUIREMENTS, help="Requirement label only")
    keys.add_argument("--no-api-key", dest="api_key", action="store_const", const="none")
    parser.add_argument("--network", choices=REQUIREMENTS)
    parser.add_argument("--compare", "--ids", nargs="+", metavar="ID", help="Return exact IDs in order")
    sorts = parser.add_mutually_exclusive_group()
    sorts.add_argument("--sort", choices=("relevance", "stars", "forks", *("growth-" + w for w in WINDOWS)))
    sorts.add_argument("--growth", choices=WINDOWS, help="Repository net star growth")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--fixture", type=Path, help="Read a local JSON snapshot or site directory")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 50:
        parser.error("--limit must be 1 to 50")
    if args.growth:
        args.sort = "growth-" + args.growth
    if args.compare and (args.query or args.category != "all" or args.sort):
        parser.error("Compare exact IDs without search terms, categories or sorting")
    if args.sort and args.sort.startswith("growth-"):
        args.repos = True
    if (args.repos or args.compare) and (args.agent or args.network or args.api_key):
        parser.error("Agent and requirement filters apply to skill searches only")
    args.sort = args.sort or ("stars" if args.repos else "relevance")
    return args


def main(argv=None):
    try:
        print(json.dumps(lookup(parse(argv)), ensure_ascii=False, allow_nan=False))
    except DataError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    except (OSError, http.client.HTTPException, KeyError, TypeError, ValueError,
            AttributeError, RecursionError, OverflowError):
        print('{"error":"Unable to load or validate the SkillRank snapshot"}', file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
