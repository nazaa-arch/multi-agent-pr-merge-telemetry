"""Data models for multi-agent PR merge and team telemetry."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Literal

AuthorType = Literal["agent", "human"]
PRState = Literal["open", "closed", "merged"]


def parse_iso_timestamp(value: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp string (supporting trailing 'Z') into a UTC-aware datetime."""
    if not value:
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    return datetime.fromisoformat(normalized)


@dataclass(frozen=True)
class PullRequest:
    """Normalized representation of a GitHub pull request with agent telemetry metadata."""

    id: str
    number: int
    repo: str
    title: str
    author: str
    created_at: str
    state: PRState = "open"
    merged_at: str | None = None
    closed_at: str | None = None
    labels: tuple[str, ...] = ()
    body: str = ""
    additions: int = 0
    deletions: int = 0
    changed_files: int = 0
    review_comments: int = 0
    commits: int = 1
    author_type: AuthorType | None = None
    agent_team_id: str | None = None
    agent_team_size: int | None = None
    agent_role: str | None = None

    @property
    def is_merged(self) -> bool:
        return self.state == "merged" or self.merged_at is not None

    @property
    def time_to_merge_hours(self) -> float | None:
        """Return hours elapsed between PR creation and merge, or None if unmerged."""
        if not self.merged_at:
            return None
        created = parse_iso_timestamp(self.created_at)
        merged = parse_iso_timestamp(self.merged_at)
        if created is None or merged is None:
            return None
        delta_seconds = (merged - created).total_seconds()
        return max(0.0, round(delta_seconds / 3600.0, 2))

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> PullRequest:
        """Create a PullRequest from a JSON-compatible dictionary."""
        state_raw = str(raw.get("state", "open")).lower()
        merged_at = raw.get("merged_at")
        if merged_at and state_raw == "closed":
            state: PRState = "merged"
        elif state_raw in ("open", "closed", "merged"):
            state = state_raw  # type: ignore[assignment]
        else:
            state = "merged" if merged_at else "open"

        raw_labels = raw.get("labels") or []
        labels = tuple(
            str(lbl["name"] if isinstance(lbl, dict) else lbl).strip()
            for lbl in raw_labels
            if lbl
        )

        team_size_val = raw.get("agent_team_size")
        team_size = int(team_size_val) if team_size_val is not None else None

        author_type_raw = raw.get("author_type")
        author_type: AuthorType | None = (
            author_type_raw if author_type_raw in ("agent", "human") else None
        )

        return cls(
            id=str(raw.get("id") or f"{raw.get('repo', 'unknown')}#{raw.get('number', 0)}"),
            number=int(raw.get("number", 0)),
            repo=str(raw.get("repo", "unknown/repo")),
            title=str(raw.get("title", "")),
            author=str(raw.get("author", "unknown")),
            created_at=str(raw.get("created_at", "")),
            state=state,
            merged_at=str(merged_at) if merged_at else None,
            closed_at=str(raw["closed_at"]) if raw.get("closed_at") else None,
            labels=labels,
            body=str(raw.get("body") or ""),
            additions=int(raw.get("additions", 0)),
            deletions=int(raw.get("deletions", 0)),
            changed_files=int(raw.get("changed_files", 0)),
            review_comments=int(raw.get("review_comments", 0)),
            commits=int(raw.get("commits", 1)),
            author_type=author_type,
            agent_team_id=str(raw["agent_team_id"]) if raw.get("agent_team_id") else None,
            agent_team_size=team_size,
            agent_role=str(raw["agent_role"]) if raw.get("agent_role") else None,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary."""
        data = asdict(self)
        data["labels"] = list(self.labels)
        data["time_to_merge_hours"] = self.time_to_merge_hours
        return data


@dataclass(frozen=True)
class TimeToMergeStats:
    """Summary statistics for time-to-merge in hours."""

    count: int
    mean_hours: float | None
    median_hours: float | None
    p90_hours: float | None
    min_hours: float | None
    max_hours: float | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AgentTeamMetrics:
    """Telemetry metrics for a single multi-agent team."""

    team_id: str
    team_size: int
    is_large_team: bool
    total_prs: int
    merged_prs: int
    open_prs: int
    closed_unmerged_prs: int
    merge_rate_pct: float
    avg_review_comments: float
    total_lines_changed: int
    time_to_merge: TimeToMergeStats
    roles: list[str] = field(default_factory=list)
    repos: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["time_to_merge"] = self.time_to_merge.to_dict()
        return data


@dataclass(frozen=True)
class RepositoryMetrics:
    """Per-repository breakdown of agent vs human PR telemetry."""

    repo: str
    total_prs: int
    agent_prs: int
    human_prs: int
    agent_pr_share_pct: float
    agent_merge_rate_pct: float
    human_merge_rate_pct: float
    agent_median_ttm_hours: float | None
    human_median_ttm_hours: float | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DailyTrendPoint:
    """Daily PR activity bucket for time-series charts."""

    date: str
    agent_opened: int
    human_opened: int
    agent_merged: int
    human_merged: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BenchmarkComparison:
    """Comparison against Anthropic multi-agent reference benchmarks."""

    benchmark_large_team_agent_share_pct: float
    observed_large_team_agent_share_pct: float
    large_team_share_delta_pct: float
    benchmark_agent_merge_rate_pct: float
    observed_agent_merge_rate_pct: float
    agent_merge_rate_delta_pct: float
    large_team_threshold: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TelemetryReport:
    """Complete telemetry report ready for CLI output or dashboard consumption."""

    generated_at: str
    total_prs: int
    agent_prs: int
    human_prs: int
    agent_vs_human_ratio: float | None
    agent_share_pct: float
    human_share_pct: float
    agent_merged_prs: int
    human_merged_prs: int
    agent_merge_rate_pct: float
    human_merge_rate_pct: float
    overall_merge_rate_pct: float
    large_team_agent_prs: int
    small_or_solo_agent_prs: int
    large_team_agent_share_pct: float
    overall_ttm: TimeToMergeStats
    agent_ttm: TimeToMergeStats
    human_ttm: TimeToMergeStats
    large_team_ttm: TimeToMergeStats
    solo_or_small_team_ttm: TimeToMergeStats
    teams: list[AgentTeamMetrics]
    repositories: list[RepositoryMetrics]
    daily_trend: list[DailyTrendPoint]
    benchmarks: BenchmarkComparison
    pull_requests: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "generated_at": self.generated_at,
            "total_prs": self.total_prs,
            "agent_prs": self.agent_prs,
            "human_prs": self.human_prs,
            "agent_vs_human_ratio": self.agent_vs_human_ratio,
            "agent_share_pct": self.agent_share_pct,
            "human_share_pct": self.human_share_pct,
            "agent_merged_prs": self.agent_merged_prs,
            "human_merged_prs": self.human_merged_prs,
            "agent_merge_rate_pct": self.agent_merge_rate_pct,
            "human_merge_rate_pct": self.human_merge_rate_pct,
            "overall_merge_rate_pct": self.overall_merge_rate_pct,
            "large_team_agent_prs": self.large_team_agent_prs,
            "small_or_solo_agent_prs": self.small_or_solo_agent_prs,
            "large_team_agent_share_pct": self.large_team_agent_share_pct,
            "overall_ttm": self.overall_ttm.to_dict(),
            "agent_ttm": self.agent_ttm.to_dict(),
            "human_ttm": self.human_ttm.to_dict(),
            "large_team_ttm": self.large_team_ttm.to_dict(),
            "solo_or_small_team_ttm": self.solo_or_small_team_ttm.to_dict(),
            "teams": [t.to_dict() for t in self.teams],
            "repositories": [r.to_dict() for r in self.repositories],
            "daily_trend": [d.to_dict() for d in self.daily_trend],
            "benchmarks": self.benchmarks.to_dict(),
            "pull_requests": self.pull_requests,
        }
