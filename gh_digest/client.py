"""Small GitHub REST client on top of urllib (stdlib only).

Tests inject a fake object with the same get/post/put/patch surface.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

API_BASE = "https://api.github.com"
API_VERSION = "2022-11-28"
NOTIFICATIONS_PATH = "/notifications?all=true&per_page=100"


class GitHubError(Exception):
    """GitHub answered with an error status."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"GitHub API returned HTTP {status}: {message}")
        self.status = status
        self.message = message


class NetworkError(Exception):
    """The request never reached GitHub."""


class Client:
    """GET/POST/PUT/PATCH against the GitHub REST API."""

    def __init__(self, token: str | None = None, base_url: str = API_BASE) -> None:
        self.token = token
        self.base_url = base_url.rstrip("/")

    def get(self, path: str):
        return self._request("GET", path)

    def post(self, path: str, data=None):
        return self._request("POST", path, data)

    def put(self, path: str, data=None):
        return self._request("PUT", path, data)

    def patch(self, path: str, data=None):
        return self._request("PATCH", path, data)

    def _request(self, method: str, path: str, data=None):
        body = None if data is None else json.dumps(data).encode("utf-8")
        request = urllib.request.Request(self.base_url + path, data=body, method=method)
        request.add_header("Accept", "application/vnd.github+json")
        request.add_header("X-GitHub-Api-Version", API_VERSION)
        if self.token:
            request.add_header("Authorization", f"Bearer {self.token}")
        if body is not None:
            request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read()
        except urllib.error.HTTPError as error:
            raise GitHubError(error.code, _error_message(error)) from error
        except (urllib.error.URLError, OSError) as error:
            raise NetworkError(str(error)) from error
        # 205 Reset Content (mark-all-read) has no body.
        return json.loads(raw) if raw else None


def _error_message(error: urllib.error.HTTPError) -> str:
    try:
        payload = json.loads(error.read().decode("utf-8", "replace"))
    except (ValueError, AttributeError):
        payload = None
    if isinstance(payload, dict) and payload.get("message"):
        return str(payload["message"])
    return str(error.reason or "request failed")
