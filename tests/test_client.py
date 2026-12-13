import io
import unittest
import urllib.error
from unittest import mock

from gh_digest.client import Client, GitHubError, NetworkError, NOTIFICATIONS_PATH


class FakeResponse:
    def __init__(self, payload=b""):
        self._payload = payload

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def headers_of(request):
    return {key.lower(): value for key, value in request.header_items()}


class ClientTests(unittest.TestCase):
    def test_get_sends_auth_and_api_version_headers(self):
        with mock.patch("urllib.request.urlopen", return_value=FakeResponse(b"[]")) as opener:
            result = Client("tok").get(NOTIFICATIONS_PATH)
        request = opener.call_args[0][0]
        headers = headers_of(request)
        self.assertEqual(result, [])
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(
            request.full_url, "https://api.github.com" + NOTIFICATIONS_PATH
        )
        self.assertEqual(headers["authorization"], "Bearer tok")
        self.assertEqual(headers["accept"], "application/vnd.github+json")
        self.assertEqual(headers["x-github-api-version"], "2022-11-28")

    def test_patch_sends_json_body(self):
        with mock.patch("urllib.request.urlopen", return_value=FakeResponse(b"")) as opener:
            Client("tok").patch("/notifications/threads/1", {"state": "read"})
        request = opener.call_args[0][0]
        headers = headers_of(request)
        self.assertEqual(request.get_method(), "PATCH")
        self.assertEqual(request.data, b'{"state": "read"}')
        self.assertEqual(headers["content-type"], "application/json")

    def test_put_without_body_sends_no_payload(self):
        with mock.patch("urllib.request.urlopen", return_value=FakeResponse(b"")) as opener:
            result = Client("tok").put("/notifications")
        request = opener.call_args[0][0]
        self.assertEqual(request.get_method(), "PUT")
        self.assertIsNone(request.data)
        self.assertIsNone(result)  # 205 Reset Content has an empty body

    def test_post_is_available(self):
        with mock.patch("urllib.request.urlopen", return_value=FakeResponse(b"{}")) as opener:
            Client("tok").post("/markdown", {"text": "hi"})
        self.assertEqual(opener.call_args[0][0].get_method(), "POST")

    def test_http_401_raises_github_error_with_message(self):
        error = urllib.error.HTTPError(
            "https://api.github.com/notifications",
            401,
            "Unauthorized",
            {},
            io.BytesIO(b'{"message":"Bad credentials"}'),
        )
        with mock.patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaises(GitHubError) as caught:
                Client("bad").get(NOTIFICATIONS_PATH)
        self.assertEqual(caught.exception.status, 401)
        self.assertEqual(caught.exception.message, "Bad credentials")

    def test_network_failure_raises_network_error(self):
        with mock.patch(
            "urllib.request.urlopen",
            side_effect=urllib.error.URLError("connection refused"),
        ):
            with self.assertRaises(NetworkError):
                Client("tok").get(NOTIFICATIONS_PATH)

    def test_no_token_means_no_authorization_header(self):
        with mock.patch("urllib.request.urlopen", return_value=FakeResponse(b"[]")) as opener:
            Client().get(NOTIFICATIONS_PATH)
        headers = headers_of(opener.call_args[0][0])
        self.assertNotIn("authorization", headers)


if __name__ == "__main__":
    unittest.main()
