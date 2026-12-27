"""Join two public snapshots locally. Citation URLs and editorial text are data only."""

import http.client
import json
import re
from contextlib import closing
from pathlib import Path


SEARCH = "/api/v1/search.json"
DECISIONS = "/api/v1/decisions.json"
IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9._-]*")
SHA = re.compile(r"[0-9a-f]{40}")
SKILL_PATH = re.compile(r"(?:(?!\.{1,2}/)[a-zA-Z0-9_.-]+/)*SKILL\.md")
LINES = re.compile(r"L([1-9][0-9]{0,7})-L([1-9][0-9]{0,7})")


def _read_decisions(search, fixture):
    """The search reader's endpoint list is fixed. Apply its limits to this one new file."""
    limit = search.MAX_BYTES
    if fixture is not None:
        path = fixture / DECISIONS.lstrip("/")
        search.require(path.is_file(), "Missing local decisions snapshot")
        with path.open("rb") as stream:
            raw = stream.read(limit + 1)
    else:
        with closing(http.client.HTTPSConnection(search.HOST, timeout=12)) as connection:
            connection.request("GET", DECISIONS, headers={
                "Accept": "application/json", "User-Agent": "SkillRank-Skill/1"})
            with connection.getresponse() as response:
                search.require(response.status == 200, f"SkillRank returned HTTP {response.status}")
                search.require(response.headers.get_content_type() == "application/json",
                               "Expected JSON from SkillRank")
                raw = response.read(limit + 1)
    search.require(len(raw) <= limit, "Snapshot exceeds 5 MiB")
    data = json.loads(raw.decode("utf-8"))
    search.require(isinstance(data, dict), "Invalid decision snapshot")
    return data


def _text(value):
    return isinstance(value, str) and value.isprintable() and bool(value.strip())


def _strings(values):
    return isinstance(values, list) and all(_text(v) for v in values)


def _bilingual(row, *fields):
    return isinstance(row, dict) and all(
        _text(row.get(field + suffix)) for field in fields for suffix in ("", "Zh"))


def _current(search, row):
    """An unchecked revision or an unrecognised requirement cannot support a choice."""
    if (row.get("pendingCheck") is not False or row.get("needsReview", False) is not False
            or not search.valid_repo(row.get("repo")) or not search.current_task_source(row)
            or not SKILL_PATH.fullmatch(row["path"])
            or not all(_strings(row.get(k)) for k in ("agents", "dependencies"))
            or not all(row.get(k) in search.REQUIREMENTS for k in ("network", "apiKey"))):
        return False
    blob, readme = row.get("blob"), row.get("readmeBlob")
    if not (_text(blob) and SHA.fullmatch(blob)
            and (readme is None or _text(readme) and SHA.fullmatch(readme))):
        return False
    base = f"https://github.com/{row['repo']}/blob/{row['commit']}/"
    site = f"https://{search.HOST}"
    return (row.get("evidenceUrl") == base + ("README.md" if readme else row["path"])
            and ("url" not in row or row["url"] == f"{site}/skill/{row['id']}/")
            and ("historyUrl" not in row or row["historyUrl"] ==
                 f"{site}/api/v1/history/{row['repo'].lower()}.json"))


def _citation(row, value):
    """Return the exact file and line reference, or None for an unpinned citation."""
    if not _text(value):
        return None
    url, _, fragment = value.partition("#")
    match = LINES.fullmatch(fragment)
    if not match or not 0 <= int(match[2]) - int(match[1]) < 16:
        return None
    if url == row["sourceUrl"]:
        kind = "skill"
    elif row.get("readmeBlob") and url == row["evidenceUrl"]:
        kind = "readme"
    else:
        return None
    return f"{kind}:{match[1]}-{match[2]}"


def _note(row, note, kind):
    return (_bilingual(note, "text") and note.get("kind") == kind and _text(note.get("ref"))
            and _citation(row, note.get("sourceUrl")) == note["ref"])


def _matches_pin(search, row, pin):
    if not (isinstance(pin, dict) and all(
            k in pin and pin[k] == row.get(k)
            for k in ("repo", "path", "commit", "blob", "readmeBlob", "verifiedAt"))):
        return False
    req, agent = pin.get("requirements"), pin.get("agentEvidence")
    sources = agent.get("sources") if isinstance(agent, dict) else None
    notes = pin.get("conditions")
    return (pin.get("dataUrl") == f"https://{search.HOST}/api/v1/skills/{row['id']}.json"
            and isinstance(req, dict) and req.get("cost") == "unknown"
            and all(req.get(k) == row[k] for k in ("agents", "dependencies", "network", "apiKey"))
            and _strings(sources) and bool(sources) == bool(row["agents"])
            and agent.get("scope") == ("installationOrDocumentation" if sources else "unknown")
            and all(_citation(row, src) for src in sources)
            and _note(row, pin.get("boundary"), "editorialLimit")
            and isinstance(notes, list) and all(
                _note(row, note, "scopeNote") and note.get("topic") in ("apiKey", "network", "cost")
                for note in notes))


