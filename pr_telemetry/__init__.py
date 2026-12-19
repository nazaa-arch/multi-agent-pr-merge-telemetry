"""Multi-Agent PR Merge & Team Telemetry Tracker (zero-dependency Python core)."""

from .classifier import ClassificationResult, classify_pull_request, enrich_pull_request
from .github_client import GitHubClientError, fetch_repository_prs, github_api_pr_to_model
from .metrics import (
    BENCHMARK_AGENT_MERGE_RATE_PCT,
    BENCHMARK_LARGE_TEAM_SHARE_PCT,
    DEFAULT_LARGE_TEAM_THRESHOLD,
    compute_telemetry_report,
    compute_time_to_merge_stats,
)
from .models import (
    AgentTeamMetrics,
    BenchmarkComparison,
    DailyTrendPoint,
    PullRequest,
    RepositoryMetrics,
    TelemetryReport,
    TimeToMergeStats,
)
from .sample_data import (
    generate_sample_pull_requests,
    load_pull_requests_from_json,
    write_sample_dataset,
)

__all__ = [
    "AgentTeamMetrics",
    "BENCHMARK_AGENT_MERGE_RATE_PCT",
    "BENCHMARK_LARGE_TEAM_SHARE_PCT",
    "BenchmarkComparison",
    "ClassificationResult",
    "DEFAULT_LARGE_TEAM_THRESHOLD",
    "DailyTrendPoint",
    "GitHubClientError",
    "PullRequest",
    "RepositoryMetrics",
    "TelemetryReport",
    "TimeToMergeStats",
    "classify_pull_request",
    "compute_telemetry_report",
    "compute_time_to_merge_stats",
    "enrich_pull_request",
    "fetch_repository_prs",
    "generate_sample_pull_requests",
    "github_api_pr_to_model",
    "load_pull_requests_from_json",
    "write_sample_dataset",
]
