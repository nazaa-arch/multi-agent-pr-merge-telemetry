"""Zero-dependency GitHub REST API v3 client for fetching pull request telemetry."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from .models import PullRequest


class GitHubClientError(RuntimeError):
    """Raised when the GitHub API request fails or returns invalid data."""


def github_api_pr_to_model(raw_pr: dict[str, Any], repo: str) -> PullRequest:
    """Convert a GitHub REST API pull request payload into a PullRequest instance."""
    user = raw_pr.get("user") or {}
    author = str(user.get("login") or "unknown")
    merged_at = raw_pr.get("merged_at")
    raw_state = str(raw_pr.get("state") or "open").lower()
    state = "merged" if merged_at else ("closed" if raw_state == "closed" else "open")

    labels = tuple(
        str(lbl.get("name", "")).strip()
        for lbl in (raw_pr.get("labels") or [])
        if isinstance(lbl, dict) and lbl.get("name")
    )

    return PullRequest(
        id=f"{repo}#{raw_pr.get('number', 0)}",
        number=int(raw_pr.get("number", 0)),
        repo=repo,
        title=str(raw_pr.get("title") or ""),
        author=author,
        created_at=str(raw_pr.get("created_at") or ""),
        state=state,  # type: ignore[arg-type]
        merged_at=str(merged_at) if merged_at else None,
        closed_at=str(raw_pr["closed_at"]) if raw_pr.get("closed_at") else None,
        labels=labels,
        body=str(raw_pr.get("body") or ""),
        additions=int(raw_pr.get("additions") or 0),
        deletions=int(raw_pr.get("deletions") or 0),
        changed_files=int(raw_pr.get("changed_files") or 0),
        review_comments=int(raw_pr.get("review_comments") or 0),
        commits=int(raw_pr.get("commits") or 1),
    )


def fetch_repository_prs(
    repo: str,
    *,
    token: str | None = None,
    state: str = "all",
    max_pages: int = 3,
    per_page: int = 50,
    api_base: str = "https://api.github.com",
    timeout_seconds: float = 15.0,
) -> list[PullRequest]:
    """Fetch pull requests for `owner/repo` using GitHub REST API v3."""
    if "/" not in repo:
        raise ValueError(f"Expected 'owner/repo' format, got: {repo!r}")

    resolved_token = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "multi-agent-pr-merge-telemetry/0.1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if resolved_token:
        headers["Authorization"] = f"Bearer {resolved_token}"

    collected: list[PullRequest] = []
    base = api_base.rstrip("/")

    for page in range(1, max_pages + 1):
        query = urllib.parse.urlencode(
            {
                "state": state,
                "sort": "updated",
                "direction": "desc",
                "per_page": str(per_page),
                "page": str(page),
            }
        )
        url = f"{base}/repos/{repo}/pulls?{query}"
        req = urllib.request.Request(url, headers=headers, method="GET")

        try:
            with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise GitHubClientError(
                f"GitHub API HTTP {exc.code} for {repo}: {detail}"
            ) from exc
        except urllib.error.URLError as exc:
            raise GitHubClientError(
                f"Network error fetching {repo}: {exc.reason}"
            ) from exc

        if not isinstance(payload, list):
            raise GitHubClientError(
                f"Unexpected GitHub API payload type for {repo}: {type(payload).__name__}"
            )

        if not payload:
            break

        for item in payload:
            collected.append(github_api_pr_to_model(item, repo))

        if len(payload) < per_page:
            break

    return collected
