#!/usr/bin/env python3
"""Explain a conditional choice or compare specific IDs. Python 3.9+, stdlib only."""
import argparse
import http.client
import importlib.util
import json
from pathlib import Path
import re
import sys


def bundled(name):
    path = Path(__file__).resolve().with_name(name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


search = bundled("search")
engine = search.load_task_search()
evidence = bundled("evidence")
choice = bundled("choice")
SLUG = re.compile(r"[a-z0-9][a-z0-9._-]{0,127}")
MESSAGES = {
    "recommend": ("This recommendation is based on documentation. Check each condition and output.",
                  "推荐依据来自文档。先确认各步适用条件，再按检查项验收。"),
    "compare": ("Check fit for each task. Missing relations give no basis for substitution or handoff.",
                "逐项核对任务适用性。缺少关系依据时不能认定可以替代或交接。"),
    "lookup": ("Search matches only. Specify an input and desired output to assess fit.",
               "只有检索命中。请提供输入和预期产出以判断适用性。"),
    "clarify": ("Clarify the task, exclusions and intended output.", "请明确具体任务、排除项和预期产出。"),
    "conflict": ("Resolve conflicting requirements first.", "请先解决相互冲突的条件。"),
    "historical": ("Historical entry only. Recheck the source before use.", "仅有历史条目，使用前需复核来源。"),
    "no_match": ("No match in this snapshot. Check scope and task wording.",
                 "此快照中未找到匹配项。请核对任务范围和表述。"),
    "insufficient": ("At least one step or condition lacks evidence. Clarify it before choosing.",
                     "至少有一个步骤或条件缺少依据，请先澄清再选择。"),
}


def validate(query, ids, filters, lang):
    def slug(s):
        return isinstance(s, str) and SLUG.fullmatch(s)
    search.require(lang in ("en", "zh") and (query is not None or ids is not None), "Expected task or ids")
    if query is not None:
        search.require(isinstance(query, str) and query.strip() and len(query) <= 500
                       and not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]", query),
                       "Invalid task")
    if ids is not None:
        search.require(isinstance(ids, list) and 2 <= len(ids) <= 3 and all(map(slug, ids))
                       and len(set(ids)) == len(ids), "Expected 2 or 3 distinct IDs")
    search.require(isinstance(filters, dict), "Expected filters")
    for k, v in filters.items():
        search.require((k == "category" and v in search.TOPICS)
                       or (k == "agent" and slug(v) and v != "all")
                       or (k in ("network", "apiKey") and v in search.REQUIREMENTS), "Invalid filter")


def fields(obj, *keys):
    return {k: obj[k] for k in keys}


