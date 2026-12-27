"""Trace mapped search and apply the reviewed choices from the same snapshot."""
import re
import unicodedata


_NEGATIVE = re.compile(
    r"\b(?:do not|don't|avoid|not for|without using)\b|不要(?:使用|做|用|推荐)|"
    r"不能(?:使用|用)|禁止(?:使用|用)|不(?:使用|用|支持)|不想要|别用"
)


def _phrases(task):
    return [*task["phrases"], *task["phrasesZh"], task["symptom"], task["symptomZh"],
            task["title"], task["titleZh"]]


def trace(engine, rows, index, query, filters):
    """Mirror task-search.js find's optional trace, using task_search.py for ranking."""
    out = {"steps": [], "filters": {}, "total": 0}
    norm = engine.norm
    q = norm(query)
    if not q or len(q) > 500:
        return out
    active = {k: v for k, v in filters.items() if v and v != "all"}
    by_id = {r["id"]: r for r in rows}
    blocked = set(index["blocked"])
    blocked.update(r["id"] for r in rows if r.get("needsReview") or r.get("pendingCheck"))
    exact = any(q in (norm(r["name"]), norm(r["id"]), norm(r["repo"])) for r in rows)
    if not exact:
        for pattern, key in ((engine.OFFLINE, "network"), (engine.KEYLESS, "apiKey"),
                             (engine.AGENT, "agent")):
            if key == "agent" and _NEGATIVE.search(q):
                return out
            for match in pattern.finditer(q):
                value = (match[1] or match[2]).replace(" ", "-") if key == "agent" else "none"
                if active.setdefault(key, value) != value:
                    return out
            q = norm(pattern.sub(" ", q))
        if not q or q in engine.VAGUE:
            return out
    parts = [q]
    if not exact and engine.SPLIT.search(q):
        known = any(q == norm(v) for t in index["tasks"] for v in _phrases(t))
        if not known and not any(q == norm(v) for e in index["examples"].values() for v in e.values()):
            parts = [p for p in map(norm, engine.SPLIT.split(q)) if p]
    if not parts or len(parts) > 5:
        return out
    if len(parts) > 1 and engine.one_intent(q, parts, index):
        parts = [q]

    # Keep the failed step and original total, even when retrieval stops early.
    out.update(filters=active, total=len(parts))
    for part in parts:
        step = {"part": part, "eligible": []}
        out["steps"].append(step)
        ranking = engine.rank(rows, index, part, "mapped", None)
        if ranking is None:
            step["task"] = engine.intent_scores(part, index)[0][2]["id"]
            break
        if not ranking:
            break
        top, _, field, task = ranking[0]
        if task:
            step["task"] = task["id"]
        elif field in ("name", "tag"):
            step["references"] = [h[1] for h in ranking if h[0] == top][:3]
        floor = top if top >= 1400 else 850 if top >= 850 else 650 if top >= 650 else 0
        choices = [h for h in ranking if h[0] >= floor and h[1] not in blocked
                   and engine.allowed(by_id[h[1]], active)]
        if task:
            step["eligible"] = [h[1] for h in choices if h[3] is task]
        if not choices or (top >= 850 and task and not step["eligible"]):
            break
    return out


def difference(row, filters):
    """Report contradicted requirements first, keeping unknowns as pending."""
    pending, excluded = [], []
    for key, expected in filters.items():
        if not expected or expected == "all":
            continue
        if key in ("agent", "category"):
            values = row.get("agents" if key == "agent" else "categories") or []
            if expected in values:
                continue
            actual = ", ".join(values) or "unknown"
            target = excluded if values else pending
        elif key in ("network", "apiKey"):
            actual = row.get(key) or "unknown"
            if actual != "unknown" and actual == expected:
                continue
            target = pending if actual == "unknown" else excluded
        else:
            continue
        target.append({"key": key, "expected": expected, "actual": actual})
    if excluded or pending:
        return {"status": "excluded" if excluded else "wait", "reasons": excluded + pending}
    return None


