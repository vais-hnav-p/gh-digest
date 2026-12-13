import io
import json
import os
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from gh_digest.cli import main
from gh_digest.client import GitHubError, NetworkError

FIXTURE = str(Path(__file__).resolve().parent / "fixtures" / "notifications.json")


class FakeClient:
    """Stands in for gh_digest.client.Client; records every call."""

    def __init__(self, error=None, payload=None):
        self.calls = []
        self.error = error
        self.payload = [] if payload is None else payload

    def get(self, path):
        self.calls.append(("GET", path))
        if self.error:
            raise self.error
        return self.payload

    def post(self, path, data=None):
        self.calls.append(("POST", path, data))
        if self.error:
            raise self.error
        return self.payload

    def put(self, path, data=None):
        self.calls.append(("PUT", path, data))
        if self.error:
            raise self.error
        return self.payload

    def patch(self, path, data=None):
        self.calls.append(("PATCH", path, data))
        if self.error:
            raise self.error
        return self.payload


def run(argv):
    """Run the CLI, returning (exit_code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class DigestCommandTests(unittest.TestCase):
    def test_fixture_digest_text(self):
        code, out, err = run(["digest", "--fixture", FIXTURE])
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertTrue(out.startswith("gh-digest: 10 unread across 3 repos"))

    def test_fixture_digest_json(self):
        code, out, err = run(["digest", "--fixture", FIXTURE, "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["summary"], {"unread": 10, "repos": 3})
        self.assertEqual(payload["repositories"][0]["name"], "acme/web-app")

    def test_json_output_is_parseable_and_text_free(self):
        code, out, _ = run(["digest", "--fixture", FIXTURE, "--json"])
        self.assertEqual(code, 0)
        self.assertNotIn("gh-digest:", out.splitlines()[0])
        json.loads(out)

    def test_repo_flag_filters_json_digest(self):
        code, out, _ = run(
            ["digest", "--fixture", FIXTURE, "--repo", "docs/site", "--json"]
        )
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["summary"], {"unread": 2, "repos": 1})

    def test_repo_flag_is_repeatable(self):
        code, out, _ = run(
            [
                "digest",
                "--fixture",
                FIXTURE,
                "--repo",
                "acme/web-app",
                "--repo",
                "platform/api",
                "--json",
            ]
        )
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["summary"], {"unread": 8, "repos": 2})

    def test_hours_flag_filters_json_digest(self):
        # Fixture ages are measured from the clock, so assert only that the
        # flag narrows the result and stays inside the 6h window.
        code, out, _ = run(["digest", "--fixture", FIXTURE, "--hours", "6", "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertLessEqual(payload["summary"]["unread"], 6)
        ages = [
            item["age"]
            for repo in payload["repositories"]
            for group in repo["reasons"]
            for item in group["notifications"]
        ]
        for age in ages:
            self.assertTrue(age.endswith("m") or age.endswith("h"), age)

    def test_missing_token_is_exit_2(self):
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": ""}):
            code, _, err = run(["digest"])
        self.assertEqual(code, 2)
        self.assertIn("GITHUB_TOKEN is not set", err)


class ReadCommandTests(unittest.TestCase):
    def test_read_all_uses_put(self):
        fake = FakeClient()
        with mock.patch("gh_digest.cli.Client", return_value=fake):
            code, out, err = run(["read", "--token", "t"])
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual(fake.calls, [("PUT", "/notifications", None)])
        self.assertIn("marked all notifications read", out)

    def test_read_ids_uses_patch_per_thread(self):
        fake = FakeClient()
        with mock.patch("gh_digest.cli.Client", return_value=fake):
            code, out, err = run(["read", "4188420123", "6302759922", "--token", "t"])
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual(
            fake.calls,
            [
                ("PATCH", "/notifications/threads/4188420123", None),
                ("PATCH", "/notifications/threads/6302759922", None),
            ],
        )
        self.assertIn("marked 2 notification(s) read", out)

    def test_dry_run_makes_no_writes(self):
        fake = FakeClient()
        with mock.patch("gh_digest.cli.Client", return_value=fake):
            code, out, err = run(["read", "--dry-run", "4188420123"])
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual(fake.calls, [])
        self.assertIn("would mark read: 4188420123", out)

    def test_dry_run_all_makes_no_writes_and_needs_no_token(self):
        fake = FakeClient()
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": ""}):
            with mock.patch("gh_digest.cli.Client", return_value=fake):
                code, out, _ = run(["read", "--dry-run"])
        self.assertEqual(code, 0)
        self.assertEqual(fake.calls, [])
        self.assertIn("PUT /notifications", out)

    def test_read_without_token_is_exit_2(self):
        fake = FakeClient()
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": ""}):
            with mock.patch("gh_digest.cli.Client", return_value=fake):
                code, _, err = run(["read"])
        self.assertEqual(code, 2)
        self.assertIn("GITHUB_TOKEN is not set", err)
        self.assertEqual(fake.calls, [])


class OpenCommandTests(unittest.TestCase):
    def test_open_prints_web_url(self):
        code, out, err = run(["open", "41884201", "--fixture", FIXTURE])
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual(out.strip(), "https://github.com/acme/web-app/issues/512")

    def test_open_accepts_full_id(self):
        code, out, _ = run(["open", "6302759922", "--fixture", FIXTURE])
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "https://github.com/docs/site/issues/338")

    def test_open_unknown_id_is_exit_2(self):
        code, _, err = run(["open", "deadbeef", "--fixture", FIXTURE])
        self.assertEqual(code, 2)
        self.assertIn("no notification with id deadbeef", err)

    def test_open_ambiguous_prefix_is_exit_2(self):
        code, _, err = run(["open", "4188", "--fixture", FIXTURE])
        self.assertEqual(code, 2)
        self.assertIn("matches 5 threads", err)

    def test_open_without_id_is_exit_2(self):
        code, _, err = run(["open", "--fixture", FIXTURE])
        self.assertEqual(code, 2)
        self.assertIn("open needs a thread id", err)


class ErrorHandlingTests(unittest.TestCase):
    def test_401_is_exit_2_with_clear_message(self):
        fake = FakeClient(error=GitHubError(401, "Bad credentials"))
        with mock.patch("gh_digest.cli.Client", return_value=fake):
            code, _, err = run(["digest", "--token", "bad"])
        self.assertEqual(code, 2)
        self.assertIn("invalid GITHUB_TOKEN", err)
        self.assertIn("401", err)

    def test_network_failure_is_exit_2(self):
        fake = FakeClient(error=NetworkError("timed out"))
        with mock.patch("gh_digest.cli.Client", return_value=fake):
            code, _, err = run(["digest", "--token", "t"])
        self.assertEqual(code, 2)
        self.assertIn("network failure", err)
        self.assertIn("timed out", err)

    def test_other_api_error_is_exit_2(self):
        fake = FakeClient(error=GitHubError(500, "Server Error"))
        with mock.patch("gh_digest.cli.Client", return_value=fake):
            code, _, err = run(["digest", "--token", "t"])
        self.assertEqual(code, 2)
        self.assertIn("HTTP 500", err)

    def test_unreadable_fixture_is_exit_2(self):
        code, _, err = run(["digest", "--fixture", "no/such/file.json"])
        self.assertEqual(code, 2)
        self.assertIn("cannot read fixture", err)

    def test_invalid_json_fixture_is_exit_2(self):
        import tempfile

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            handle.write("{not json")
            path = handle.name
        try:
            code, _, err = run(["digest", "--fixture", path])
        finally:
            os.unlink(path)
        self.assertEqual(code, 2)
        self.assertIn("not valid JSON", err)


if __name__ == "__main__":
    unittest.main()
