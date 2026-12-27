"""Optional paired evidence on editorial choices, using only synthetic local data."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from test_evidence import bundled, snapshots
from test_mcp_server import COMPARE, DISCOVER, INIT, READY, exchange, invoke, mcp, msg


advise = bundled("advise")


class BenchmarkEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.feed, self.data = snapshots()
        self.feed["index"]["tasks"][1].update(phrases=["verify"], phrasesZh=["验证"])
        self.feed["index"]["tasks"][1]["skills"].append("a")
        self.data["tasks"]["second"]["choices"].append(self.data["tasks"]["first"]["choices"][0])
        self.result = dict(control=90.08, skill=87.92, delta=-2.17, assignments=4, rounds=3,
                           model="DeepSeek Flash", sensitive=True, reviewerSensitive=False)
        self.record = dict(version="3.1", status="scored", match="current", tasks=["first"],
                           source=self.feed["items"][0]["sourceUrl"] + "#L17",
                           url="https://getskillrank.com/benchmarks/#core-a",
                           scope="Example task", scopeZh="示例任务", result=self.result,
                           outside="Other uses", outsideZh="其他用途")
        self.data["benchmarks"] = {"a": self.record}
        for mock in (patch.object(advise.search, "read_json", return_value=self.feed),
                     patch.object(advise.evidence, "_read_decisions", return_value=self.data),
                     patch.object(advise.http.client, "HTTPSConnection", side_effect=AssertionError("network"))):
            mock.start()
            self.addCleanup(mock.stop)

    def test_scores_do_not_change_choice_and_are_scoped_per_fit(self):
        self.record["debug"] = self.result["debug"] = "private"
        output = advise.run(query="demo")
        self.assertNotIn("private", json.dumps(output))
        self.assertIs(output["measured"], False)
        option = output["steps"][0]["first"]
        self.assertEqual((option["id"], option["basis"]), ("a", "editorial"))
        self.assertEqual(option["benchmark"]["result"]["delta"], -2.17)
        self.assertNotIn("benchmark", output["steps"][0]["alternatives"][0])
        self.assertNotIn("result", advise.run(query="a")["matches"][0]["benchmark"])
        fits = advise.run(ids=["a", "b"])["comparison"]["items"][0]["fits"]
        self.assertEqual([f["benchmark"]["taskMatched"] for f in fits], [True, False])
        self.assertEqual(["result" in f["benchmark"] for f in fits], [True, False])
        other = advise.run(query="verify", ids=["c", "a"])
        self.assertNotIn('"result"', json.dumps(other))
        self.assertNotIn("/a/SKILL.md", json.dumps(advise.run(ids=["b", "c"])))

    def test_historical_unverified_and_unscored_have_no_numbers(self):
        record = {k: v for k, v in self.record.items() if k != "result"}
        for match in ("historical", "unverified"):
            source = record["source"].replace("1" * 40, "2" * 40)
            self.data["benchmarks"] = {"a": dict(record, match=match, source=source, tasks=[])}
            info = advise.run(query="demo")["steps"][0]["first"]["benchmark"]
            self.assertEqual(info["match"], match)
            self.assertNotIn("result", info)
        for status in ("Conditional", "NA", "pending"):
            self.data["benchmarks"] = {"a": dict(record, status=status, reason="No trial",
                reasonZh="未测试", url=record["url"].replace("#core-", "#na-"))}
            info = advise.run(query="demo", lang="zh")["steps"][0]["first"]["benchmark"]
            self.assertEqual(info["reason"], "未测试")
            self.assertNotIn("result", info)

    def test_bad_optional_data_cannot_corrupt_the_editorial_answer(self):
        source = self.record["source"]
        invalid = [None, [], {"a": "x"}, {"a": {}}, {"b": self.record}]
        for key, bad in (("version", 3.1), ("match", "other"), ("status", "pass"),
                         ("tasks", ["first", "first"]), ("tasks", ["missing"]), ("tasks", [{}]),
                         ("url", "https://elsewhere.com/#core-a"), ("url", self.record["url"] + "b"),
                         ("scopeZh", "\x00"), ("result", None), ("source", source + "-L21"),
                         ("source", source.replace("#L17", "#L0")),
                         ("source", source.replace("/a/", "/b/")),
                         ("source", source.replace("org/", "elsewhere/")),
                         ("source", source.replace("1" * 40, "3" * 40))):
            invalid.append({"a": dict(self.record, **{key: bad})})
        for key, bad in (("control", True), ("skill", float("nan")), ("delta", float("inf")),
                         ("control", -1), ("skill", 101), ("delta", -2.174), ("delta", 9),
                         ("model", "other"), ("rounds", 4), ("assignments", 4.0),
                         ("sensitive", None), ("reviewerSensitive", 0)):
            invalid.append({"a": dict(self.record, result=dict(self.result, **{key: bad}))})
        invalid.append({"a": dict(self.record, match="historical", tasks=[],
                                  source=source.replace("1" * 40, "2" * 40))})
        invalid.append({"a": dict(self.record, status="NA", url=self.record["url"].replace("core-", "na-"))})
        del self.data["benchmarks"]
        original = advise.run(query="demo")
        for records in invalid:
            with self.subTest(records=records):
                self.data["benchmarks"] = records
                self.assertEqual(advise.run(query="demo"), original)

    def test_withheld_revision_cannot_supply_a_score(self):
        self.feed["items"][0]["pendingCheck"] = True
        self.assertNotIn("benchmark", json.dumps(advise.run(query="demo")))
        self.assertNotIn("benchmark", json.dumps(advise.run(ids=["a", "b"])))

    def test_both_mcp_tools_project_the_same_localized_evidence(self):
        args = {"query": "示例", "lang": "zh"}
        _, discover, compare = exchange(mcp.Session(advise.run, Path(".")), msg("initialize", INIT),
                                        READY, invoke(DISCOVER, args), invoke(COMPARE, dict(args, ids=["a", "b"])))
        choice = discover["result"]["structuredContent"]["steps"][0]["first"]
        fit = compare["result"]["structuredContent"]["comparison"]["items"][0]["fits"][0]
        self.assertEqual(choice["benchmark"], fit["benchmark"])
        info = fit["benchmark"]
        self.assertEqual((info["scope"], info["outside"]), ("示例任务", "其他用途"))
        self.assertEqual(info["result"], self.result)
        self.assertNotIn("scopeZh", info)