# These constraints can only narrow the advice. JS word boundaries here are ASCII.
_KEYLESS = re.compile(
    r"(?:不能|不得|不可以|不准|不允许|不想|无需|没有|无法|禁止|不依赖|不提供|不带|不接)"
    r"(?:使用|提供|申请|接入|连接|访问)?\s*(?:api\s*)?(?:密钥|秘钥|key(?a:\b))|"
    r"(?:can't|cannot|must not|no need to)\s+(?:use|provide|request)\s+(?:an? )?(?:api )?key(?a:\b)"
)
_OFFLINE = re.compile(
    r"(?:不能|不得|不可以|不准|不允许|禁止|不依赖|无需|不需要|不能有|无)"
    r"(?:使用|连接|访问|接入)?(?:上网|联网|网络|互联网|外网)|"
    r"(?:cannot|can't|must not) (?:go online|access (?:the )?(?:internet|network))|"
    r"no (?:outbound )?connections?"
)
_AGENT = r"(codex|claude[ -](?:code|desktop)|cursor|gemini[ -]cli|openclaw|opencode|hermes|morphmind|trae|pi)"
_ONLY = re.compile(r"(?a:\b)" + _AGENT + r"[ -]only(?a:\b)|"
                   r"(?:(?a:\b)only |仅限|只支持|必须支持)\s*" + _AGENT + r"(?![a-z0-9])")
_STRICT = re.compile(
    r"(?:只能|不能|不得|禁止|不可|不允许|必须|仅限|只支持|不接受|免费|不安装|不依赖|不想|不要|不可以|没有|无法|无需|不提供|排除|限用|禁用|不准|不装|不带|拒绝|不支持|仅可|只允许)"
    r"|\b(?:without|cannot|must|mustn't|can't|free|prohibited|restricted to|no|only|forbidden|excluded?|banned|not|disallowed|avoid)\b", re.ASCII
)
# An unparsed clause could contain an extra action. Do not bridge it.
_EXTRA = re.compile(r"[;；→⇒|]|->|然后|并且|接着|随后|最后|之后再|[,，]\s*(?:再|另|并|翻译|发送|发布|部署|导出|上传|付款|删除|translate(?a:\b)|send(?a:\b)|publish(?a:\b)|deploy(?a:\b)|export(?a:\b)|upload(?a:\b)|delete(?a:\b))|(?a:\b)(?:then|afterwards|subsequently|finally|followed by)(?a:\b)")
_PYTHON = re.compile(
    r"(?:without|no|not|cannot use|can't use|exclude|avoid)\s+python|"
    r"python\s+(?:is\s+)?(?:forbidden|banned|prohibited|disallowed|not allowed)|"
    r"(?:不允许|不能|禁止|不用|不装|没有|排除|禁用|不准)(?:安装|使用|用)?\s*python|(?:只能用|仅限|限用|只允许)\s*(?:javascript|js)(?a:\b)"
)


def _constraints(trace, tasks):
    filters = trace["filters"].copy()
    conflict = False

    def add(field, value):
        nonlocal conflict
        if filters.get(field) and filters[field] != value:
            conflict = True
        else:
            filters[field] = value
        return " "

    # Whole reviewed examples can contain words such as "no" as part of the symptom.
    parts = []
    for step in trace["steps"]:
        task = tasks.get(step.get("task"))
        if task and any(unicodedata.normalize("NFKC", s).lower().rstrip(".,!?。") == step["part"]
                        for s in _phrases(task)):
            continue
        parts.append(step["part"].replace("’", "'").replace("‘", "'"))
    q = _KEYLESS.sub(lambda m: add("apiKey", "none"), " ".join(parts))
    q = _OFFLINE.sub(lambda m: add("network", "none"), q)
    q = _ONLY.sub(lambda m: add("agent", (m[1] or m[2]).replace(" ", "-")), q)
    unresolved = trace["total"] > 1 and re.search(r"[,，]\s*\S", q)
    if filters.get("agent"):
        q = re.sub(r"(?a:\b)only\s*$|只\s*$", " ", q)
    q = re.sub(r"只用键盘|只能用键盘|only pass(?:es)?|keyboard[ -]only|without a mouse", " ", q)
    return {"filters": filters, "conflict": conflict,
            "review": bool(unresolved or _STRICT.search(q) or _EXTRA.search(q)),
            "python": bool(_PYTHON.search(q))}


def _verified_source(choice, meta):
    commit = meta.get("commit")
    url = choice.get("sourceUrl")
    if not isinstance(commit, str) or not re.fullmatch("[0-9a-f]{40}", commit) or not isinstance(url, str):
        return False
    file, _, lines = url.rpartition("#")
    span = re.fullmatch(r"L([1-9][0-9]*)-L([1-9][0-9]*)", lines)
    if not span or not 0 <= int(span[2]) - int(span[1]) < 16:
        return False
    base = f"https://github.com/{meta['repo']}/blob/{commit}/"
    return file == base + meta["path"] or bool(meta.get("readmeBlob") and file == base + "README.md")


