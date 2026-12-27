"""Exercise reviewed advice with a tiny, entirely local snapshot."""
import importlib.util
import unittest
from pathlib import Path


def load(name):
    path = Path(__file__).resolve().parents[1] / "skills" / "skillrank" / "scripts" / (name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


engine = load("task_search")
choice = load("choice")


def task(tid, en, zh, skills):
    return dict(id=tid, title=en, titleZh=zh, phrases=[en], phrasesZh=[zh], skills=skills,
                symptom="no " + en, symptomZh="缺少" + zh)


class ChoiceTest(unittest.TestCase):
    def setUp(self):
        tasks = [task("write", "draft a page", "起草网页", ["alpha", "beta"]),
                 task("check", "inspect a page", "检查网页", ["gamma"])]
        self.index = dict(updatedAt="today", tasks=tasks, blocked=[], examples={}, rules={}, concepts={})
        self.rows = []
        self.data = dict(version=1, schema=1, measured=False, updatedAt="today", tasks={}, skills={}, relations=[])
        sources = {}
        for t in tasks:
            choices = []
            self.data["tasks"][t["id"]] = dict(choices=choices, withheld=[])
            for sid in t["skills"]:
                req = dict(agents=["codex"], network="unknown" if sid == "beta" else "none",
                           apiKey="none", dependencies=["Python"] if sid == "gamma" else [])
                meta = dict(repo="sample/" + sid, commit="a" * 40, path="SKILL.md")
                self.rows.append(dict(id=sid, name=sid, summary="", summaryZh="", categories=["web"],
                                      tags=[sid + " tag"], **req, **meta))
                self.data["skills"][sid] = dict(requirements=req, **meta)
                sources[sid] = "https://github.com/{repo}/blob/{commit}/{path}#L1-L16".format(**meta)
                choices.append(dict(id=sid, sourceUrl=sources[sid],
                                    signals=["mobile", "手机"] if sid == "beta" else []))
        self.data["relations"].append({"kind": "next", "task": "write", "nextTask": "check",
                                       "from": "alpha", "to": "gamma", "fromSource": sources["alpha"],
                                       "toSource": sources["gamma"]})

    def plan(self, query, **filters):
        self.trace = choice.trace(engine, self.rows, self.index, query, filters)
        self.result = engine.find(self.rows, self.index, query, filters)
        return choice.decide(self.rows, self.index, self.data, self.result, self.trace)

    def test_preference_and_hard_constraints(self):
        for q in ("draft a page for mobile", "起草网页，适配手机"):
            opts = self.plan(q)["steps"][0]["options"]
            self.assertEqual([o["choice"]["id"] for o in opts], ["beta", "alpha"])
            step = self.plan(q + " offline with Codex")["steps"][0]
            self.assertEqual(self.trace["filters"], {"network": "none", "agent": "codex"})
            self.assertEqual(self.trace["steps"][0]["eligible"], ["alpha"])
            self.assertEqual(step["wait"][0]["reasons"][0]["actual"], "unknown")
            self.assertEqual(step["options"][0]["choice"]["id"], "alpha")
        self.assertFalse(self.plan("draft a page", network="unknown")["complete"])
        self.assertFalse(self.plan("draft a page offline", network="required")["complete"])
        self.assertEqual(self.trace, {"steps": [], "filters": {}, "total": 0})

    def test_missing_evidence_and_raw_hits(self):
        row = dict(agents=[], categories=["web"], network="unknown", apiKey="required")
        diff = choice.difference(row, dict(network="none", apiKey="none", agent="codex", category="web"))
        self.assertEqual(diff["status"], "excluded")
        self.assertEqual([r["key"] for r in diff["reasons"]], ["apiKey", "network", "agent"])
        self.assertIsNone(choice.difference(row, dict(category="web", agent="all")))
        self.assertFalse(self.plan("beta")["complete"])
        step = self.plan("beta tag", network="none")["steps"][0]
        self.assertEqual(self.trace["steps"], [{"part": "beta tag", "eligible": [], "references": ["beta"]}])
        self.assertEqual(step["wait"][0]["id"], "beta")
        self.assertNotIn("task", step)

    def test_workflow_positions_and_ordered_links(self):
        for q in ("draft a page then inspect a page", "起草网页然后检查网页"):
            self.assertEqual(self.plan(q)["links"], self.data["relations"])
        self.assertEqual(self.plan("检查网页然后起草网页")["links"], [None])
        self.data["relations"][0]["fromSource"] += "0"
        self.assertEqual(self.plan("起草网页然后检查网页")["links"], [None])
        out = self.plan("起草网页然后beta然后检查网页")
        self.assertEqual(self.trace["total"], 3)
        self.assertNotIn("task", self.trace["steps"][1])
        self.assertFalse(out["complete"])
        self.assertEqual([s["options"] for s in out["steps"]], [[], []])
        self.plan("起草网页然后zzzz然后检查网页")
        self.assertEqual(self.trace["total"], 3)
        self.assertEqual(self.trace["steps"][-1], {"part": "zzzz", "eligible": []})

    def test_guard_and_scope(self):
        for q in ("inspect a page without Python", "检查网页但只能用 JavaScript"):
            step = self.plan(q)["steps"][0]
            self.assertEqual(step["excluded"], [{"id": "gamma", "python": True}])
        self.assertTrue(self.plan("no inspect a page")["complete"])  # Reviewed symptom.
        self.assertFalse(self.plan("检查网页，不能生成图片")["complete"])
        self.assertTrue(self.plan("inspect a page only Cursor", agent="codex")["guard"]["conflict"])
        self.data["tasks"]["check"]["choices"][0]["outside"] = {"terms": ["print"]}
        self.assertEqual(self.plan("inspect a page for print")["outOfScope"], ["gamma"])

    def test_stale_sources_and_snapshots(self):
        q = "draft a page then inspect a page"
        check = self.data["tasks"]["check"]["choices"][0]
        check["sourceUrl"] = check["sourceUrl"].replace("L16", "L17")
        out = self.plan(q)
        self.assertEqual(out["steps"][1]["wait"], [{"id": "gamma", "stale": True}])
        self.assertFalse(out["steps"][0]["options"])
        self.index["tasks"][1]["skills"] = []
        self.plan("检查网页")
        self.assertEqual(self.trace["steps"][0], {"part": "检查网页", "eligible": [], "task": "check"})
        self.data["updatedAt"] = "yesterday"
        self.assertEqual(self.plan("起草网页")["steps"], [])


if __name__ == "__main__":
    unittest.main()
