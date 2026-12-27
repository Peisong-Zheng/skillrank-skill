"""Local task retrieval using a fixed SkillRank snapshot. Keep in sync with task-search.js."""
import re
import unicodedata

# Strip only explicit constraints. Other words stay in the local query.
OFFLINE = re.compile(r"\b(?:fully\s+offline|offline(?:-only)?|air[- ]?gapped|(?:no|without|disabled?) (?:an? )?(?:internet|network)(?: access| connection)?)\b|(?:全程|完全|必须)?(?:离线|断网|不联网|无需联网|禁止联网|不能联网|没有网络|无网络|不连网|不能访问网络|不需要联网|不可联网|不要联网|不许联网|不用联网|不能上网|不上网|禁用网络|无需网络|不接入网络|不能连网|不允许联网|断开网络|(?:不使用|不要|不用|不能用)网络)")
KEYLESS = re.compile(r"\b(?:no|without)(?: an?)? (?:api[ -]?)?keys?\b|(?:不需要|不要|免|不用|无需|不能使用|不使用|不能用|没有|无)\s*(?:api\s*)?(?:密钥|秘钥|keys?)")
AGENT = re.compile(r"\b(?:for|use|using|with|in)\s+(codex|claude[- ](?:code|desktop)|cursor|gemini[- ]cli|openclaw|opencode|hermes|morphmind|trae|pi)\b|(?:用|在|支持|适配|限定|只限|通过)\s*(codex|claude[- ](?:code|desktop)|cursor|gemini[- ]cli|openclaw|opencode|hermes|morphmind|trae|pi)")
SPLIT = re.compile(r"\s*(?:\band then\b|\bthen\b|\band\b|然后|并且|并(?=做|用|运行|测试|验证|检查|写)|再(?=做|用|运行|测试|验证|检查|写)|[；;])\s*")
VAGUE = {"design", "设计", "做设计", "我想做设计", "测试", "test", "testing", "帮我设计",
         "help me design", "help with tests", "help with testing", "ui", "ux", "帮我做测试",
         "帮我做设计", "帮我测试", "做测试", "write tests", "写测试", "搞设计", "help with design"}
STOP = set("a an and as at by can do for from how i in into is it me my of on or our please that the this to use using want with you".split())


def norm(s):
    return " ".join(unicodedata.normalize("NFKC", s).lower().strip(" \t\n.,!?;。？，！；").split())


def terms(s):
    out = set()
    for token in re.findall(r"[a-z0-9]+|[\u3400-\u9fff]+", norm(s)):
        if not token.isascii():
            out.update(token[i:i+2] for i in range(len(token) - 1))
        elif token not in STOP:
            out.add(token)
    return out


def includes(s, phrase):
    if not phrase.isascii():
        return phrase in s
    i = s.find(phrase)
    while i != -1:
        end = i + len(phrase)
        if not re.search(r"[a-z0-9]", s[max(i-1, 0):i] + s[end:end+1]):
            return True
        i = s.find(phrase, i + 1)
    return False


def signals(query, index):
    # Match short literal terms in the local lexicon, not patterns supplied by a server.
    normalized = re.sub(r"[-_/]", " ", query)
    variants = set()
    for w in re.findall("[a-z]{4,}", query):
        for end in ("s", "es", "ed", "ing"):
            if w.endswith(end) and len(w) - len(end) >= 3:
                variants.add(w[:-len(end)])
    return {name for name, synonyms in index["concepts"].items()
            if any(norm(w) in variants or includes(normalized, norm(w).replace("-", " ")) for w in synonyms)}


def intent_scores(query, index):
    concepts = signals(query, index)
    scores = []
    for task in index["tasks"]:
        phrase = max((len(v) for v in task["phrases"] + task["phrasesZh"] +
                      [task["title"], task["titleZh"]] if includes(query, norm(v))), default=0)
        symptom = any(includes(query, norm(task[k])) for k in ("symptom", "symptomZh"))
        group = max((len(g) for g in index["rules"].get(task["id"], []) if set(g) <= concepts), default=0)
        if phrase or symptom or group:
            scores.append((1000 + phrase if phrase else 950 if symptom else 850 + group,
                           "phrase" if phrase else "symptom" if symptom else "concept", task))
    return sorted(scores, key=lambda x: (-x[0], x[2]["id"]))


