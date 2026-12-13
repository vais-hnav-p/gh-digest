"""Group, filter and render GitHub notifications as a digest."""
from __future__ import annotations

from datetime import datetime

TITLE_WIDTH = 56


def parse_ts(value: str) -> datetime:
    """Parse GitHub's ISO-8601 timestamps ('Z' works on every Python >= 3.10)."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def format_age(updated_at: str, now: datetime) -> str:
    """Compact age: 45m / 3h / 2d (future timestamps clamp to 0m)."""
    minutes = max(0, int((now - parse_ts(updated_at)).total_seconds() // 60))
    if minutes < 60:
        return f"{minutes}m"
    hours = minutes // 60
    if hours < 24:
        return f"{hours}h"
    return f"{hours // 24}d"


def short_id(thread_id: str) -> str:
    return thread_id[:8]


def subject_url(notification: dict) -> str:
    """Browser URL for a thread; subject.url points at the API, not the page."""
    url = (notification.get("subject") or {}).get("url") or ""
    prefix = "https://api.github.com/repos/"
    if url.startswith(prefix):
        return "https://github.com/" + url[len(prefix):]
    return url


def filter_notifications(notifications, repos=(), hours=None, now=None):
    """Unread notifications, optionally narrowed by repo and age."""
    selected = []
    for notification in notifications:
        if not notification.get("unread"):
            continue
        full_name = (notification.get("repository") or {}).get("full_name", "")
        if repos and full_name not in repos:
            continue
        if hours is not None:
            age_hours = (now - parse_ts(notification["updated_at"])).total_seconds() / 3600
            if age_hours > hours:
                continue
        selected.append(notification)
    return selected


def build_digest(notifications, now, repos=(), hours=None) -> dict:
    """unread grouped by repository, then by reason, biggest groups first."""
    selected = filter_notifications(notifications, repos, hours, now)

    by_repo: dict[str, list] = {}
    for notification in selected:
        by_repo.setdefault(notification["repository"]["full_name"], []).append(notification)

    repositories = []
    for name in sorted(by_repo, key=lambda r: (-len(by_repo[r]), r)):
        items = by_repo[name]
        by_reason: dict[str, list] = {}
        for notification in items:
            by_reason.setdefault(notification.get("reason") or "unknown", []).append(notification)

        reasons = []
        for reason in sorted(by_reason, key=lambda r: (-len(by_reason[r]), r)):
            group = sorted(
                by_reason[reason], key=lambda n: n["updated_at"], reverse=True
            )
            reasons.append(
                {
                    "reason": reason,
                    "count": len(group),
                    "notifications": [
                        {
                            "id": n["id"],
                            "short_id": short_id(n["id"]),
                            "title": n["subject"]["title"],
                            "reason": n.get("reason") or "unknown",
                            "updated_at": n["updated_at"],
                            "age": format_age(n["updated_at"], now),
                            "url": subject_url(n),
                        }
                        for n in group
                    ],
                }
            )
        repositories.append({"name": name, "unread": len(items), "reasons": reasons})

    return {
        "summary": {"unread": len(selected), "repos": len(repositories)},
        "repositories": repositories,
    }


def render_text(digest: dict) -> str:
    """Aligned ASCII digest, safe on the Windows console."""
    summary = digest["summary"]
    lines = [f"gh-digest: {summary['unread']} unread across {summary['repos']} repos"]
    for repo in digest["repositories"]:
        lines.append("")
        lines.append(f"{repo['name']}  ({repo['unread']} unread)")
        for group in repo["reasons"]:
            lines.append(f"  {group['reason']}  ({group['count']})")
            for item in group["notifications"]:
                title = item["title"]
                if len(title) > TITLE_WIDTH:
                    title = title[: TITLE_WIDTH - 3] + "..."
                lines.append(
                    f"    {title:<{TITLE_WIDTH}} {item['short_id']} {item['age']:>4}"
                )
    if not digest["repositories"]:
        lines.append("")
        lines.append("  nothing unread - inbox zero")
    return "\n".join(lines)
