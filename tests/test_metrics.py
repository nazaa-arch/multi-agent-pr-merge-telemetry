"""Unit tests for PR telemetry metrics, time-to-merge stats, and benchmark comparisons."""

from __future__ import annotations

import json
import unittest

from pr_telemetry.metrics import (
    BENCHMARK_AGENT_MERGE_RATE_PCT,
    BENCHMARK_LARGE_TEAM_SHARE_PCT,
    compute_telemetry_report,
    compute_time_to_merge_stats,
)
from pr_telemetry.models import PullRequest
from pr_telemetry.sample_data import generate_sample_pull_requests


class TestMetrics(unittest.TestCase):
    def test_pull_request_time_to_merge_and_state_normalization(self) -> None:
        merged_pr = PullRequest.from_dict(
            {
                "number": 10,
                "repo": "acme/core",
                "title": "feat: add cache",
                "author": "claude-01",
                "created_at": "2026-12-10T08:00:00Z",
                "merged_at": "2026-12-10T09:30:00Z",
                "state": "closed",
                "labels": [{"name": "agent-authored"}, "fast-track"],
            }
        )
        self.assertEqual(merged_pr.state, "merged")
        self.assertTrue(merged_pr.is_merged)
        self.assertEqual(merged_pr.time_to_merge_hours, 1.5)
        self.assertEqual(merged_pr.labels, ("agent-authored", "fast-track"))

        open_pr = PullRequest.from_dict(
            {
                "number": 11,
                "repo": "acme/core",
                "title": "wip",
                "author": "alice",
                "created_at": "2026-12-10T08:00:00Z",
                "state": "open",
            }
        )
        self.assertFalse(open_pr.is_merged)
        self.assertIsNone(open_pr.time_to_merge_hours)

        # Negative clock skew should clamp to 0.0
        skewed_pr = PullRequest.from_dict(
            {
                "number": 12,
                "repo": "acme/core",
                "title": "skew",
                "author": "alice",
                "created_at": "2026-12-10T10:00:00Z",
                "merged_at": "2026-12-10T09:55:00Z",
                "state": "merged",
            }
        )
        self.assertEqual(skewed_pr.time_to_merge_hours, 0.0)

    def test_compute_time_to_merge_stats_empty_single_and_multi(self) -> None:
        empty = compute_time_to_merge_stats([])
        self.assertEqual(empty.count, 0)
        self.assertIsNone(empty.mean_hours)
        self.assertIsNone(empty.median_hours)
        self.assertIsNone(empty.p90_hours)

        single_pr = PullRequest.from_dict(
            {
                "number": 1,
                "repo": "acme/core",
                "title": "single",
                "author": "claude-01",
                "created_at": "2026-12-10T00:00:00Z",
                "merged_at": "2026-12-10T02:00:00Z",
                "state": "merged",
            }
        )
        single_stats = compute_time_to_merge_stats([single_pr])
        self.assertEqual(single_stats.count, 1)
        self.assertEqual(single_stats.mean_hours, 2.0)
        self.assertEqual(single_stats.median_hours, 2.0)
        self.assertEqual(single_stats.p90_hours, 2.0)
        self.assertEqual(single_stats.min_hours, 2.0)
        self.assertEqual(single_stats.max_hours, 2.0)

        # Durations: 1.0, 2.0, 3.0, 4.0, 10.0 hours
        hours_list = [1, 2, 3, 4, 10]
        prs = [
            PullRequest.from_dict(
                {
                    "number": i,
                    "repo": "acme/core",
                    "title": f"pr-{i}",
                    "author": "claude-01",
                    "created_at": "2026-12-10T00:00:00Z",
                    "merged_at": f"2026-12-10T{h:02d}:00:00Z",
                    "state": "merged",
                }
            )
            for i, h in enumerate(hours_list, start=1)
        ]
        stats = compute_time_to_merge_stats(prs)
        self.assertEqual(stats.count, 5)
        self.assertEqual(stats.mean_hours, 4.0)
        self.assertEqual(stats.median_hours, 3.0)
        self.assertEqual(stats.p90_hours, 7.6)
        self.assertEqual(stats.min_hours, 1.0)
        self.assertEqual(stats.max_hours, 10.0)

    def test_sample_dataset_telemetry_report(self) -> None:
        prs = generate_sample_pull_requests()
        report = compute_telemetry_report(prs, generated_at="2026-12-19T12:00:00Z")

        self.assertEqual(report.generated_at, "2026-12-19T12:00:00Z")
        self.assertEqual(report.total_prs, 26)
        self.assertEqual(report.agent_prs, 20)
        self.assertEqual(report.human_prs, 6)
        self.assertEqual(report.agent_vs_human_ratio, 3.33)
        self.assertEqual(report.agent_share_pct, 76.9)
        self.assertEqual(report.human_share_pct, 23.1)

        self.assertEqual(report.agent_merged_prs, 18)
        self.assertEqual(report.human_merged_prs, 4)
        self.assertEqual(report.agent_merge_rate_pct, 90.0)
        self.assertEqual(report.human_merge_rate_pct, 66.7)
        self.assertEqual(report.overall_merge_rate_pct, 84.6)

        self.assertEqual(report.large_team_agent_prs, 16)
        self.assertEqual(report.small_or_solo_agent_prs, 4)
        self.assertEqual(report.large_team_agent_share_pct, 80.0)

        # Benchmark comparisons
        self.assertEqual(
            report.benchmarks.benchmark_large_team_agent_share_pct,
            BENCHMARK_LARGE_TEAM_SHARE_PCT,
        )
        self.assertEqual(report.benchmarks.large_team_share_delta_pct, 8.0)
        self.assertEqual(
            report.benchmarks.benchmark_agent_merge_rate_pct,
            BENCHMARK_AGENT_MERGE_RATE_PCT,
        )
        self.assertEqual(report.benchmarks.agent_merge_rate_delta_pct, 0.0)

        # Teams ordered by total PRs descending
        self.assertEqual(report.teams[0].team_id, "swarm-core-14")
        self.assertEqual(report.teams[0].total_prs, 8)
        self.assertEqual(report.teams[0].merge_rate_pct, 100.0)
        self.assertTrue(report.teams[0].is_large_team)
        self.assertIn("planner", report.teams[0].roles)

        # Repositories breakdown
        repo_names = [r.repo for r in report.repositories]
        self.assertEqual(
            repo_names,
            [
                "acme/agent-orchestrator",
                "acme/telemetry-pipeline",
                "acme/web-console",
            ],
        )

        # Daily trend chronologically sorted and sums match totals
        dates = [d.date for d in report.daily_trend]
        self.assertEqual(dates, sorted(dates))
        self.assertEqual(sum(d.agent_opened for d in report.daily_trend), 20)
        self.assertEqual(sum(d.human_opened for d in report.daily_trend), 6)
        self.assertEqual(sum(d.agent_merged for d in report.daily_trend), 18)
        self.assertEqual(sum(d.human_merged for d in report.daily_trend), 4)

        # Agents merge faster than humans in sample data
        self.assertIsNotNone(report.agent_ttm.median_hours)
        self.assertIsNotNone(report.human_ttm.median_hours)
        assert report.agent_ttm.median_hours is not None
        assert report.human_ttm.median_hours is not None
        self.assertLess(report.agent_ttm.median_hours, report.human_ttm.median_hours)

        # Full report serializes cleanly to JSON
        serialized = json.dumps(report.to_dict())
        parsed = json.loads(serialized)
        self.assertEqual(parsed["total_prs"], 26)
        self.assertEqual(len(parsed["pull_requests"]), 26)

    def test_empty_and_all_agent_edge_cases(self) -> None:
        empty_report = compute_telemetry_report([])
        self.assertEqual(empty_report.total_prs, 0)
        self.assertIsNone(empty_report.agent_vs_human_ratio)
        self.assertEqual(empty_report.agent_merge_rate_pct, 0.0)
        self.assertEqual(empty_report.teams, [])
        self.assertEqual(empty_report.repositories, [])

        solo_agent_pr = PullRequest.from_dict(
            {
                "number": 1,
                "repo": "acme/solo",
                "title": "feat: auto",
                "author": "claude-bot",
                "created_at": "2026-12-10T10:00:00Z",
                "merged_at": "2026-12-10T11:00:00Z",
                "state": "merged",
                "agent_team_id": "squad-4",
                "agent_team_size": 4,
            }
        )
        report = compute_telemetry_report([solo_agent_pr], large_team_threshold=4)
        self.assertIsNone(report.agent_vs_human_ratio)
        self.assertEqual(report.large_team_agent_prs, 1)
        self.assertEqual(report.large_team_agent_share_pct, 100.0)
        self.assertTrue(report.teams[0].is_large_team)


if __name__ == "__main__":
    unittest.main()