def one_intent(q, parts, index):
    # Related fragments can be objects of one verb ("audit spacing and alignment").
    # Keep separate steps if each has its own match, or if a fragment is unsupported.
    if all(intent_scores(p, index) for p in parts):
        return False
    for _, _, task in intent_scores(q, index):
        related = {c for g in index["rules"].get(task["id"], []) for c in g}
        if all(signals(p, index) & related for p in parts):
            return True
    return False


def literal(row, q):
    if q == norm(row["id"]):
        return 2001, "name"
    if q == norm(row["name"]):
        return 2000, "name"
    tags = [norm(w) for w in row["tags"]]
    if q in tags:
        return 710, "tag"
    if q == norm(row["repo"]):
        return 705, "repo"
    fields = norm(" ".join([row["name"], row["id"], row["summary"], row["summaryZh"], *tags]))
    words = [w for w in re.split(r"[\s,、]+", q) if w]
    if words and all(includes(fields, w) if len(words) > 1 else w in fields for w in words):
        return 650, "description"
    related = norm(" ".join([row["repo"], *(row.get("agents") or [])]))
    if words and all(w in fields or w in related for w in words) and any(w in related for w in words):
        return 650, "metadata"
    return 0, ""


def rank(rows, index, query, method, semantic):
    tasks = intent_scores(query, index) if method == "mapped" else []
    ranked = []
    latent = semantic.rank(query) if method == "semantic" else []
    tokens = terms(query)
    for r in rows:
        sid = r["id"]
        score, field = literal(r, query)
        matched = None
        if score < 2000 and method == "semantic":
            score, field = ((800 - latent.index(sid), "semantic") if sid in latent else (0, ""))
        elif score < 2000 and method == "mapped":
            if query in [norm(v) for v in index["examples"].get(sid, {}).values()]:
                ranked.append((1400, sid, "example", None))
                continue
            for priority, why, task in tasks:
                if sid in task["skills"]:
                    matched = task
                    score, field = priority + (12 if score == 710 else 0), why
                    break
            if not matched:
                example = index["examples"].get(sid, {})
                text = norm(" ".join(example.values()))
                if len(query) > 1 and query in text and score < 700:
                    score, field = 700, "example"
                elif not score and len(tokens) >= 2:
                    desc = terms(" ".join([r["name"], *r["tags"], r["summary"], r["summaryZh"]]))
                    hit = len(tokens & desc)
                    union = len(tokens & (desc | terms(text)))
                    if union >= 2 and union / len(tokens) >= 0.5:
                        score, field = 100 + 3 * union + hit, "example" if union > hit else "description"
        if score:
            ranked.append((score, sid, field, matched))
    if tasks and not tasks[0][2]["skills"] and not any(h[0] >= 1400 for h in ranked):
        return None  # A known task has lost all verified mappings.
    return sorted(ranked, key=lambda x: (-x[0], x[1]))


def allowed(row, filters):
    for k, v in filters.items():
        if k == "category":
            if v not in row["categories"]:
                return False
        elif k == "agent":
            if v not in (row["agents"] or ["unknown"]):
                return False
        elif row[k] != v:
            return False
    return True


MESSAGES = {
    "insufficient": ("No current evidence meets all requirements. Check the filters and source.",
                     "现有资料不足以确认全部条件，请核对筛选条件和原文。"),
    "conflict": ("The request conflicts with a filter. Which requirement should apply?",
                 "需求与筛选条件冲突，请确认要保留哪项条件。"),
    "clarify": ("What should the result be? Try a page, an interface review or a browser test.",
                "希望得到什么结果？可以说明要制作网页、评审界面，还是测试浏览器操作。"),
    "no_match": ("No supported match in this directory. Try a specific task or a skill name.",
                 "目录里没有足够相关的记录。请尝试描述具体任务或输入技能名。"),
    "historical": ("Historical entry only. Verify the current file before use.",
                   "仅供查阅历史信息。使用前请重新核对最新文件。"),
    "match": ("Candidates from the directory. Check the evidence before use.",
              "以下是目录候选，使用前请核对依据。"),
    "workflow": ("Candidates by step. Check the hand-off between steps.",
                 "按步骤列出候选，步骤之间的衔接需要另行核对。")
}
REASONS = {
    "name": ("Exact name or ID", "名称或编号完全匹配"),
    "tag": ("Tag", "标签匹配"), "repo": ("Repository", "仓库匹配"),
    "description": ("Directory text", "目录文字匹配"),
    "metadata": ("Repository or agent text", "仓库或代理文字匹配"),
    "example": ("Usage example", "使用示例匹配"),
    "phrase": ("Task", "任务短语"), "symptom": ("Symptom", "问题现象"),
    "concept": ("Related terms", "相关概念"), "semantic": ("Text similarity", "文本相似度")
}


