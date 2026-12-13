import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

from gh_digest.digest import build_digest, render_text

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "notifications.json"
NOW = datetime(2026, 12, 13, 23, 0, tzinfo=timezone.utc)


def load_fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class GroupingTests(unittest.TestCase):
    def setUp(self):
        self.digest = build_digest(load_fixture(), NOW)

    def test_summary_counts_unread_only(self):
        # 12 fixture notifications, 2 of them already read.
        self.assertEqual(self.digest["summary"], {"unread": 10, "repos": 3})

    def test_repositories_ordered_by_size_then_name(self):
        names = [repo["name"] for repo in self.digest["repositories"]]
        self.assertEqual(names, ["acme/web-app", "platform/api", "docs/site"])
        self.assertEqual(
            [repo["unread"] for repo in self.digest["repositories"]], [4, 4, 2]
        )

    def test_grouped_by_reason_within_repo(self):
        acme = self.digest["repositories"][0]
        groups = [(g["reason"], g["count"]) for g in acme["reasons"]]
        self.assertEqual(groups, [("mention", 2), ("comment", 1), ("review_requested", 1)])

    def test_items_sorted_newest_first_with_ages(self):
        mention = self.digest["repositories"][0]["reasons"][0]
        titles = [item["title"] for item in mention["notifications"]]
        self.assertEqual(
            titles, ["Fix OAuth redirect loop on /login", "Release 1.4.0 checklist"]
        )
        self.assertEqual(mention["notifications"][0]["age"], "30m")
        self.assertEqual(mention["notifications"][1]["age"], "3h")

    def test_json_item_shape(self):
        item = self.digest["repositories"][0]["reasons"][0]["notifications"][0]
        self.assertEqual(
            set(item),
            {"id", "short_id", "title", "reason", "updated_at", "age", "url"},
        )
        self.assertEqual(item["short_id"], "41884201")
        self.assertEqual(item["url"], "https://github.com/acme/web-app/issues/512")

    def test_json_top_level_shape(self):
        self.assertEqual(set(self.digest), {"summary", "repositories"})
        repo = self.digest["repositories"][0]
        self.assertEqual(set(repo), {"name", "unread", "reasons"})
        group = repo["reasons"][0]
        self.assertEqual(set(group), {"reason", "count", "notifications"})

    def test_read_notifications_are_excluded(self):
        ids = [
            item["id"]
            for repo in self.digest["repositories"]
            for group in repo["reasons"]
            for item in group["notifications"]
        ]
        self.assertNotIn("4188462005", ids)  # read fixture entry
        self.assertNotIn("6302761140", ids)  # read fixture entry
        self.assertEqual(len(ids), 10)


class FilterTests(unittest.TestCase):
    def test_repo_filter(self):
        digest = build_digest(load_fixture(), NOW, repos=["acme/web-app"])
        self.assertEqual(digest["summary"], {"unread": 4, "repos": 1})
        self.assertEqual(digest["repositories"][0]["name"], "acme/web-app")

    def test_repo_filter_is_repeatable(self):
        digest = build_digest(
            load_fixture(), NOW, repos=["acme/web-app", "docs/site"]
        )
        self.assertEqual(digest["summary"], {"unread": 6, "repos": 2})
        names = [repo["name"] for repo in digest["repositories"]]
        self.assertEqual(names, ["acme/web-app", "docs/site"])

    def test_unknown_repo_yields_empty_digest(self):
        digest = build_digest(load_fixture(), NOW, repos=["nope/nothing"])
        self.assertEqual(digest["summary"], {"unread": 0, "repos": 0})

    def test_hours_filter(self):
        digest = build_digest(load_fixture(), NOW, hours=6)
        self.assertEqual(digest["summary"]["unread"], 6)
        for repo in digest["repositories"]:
            for group in repo["reasons"]:
                for item in group["notifications"]:
                    self.assertIn(item["age"], {"30m", "45m", "3h", "4h", "5h", "6h"})

    def test_hours_filter_one_hour(self):
        digest = build_digest(load_fixture(), NOW, hours=1)
        self.assertEqual(digest["summary"]["unread"], 2)

    def test_hours_filter_and_repo_filter_combine(self):
        digest = build_digest(load_fixture(), NOW, repos=["platform/api"], hours=6)
        self.assertEqual(digest["summary"], {"unread": 2, "repos": 1})
        reasons = [
            group["reason"] for group in digest["repositories"][0]["reasons"]
        ]
        self.assertEqual(sorted(reasons), ["assign", "review_requested"])


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.text = render_text(build_digest(load_fixture(), NOW))

    def test_summary_line(self):
        self.assertEqual(self.text.splitlines()[0], "gh-digest: 10 unread across 3 repos")

    def test_groups_and_short_ids_present(self):
        self.assertIn("acme/web-app  (4 unread)", self.text)
        self.assertIn("  mention  (2)", self.text)
        self.assertIn("41884201", self.text)
        self.assertIn("2d", self.text)

    def test_output_is_pure_ascii(self):
        self.assertTrue(all(ord(char) < 128 for char in self.text))

    def test_long_titles_are_truncated_to_alignment(self):
        notifications = load_fixture()
        notifications[0]["subject"]["title"] = "x" * 200
        text = render_text(build_digest(notifications, NOW))
        line = next(line for line in text.splitlines() if "xxx" in line)
        self.assertTrue(line.rstrip().endswith("41884201  30m"))
        self.assertIn("...", line)
        # 4 indent + 56 title + space + 8 id + space + 4 age
        self.assertLessEqual(len(line), 74)

    def test_empty_digest_message(self):
        text = render_text(build_digest([], NOW))
        self.assertIn("0 unread across 0 repos", text)
        self.assertIn("nothing unread", text)


if __name__ == "__main__":
    unittest.main()
