"""Synthetic examples only. All live requests are blocked or mocked."""

import io
import json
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
        "url": f"https://skillrank-bh0.pages.dev/skills/{slug}/",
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

    def test_compound_task_is_conjunctive_and_evidence_is_preserved(self):
        report = self.query("arXiv + Obsidian", "--agent", "Codex")
        self.assertEqual(report["tracked"], 1)
        item = report["items"][0]
        self.assertEqual(item["id"], "paper-notes")
        self.assertIn(item["commit"], item["sourceUrl"])
        self.assertEqual(item["verifiedAt"], WEEK)
        self.assertTrue(item["evidenceUrl"].endswith("#L10"))
        self.assertEqual(self.query("arxiv obsidian", "--agent", "cursor")["status"], "no_matches")

    def test_collection_name_does_not_imply_skill_capability(self):
        self.data["items"].append(skill("glossary", 92, 5, tags=["Obsidian"], repo="example/arxiv"))
        self.assertEqual(self.query("arxiv obsidian")["tracked"], 1)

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
            client.assert_called_once_with("skillrank-bh0.pages.dev", timeout=12)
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