class Answer:
    """Project only public fields used to substantiate this answer."""

    def __init__(self, feed, data, lang):
        self.rows = {row["id"]: row for row in feed["items"]}
        self.blocked = set(feed["index"]["blocked"])
        self.data = data
        self.suffix = "Zh" if lang == "zh" else ""

    def local(self, obj, *keys):
        return {k: obj[k + self.suffix] for k in keys}

    def note(self, note):
        return {**self.local(note, "text"), **fields(note, "kind", "sourceUrl")}

    def proof(self, sid):
        meta = self.data["skills"][sid]
        req = fields(meta["requirements"], "agents", "dependencies", "network", "apiKey", "cost")
        return {"id": sid, **fields(meta, "repo", "commit", "verifiedAt", "dataUrl"),
                "requirements": req, "boundary": self.note(meta["boundary"]),
                "conditions": [{"topic": n["topic"], **self.note(n)} for n in meta["conditions"]],
                "agentEvidence": fields(meta["agentEvidence"], "scope", "sources")}

    def benchmark(self, sid, task=None):
        """Attach evidence after selection. Never transfer a score to another fit."""
        record = self.data.get("benchmarks", {}).get(sid)
        if not record:
            return {}
        info = fields(record, "version", "status", "match", "source", "url")
        info.update(self.local(record, *(k for k in ("scope", "reason", "outside") if k in record)))
        if task is not None:
            info["taskMatched"] = task in record["tasks"]
            if info["taskMatched"] and "result" in record:
                info["result"] = record["result"]
        return {"benchmark": info}

    def option(self, opt, task):
        c = opt["choice"]
        return {**self.proof(c["id"]), **self.local(c, "when", "use"), "sourceUrl": c["sourceUrl"],
                "basis": "specific" if opt["specific"] else "editorial", **self.benchmark(c["id"], task)}

    def relation(self, edge):
        out = {**fields(edge, "kind", "task", "nextTask", "from", "to", "fromSource", "toSource"),
               **self.local(edge, "why")}
        target = self.data["tasks"][edge["nextTask"]]
        if edge["kind"] != "alternative":
            out.update(self.local(edge, "handoff"))
            out.update(self.local(target, "check"))
        return out

    def issue(self, issue):
        out = {"id": issue["id"]}
        if "scope" in issue:
            return dict(out, reason="scope", **self.local(issue["scope"], "why"))
        if "reasons" in issue:
            return dict(out, reason="requirements", differences=issue["reasons"])
        return dict(out, reason="withheld" if issue.get("stale") else
                    "requiresPython" if issue.get("python") else "unresolved")

    def step(self, step, link, has_next):
        out = {"task": step.get("task"), "first": None, "alternatives": [], "other": [],
               "wait": [self.issue(s) for s in step["wait"]],
               "excluded": [self.issue(s) for s in step["excluded"]]}
        if "info" in step:
            info = step["info"]
            out.update(self.local(info, "title", "input", "output", "check", "exclude", "clarify"))
            out["dataUrl"] = info["dataUrl"]
        if step["options"]:
            first, *others = step["options"]
            out["first"] = self.option(first, step["task"])
            for opt in others:
                item = self.option(opt, step["task"])
                edge = next((e for e in self.data["relations"]
                             if e["task"] == step["task"] and e["kind"] == "alternative"
                             and e["from"] == out["first"]["id"] and e["to"] == item["id"]), None)
                if edge:
                    out["alternatives"].append(dict(item, relation=self.relation(edge)))
                else:
                    out["other"].append(item)
            if has_next:
                out["handoff"] = self.relation(link) if link else None
                if not link:
                    out["notice"] = ("没有该方向的交接依据，请分别核对两个步骤。" if self.suffix else
                                     "No reviewed handoff in this direction. Check the steps separately.")
        return out

    def compare(self, ids, filters, plan):
        """Never import unselected candidates or bridge unrecognized tasks."""
        selected, items, relations = set(), [], []
        valid_context = plan is None or plan["complete"]
        steps = plan["steps"] if plan else []
        tasks = [s.get("task") for s in steps]

        def eligible(i, sid):
            return any(o["choice"]["id"] == sid for o in steps[i]["options"])

        for sid in ids:
            row = self.rows.get(sid)
            missing = (not row or sid in self.blocked or sid not in self.data["skills"])
            if missing:
                status = "missing" if not row else "withheld" if sid in self.blocked else "unreviewed"
                items.append(dict(id=sid if row else None, status=status))
                continue
            mismatch = choice.difference(row, filters)
            if mismatch:
                items.append(dict(id=sid, status=mismatch["status"], differences=mismatch["reasons"]))
                continue
            issues = [dict(self.issue(r), task=s.get("task"), step=i + 1)
                      for i, s in enumerate(steps) for r in s["excluded"] + s["wait"] if r["id"] == sid]
            valid_tasks = {tid for i, tid in enumerate(tasks) if eligible(i, sid)}
            if not valid_context or steps and not valid_tasks:
                status = "outsideSelection" if valid_context else "unresolved"
                items.append(dict(id=sid, status=status, issues=issues))
                continue
            selected.add(sid)
            fits = [dict(task=tid, sourceUrl=c["sourceUrl"], **self.local(c, "when", "use"),
                         **self.local(task, "check"), **self.benchmark(sid, tid))
                    for tid, task in self.data["tasks"].items() if not tasks or tid in valid_tasks
                    for c in task["choices"] if c["id"] == sid]
            license_id = row.get("license")
            if not isinstance(license_id, str) or not re.fullmatch(r"[A-Za-z0-9.+-]{1,80}", license_id):
                license_id = "unknown"
            items.append(dict(self.proof(sid), status="current", fits=fits, issues=issues, license=license_id))
        for edge in self.data["relations"]:
            if not {edge["from"], edge["to"]} <= selected:
                continue
            a, b = edge["task"], edge["nextTask"]
            if steps:
                offset = int(edge["kind"] != "alternative")
                if not any(tasks[i] == a and tasks[i + offset] == b and eligible(i, edge["from"])
                           and eligible(i + offset, edge["to"]) for i in range(len(tasks) - offset)):
                    continue
            record = self.relation(edge)
            if edge["kind"] == "alternative":
                reverse = next((r for r in relations if r["kind"] == "alternative" and r["task"] == a
                                and r["from"] == edge["to"] and r["to"] == edge["from"]), None)
                if reverse:
                    reverse["reverseWhy"] = record["why"]
                    continue
            relations.append(record)
        current = [r for r in items if r["status"] == "current"]
        differences = [k for k in ("network", "apiKey", "agents", "dependencies", "cost")
                       if current and any(r["requirements"][k] != current[0]["requirements"][k]
                                          for r in current[1:])]
        if len({r["license"] for r in current}) > 1:
            differences.append("license")
        uncovered = [i + 1 for i in range(len(steps)) if not any(eligible(i, sid) for sid in selected)]
        return dict(items=items, differences=differences, relations=relations,
                    uncoveredSteps=uncovered), len(selected) >= 2 and not uncovered


