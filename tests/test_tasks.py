"""Synthetic search snapshots only. Network requests are blocked or mocked."""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from email.message import Message
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "skillrank" / "scripts"))
import search


NOW = "2026-05-08T12:00:00Z"
COMMIT = "a" * 40


def snapshot():
    items = []
    for sid, stars in (("paint-blue", 500), ("paint-red", 10)):
        link = f"https://github.com/example/{sid}/blob/{COMMIT}/SKILL.md"
        items.append({"id": sid, "repo": "example/" + sid, "name": sid.title(),
                      "summary": "Paint", "summaryZh": "绘画", "tags": ["paint"],
                      "categories": ["design"], "agents": ["codex"], "stars": stars, "forks": 1,
                      "apiKey": "none", "network": "optional", "sourceUrl": link,
                      "path": "SKILL.md", "commit": COMMIT, "evidenceUrl": link + "#L5",
                      "pushedAt": NOW, "checkedPushedAt": NOW, "verifiedAt": NOW, "needsReview": False,
                      "pendingCheck": False, "command": "untrusted"})
    index = {"schema": 1, "updatedAt": NOW, "tasks": [], "concepts": {}, "rules": {},
             "examples": {}, "blocked": []}
    return {"version": 1, "updatedAt": NOW, "items": items, "index": index}


def paint_task():
    return {"id": "coat", "title": "Apply a base coat", "titleZh": "绘制底色",
            "phrases": ["tint the base"], "phrasesZh": ["铺底色"],
            "symptom": "base too pale", "symptomZh": "底色太浅", "skills": ["paint-red"]}


def response(*ids, decision="match"):
    return {"decision": decision, "message": "Example", "messageZh": "示例",
            "hits": [{"id": sid, "field": "name", "reason": "Paint", "reasonZh": "绘画",
                      "limit": "One color", "limitZh": "单色", "task": "paint", "other": 1}
                     for sid in ids]}


class TaskTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.file = self.folder / "api/v1/search.json"
        self.file.parent.mkdir(parents=True)
        self.data = snapshot()
        network = patch.object(search.http.client, "HTTPSConnection",
                               side_effect=AssertionError("Unexpected network access"))
        network.start()
        self.addCleanup(network.stop)

    def query(self, *argv, text="绘画"):
        self.file.write_text(json.dumps(self.data), encoding="utf-8")
        return search.lookup(search.parse(["--fixture", str(self.folder), "--task", text, *argv]))

    def test_bundled_matcher_uses_task_language_and_preserves_evidence(self):
        self.data["index"].update(tasks=[paint_task()], examples={"paint-blue": {"when": "wash"}},
                                  concepts={"layer": ["layers"], "red": ["crimson"]},
                                  rules={"coat": [["layer", "red"]]})
        for text, field in (("底色太浅", "symptom"), ("tint the base", "phrase"),
                            ("layers crimson", "concept")):
            with self.subTest(text=text):
                report = self.query(text=text)
                item, = report["items"]
                self.assertEqual((item["id"], item["match"]["task"]), ("paint-red", "coat"))
                self.assertEqual(item["match"]["field"], field)
                self.assertIn("绘制底色", item["match"]["reasonZh"])
                self.assertEqual(item["sourceUrl"], self.data["items"][1]["sourceUrl"])
        self.assertEqual(self.query(text="wash")["items"][0]["match"]["field"], "example")

    def test_empty_mapping_withholds_only_that_task(self):
        self.data["index"]["tasks"] = [dict(paint_task(), skills=[])]
        self.assertEqual(self.query(text="底色太浅")["decision"], "insufficient")
        self.assertEqual(self.query(text="paint-blue")["decision"], "match")

    def test_hard_filters_do_not_accept_unverified_skills(self):
        self.data["items"][0]["network"] = "none"
        self.data["items"][1]["network"] = "unknown"
        self.assertEqual([r["id"] for r in self.query("--network", "none")["items"]], ["paint-blue"])
        self.assertEqual(self.query("--network", "required", text="paint offline")["decision"], "conflict")
        self.data["items"][1]["pendingCheck"] = True
        self.assertEqual(self.query(text="paint-red")["decision"], "historical")
        filtered = self.query("--agent", "codex", text="paint-red")
        self.assertEqual((filtered["decision"], filtered["items"]), ("insufficient", []))

    def test_missing_or_inconsistent_source_only_withholds_the_affected_skill(self):
        link = self.data["items"][0]["sourceUrl"]
        for change in ({"sourceUrl": ""}, {"sourceUrl": link.replace("paint-blue", "other")},
                       {"commit": ""}, {"commit": "b" * 40}, {"path": "other/SKILL.md"},
                       {"path": "../SKILL.md", "sourceUrl": link.replace("SKILL.md", "../SKILL.md")},
                       {"commit": "main", "sourceUrl": link.replace(COMMIT, "main")},
                       {"checkedPushedAt": None}, {"pushedAt": "bad"}, {"verifiedAt": []},
                       {"verifiedAt": "2026-05-08T11:59:59Z"},
                       {"pushedAt": "2026-05-08T12:00:00.001Z"}):
            with self.subTest(change=change):
                self.data = snapshot()
                self.data["items"][0].update(change)
                report = self.query()
                self.assertEqual([item["id"] for item in report["items"]], ["paint-red"])
                historical = self.query(text="paint-blue")
                self.assertEqual(historical["decision"], "historical")
                self.assertIs(historical["items"][0]["pendingCheck"], True)

    def test_encoded_path_and_distinct_timestamps_preserve_valid_sources_and_flags(self):
        row = self.data["items"][0]
        row.update(path="skills/蓝 #1/SKILL.md", pushedAt="2026-05-07T00:00:00Z",
                   checkedPushedAt="2026-05-08T11:00:00Z",
                   sourceUrl=f"https://github.com/example/paint-blue/blob/{COMMIT}/skills/%E8%93%9D%20%231/SKILL.md")
        self.assertEqual(self.query(text="paint-blue")["decision"], "match")
        for flag in ("pendingCheck", "needsReview"):
            with self.subTest(flag=flag):
                row[flag] = True
                self.assertEqual(self.query(text="paint-blue")["decision"], "historical")
                row[flag] = False

    def test_order_limit_filters_projection_and_bilingual_reasons(self):
        self.data["items"][0].update(pendingCheck=True, sourceUrl="file:///private")
        with patch.object(search, "load_task_search") as load:
            find = load.return_value.find
            find.return_value = response("paint-red", "paint-blue")
            report = self.query("--agent", "Codex", "--api-key", "none", "--category", "design",
                                "--network", "optional", "--limit", "1")
            find.assert_called_once()
            rows, index, text, filters = find.call_args.args
        self.assertEqual((index, text), (self.data["index"], "绘画"))
        self.assertEqual(filters, {"agent": "codex", "apiKey": "none", "network": "optional",
                                   "category": "design"})
        self.assertEqual([r["pendingCheck"] for r in rows], [True, False])
        self.assertIsNone(rows[0]["sourceUrl"])
        self.assertNotIn("command", rows[0])
        self.assertEqual(report["sources"], ["fixture:/api/v1/search.json"])
        self.assertEqual((report["scope"], report["updatedAt"]), ("skills", NOW))
        self.assertEqual((report["decision"], report["tracked"], report["status"]), ("match", 2, "ok"))
        item, = report["items"]
        self.assertEqual(item["id"], "paint-red")
        self.assertEqual(item["evidenceUrl"], self.data["items"][1]["evidenceUrl"])
        self.assertEqual(item["match"], {"field": "name", "task": "paint",
                         "reason": "Paint", "reasonZh": "绘画", "limit": "One color", "limitZh": "单色"})

    def test_one_fixed_request_with_no_user_input(self):
        with patch.object(search.http.client, "HTTPSConnection") as client, \
                patch.object(search, "load_task_search") as load:
            conn = client.return_value
            reply = conn.getresponse.return_value.__enter__.return_value
            reply.status = 200
            reply.headers = Message()
            reply.headers["Content-Type"] = "application/json"
            reply.read.return_value = json.dumps(self.data).encode()
            load.return_value.find.return_value = response(decision="no_match")
            report = search.lookup(search.parse(["--task", "private/phrase?x=1", "--agent", "private"]))
            client.assert_called_once_with("getskillrank.com", timeout=12)
            conn.request.assert_called_once_with("GET", "/api/v1/search.json",
                headers={"Accept": "application/json", "User-Agent": "SkillRank-Skill/1"})
            reply.read.assert_called_once_with(search.MAX_BYTES + 1)
            self.assertEqual(report["sources"], ["https://getskillrank.com/api/v1/search.json"])

    def test_preserve_decisions_and_omit_inactive_filters(self):
        with patch.object(search, "load_task_search") as load:
            find = load.return_value.find
            for decision in ("clarify", "conflict", "no_match", "insufficient"):
                find.return_value = response(decision=decision)
                report = self.query("--category", "all")
                self.assertEqual(find.call_args.args[-1], {})
                self.assertEqual((report["decision"], report["message"], report["messageZh"]),
                                 (decision, "Example", "示例"))
                self.assertEqual((report["status"], report["tracked"], report["items"]),
                                 ("no_matches", 0, []))
            find.return_value = response("paint-blue", decision="historical")
            del find.return_value["hits"][0]["task"]
            report = self.query("--no-api-key")
            self.assertEqual(find.call_args.args[-1], {"apiKey": "none"})
            self.assertEqual(report["decision"], "historical")
            self.assertNotIn("task", report["items"][0]["match"])

    def test_reject_missing_or_mixed_search_data_before_matching(self):
        index = self.data["index"]
        for changes in ({"index": None}, {"version": 2}, {"items": []},
                        {"index": dict(index, schema=True)}, {"index": dict(index, schema=2)},
                        {"index": dict(index, updatedAt="2026-05-07T12:00:00Z")},
                        {"index": dict(index, blocked=[False])},
                        *({"index": dict(index, **{key: None})} for key in index)):
            self.data = dict(snapshot(), **changes)
            with self.subTest(changes=changes), self.assertRaises(search.DataError):
                self.query()
        for pending in (None, 0, 1, "false"):
            self.data = snapshot()
            self.data["items"][-1]["pendingCheck"] = pending
            with self.subTest(pending=pending), self.assertRaises(search.DataError):
                self.query()
        del self.data["items"][-1]["pendingCheck"]
        with self.assertRaises(search.DataError):
            self.query()
        del self.data["index"]
        with self.assertRaises(search.DataError):
            self.query()

    def test_inconsistent_index_fails_even_if_query_would_skip_it(self):
        task = paint_task()
        for change in ({"blocked": ["absent"]}, {"examples": {"absent": {"title": "wash"}}},
                       {"examples": {"paint-blue": {"title": False}}}, {"concepts": {"a": "bad"}},
                       {"tasks": [dict(task, skills=["absent"])]}, {"tasks": [task, task]},
                       {"tasks": [dict(task, phrases=[None])]}, {"rules": {"absent": []}},
                       {"rules": {"coat": [["absent"]]}}, {"rules": {"coat": [[]]}}):
            self.data = snapshot()
            self.data["index"]["tasks"] = [task]
            self.data["index"].update(change)
            with self.subTest(change=change), self.assertRaises(search.DataError):
                self.query(text="design")

    def test_bad_identifiers_or_unusable_index_are_errors_even_beyond_limit(self):
        with patch.object(search, "load_task_search") as load:
            find = load.return_value.find
            for sid in ("absent", "paint-red"):
                find.return_value = response("paint-red", sid)
                with self.assertRaises(search.DataError):
                    self.query("--limit", "1")
            for error in (KeyError("private"), ValueError("private")):
                find.side_effect = error
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    self.assertEqual(search.main(["--task", "private", "--fixture", str(self.file)]), 1)
                self.assertEqual(out.getvalue(), "")
                self.assertIn("error", json.loads(err.getvalue()))
                self.assertNotIn("private", err.getvalue())

    def test_invalid_combinations(self):
        for flags in (["term"], ["--repos"], ["--guide", "a"], ["--guides"], ["--ids", "a"],
                      ["--history", "example/repo"], ["--window", "7d"], ["--points"],
                      ["--growth", "7d"], ["--sort", "relevance"], ["--sort", "stars"],
                      ["--sort", "growth-30d"], ["--agent", ""], ["--agent", "all"], ["--limit", "51"]):
            with self.subTest(flags=flags), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                search.parse(["--task", "paint", *flags])
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            search.parse(["--task", "  "])

    def test_keyword_mode_does_not_need_matcher_or_index(self):
        del self.data["index"]
        for row in self.data["items"]:
            del row["pendingCheck"]
            del row["checkedPushedAt"]
            del row["commit"]
        self.file.write_text(json.dumps(self.data), encoding="utf-8")
        with patch.object(search, "load_task_search") as load:
            report = search.lookup(search.parse(["paint", "--fixture", str(self.file)]))
            load.assert_not_called()
            self.assertEqual(report["tracked"], 2)

    def test_isolated_python_loads_bundled_matcher_with_a_single_file(self):
        self.file.write_text(json.dumps(self.data), encoding="utf-8")
        proc = subprocess.run([sys.executable, "-I", "-B", search.__file__, "--task", "paint-red",
                               "--fixture", str(self.file)], capture_output=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["decision"], "match")
        self.assertEqual(report["items"][0]["id"], "paint-red")


if __name__ == "__main__":
    unittest.main()
