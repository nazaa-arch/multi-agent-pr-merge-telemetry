"""PR author classification (AI agent vs human) and multi-agent team extraction."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .models import AuthorType, PullRequest

DEFAULT_AGENT_AUTHOR_PATTERNS: tuple[str, ...] = (
    r"\[bot\]$",
    r"^claude[-_]",
    r"^anthropic[-_]",
    r"^devin([-_]|$)",
    r"^copilot([-_]|$)",
    r"^codex([-_]|$)",
    r"^cursor[-_]agent",
    r"^sweep[-_]ai",
    r"^jules([-_]|$)",
    r"^openhands([-_]|$)",
    r"^coderabbit",
    r"^dependabot",
    r"^renovate",
    r"[-_]agent$",
    r"[-_]bot$",
)

AGENT_LABELS: frozenset[str] = frozenset(
    {
        "agent",
        "agent-authored",
        "ai-agent",
        "multi-agent",
        "autonomous-agent",
        "bot",
        "claude-code",
        "swarm",
    }
)

HUMAN_OVERRIDE_LABELS: frozenset[str] = frozenset({"human-authored", "manual-pr"})

_TEAM_ID_RE = re.compile(
    r"(?:agent[_-]?team|swarm|team)[=:]\s*([A-Za-z0-9_.-]+)", re.IGNORECASE
)
_TEAM_SIZE_RE = re.compile(
    r"(?:team[_-]?size|swarm[_-]?size|agents)[=:]\s*(\d+)", re.IGNORECASE
)
_ROLE_RE = re.compile(r"(?:agent[_-]?role|role)[=:]\s*([A-Za-z0-9_.-]+)", re.IGNORECASE)
_CO_AUTHORED_AGENT_RE = re.compile(
    r"Co-authored-by:\s*.*?(claude|devin|copilot|codex|cursor|agent|bot)", re.IGNORECASE
)


@dataclass(frozen=True)
class ClassificationResult:
    """Resolved classification and team attribution for a pull request."""

    author_type: AuthorType
    agent_team_id: str | None
    agent_team_size: int | None
    agent_role: str | None
    confidence_reasons: tuple[str, ...]


def classify_pull_request(
    pr: PullRequest,
    extra_agent_patterns: tuple[str, ...] = (),
) -> ClassificationResult:
    """Classify a pull request as agent- or human-authored and infer multi-agent team metadata."""
    reasons: list[str] = []
    lower_labels = {lbl.lower() for lbl in pr.labels}
    author_lower = pr.author.lower().strip()

    # 1. Explicit author_type field takes precedence unless unset.
    author_type: AuthorType | None = pr.author_type
    if author_type is not None:
        reasons.append(f"explicit_author_type:{author_type}")

    # 2. Label overrides and signals.
    if author_type is None and (lower_labels & HUMAN_OVERRIDE_LABELS):
        author_type = "human"
        reasons.append("human_override_label")

    if author_type is None and (lower_labels & AGENT_LABELS):
        author_type = "agent"
        reasons.append("agent_label")

    # 3. Author handle patterns.
    patterns = DEFAULT_AGENT_AUTHOR_PATTERNS + extra_agent_patterns
    if author_type is None:
        for pattern in patterns:
            if re.search(pattern, author_lower):
                author_type = "agent"
                reasons.append(f"author_pattern:{pattern}")
                break

    # 4. PR body / co-authored trailer hints.
    if author_type is None and pr.body:
        if _CO_AUTHORED_AGENT_RE.search(pr.body):
            author_type = "agent"
            reasons.append("co_authored_agent_trailer")

    # 5. Agent team attribution implies agent authorship if still unknown.
    team_id = pr.agent_team_id
    team_size = pr.agent_team_size
    role = pr.agent_role

    search_blob = "\n".join([*pr.labels, pr.title, pr.body])
    if team_id is None:
        match = _TEAM_ID_RE.search(search_blob)
        if match:
            team_id = match.group(1)
            reasons.append("extracted_team_id")

    if team_size is None:
        match = _TEAM_SIZE_RE.search(search_blob)
        if match:
            parsed_size = int(match.group(1))
            if parsed_size > 0:
                team_size = parsed_size
                reasons.append("extracted_team_size")

    if role is None:
        match = _ROLE_RE.search(search_blob)
        if match:
            role = match.group(1)

    if author_type is None:
        if team_id is not None or team_size is not None:
            author_type = "agent"
            reasons.append("team_metadata_signal")
        else:
            author_type = "human"
            reasons.append("default_human")

    if author_type == "human":
        team_id = None
        team_size = None
        role = None
    else:
        if team_id and team_size is None:
            team_size = 1
        elif team_size and not team_id:
            team_id = f"swarm-{pr.repo.split('/')[-1]}"

    return ClassificationResult(
        author_type=author_type,
        agent_team_id=team_id,
        agent_team_size=team_size,
        agent_role=role,
        confidence_reasons=tuple(reasons),
    )


def enrich_pull_request(
    pr: PullRequest,
    extra_agent_patterns: tuple[str, ...] = (),
) -> PullRequest:
    """Return a copy of PullRequest populated with classified author_type and team fields."""
    result = classify_pull_request(pr, extra_agent_patterns=extra_agent_patterns)
    return PullRequest(
        id=pr.id,
        number=pr.number,
        repo=pr.repo,
        title=pr.title,
        author=pr.author,
        created_at=pr.created_at,
        state=pr.state,
        merged_at=pr.merged_at,
        closed_at=pr.closed_at,
        labels=pr.labels,
        body=pr.body,
        additions=pr.additions,
        deletions=pr.deletions,
        changed_files=pr.changed_files,
        review_comments=pr.review_comments,
        commits=pr.commits,
        author_type=result.author_type,
        agent_team_id=result.agent_team_id,
        agent_team_size=result.agent_team_size,
        agent_role=result.agent_role,
    )