def run(*, query=None, ids=None, filters=None, lang="en", fixture=None):
    filters = {} if filters is None else filters
    validate(query, ids, filters, lang)
    feed, data = evidence.load(search, fixture)
    if "agent" in filters:
        search.require(any(filters["agent"] in row["agents"] for row in feed["items"]),
                       "Unknown agent. Choose a documented public agent ID.")
    answer = Answer(feed, data, lang)
    out = dict(version=1, updatedAt=feed["updatedAt"], measured=False, lang=lang,
               mode="compare" if ids else "discover", steps=[])
    plan, status = None, "insufficient"
    if query:
        rows, index = feed["items"], feed["index"]
        result = engine.find(rows, index, query, filters)
        trace = choice.trace(engine, rows, index, query, filters)
        plan = choice.decide(rows, index, data, result, trace)
        guard = plan["guard"]
        filters = guard["filters"] or filters
        status = result["decision"]
        if guard["conflict"]:
            status = "conflict"
        elif plan["complete"]:
            status = "recommend"
        elif status == "match":
            status = ("lookup" if trace["total"] == 1 and not plan["steps"]
                      and not guard["review"] else "insufficient")
        out["stepCount"] = trace["total"]
        out["unmapped"] = [i + 1 for i, s in enumerate(trace["steps"]) if not s.get("task")]
        out["unchecked"] = list(range(len(trace["steps"]) + 1, trace["total"] + 1))
        if not ids:
            for i, step in enumerate(plan["steps"]):
                link = plan["links"][i] if i < len(plan["links"]) else None
                out["steps"].append(answer.step(step, link, i + 1 < trace["total"]))
            if status in ("lookup", "historical"):
                out["matches"] = [{"id": hit["id"], **answer.local(hit, "reason", "limit"),
                                   **answer.benchmark(hit["id"]),
                                   "dataUrl": f"https://{search.HOST}/api/v1/skills/{hit['id']}.json"}
                                  for hit in result["hits"][:3]]
    if ids:
        out["comparison"], comparable = answer.compare(ids, filters, plan)
        if status not in ("clarify", "conflict", "no_match", "historical"):
            status = "compare" if comparable else "insufficient"
    out.update(filters=filters, decision=status, message=MESSAGES[status][int(lang == "zh")])
    return out


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid arguments. See --help. Use only requirement labels for --api-key.\n")


def main():
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--task")
    parser.add_argument("--compare", nargs="+", metavar="ID")
    parser.add_argument("--lang", choices=("en", "zh"), default="en")
    parser.add_argument("--fixture", type=Path, help="Local site root containing api/v1/")
    parser.add_argument("--agent")
    parser.add_argument("--category", choices=search.TOPICS)
    parser.add_argument("--network", choices=search.REQUIREMENTS)
    parser.add_argument("--api-key", dest="apiKey", choices=search.REQUIREMENTS)
    args = vars(parser.parse_args())
    try:
        result = run(query=args.pop("task"), ids=args.pop("compare"), lang=args.pop("lang"),
                     fixture=args.pop("fixture"), filters={k: v for k, v in args.items() if v})
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")))
    except search.DataError as error:
        print(str(error), file=sys.stderr)
        return 2
    except (OSError, ValueError, http.client.HTTPException, RecursionError):
        print("Cannot read SkillRank data. Check both snapshots and retry.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