def explain(row, field, task, historical):
    en, zh = REASONS[field]
    hit = {"id": row["id"], "field": field}
    if task:
        hit["task"] = task["id"]
        en += " · " + task["title"]
        zh += " · " + task["titleZh"]
    if historical:
        limit = MESSAGES["historical"]
    elif row["network"] == "unknown":
        limit = ("Network needs unverified.", "联网需求尚未核实。")
    elif row["network"] == "required":
        limit = ("Network access required.", "需要联网。")
    elif row["apiKey"] == "required":
        limit = ("API key required.", "需要 API 密钥。")
    elif row["network"] == "optional":
        limit = ("Some features may need a connection.", "部分功能可能需要联网。")
    elif row["apiKey"] == "unknown":
        limit = ("API key needs unverified.", "密钥要求尚未核实。")
    else:
        limit = ("Task performance untested.", "没有这项任务的实测结果。")
    hit.update(reason=en, reasonZh=zh, limit=limit[0], limitZh=limit[1])
    return hit


def result(decision, hits=None, workflow=False):
    en, zh = MESSAGES["workflow" if workflow else decision]
    return dict(decision=decision, message=en, messageZh=zh, hits=hits or [])


def find(rows, index, query, filters, *, method="mapped", semantic=None):
    q = norm(query)
    if not q or len(q) > 500:
        return result("clarify")
    filters = {k: v for k, v in filters.items() if v and v != "all"}
    by_id = {s["id"]: s for s in rows}
    blocked = set(index["blocked"]) | {s["id"] for s in rows if s.get("needsReview") or s.get("pendingCheck")}
    exact = any(q in (norm(r["name"]), norm(r["id"]), norm(r["repo"])) for r in rows)
    if not exact:
        for regex, key in ((OFFLINE, "network"), (KEYLESS, "apiKey"), (AGENT, "agent")):
            if key == "agent" and re.search(r"\b(?:do not|don't|avoid|not for|without using)\b|不要(?:使用|做|用|推荐)|不能(?:使用|用)|禁止(?:使用|用)|不(?:使用|用|支持)|不想要|别用", q):
                return result("clarify")
            for match in regex.finditer(q):
                value = ((match[1] or match[2]).replace(" ", "-") if key == "agent" else "none")
                if filters.setdefault(key, value) != value:
                    return result("conflict")
            q = norm(regex.sub(" ", q))
        if not q or q in VAGUE:
            return result("clarify")
    # Conjunctions inside a known phrase (e.g. "spacing and alignment") belong together.
    single = exact or any(q == norm(v) for t in index["tasks"]
                          for v in [t["title"], t["titleZh"], t["symptom"], t["symptomZh"],
                                    *t["phrases"], *t["phrasesZh"]])
    single = single or any(q == norm(v) for e in index["examples"].values() for v in e.values())
    parts = [q] if single else [p for p in map(norm, SPLIT.split(q)) if p]
    if not parts or len(parts) > 5:
        return result("clarify")
    if len(parts) > 1 and method == "mapped" and one_intent(q, parts, index):
        parts = [q]
    groups = []
    for part in parts:
        ranking = rank(rows, index, part, method, semantic)
        if ranking is None:
            return result("insufficient")
        if not ranking:
            return result("insufficient" if filters else "no_match")
        top = ranking[0][0]
        # Do not replace an exact or curated match with a weak text overlap.
        floor = top if top >= 1400 else 850 if top >= 850 else 650 if top >= 650 else 0
        choices = [h for h in ranking if h[0] >= floor and h[1] not in blocked
                   and allowed(by_id[h[1]], filters)]
        if top >= 850 and ranking[0][3] and not any(h[3] is ranking[0][3] for h in choices):
            return result("insufficient")
        if not choices:
            if not filters and len(parts) == 1 and top >= 2000:
                return result("historical", [explain(by_id[sid], field, None, True)
                                             for score, sid, field, task in ranking if score == top])
            return result("insufficient")
        groups.append(choices)
    hits = {}
    for i in range(max(map(len, groups))):
        for group in groups:
            if len(group) > i:
                _, sid, field, task = group[i]
                hits.setdefault(sid, explain(by_id[sid], field, task, False))
    return result("match", list(hits.values()), len(parts) > 1)
