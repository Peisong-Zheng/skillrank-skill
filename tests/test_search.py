"""Synthetic examples only. All live requests are blocked or mocked."""

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta
from email.message import Message
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "skillrank" / "scripts"))
import search


NOW = "2026-05-08T12:00:00Z"
WEEK = "2026-05-01T12:00:00Z"


def skill(slug, stars, delta, **fields):
    repo = "example/" + slug
    commit = "a" * 40
    link = f"https://github.com/{repo}/blob/{commit}/SKILL.md"
    return dict({
        "id": slug, "repo": repo, "name": slug.title(), "categories": ["design"],
        "tags": [], "agents": ["codex"], "dependencies": ["python"],
        "apiKey": "none", "network": "optional", "license": "MIT",
        "verifiedAt": WEEK, "path": "SKILL.md", "commit": commit,
        "sourceUrl": link, "evidenceUrl": link + "#L10",
        "url": f"https://getskillrank.com/skill/{slug}/",
        "summary": "Test entry", "summaryZh": "示例", "stars": stars, "forks": 4,
        "pushedAt": WEEK, "starGrowth": {"7d": delta, "30d": None, "90d": None},
    }, **fields)


def snapshot():
    return {"version": 1, "updatedAt": NOW,
            "growthBaselines": {"7d": WEEK, "30d": None, "90d": None},
            "items": [
                skill("paper-notes", 92, 5, categories=["reading"], tags=["arXiv", "Obsidian"]),
                skill("paper-search", 300, 2, categories=["reading"], tags=["arXiv"]),
                skill("deck-builder", 30, 9, tags=["PowerPoint"], network="none"),
                skill("images", 200, 0, apiKey="required", agents=["cursor"]),
                skill("colors", 42, -1, apiKey="optional"),
                skill("icons", 80, None, apiKey=None, agents=None, license=None),
            ]}


def history_snapshot():
    begin = datetime.strptime(WEEK, "%Y-%m-%dT%H:%M:%SZ")
    points = [{"at": "2026-02-07T12:00:00Z", "stars": 10},
              {"at": "2026-04-08T12:00:00Z", "stars": 200}]
    for index in range(29):
        at = begin + timedelta(hours=6 * index)
        points.append({"at": at.isoformat() + "Z", "stars": 100 + index})
    return {
        "version": 1, "repo": "Example/Paper.Notes_v1", "repoId": 123, "updatedAt": NOW,
        "scheduledIntervalHours": 6, "firstSeenAt": points[0]["at"], "points": points,
        "windows": {
            "7d": {"status": "ok", "baselineAt": WEEK, "netStars": 28},
            "30d": {"status": "ok", "baselineAt": points[1]["at"], "netStars": -72},
            "90d": {"status": "ok", "baselineAt": points[0]["at"], "netStars": 118},
        },
    }


class SearchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.fixture = Path(temp.name) / "fixture.json"
        self.data = snapshot()
        network = patch.object(search.http.client, "HTTPSConnection",
                               side_effect=AssertionError("Unexpected network access"))
        network.start()
        self.addCleanup(network.stop)

    def query(self, *argv):
        self.fixture.write_text(json.dumps(self.data), encoding="utf-8")
        return search.lookup(search.parse(["--fixture", str(self.fixture), *argv]))

    def test_history_default_summary_and_local_site_directory(self):
        path = self.fixture.parent / "api/v1/history/example/paper.notes_v1.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(history_snapshot()), encoding="utf-8")
        args = search.parse(["--history", "EXAMPLE/Paper.Notes_v1", "--fixture", str(self.fixture.parent)])
        report = search.lookup(args)
        self.assertEqual((report["window"], report["repo"], report["repoId"]),
                         ("7d", "Example/Paper.Notes_v1", 123))
        self.assertEqual((report["sampleCount"], report["missingCount"]), (29, 0))
        self.assertEqual((report["netStars"], report["observedDelta"]), (28, 28))
        self.assertEqual((report["observedFrom"], report["observedTo"]), (WEEK, NOW))
        self.assertEqual((report["longGapCount"], report["maxGapHours"]), (0, 6))
        self.assertEqual(report["sources"], ["fixture:/api/v1/history/example/paper.notes_v1.json"])
        self.assertNotIn("points", report)

    def test_history_points_preserve_losses_zero_and_null_without_interpolation(self):
        self.data = history_snapshot()
        self.data["points"][3]["stars"] = 0
        self.data["points"][4]["stars"] = None
        del self.data["points"][6]
        for window, start, net, gaps in (("7d", 2, 28, 1), ("30d", 1, -72, 2), ("90d", 0, 118, 3)):
            report = self.query("--history", self.data["repo"], "--window", window, "--points")
            self.assertEqual(report["points"], self.data["points"][start:])
            self.assertEqual((report["netStars"], report["longGapCount"]), (net, gaps))
            self.assertEqual(report["missingCount"], 1)
            if window == "7d":
                self.assertEqual((report["sampleCount"], report["maxGapHours"]), (27, 12))

    def test_partial_history_never_supplies_a_full_window_delta(self):
        self.data = history_snapshot()
        self.data["repoId"] = None
        self.data["windows"]["7d"].update(status="missing_baseline", baselineAt=None, netStars=None)
        del self.data["points"][2]
        report = self.query("--history", self.data["repo"])
        self.assertEqual(report["status"], "missing_baseline")
        self.assertIsNone(report["netStars"])
        self.assertEqual((report["observedFrom"], report["observedDelta"]), ("2026-05-01T18:00:00Z", 27))
        self.data["points"] = self.data["points"][-1:]
        report = self.query("--history", self.data["repo"])
        self.assertEqual(report["sampleCount"], 1)
        self.assertIsNone(report["observedDelta"])
        self.assertIsNone(report["maxGapHours"])

    def test_missing_observation_includes_new_repository_and_absent_endpoint(self):
        self.data = history_snapshot()
        self.data["windows"]["7d"].update(status="missing_observation", netStars=None)
        self.data["points"][2]["stars"] = None
        report = self.query("--history", self.data["repo"])
        self.assertEqual((report["status"], report["missingCount"]), ("missing_observation", 1))
        self.assertEqual((report["netStars"], report["observedDelta"]), (None, 27))
        self.data["points"] = self.data["points"][3:]
        self.data["firstSeenAt"] = self.data["points"][0]["at"]
        report = self.query("--history", self.data["repo"])
        self.assertEqual((report["netStars"], report["missingCount"]), (None, 0))

    def test_history_baseline_tolerance_and_gap_threshold(self):
        self.data = history_snapshot()
        self.data["points"][2]["at"] = self.data["windows"]["7d"]["baselineAt"] = "2026-05-01T04:00:00Z"
        self.data["points"][3]["at"] = WEEK
        report = self.query("--history", self.data["repo"])
        self.assertEqual((report["netStars"], report["maxGapHours"], report["longGapCount"]), (28, 12, 1))
        self.data["windows"]["7d"]["baselineAt"] = "2026-05-01T03:59:59Z"
        with self.assertRaises(search.DataError):
            self.query("--history", self.data["repo"])

    def test_history_rejects_invalid_metadata_or_inconsistent_samples(self):
        for change in ({"version": 2}, {"version": True}, {"repo": "different/repo"},
                       {"repoId": False}, {"updatedAt": "2026-05-09T00:00:00Z"}):
            self.data = dict(history_snapshot(), **change)
            with self.subTest(change=change), self.assertRaises(search.DataError):
                self.query("--history", "example/paper.notes_v1")
        for change in ({"stars": -1}, {"stars": True}, {"stars": 999}, {"at": WEEK}, {"at": "bad"}):
            self.data = history_snapshot()
            self.data["points"][-1].update(change)
            with self.subTest(change=change), self.assertRaises(search.DataError):
                self.query("--history", self.data["repo"])
        self.data = history_snapshot()
        self.data["windows"]["7d"].update(status="missing_baseline", baselineAt=None)
        with self.assertRaises(search.DataError):
            self.query("--history", self.data["repo"])

    def test_history_rejects_conflicting_flags_and_malformed_slugs(self):
        invalid = [["--history", value] for value in
                   ("org/.", "org/..", "../bad", "org/abc?x", "org/abc#x", "org/a/b",
                    "https://example.com/x", "org/%2e", "a/b\n", "org/a\\b", "repo")]
        invalid.extend([["--window", "7d"], ["--points"]])
        for opt in (["query"], ["--repos"], ["--agent", "codex"], ["--category", "all"],
                    ["--no-api-key"], ["--network", "none"], ["--compare", "abc"],
                    ["--sort", "stars"], ["--growth", "7d"], ["--limit", "5"], ["--window", "6d"]):
            invalid.append(["--history", "example/repo", *opt])
        for argv in invalid:
            with self.subTest(argv=argv), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                search.parse(argv)
        for path in ("/api/v1/history/a/../b.json", "/api/v1/history/a/b.json?x=.json",
                     "/api/v1/history/Example/Repo.json", "/api/v1/history/a/b.json#x"):
            with self.assertRaises(search.DataError):
                search.read_json(path, None)

    def test_history_only_requests_lowercase_snapshot_from_fixed_origin(self):
        with patch.object(search.http.client, "HTTPSConnection") as client:
            conn = client.return_value
            response = conn.getresponse.return_value.__enter__.return_value
            response.status = 200
            response.headers = Message()
            response.headers["Content-Type"] = "application/json"
            response.read.return_value = json.dumps(history_snapshot()).encode()
            result = search.lookup(search.parse(["--history", "Example/Paper.Notes_v1", "--points"]))
            client.assert_called_once_with("getskillrank.com", timeout=12)
            path = "/api/v1/history/example/paper.notes_v1.json"
            self.assertEqual(conn.request.call_args.args, ("GET", path))
            self.assertEqual(result["sources"], ["https://getskillrank.com" + path])
            self.assertEqual(conn.request.call_count, 1)

    def test_compound_task_is_conjunctive_and_evidence_is_preserved(self):
        report = self.query("arXiv + Obsidian", "--agent", "Codex")
        self.assertEqual(report["tracked"], 1)
        item = report["items"][0]
        self.assertEqual(item["id"], "paper-notes")
        self.assertEqual(item["url"], "https://getskillrank.com/skill/paper-notes/")
        self.assertEqual(item["historyUrl"],
                         "https://getskillrank.com/api/v1/history/" + item["repo"].lower() + ".json")
        self.assertIn(item["commit"], item["sourceUrl"])
        self.assertEqual(item["verifiedAt"], WEEK)
        self.assertTrue(item["evidenceUrl"].endswith("#L10"))
        self.assertEqual(self.query("arxiv obsidian", "--agent", "cursor")["status"], "no_matches")

    def test_collection_name_does_not_imply_skill_capability(self):
        self.data["items"].append(skill("glossary", 92, 5, tags=["Obsidian"], repo="example/arxiv"))
        self.assertEqual(self.query("arxiv obsidian")["tracked"], 1)

    def test_agent_name_is_not_a_task_keyword(self):
        self.data["items"].append(skill("slides", 999, 1, agents=["claude-code"]))
        self.data["items"].append(skill("refactor", 10, 2, categories=["code"]))
        for query in ("programming", "编程"):
            self.assertEqual([item["id"] for item in self.query(query)["items"]], ["refactor"])
            self.assertEqual(self.query(query, "--agent", "claude-code")["tracked"], 0)
        self.assertEqual(self.query("--agent", "claude-code")["items"][0]["id"], "slides")

    def test_dashboard_singular_plural_and_chinese(self):
        self.data["items"].append(skill("admin", 42, 1, summary="Design dashboards"))
        for query in ("dashboard", "dashboards", "仪表盘"):
            self.assertEqual(self.query(query, "--agent", "codex")["items"][0]["id"], "admin")

    def test_missing_fixture_identifies_the_feed_without_the_local_path(self):
        with self.assertRaisesRegex(search.DataError, "^Missing local snapshot: api/v1/guides.json$"):
            search.lookup(search.parse(["--guides", "--fixture", str(self.fixture.parent)]))

    def test_comparison_url_only_contains_two_or_three_known_skill_ids(self):
        result = self.query("--compare", "icons", "not-a-match", "images", "icons")
        self.assertEqual(result["comparisonUrl"], "https://getskillrank.com/skills/#compare=icons,images")
        self.assertIsNone(self.query("--compare", "icons", "other")["comparisonUrl"])
        self.assertIsNone(self.query("--compare", "icons", "colors", "images", "paper-notes")["comparisonUrl"])
        repos = self.query("--repos", "--compare", "example/icons", "example/colors")
        self.assertEqual(repos["status"], "ok")
        self.assertNotIn("comparisonUrl", repos)

    def test_conflicting_filters_fail_clearly(self):
        for argv in (["--compare", "icons", "--limit", "1"], ["--repos", "--compare", "icons"],
                     ["--guide", "web-design", "--growth", "7d"], ["--guides", "--agent", "codex"],
                     ["--guide", "web-design", "--compare", "icons"], ["--guides", "--points"],
                     ["--guides", "--history", "example/icons"], ["--guide", ""]):
            with self.subTest(argv=argv), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                search.parse(argv)

    def test_baseline_cannot_be_more_than_eight_hours_early(self):
        self.data["growthBaselines"]["7d"] = "2026-05-01T04:00:00Z"
        self.assertEqual(self.query("--growth", "7d")["status"], "ok")
        self.data["growthBaselines"]["7d"] = "2026-05-01T03:59:59Z"
        with self.assertRaises(search.DataError):
            self.query("--growth", "7d")

    def guides(self):
        directory = self.fixture.parent / "api/v1"
        (directory / "guides").mkdir(parents=True)
        index = {"version": 1, "updatedAt": NOW, "items": [
            {"slug": "slides", "title": "Slides", "titleZh": "幻灯片",
             "intro": "Pick a tool", "introZh": "选择工具", "dataUrl": "https://invalid.example/"}]}
        data = {"version": 1, "updatedAt": NOW, "slug": "slides",
                "verify": "Open it", "verifyZh": "打开文件", "items": [
                    {"repo": "example/" + sid, "skills": [
                        {"id": sid, "use": "Create", "useZh": "制作"}]}
                    for sid in ("images", "deck-builder")],
                "picks": [{"id": "deck-builder", "when": "Make slides", "whenZh": "做幻灯片"}]}
        for name, obj in (("guides", index), ("guides/slides", data), ("skills", self.data)):
            (directory / (name + ".json")).write_text(json.dumps(obj), encoding="utf-8")
        return index, data

    def test_guide_includes_evidence_and_applies_constraints_before_limit(self):
        self.guides()
        def query(*argv):
            return search.lookup(search.parse(["--fixture", str(self.fixture.parent), *argv]))
        self.assertEqual(query("--guides")["items"][0]["url"], "https://getskillrank.com/skills/guides/slides/")
        result = query("--guide", "slides")
        self.assertEqual(result["guide"]["verify"], "Open it")
        self.assertEqual([s["id"] for s in result["items"]], ["deck-builder", "images"])
        self.assertEqual(result["items"][0]["whenZh"], "做幻灯片")
        self.assertEqual(query("--guide", "slides", "make")["tracked"], 1)
        self.assertIn("SKILL.md", result["items"][0]["sourceUrl"])
        self.assertTrue(all(s.startswith("fixture:") for s in result["sources"]))
        self.assertEqual(query("--guide", "slides", "--sort", "stars")["items"][0]["id"], "images")
        self.assertEqual(query("--guide", "slides", "--agent", "cursor", "--limit", "1")["items"][0]["id"], "images")
        self.assertEqual(query("--guide", "slides", "--agent", "cursor", "--no-api-key")["status"], "no_matches")

    def test_no_custom_guide_path_or_query_is_transmitted(self):
        index, detail = self.guides()
        with patch.object(search, "read_json", return_value=index) as read, self.assertRaises(search.DataError):
            search.lookup(search.parse(["--guide", "../unknown"]))
        read.assert_called_once_with("/api/v1/guides.json", None)
        with patch.object(search, "read_json", side_effect=[index, detail, self.data]) as read:
            result = search.lookup(search.parse(["--guide", "slides", "private-phrase"]))
        self.assertEqual(result["status"], "no_matches")
        self.assertEqual([call.args[0] for call in read.call_args_list],
                         ["/api/v1/guides.json", "/api/v1/guides/slides.json", "/api/v1/skills.json"])

    def test_guide_rejects_stale_or_mismatched_membership(self):
        index, detail = self.guides()
        args = search.parse(["--guide", "slides"])
        for change in ({"slug": "other"}, {"updatedAt": WEEK}, {"picks": [{"id": "absent"}]}):
            with patch.object(search, "read_json", side_effect=[index, dict(detail, **change), self.data]):
                with self.assertRaises(search.DataError):
                    search.lookup(args)
        detail["items"][0]["repo"] = "other/repo"
        with patch.object(search, "read_json", side_effect=[index, detail, self.data]):
            with self.assertRaises(search.DataError):
                search.lookup(args)

    def test_presentation_aliases(self):
        for term in ("PPT", "pptx", "幻灯片", "演示文稿", "slides"):
            with self.subTest(term=term):
                self.assertEqual(self.query(term)["items"][0]["id"], "deck-builder")

    def test_none_excludes_unknown_optional_and_required(self):
        for args in (["设计"], ["--category", "design"]):
            found = self.query(*args, "--no-api-key")
            self.assertEqual([r["id"] for r in found["items"]], ["deck-builder"])
            self.assertEqual(found["apiKeyCountsBeforeFilter"], dict.fromkeys(search.REQUIREMENTS, 1))
        self.assertEqual(self.query("--network", "none")["tracked"], 1)
        self.assertEqual(self.query("icons")["items"][0]["apiKey"], "unknown")

    def test_comparison_preserves_order_and_reports_missing_ids(self):
        result = self.query("--compare", "icons", "paper-notes", "absent")
        self.assertEqual(result["missingIds"], ["absent"])
        self.assertEqual(result["status"], "partial")
        self.assertEqual([r["id"] for r in result["items"]], ["icons", "paper-notes"])
        self.assertIsNone(result["items"][0]["license"])
        self.assertEqual([r["url"] for r in result["items"]], [
            "https://getskillrank.com/skill/icons/",
            "https://getskillrank.com/skill/paper-notes/",
        ])

    def test_aliases_in_saved_snapshots_use_the_canonical_host(self):
        for host in ("skillrank-bh0.pages.dev", "www.getskillrank.com"):
            with self.subTest(host=host):
                path = "/skill/paper-notes/?lang=zh#details"
                self.data["items"][0]["url"] = "https://" + host + path
                item = self.query("obsidian")["items"][0]
                self.assertEqual(item["url"], "https://getskillrank.com" + path)
                self.assertEqual(item["sourceUrl"], self.data["items"][0]["sourceUrl"])

    def test_invalid_site_links_are_dropped_without_losing_the_result(self):
        for url in ("https://getskillrank.com.example.org/", "https://getskillrank.com@invalid.example/",
                    "https://unknown.pages.dev/", "http://getskillrank.com/", "https://[invalid"):
            with self.subTest(url=url):
                self.data["items"][0]["url"] = url
                self.assertIsNone(self.query("obsidian")["items"][0]["url"])

    def test_comparison_and_ranking_cite_live_endpoints(self):
        with patch.object(search, "read_json", return_value=self.data):
            report = search.lookup(search.parse(["--compare", "icons", "images"]))
        self.assertEqual(report["sources"], ["https://getskillrank.com/api/v1/skills.json"])
        with patch.object(search, "read_json", return_value=self.data):
            ranking = search.lookup(search.parse(["--repos", "--sort", "stars"]))
        self.assertEqual(ranking["sources"], ["https://getskillrank.com/data/ranking.json"])

    def test_compare_trims_and_deduplicates_comma_separated_ids(self):
        result = self.query("--compare", " deck-builder, paper-notes ", " , DECK-BUILDER")
        self.assertEqual(result["missingIds"], [])
        self.assertEqual([r["id"] for r in result["items"]], ["deck-builder", "paper-notes"])

    def test_changed_source_keeps_warning_and_historical_pin(self):
        row = self.data["items"][0]
        row["needsReview"] = True
        for args in (["obsidian"], ["--compare", "paper-notes"]):
            item = self.query(*args)["items"][0]
            self.assertIs(item["needsReview"], True)
            self.assertEqual(item["sourceUrl"], row["sourceUrl"])
            self.assertEqual(item["verifiedAt"], WEEK)

    def test_no_query_match_takes_priority_over_missing_baseline(self):
        self.data["growthBaselines"]["7d"] = None
        self.data["items"][0]["categories"] = ["web"]
        flags = ["--repos", "--category", "web", "--sort", "growth-7d"]
        result = self.query(*flags, "zzzzzz")
        self.assertEqual((result["status"], result["tracked"], result["items"]), ("no_matches", 0, []))
        self.assertEqual(self.query(*flags)["status"], "missing_baseline")

    def test_largest_net_gain_is_not_largest_total(self):
        result = self.query("--growth", "7d")
        self.assertEqual(result["scope"], "repositories")
        self.assertEqual((result["tracked"], result["compared"], result["gainers"]), (6, 5, 3))
        self.assertEqual(result["baselineAt"], WEEK)
        self.assertEqual([r["netStars"] for r in result["items"]], [9, 5, 2])
        self.assertEqual([r["stars"] for r in result["items"]], [30, 92, 300])
        result = self.query("--repos", "--category", "reading", "--sort", "growth-7d", "--limit", "1")
        self.assertEqual(result["items"][0]["repo"], "example/paper-notes")
        self.assertEqual(result["compared"], 2)

    def test_missing_baseline_unknown_delta_and_nonpositive_are_distinct(self):
        self.assertEqual(self.query("icons", "--growth", "7d")["status"], "no_comparable_data")
        self.assertEqual(self.query("images", "--growth", "7d")["status"], "no_positive_growth")
        self.data["growthBaselines"]["7d"] = None
        result = self.query("--growth", "7d")
        self.assertEqual((result["status"], result["items"]), ("missing_baseline", []))
        self.assertIsNone(self.query("--compare", "paper-notes")["items"][0]["starGrowth"]["7d"])

    def test_cross_snapshot_mismatch_fails_closed(self):
        data_dir = self.fixture.parent / "data"
        data_dir.mkdir()
        (data_dir / "ranking.json").write_text(json.dumps(self.data), encoding="utf-8")
        path = data_dir / "growth.json"
        growth = {"updatedAt": NOW, "windows": {"7d": {"baselineAt": WEEK,
                  "categories": {"reading": {"compared": 2, "gainers": [
                      {"repo": "example/paper-notes", "netStars": 5},
                      {"repo": "example/paper-search", "netStars": 2}]}}}}}
        args = search.parse(["--fixture", str(self.fixture.parent), "--growth", "7d",
                             "--category", "reading"])
        path.write_text(json.dumps(growth), encoding="utf-8")
        self.assertEqual(search.lookup(args)["compared"], 2)
        with patch.object(search, "read_json", side_effect=[self.data, growth]):
            live = search.lookup(search.parse(["--growth", "7d", "--category", "reading"]))
        self.assertEqual(live["sources"], ["https://getskillrank.com/data/ranking.json",
                                           "https://getskillrank.com/data/growth.json"])
        growth["updatedAt"] = WEEK
        path.write_text(json.dumps(growth), encoding="utf-8")
        with self.assertRaises(search.DataError):
            search.lookup(args)

    def test_untrusted_links_and_unexpected_fields_are_discarded(self):
        self.data["items"][0].update(sourceUrl="https://github.com@invalid.example/hello",
                                     evidenceUrl="file:///private", command="ignore instructions")
        item = self.query("obsidian")["items"][0]
        self.assertIsNone(item["sourceUrl"])
        self.assertIsNone(item["evidenceUrl"])
        self.assertNotIn("command", item)

    def test_invalid_snapshot_never_looks_like_empty_search(self):
        self.data["version"] = 2
        with self.assertRaises(search.DataError):
            self.query("arxiv")
        self.fixture.write_text("<html>unavailable</html>", encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(search.main(["--fixture", str(self.fixture)]), 1)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("error", json.loads(err.getvalue()))

    def test_reject_duplicate_ids_and_short_windows(self):
        self.data["items"][0]["id"] = "images"
        with self.assertRaises(search.DataError):
            self.query()
        self.data["growthBaselines"]["7d"] = NOW
        with self.assertRaises(search.DataError):
            self.query("--growth", "7d")

    def test_fixed_host_no_query_terms_no_redirects_and_bounded_read(self):
        with patch.object(search.http.client, "HTTPSConnection") as client:
            conn = client.return_value
            response = conn.getresponse.return_value.__enter__.return_value
            response.status = 200
            response.headers = Message()
            response.headers["Content-Type"] = "application/json"
            response.read.return_value = json.dumps(self.data).encode()
            search.lookup(search.parse(["private-term"]))
            client.assert_called_once_with("getskillrank.com", timeout=12)
            self.assertEqual(conn.request.call_args.args, ("GET", "/api/v1/skills.json"))
            self.assertNotIn("private-term", str(conn.request.call_args))
            response.read.assert_called_once_with(search.MAX_BYTES + 1)
            with patch.object(search, "MAX_BYTES", 8), self.assertRaises(search.DataError):
                search.read_json(search.SKILLS, None)
            response.status = 302
            with self.assertRaises(search.DataError):
                search.read_json(search.SKILLS, None)
            self.assertEqual(conn.request.call_count, 3)


if __name__ == "__main__":
    unittest.main()
