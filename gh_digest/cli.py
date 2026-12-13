"""gh-digest command line interface."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

from .client import Client, GitHubError, NetworkError, NOTIFICATIONS_PATH
from .digest import build_digest, render_text, subject_url


class CliError(Exception):
    """User-facing problem: printed to stderr, exit code 2."""


def _token(args) -> str:
    token = args.token or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise CliError("GITHUB_TOKEN is not set (export it or pass --token)")
    return token


def _fetch_notifications(args) -> list:
    if getattr(args, "fixture", None):
        try:
            with open(args.fixture, encoding="utf-8") as handle:
                return json.load(handle)
        except OSError as error:
            raise CliError(f"cannot read fixture {args.fixture}: {error}") from error
        except ValueError as error:
            raise CliError(f"fixture {args.fixture} is not valid JSON: {error}") from error
    return Client(_token(args)).get(NOTIFICATIONS_PATH)


def cmd_digest(args) -> int:
    digest = build_digest(
        _fetch_notifications(args),
        datetime.now(timezone.utc),
        repos=args.repo,
        hours=args.hours,
    )
    if args.json:
        print(json.dumps(digest, indent=2))
    else:
        print(render_text(digest))
    return 0


def cmd_read(args) -> int:
    if args.dry_run:
        if args.ids:
            for thread_id in args.ids:
                print(f"would mark read: {thread_id}")
        else:
            print("would mark read: all notifications (PUT /notifications)")
        return 0
    client = Client(_token(args))
    if not args.ids:
        client.put("/notifications")
        print("marked all notifications read")
        return 0
    for thread_id in args.ids:
        client.patch(f"/notifications/threads/{thread_id}")
    print(f"marked {len(args.ids)} notification(s) read")
    return 0


def cmd_open(args) -> int:
    if not args.id:
        raise CliError("open needs a thread id (short ids appear in `gh-digest digest`)")
    matches = [
        n for n in _fetch_notifications(args) if n["id"].startswith(args.id)
    ]
    if not matches:
        raise CliError(f"no notification with id {args.id}")
    if len(matches) > 1:
        raise CliError(f"id {args.id} matches {len(matches)} threads; use more digits")
    url = subject_url(matches[0])
    if args.launch:
        _launch(url)
    print(url)
    return 0


def _launch(url: str) -> None:
    if os.name == "nt":
        os.startfile(url)  # noqa: S606 - user asked to open their own browser
    else:
        subprocess.Popen(["xdg-open" if sys.platform.startswith("linux") else "open", url])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gh-digest",
        description="Collapse GitHub notifications into one daily digest.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    digest_parser = subparsers.add_parser(
        "digest", help="group unread notifications by repository and reason"
    )
    digest_parser.add_argument("--json", action="store_true", help="machine output")
    digest_parser.add_argument(
        "--repo", action="append", default=[], metavar="OWNER/NAME",
        help="only this repository (repeatable)",
    )
    digest_parser.add_argument(
        "--hours", type=int, metavar="N", help="only notifications from the last N hours"
    )
    digest_parser.add_argument(
        "--fixture", metavar="PATH", help="read notifications from a file, not the API"
    )
    digest_parser.add_argument("--token", help="GitHub token (default: GITHUB_TOKEN)")
    digest_parser.set_defaults(func=cmd_digest)

    read_parser = subparsers.add_parser("read", help="mark notifications read")
    read_parser.add_argument("ids", nargs="*", metavar="id", help="thread ids (default: all)")
    read_parser.add_argument(
        "--dry-run", action="store_true", help="print what would be marked, write nothing"
    )
    read_parser.add_argument("--token", help="GitHub token (default: GITHUB_TOKEN)")
    read_parser.set_defaults(func=cmd_read)

    open_parser = subparsers.add_parser("open", help="print or open a thread URL")
    open_parser.add_argument("id", nargs="?", help="thread id or short id from digest")
    open_parser.add_argument(
        "--launch", action="store_true", help="open the URL in a browser"
    )
    open_parser.add_argument(
        "--fixture", metavar="PATH", help="read notifications from a file, not the API"
    )
    open_parser.add_argument("--token", help="GitHub token (default: GITHUB_TOKEN)")
    open_parser.set_defaults(func=cmd_open)

    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except CliError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except GitHubError as error:
        if error.status == 401:
            print("error: invalid GITHUB_TOKEN (GitHub returned HTTP 401)", file=sys.stderr)
        else:
            print(f"error: {error}", file=sys.stderr)
        return 2
    except NetworkError as error:
        print(f"error: network failure contacting GitHub: {error}", file=sys.stderr)
        return 2
