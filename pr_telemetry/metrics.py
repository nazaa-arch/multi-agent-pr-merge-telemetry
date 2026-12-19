"""Telemetry calculation engine for agent-vs-human PRs, team activity, and time-to-merge."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import math
from statistics import mean, median
from typing import Iterable

from .classifier import enrich_pull_request
from .models import (
    AgentTeamMetrics,
    BenchmarkComparison,
    DailyTrendPoint,
    PullRequest,
    RepositoryMetrics,
    TelemetryReport,
    TimeToMergeStats,
)

# Reference Anthropic multi-agent findings (AIToolsRecap, Dec 16 2026):
# - 72% of agents work in teams of 10+ agents
# - 90%+ of agent-generated code gets merged
BENCHMARK_LARGE_TEAM_SHARE_PCT = 72.0
BENCHMARK_AGENT_MERGE_RATE_PCT = 90.0
DEFAULT_LARGE_TEAM_THRESHOLD = 10


def _pct(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round((numerator / denominator) * 100.0, 1)


def _percentile(sorted_values: list[float], p: float) -> float:
    """Compute linear-interpolated percentile p (0..100) from a sorted non-empty list."""
    if len(sorted_values) == 1:
        return round(sorted_values[0], 2)
    rank = (p / 100.0) * (len(sorted_values) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return round(sorted_values[low], 2)
    fraction = rank - low
    interpolated = sorted_values[low] + fraction * (sorted_values[high] - sorted_values[low])
    return round(interpolated, 2)


def compute_time_to_merge_stats(prs: Iterable[PullRequest]) -> TimeToMergeStats:
    """Compute mean, median, p90, min, and max time-to-merge in hours."""
    durations = sorted(
        ttm for pr in prs if (ttm := pr.time_to_merge_hours) is not None
    )
    if not durations:
        return TimeToMergeStats(
            count=0,
            mean_hours=None,
            median_hours=None,
            p90_hours=None,
            min_hours=None,
            max_hours=None,
        )

    return TimeToMergeStats(
        count=len(durations),
        mean_hours=round(mean(durations), 2),
        median_hours=round(median(durations), 2),
        p90_hours=_percentile(durations, 90.0),
        min_hours=round(durations[0], 2),
        max_hours=round(durations[-1], 2),
    )


def compute_telemetry_report(
    pull_requests: Iterable[PullRequest],
    *,
    large_team_threshold: int = DEFAULT_LARGE_TEAM_THRESHOLD,
    extra_agent_patterns: tuple[str, ...] = (),
    generated_at: str | None = None,
) -> TelemetryReport:
    """Build a full TelemetryReport from a collection of PullRequest objects."""
    enriched = [
        enrich_pull_request(pr, extra_agent_patterns=extra_agent_patterns)
        for pr in pull_requests
    ]

    agent_prs = [pr for pr in enriched if pr.author_type == "agent"]
    human_prs = [pr for pr in enriched if pr.author_type == "human"]

    total_count = len(enriched)
    agent_count = len(agent_prs)
    human_count = len(human_prs)

    ratio: float | None = (
        round(agent_count / human_count, 2) if human_count > 0 else None
    )

    agent_merged = [pr for pr in agent_prs if pr.is_merged]
    human_merged = [pr for pr in human_prs if pr.is_merged]

    agent_merge_rate = _pct(len(agent_merged), agent_count)
    human_merge_rate = _pct(len(human_merged), human_count)
    overall_merge_rate = _pct(len(agent_merged) + len(human_merged), total_count)

    large_team_prs = [
        pr
        for pr in agent_prs
        if (pr.agent_team_size or 1) >= large_team_threshold
    ]
    small_or_solo_prs = [
        pr
        for pr in agent_prs
        if (pr.agent_team_size or 1) < large_team_threshold
    ]
    large_team_share_pct = _pct(len(large_team_prs), agent_count)

    # Multi-agent team breakdown
    teams_bucket: dict[str, list[PullRequest]] = defaultdict(list)
    for pr in agent_prs:
        team_key = pr.agent_team_id or f"solo:{pr.author}"
        teams_bucket[team_key].append(pr)

    team_metrics: list[AgentTeamMetrics] = []
    for team_id, prs in teams_bucket.items():
        observed_sizes = [pr.agent_team_size for pr in prs if pr.agent_team_size]
        inferred_size = max(observed_sizes) if observed_sizes else len({pr.author for pr in prs})
        merged_count = sum(1 for pr in prs if pr.is_merged)
        open_count = sum(1 for pr in prs if pr.state == "open" and not pr.is_merged)
        closed_unmerged_count = len(prs) - merged_count - open_count
        avg_comments = round(
            mean(pr.review_comments for pr in prs), 1
        ) if prs else 0.0
        lines_changed = sum(pr.additions + pr.deletions for pr in prs)
        roles = sorted({pr.agent_role for pr in prs if pr.agent_role})
        repos = sorted({pr.repo for pr in prs})

        team_metrics.append(
            AgentTeamMetrics(
                team_id=team_id,
                team_size=inferred_size,
                is_large_team=inferred_size >= large_team_threshold,
                total_prs=len(prs),
                merged_prs=merged_count,
                open_prs=open_count,
                closed_unmerged_prs=closed_unmerged_count,
                merge_rate_pct=_pct(merged_count, len(prs)),
                avg_review_comments=avg_comments,
                total_lines_changed=lines_changed,
                time_to_merge=compute_time_to_merge_stats(prs),
                roles=roles,
                repos=repos,
            )
        )

    team_metrics.sort(key=lambda item: (-item.total_prs, -item.team_size, item.team_id))

    # Repository breakdown
    repo_bucket: dict[str, list[PullRequest]] = defaultdict(list)
    for pr in enriched:
        repo_bucket[pr.repo].append(pr)

    repo_metrics: list[RepositoryMetrics] = []
    for repo_name, prs in sorted(repo_bucket.items()):
        r_agent = [pr for pr in prs if pr.author_type == "agent"]
        r_human = [pr for pr in prs if pr.author_type == "human"]
        r_agent_merged = sum(1 for pr in r_agent if pr.is_merged)
        r_human_merged = sum(1 for pr in r_human if pr.is_merged)
        r_agent_ttm = compute_time_to_merge_stats(r_agent).median_hours
        r_human_ttm = compute_time_to_merge_stats(r_human).median_hours
        repo_metrics.append(
            RepositoryMetrics(
                repo=repo_name,
                total_prs=len(prs),
                agent_prs=len(r_agent),
                human_prs=len(r_human),
                agent_pr_share_pct=_pct(len(r_agent), len(prs)),
                agent_merge_rate_pct=_pct(r_agent_merged, len(r_agent)),
                human_merge_rate_pct=_pct(r_human_merged, len(r_human)),
                agent_median_ttm_hours=r_agent_ttm,
                human_median_ttm_hours=r_human_ttm,
            )
        )

    # Daily trend buckets
    trend_map: dict[str, dict[str, int]] = defaultdict(
        lambda: {
            "agent_opened": 0,
            "human_opened": 0,
            "agent_merged": 0,
            "human_merged": 0,
        }
    )
    for pr in enriched:
        created_day = pr.created_at[:10] if len(pr.created_at) >= 10 else ""
        if created_day:
            if pr.author_type == "agent":
                trend_map[created_day]["agent_opened"] += 1
            else:
                trend_map[created_day]["human_opened"] += 1
        if pr.merged_at and len(pr.merged_at) >= 10:
            merged_day = pr.merged_at[:10]
            if pr.author_type == "agent":
                trend_map[merged_day]["agent_merged"] += 1
            else:
                trend_map[merged_day]["human_merged"] += 1

    daily_trend = [
        DailyTrendPoint(
            date=day,
            agent_opened=counts["agent_opened"],
            human_opened=counts["human_opened"],
            agent_merged=counts["agent_merged"],
            human_merged=counts["human_merged"],
        )
        for day, counts in sorted(trend_map.items())
    ]

    benchmarks = BenchmarkComparison(
        benchmark_large_team_agent_share_pct=BENCHMARK_LARGE_TEAM_SHARE_PCT,
        observed_large_team_agent_share_pct=large_team_share_pct,
        large_team_share_delta_pct=round(
            large_team_share_pct - BENCHMARK_LARGE_TEAM_SHARE_PCT, 1
        ),
        benchmark_agent_merge_rate_pct=BENCHMARK_AGENT_MERGE_RATE_PCT,
        observed_agent_merge_rate_pct=agent_merge_rate,
        agent_merge_rate_delta_pct=round(
            agent_merge_rate - BENCHMARK_AGENT_MERGE_RATE_PCT, 1
        ),
        large_team_threshold=large_team_threshold,
    )

    sorted_prs = sorted(enriched, key=lambda pr: pr.created_at, reverse=True)
    report_timestamp = generated_at or datetime.now(timezone.utc).isoformat().replace(
        "+00:00", "Z"
    )

    return TelemetryReport(
        generated_at=report_timestamp,
        total_prs=total_count,
        agent_prs=agent_count,
        human_prs=human_count,
        agent_vs_human_ratio=ratio,
        agent_share_pct=_pct(agent_count, total_count),
        human_share_pct=_pct(human_count, total_count),
        agent_merged_prs=len(agent_merged),
        human_merged_prs=len(human_merged),
        agent_merge_rate_pct=agent_merge_rate,
        human_merge_rate_pct=human_merge_rate,
        overall_merge_rate_pct=overall_merge_rate,
        large_team_agent_prs=len(large_team_prs),
        small_or_solo_agent_prs=len(small_or_solo_prs),
        large_team_agent_share_pct=large_team_share_pct,
        overall_ttm=compute_time_to_merge_stats(enriched),
        agent_ttm=compute_time_to_merge_stats(agent_prs),
        human_ttm=compute_time_to_merge_stats(human_prs),
        large_team_ttm=compute_time_to_merge_stats(large_team_prs),
        solo_or_small_team_ttm=compute_time_to_merge_stats(small_or_solo_prs),
        teams=team_metrics,
        repositories=repo_metrics,
        daily_trend=daily_trend,
        benchmarks=benchmarks,
        pull_requests=[pr.to_dict() for pr in sorted_prs],
    )