def _choice(row, choice):
    if not (_bilingual(choice, "when", "use") and _citation(row, choice.get("sourceUrl"))):
        return False
    if "signals" in choice:
        signals = choice["signals"]
        if not (_strings(signals) and signals and all(len(v) < 64 for v in signals)):
            return False
    if "outside" in choice:
        outside = choice["outside"]
        if not (_bilingual(outside, "why") and _strings(outside.get("terms")) and outside["terms"]):
            return False
    return True


def _benchmark_result(result):
    """Validate the published 3.1 paired means and their independently rounded difference."""
    if (not isinstance(result, dict) or result.get("model") != "DeepSeek Flash"
            or type(result.get("assignments")) is not int or result["assignments"] != 4
            or type(result.get("rounds")) is not int or result["rounds"] != 3
            or not all(type(result.get(k)) is bool for k in ("sensitive", "reviewerSensitive"))):
        return None
    for key in ("control", "skill", "delta"):
        value = result.get(key)
        low = -100 if key == "delta" else 0
        if not (type(value) in (int, float) and low <= value <= 100 and round(value, 2) == value):
            return None
    control, skill, delta = (round(result[k] * 100) for k in ("control", "skill", "delta"))
    if abs(skill - control - delta) > 1:
        return None
    return {key: result[key] for key in ("control", "skill", "delta", "assignments", "rounds",
                                         "model", "sensitive", "reviewerSensitive")}


def _benchmark(search, row, record, active):
    """Optional evidence must refer to this file and already reviewed task choices."""
    if not isinstance(record, dict) or record.get("version") != "3.1":
        return None
    sid = row["id"]
    status, match, tasks = (record.get(k) for k in ("status", "match", "tasks"))
    anchor = "core" if status == "scored" else "na"
    if (status not in ("scored", "Conditional", "NA", "pending")
            or match not in ("current", "historical", "unverified")
            or record.get("url") != f"https://{search.HOST}/benchmarks/#{anchor}-{sid}"
            or not _text(record.get("source"))
            or not _strings(tasks) or len(set(tasks)) != len(tasks)
            or any((tid, sid) not in active for tid in tasks)
            or (tasks and match != "current")):
        return None
    base = f"https://github.com/{row['repo']}/blob/"
    pin = re.fullmatch(re.escape(base) + r"([0-9a-f]{40})/" + re.escape(row["path"])
                       + r"#L[1-9][0-9]{0,7}", record["source"])
    if (not pin or (match == "current" and pin[1] != row["commit"])
            or (match == "historical" and pin[1] == row["commit"])):
        return None
    out = {k: record[k] for k in ("version", "status", "match", "source", "url", "tasks")}
    for key in ("scope", "reason", "outside"):
        if key != "scope" and key not in record and key + "Zh" not in record:
            continue
        if not _bilingual(record, key) or (key == "reason" and status == "scored"):
            return None
        for field in (key, key + "Zh"):
            if len(record[field]) > 512:
                return None
            out[field] = record[field]
    if "result" in record:
        if status != "scored" or match != "current":
            return None
        out["result"] = _benchmark_result(record["result"])
        if not out["result"]:
            return None
    return out


def _relations(edges, active):
    """Keep supplied directions only, anchored to these exact task choices."""
    seen = set()
    keys = ("task", "from", "nextTask", "to")
    for edge in edges:
        if not (_bilingual(edge, "why") and all(_text(edge.get(k)) for k in keys)):
            continue
        a, b = (edge["task"], edge["from"]), (edge["nextTask"], edge["to"])
        kind = edge.get("kind")
        if (kind not in ("alternative", "complement", "next") or a[1] == b[1]
                or (kind == "alternative") != (a[0] == b[0])
                or (kind != "alternative" and not _bilingual(edge, "handoff"))
                or a not in active or b not in active or (a, b) in seen
                or edge.get("fromSource") != active[a] or edge.get("toSource") != active[b]):
            continue
        seen.add((a, b))
        yield edge


