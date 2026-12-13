# gh-digest

Collapses GitHub notifications into one daily digest from the terminal.
Stdlib only (Python 3.10+, `urllib`), ASCII output that is safe on the
Windows console.

```
gh-digest: 10 unread across 3 repos

acme/web-app  (4 unread)
  mention  (2)
    Fix OAuth redirect loop on /login                        41884201  14m
    Release 1.4.0 checklist                                  41884350   2h
  comment  (1)
    Flaky test in CI since #482                              41884512   1d
  review_requested  (1)
    Add rate limiting to /v1/search                          41884499  23h

platform/api  (4 unread)
  assign  (1)
    Handle 429 retries in sync worker                        52711177   5h
  comment  (1)
    RFC: cursor-based pagination for list endpoints          52711244   1d
  review_requested  (1)
    Deprecate legacy webhook fields                          52711090   4h
  security_alert  (1)
    High severity advisory: lodash prototype pollution       52711380  23h

docs/site  (2 unread)
  comment  (1)
    Broken link checker failed on main                       63027599  29m
  mention  (1)
    Update CLI install instructions for 0.9                  63027445   3h
```

Notifications are grouped by repository, then by reason
(`mention`, `review_requested`, `assign`, `comment`, ...), newest first,
with a short thread id (first 8 characters) and an age (`45m`, `3h`, `2d`).

## Setup: get a token

`gh-digest` reads a GitHub token from the `GITHUB_TOKEN` environment
variable (or `--token`).

1. On GitHub: **Settings → Developer settings → Personal access tokens →
   Tokens (classic) → Generate new token (classic)**.
2. Give it the **`notifications`** scope. Add **`repo`** as well if you
   want notifications from private repositories.
3. Copy the token (starts with `ghp_`) and export it:

```powershell
# PowerShell
$env:GITHUB_TOKEN = "ghp_your_token_here"
```

```bash
# bash / zsh
export GITHUB_TOKEN=ghp_your_token_here
```

The token is only sent to `api.github.com` as `Authorization: Bearer …`.

## Install

Python 3.10 or newer, no third-party dependencies:

```bash
pip install .          # or: pipx install .
gh-digest --help
```

Without installing you can run `python -m gh_digest …` from the project
root.

## Examples

```bash
# Daily digest: unread grouped by repository, then reason
gh-digest digest

# Machine output
gh-digest digest --json

# Only some repositories (repeatable)
gh-digest digest --repo acme/web-app --repo platform/api

# Only the last 6 hours
gh-digest digest --hours 6

# Offline demo from a recorded API response (no token needed)
gh-digest digest --fixture tests/fixtures/notifications.json

# See what would be marked read, without writing anything
gh-digest read --dry-run
gh-digest read --dry-run 4188420123 6302759922

# Mark everything read (PUT /notifications), or specific threads
gh-digest read
gh-digest read 4188420123 6302759922

# Print the thread URL, or open it in a browser
gh-digest open 41884201
gh-digest open 41884201 --launch
```

`open` accepts the short ids shown in the digest (or the full thread id)
and resolves them against your notifications.

## CI / cron: run it daily

Cron (weekday mornings):

```cron
0 9 * * * cd /path/to/gh-digest && GITHUB_TOKEN=ghp_... gh-digest digest >> ~/gh-digest.log 2>&1
```

GitHub Actions:

```yaml
on:
  schedule:
    - cron: "0 9 * * 1-5"   # 09:00 UTC, Mon-Fri
jobs:
  digest:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install .
      - run: gh-digest digest --json
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
```

Tip: pipe the plain-text digest into a mail or chat step; use `--json`
whenever something else parses the result.

## Exit codes

| Code | Meaning |
|------|---------|
| 0    | Success (digest printed, notifications marked read, URL printed). |
| 2    | Error: missing/invalid `GITHUB_TOKEN` (HTTP 401), network failure, bad or unreadable `--fixture`, unknown/ambiguous thread id, or invalid arguments. The message goes to stderr. |

## Development

```bash
python -m unittest discover -s tests -v
```

Tests never touch the network: the HTTP layer is a small
`Client.get/post/put/patch(path)` object and tests inject fakes, or mock
`urllib.request.urlopen` to assert headers. The fixture at
`tests/fixtures/notifications.json` is a recorded notifications response.

## License

MIT — see [LICENSE](LICENSE). Copyright 2026 vais-hnav-p.
