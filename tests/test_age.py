import unittest
from datetime import datetime, timezone

from gh_digest.digest import format_age, parse_ts, short_id, subject_url

NOW = datetime(2026, 12, 13, 23, 0, tzinfo=timezone.utc)


class AgeTests(unittest.TestCase):
    def test_minutes(self):
        self.assertEqual(format_age("2026-12-13T22:15:00Z", NOW), "45m")

    def test_zero_minutes(self):
        self.assertEqual(format_age("2026-12-13T23:00:00Z", NOW), "0m")

    def test_hours(self):
        self.assertEqual(format_age("2026-12-13T20:00:00Z", NOW), "3h")

    def test_just_under_a_day(self):
        self.assertEqual(format_age("2026-12-12T23:30:00Z", NOW), "23h")

    def test_days(self):
        self.assertEqual(format_age("2026-12-11T23:00:00Z", NOW), "2d")

    def test_future_timestamp_clamps_to_zero(self):
        self.assertEqual(format_age("2026-12-14T09:00:00Z", NOW), "0m")

    def test_parse_z_suffix_is_aware(self):
        parsed = parse_ts("2026-12-13T22:30:00Z")
        self.assertIsNotNone(parsed.tzinfo)
        self.assertEqual(parsed.hour, 22)

    def test_parse_with_offset(self):
        parsed = parse_ts("2026-12-13T18:00:00+02:00")
        self.assertEqual(parsed.hour, 18)
        self.assertEqual(parsed.utcoffset().total_seconds(), 2 * 3600)


class IdAndUrlTests(unittest.TestCase):
    def test_short_id_is_first_eight_chars(self):
        self.assertEqual(short_id("4188420123"), "41884201")
        self.assertEqual(len(short_id("abc")), 3)

    def test_subject_url_converts_api_url_to_web_url(self):
        notification = {"subject": {"url": "https://api.github.com/repos/acme/web-app/issues/512"}}
        self.assertEqual(subject_url(notification), "https://github.com/acme/web-app/issues/512")

    def test_subject_url_passes_through_other_urls(self):
        notification = {"subject": {"url": "https://example.com/thread/1"}}
        self.assertEqual(subject_url(notification), "https://example.com/thread/1")

    def test_subject_url_missing_subject(self):
        self.assertEqual(subject_url({}), "")


if __name__ == "__main__":
    unittest.main()