def _filter_tasks(search, index, rows, data, blocked):
    require = search.require
    tasks = data.get("tasks")
    require(isinstance(tasks, dict) and tasks.keys() == {t["id"] for t in index["tasks"]},
            "Task directories do not agree")
    active, held = {}, set()
    for entry in index["tasks"]:
        tid = entry["id"]
        task = tasks[tid]
        require(IDENTIFIER.fullmatch(tid)
                and _bilingual(task, "title", "input", "output", "check", "exclude", "clarify")
                and all(task[k] == entry[k] for k in ("title", "titleZh"))
                and task.get("dataUrl") == f"https://{search.HOST}/api/v1/tasks/{tid}.json"
                and isinstance(task.get("choices"), list) and isinstance(task.get("withheld"), list),
                "Invalid task details")
        mapped = set(entry["skills"])
        require(len(mapped) == len(entry["skills"]), "Duplicate task mapping")
        seen, keep = set(), []
        for item in task["withheld"]:
            require(isinstance(item, dict) and _text(item.get("id")) and item["id"] in rows
                    and item["id"] not in seen and _strings(item.get("reasons")) and item["reasons"],
                    "Invalid withheld skill")
            seen.add(item["id"])
            held.add(item["id"])
        for choice in task["choices"]:
            require(isinstance(choice, dict) and _text(choice.get("id"))
                    and choice["id"] in mapped and choice["id"] not in seen,
                    "Invalid task choice identifier")
            sid = choice["id"]
            seen.add(sid)
            if sid in blocked or sid not in data["skills"] or not _choice(rows[sid], choice):
                task["withheld"].append({"id": sid, "reasons": ["decisionReview"]})
                held.add(sid)
            else:
                keep.append(choice)
                active[tid, sid] = choice["sourceUrl"]
        require(mapped <= seen, "Missing task decisions")
        task["choices"] = keep
    # A decision may be withheld for one task but valid for another.
    blocked.update(held - {sid for _, sid in active})
    return active


def load(search, fixture):
    """Read two fixed endpoints and return (feed, decisions)."""
    require = search.require
    if fixture is not None:
        fixture = Path(fixture)
        require(not str(fixture).startswith(("//", "\\\\")) and fixture.is_dir(),
                "Expected a local public directory")
    try:
        feed = search.read_json(SEARCH, fixture)
        data = _read_decisions(search, fixture)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise search.DataError("Invalid SkillRank JSON") from None
    for snapshot in (feed, data):
        search.check_version(snapshot)
        search.timestamp(snapshot.get("updatedAt"))
    require(feed["updatedAt"] == data["updatedAt"], "Snapshots changed during lookup. Retry.")
    require(type(data.get("schema")) is int and data["schema"] == 1
            and data.get("measured") is False and isinstance(data.get("skills"), dict)
            and isinstance(data.get("relations"), list), "Invalid decision snapshot")
    require(isinstance(feed.get("items"), list) and feed["items"], "Missing search records")
    rows = {}
    for row in feed["items"]:
        require(_bilingual(row, "summary") and _text(row.get("id")) and IDENTIFIER.fullmatch(row["id"])
                and row["id"] not in rows and _text(row.get("name"))
                and _strings(row.get("categories")) and _strings(row.get("tags")),
                "Invalid or duplicate search record")
        rows[row["id"]] = row
    index = search.task_index(feed, rows)
    pins = data["skills"]
    require(pins.keys() <= rows.keys(), "Unknown skill in decision snapshot")
    blocked = set(index["blocked"])
    for sid, row in rows.items():
        if not _current(search, row) or (sid in pins and not _matches_pin(search, row, pins[sid])):
            blocked.add(sid)
    active = _filter_tasks(search, index, rows, data, blocked)
    for sid in blocked:
        row = rows[sid]
        if not search.valid_repo(row.get("repo")):
            row["repo"] = ""
        if row.get("needsReview") is not True or type(row.get("pendingCheck")) is not bool:
            row["pendingCheck"] = True
        for key in ("agents", "dependencies"):
            if not _strings(row.get(key)):
                row[key] = []
        for key in ("network", "apiKey"):
            if row.get(key) not in search.REQUIREMENTS:
                row[key] = "unknown"
    index["blocked"] = sorted(blocked)
    data["skills"] = {sid: pins[sid] for _, sid in active}
    data["relations"] = list(_relations(data["relations"], active))
    records = data.pop("benchmarks", None)
    if isinstance(records, dict):
        data["benchmarks"] = {
            sid: checked for sid in data["skills"]
            if (checked := _benchmark(search, rows[sid], records.get(sid), active))
        }
    return feed, data
