"""Offline tests for the bundled snapshot reader, including the HTTP boundary."""

import importlib.util
import io
import json
import unittest
from email.message import Message
from pathlib import Path
from unittest.mock import MagicMock, patch


def bundled(name):
    path = Path(__file__).resolve().parents[1] / "skills" / "skillrank" / "scripts" / (name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


search = bundled("search")
evidence = bundled("evidence")
STAMP = "2026-01-01T12:00:00Z"
API = "https://getskillrank.com/api/v1/"


def bilingual(*fields):
    return {key + suffix: "Example" for key in fields for suffix in ("", "Zh")}


def snapshots():
    items, pins, choices = [], {}, {}
    for sid in ("a", "b", "c", "catalog-only"):
        path = sid + "/SKILL.md"
        base = "https://github.com/org/tools/blob/" + "1" * 40 + "/"
        src, doc = base + path, base + ("README.md" if sid == "a" else path)
        revision = dict(repo="org/tools", path=path, blob="2" * 40, commit="1" * 40, verifiedAt=STAMP)
        req = dict(agents=["codex"], dependencies=[], network="optional", apiKey="unknown")
        row = dict(id=sid, name=sid, tags=[], categories=["code"], pendingCheck=False,
                   stars=1, forks=1, checkedPushedAt=STAMP, pushedAt=STAMP, sourceUrl=src,
                   evidenceUrl=doc, **revision, **req, **bilingual("summary"))
        if sid == "a":
            row["readmeBlob"] = "3" * 40
        items.append(row)
        if sid == "catalog-only":
            continue
        boundary = dict(kind="editorialLimit", ref="skill:1-1", sourceUrl=src + "#L1-L1",
                        **bilingual("text"))
        agents = dict(scope="installationOrDocumentation", sources=[doc + "#L1-L3"])
        pins[sid] = dict(**revision, readmeBlob=row.get("readmeBlob"), agentEvidence=agents,
                         requirements=dict(req, cost="unknown"), conditions=[], boundary=boundary,
                         dataUrl=API + "skills/" + sid + ".json")
        choices[sid] = dict(id=sid, sourceUrl=doc + "#L2-L17", **bilingual("when", "use"))

    tasks, mappings = {}, []
    for tid, ids in (("first", ["a", "b"]), ("second", ["c"])):
        mappings.append(dict(id=tid, skills=ids, phrases=["demo"], phrasesZh=["示例"],
                             **bilingual("title", "symptom")))
        tasks[tid] = dict(choices=[choices[sid] for sid in ids], withheld=[],
                          dataUrl=API + "tasks/" + tid + ".json",
                          **bilingual("title", "input", "output", "check", "exclude", "clarify"))
    edges = [
        {"task": "first", "nextTask": "first", "from": "a", "to": "b", "kind": "alternative",
         "fromSource": choices["a"]["sourceUrl"], "toSource": choices["b"]["sourceUrl"],
         **bilingual("why")},
        {"task": "first", "nextTask": "second", "from": "b", "to": "c", "kind": "next",
         "fromSource": choices["b"]["sourceUrl"], "toSource": choices["c"]["sourceUrl"],
         **bilingual("why", "handoff")},
    ]
    index = dict(schema=1, updatedAt=STAMP, tasks=mappings, examples={}, blocked=[], concepts={}, rules={})
    return (dict(version=1, updatedAt=STAMP, items=items, index=index),
            dict(version=1, schema=1, updatedAt=STAMP, measured=False,
                 skills=pins, tasks=tasks, relations=edges))


class EvidenceTests(unittest.TestCase):
    def read(self, feed, data):
        # Exercise the real file readers without writing fixtures or allowing network fallback.
        files = {"search.json": feed, "decisions.json": data}

        def open_file(path, mode):
            self.assertEqual(path.parent, Path("site/api/v1"))
            self.assertEqual(mode, "rb")
            return io.BytesIO(json.dumps(files[path.name]).encode())

        with patch.object(Path, "is_dir", return_value=True), patch.object(Path, "is_file", return_value=True), \
                patch.object(Path, "open", open_file), patch.object(
                    evidence.http.client, "HTTPSConnection", side_effect=AssertionError("network")):
            return evidence.load(search, Path("site"))

    def test_valid_and_unmapped_rows_are_unchanged(self):
        feed, data = snapshots()
        self.assertEqual(self.read(feed, data), (feed, data))

    def test_size_limit_applies_to_both_files(self):
        feed, data = snapshots()
        for target in (data, feed):
            target["padding"] = "x" * search.MAX_BYTES
            with self.assertRaises(search.DataError):
                self.read(feed, data)
            del target["padding"]

    def test_snapshot_mismatches(self):
        for key, bad in (("updatedAt", STAMP.replace("12:", "11:")), ("schema", True),
                         ("measured", 0), ("version", True), ("tasks", {}), ("relations", {})):
            with self.subTest(key=key), self.assertRaises(search.DataError):
                feed, data = snapshots()
                self.read(feed, dict(data, **{key: bad}))
        feed, data = snapshots()
        feed["index"]["updatedAt"] = "bad"
        with self.assertRaises(search.DataError):
            self.read(feed, data)

    def test_conflicting_references(self):
        for key in ("items", "choices", "withheld", "skills"):
            feed, data = snapshots()
            task = data["tasks"]["first"]
            if key == "items":
                feed["items"].append(feed["items"][0])
            elif key == "choices":
                task["choices"].append(task["choices"][0])
            elif key == "withheld":
                task["withheld"].append({"id": "a", "reasons": ["pendingCheck"]})
            else:
                feed["index"]["tasks"][0]["skills"].append("missing")
            with self.subTest(key=key), self.assertRaises(search.DataError):
                self.read(feed, data)

    def check_held(self, feed, data):
        checked, valid = self.read(feed, data)
        self.assertIn("a", checked["index"]["blocked"])
        self.assertNotIn("catalog-only", checked["index"]["blocked"])
        self.assertEqual(set(valid["skills"]), {"b", "c"})
        self.assertEqual(valid["relations"], data["relations"][1:])
        first = valid["tasks"]["first"]
        self.assertEqual([x["id"] for x in first["choices"]], ["b"])
        self.assertEqual([x["id"] for x in first["withheld"]], ["a"])

    def test_status_revision_and_requirements(self):
        for key, bad in (("pendingCheck", True), ("pendingCheck", 0), ("needsReview", True),
                         ("checkedPushedAt", "2025-12-01T00:00:00Z"), ("verifiedAt", "bad"),
                         ("commit", "4" * 40), ("blob", "3" * 40), ("readmeBlob", "2" * 40),
                         ("path", "../SKILL.md"), ("evidenceUrl", "https://example.org"),
                         ("url", "https://example.org"), ("historyUrl", "file:///history.json"),
                         ("network", "none"), ("apiKey", "optional"), ("dependencies", ["php"]),
                         ("agents", []), ("agents", None)):
            with self.subTest(key=key, value=bad):
                feed, data = snapshots()
                feed["items"][0][key] = bad
                self.check_held(feed, data)
        feed, data = snapshots()
        feed["index"]["blocked"].append("a")
        self.check_held(feed, data)

    def test_pins_and_notes(self):
        for key in ("pin", "agent", "ref", "topic", "cost", "text"):
            feed, data = snapshots()
            pin = data["skills"]["a"]
            if key == "pin":
                del data["skills"]["a"]
            elif key == "agent":
                pin["agentEvidence"]["sources"] = ["https://example.org/a#L1-L3"]
            elif key == "ref":
                pin["boundary"]["ref"] = "readme:1-1"
            elif key == "topic":
                pin["conditions"] = [dict(pin["boundary"], kind="scopeNote", topic="invalid")]
            elif key == "cost":
                pin["requirements"]["cost"] = "free"
            else:
                pin["boundary"]["textZh"] = "unsafe\x1b[31m"
            with self.subTest(key=key):
                self.check_held(feed, data)

    def test_choices_and_ranges(self):
        for fragment in ("", "#L0-L4", "#L8-L4", "#L1-L17", "#L3-L3?alt", "#L3-L3\n",
                         "#L1", "#L02-L03", "#L999999999-L999999999"):
            feed, data = snapshots()
            choice = data["tasks"]["first"]["choices"][0]
            choice["sourceUrl"] = feed["items"][0]["sourceUrl"] + fragment
            with self.subTest(fragment=fragment):
                self.check_held(feed, data)
        feed, data = snapshots()
        data["tasks"]["first"]["choices"][0]["sourceUrl"] = feed["items"][1]["sourceUrl"] + "#L1-L2"
        self.check_held(feed, data)

    def test_hold_applies_to_one_task(self):
        feed, data = snapshots()
        feed["index"]["tasks"][1]["skills"].append("a")
        data["tasks"]["second"]["withheld"] = [{"id": "a", "reasons": ["decisionReview"]}]
        self.assertEqual(self.read(feed, data), (feed, data))
        # An invalid citation for one use cannot invalidate a separate documented use.
        second = data["tasks"]["second"]
        second["withheld"] = []
        second["choices"].append(dict(data["tasks"]["first"]["choices"][0], sourceUrl="invalid"))
        checked, valid = self.read(feed, data)
        self.assertEqual(checked, feed)
        self.assertEqual(valid["relations"], data["relations"])
        self.assertEqual(valid["tasks"]["first"], data["tasks"]["first"])
        self.assertEqual(valid["tasks"]["second"]["choices"], second["choices"][:1])

    def test_edges_are_directed_and_task_specific(self):
        for key, bad in (("to", "b"), ("to", "missing"), ("kind", "alternative"), ("kind", "other"),
                         ("task", "second"), ("toSource", None), ("fromSource", "other"),
                         ("handoff", None), ("whyZh", ""), ("from", {})):
            feed, data = snapshots()
            data["relations"][1][key] = bad
            with self.subTest(key=key):
                self.assertEqual(self.read(feed, data)[1]["relations"], data["relations"][:1])

    def test_remote_endpoints_are_fixed_and_bounded(self):
        for status, content_type in ((200, "application/json"), (301, "application/json"), (200, "text/html")):
            connections = [MagicMock(), MagicMock()]
            for i, payload in enumerate(snapshots()):
                reply = connections[i].getresponse.return_value.__enter__.return_value
                reply.status = status if i else 200
                reply.headers = Message()
                reply.headers["Content-Type"] = content_type if i else "application/json"
                reply.read.return_value = json.dumps(payload).encode()
            with patch.object(evidence.http.client, "HTTPSConnection", side_effect=connections) as connect:
                if status == 200 and content_type == "application/json":
                    self.assertEqual(evidence.load(search, None), snapshots())
                    for connection in connections:
                        connection.getresponse.return_value.__enter__.return_value.read.assert_called_once_with(
                            5 * 1024 * 1024 + 1)
                else:
                    with self.assertRaises(search.DataError):
                        evidence.load(search, None)
                self.assertEqual(connect.call_count, 2)
                for call in connect.call_args_list:
                    self.assertEqual(call.args, ("getskillrank.com",))
                    self.assertEqual(call.kwargs, {"timeout": 12})
                self.assertEqual([c.request.call_args.args for c in connections],
                                 [("GET", "/api/v1/search.json"), ("GET", "/api/v1/decisions.json")])


if __name__ == "__main__":
    unittest.main()