def _current(row, choice, meta, mapped, blocked):
    req = meta and meta.get("requirements")
    return (row and req and choice["id"] not in blocked and choice["id"] in mapped
            and not row.get("pendingCheck") and not row.get("needsReview")
            and meta["repo"] == row["repo"] and (not row.get("commit") or meta["commit"] == row["commit"])
            and row["network"] == req["network"] and row["apiKey"] == req["apiKey"]
            and isinstance(req.get("agents"), list) and row["agents"] == req["agents"]
            and _verified_source(choice, meta))


def _mismatch(step, row, filters):
    issue = difference(row, filters)
    if issue:
        step[issue["status"]].append({"id": row["id"], "reasons": issue["reasons"]})
    return issue


def _link(relations, before, after):
    a, b = before["options"][0]["choice"], after["options"][0]["choice"]
    return next((edge for edge in relations if edge["kind"] != "alternative"
                 and edge["task"] == before["task"] and edge["nextTask"] == after["task"]
                 and edge["from"] == a["id"] and edge["to"] == b["id"]
                 and edge["fromSource"] == a["sourceUrl"] and edge["toSource"] == b["sourceUrl"]), None)


def decide(rows, index, data, result, trace):
    """Return reviewed advice only when every step has an eligible, current hit."""
    tasks = {t["id"]: t for t in index["tasks"]}
    guard = _constraints(trace, tasks)
    steps = []
    out = {"steps": steps, "links": [], "complete": False, "guard": guard, "outOfScope": []}
    if (not isinstance(data, dict) or any(type(data.get(k)) is not int or data[k] != 1
                                         for k in ("version", "schema"))
            or data.get("updatedAt") != index["updatedAt"] or data.get("measured") is not False
            or not isinstance(data.get("tasks"), dict) or not isinstance(data.get("skills"), dict)
            or not isinstance(data.get("relations"), list) or result["decision"] not in ("match", "insufficient")):
        return out
    skills = {row["id"]: row for row in rows}
    blocked = set(index["blocked"])
    hits = {hit["id"] for hit in result["hits"]}
    for match in trace["steps"]:
        task = match.get("task")
        info = data["tasks"].get(task)
        step = {"options": [], "wait": [], "excluded": []}
        if not task or not info:
            if trace["total"] == 1 and result["decision"] == "insufficient" and match.get("references"):
                for sid in match["references"]:
                    row = skills.get(sid)
                    if not row or sid in blocked:
                        step["wait"].append({"id": sid, "stale": True})
                    else:
                        _mismatch(step, row, guard["filters"])
                steps.append(step)
            continue
        step.update(task=task, info=info)
        steps.append(step)
        mapped = tasks.get(task, {}).get("skills", [])
        step["wait"].extend({"id": c["id"], "stale": True} for c in info["withheld"])
        for position, choice in enumerate(info["choices"]):
            sid = choice["id"]
            row, meta = skills.get(sid), data["skills"].get(sid)
            if not _current(row, choice, meta, mapped, blocked):
                step["wait"].append({"id": sid, "stale": True})
                continue
            outside = choice.get("outside")
            if outside and any(term in match["part"] for term in outside["terms"]):
                step["excluded"].append({"id": sid, "scope": outside})
                out["outOfScope"].append(sid)
                continue
            if _mismatch(step, row, guard["filters"]):
                continue
            req = meta["requirements"]
            if guard["python"] and "Python" in req["dependencies"]:
                step["excluded"].append({"id": sid, "python": True})
                continue
            if guard["review"] or guard["conflict"]:
                step["wait"].append({"id": sid, "unresolved": True})
                continue
            if sid not in match["eligible"] or sid not in hits:
                continue
            specific = any(signal in match["part"] for signal in choice.get("signals") or [])
            documented = bool(req["agents"]) and req["network"] != "unknown" and req["apiKey"] != "unknown"
            step["options"].append({"choice": choice, "specific": specific,
                                    "general": position == 0 and not specific, "documented": documented})
        step["options"].sort(key=lambda o: (o["specific"], o["general"], o["documented"]), reverse=True)

    if result["decision"] == "match" and steps and len(steps) == trace["total"] and all(s["options"] for s in steps):
        out["complete"] = True
        out["links"] = [_link(data["relations"], a, b) for a, b in zip(steps, steps[1:])]
    else:
        for step in steps:
            step["options"] = []
    return out
