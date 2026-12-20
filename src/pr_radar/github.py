"""A tiny GitHub REST client built on the standard library only."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from .core import PullRequest

API_ROOT = "https://api.github.com"


class GitHubError(RuntimeError):
    pass


def _get(url: str, token: str | None) -> tuple[object, dict[str, str]]:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "pr-duplicate-radar",
            "X-GitHub-Api-Version": "2022-11-28",
            **({"Authorization": f"Bearer {token}"} if token else {}),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8")), dict(response.headers)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:300]
        hint = ""
        if error.code == 403 and "rate limit" in detail.lower():
            hint = " Set GITHUB_TOKEN to raise the rate limit."
        if error.code == 404:
            hint = " Check the owner/repo name and that the repository is public (or pass a token)."
        raise GitHubError(f"GitHub API returned {error.code}: {detail}.{hint}") from error
    except urllib.error.URLError as error:
        raise GitHubError(f"Could not reach the GitHub API: {error.reason}") from error


def _next_link(headers: dict[str, str]) -> str | None:
    for part in headers.get("Link", "").split(","):
        if 'rel="next"' in part:
            return part.split(";")[0].strip().strip("<>")
    return None


def fetch_pull_requests(
    repo: str,
    *,
    state: str = "open",
    token: str | None = None,
    include_files: bool = False,
    api_root: str = API_ROOT,
) -> list[PullRequest]:
    """Fetch every pull request in ``owner/repo`` for the given state."""
    if repo.count("/") != 1 or not all(repo.split("/")):
        raise GitHubError(f"Expected a repository as owner/repo, got {repo!r}")

    query = urllib.parse.urlencode({"state": state, "per_page": 100})
    url: str | None = f"{api_root}/repos/{repo}/pulls?{query}"
    pull_requests: list[PullRequest] = []

    while url:
        payload, headers = _get(url, token)
        if not isinstance(payload, list):
            raise GitHubError("Unexpected response from the GitHub API")
        for item in payload:
            pr = PullRequest.from_github(item)
            if include_files:
                files = fetch_changed_files(repo, pr.number, token=token, api_root=api_root)
                pr = PullRequest(**{**pr.__dict__, "files": tuple(files)})
            pull_requests.append(pr)
        url = _next_link(headers)

    return pull_requests


def fetch_changed_files(
    repo: str, number: int, *, token: str | None = None, api_root: str = API_ROOT
) -> list[str]:
    url: str | None = f"{api_root}/repos/{repo}/pulls/{number}/files?per_page=100"
    filenames: list[str] = []
    while url:
        payload, headers = _get(url, token)
        if isinstance(payload, list):
            filenames.extend(item["filename"] for item in payload if "filename" in item)
        url = _next_link(headers)
    return filenames
