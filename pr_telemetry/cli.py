"""Command-line interface for multi-agent PR merge and team telemetry."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from .github_client import fetch_repository_prs
from .metrics import DEFAULT_LARGE_TEAM_THRESHOLD, compute_telemetry_report
from .models import PullRequest, TelemetryReport
from .sample_data import (
    generate_sample_pull_requests,
    load_pull_requests_from_json,
    write_sample_dataset,
)


def _fmt_hours(value: float | None) -> str:
    return f"{value:.2f}h" if value is not None else "n/a"


def format_text_report(report: TelemetryReport) -> str:
    """Render a human-readable terminal summary of a TelemetryReport."""
    b = report.benchmarks
    ratio_text = (
        f"{report.agent_vs_human_ratio:.2f}:1"
        if report.agent_vs_human_ratio is not None
        else "n/a (0 human PRs)"
    )

    lines = [
        "=== Multi-Agent PR Merge & Team Telemetry ===",
        f"Generated At            : {report.generated_at}",
        f"Total Pull Requests     : {report.total_prs}",
        f"Agent PRs / Human PRs   : {report.agent_prs} ({report.agent_share_pct:.1f}%) / "
        f"{report.human_prs} ({report.human_share_pct:.1f}%)",
        f"Agent-to-Human Ratio    : {ratio_text}",
        f"Agent Merge Rate        : {report.agent_merge_rate_pct:.1f}% "
        f"({report.agent_merged_prs}/{report.agent_prs}) "
        f"[Benchmark >= {b.benchmark_agent_merge_rate_pct:.0f}%, delta {b.agent_merge_rate_delta_pct:+.1f}%]",
        f"Human Merge Rate        : {report.human_merge_rate_pct:.1f}% "
        f"({report.human_merged_prs}/{report.human_prs})",
        f"Agents in {b.large_team_threshold}+ Teams     : {report.large_team_agent_share_pct:.1f}% "
        f"({report.large_team_agent_prs}/{report.agent_prs}) "
        f"[Anthropic ref {b.benchmark_large_team_agent_share_pct:.0f}%, delta {b.large_team_share_delta_pct:+.1f}%]",
        "",
        "--- Time to Merge (hours) ---",
        f"Overall : median={_fmt_hours(report.overall_ttm.median_hours)} | "
        f"mean={_fmt_hours(report.overall_ttm.mean_hours)} | "
        f"p90={_fmt_hours(report.overall_ttm.p90_hours)} (n={report.overall_ttm.count})",
        f"Agents  : median={_fmt_hours(report.agent_ttm.median_hours)} | "
        f"mean={_fmt_hours(report.agent_ttm.mean_hours)} | "
        f"p90={_fmt_hours(report.agent_ttm.p90_hours)} (n={report.agent_ttm.count})",
        f"Humans  : median={_fmt_hours(report.human_ttm.median_hours)} | "
        f"mean={_fmt_hours(report.human_ttm.mean_hours)} | "
        f"p90={_fmt_hours(report.human_ttm.p90_hours)} (n={report.human_ttm.count})",
        f"{b.large_team_threshold}+ Team: median={_fmt_hours(report.large_team_ttm.median_hours)} | "
        f"mean={_fmt_hours(report.large_team_ttm.mean_hours)} | "
        f"p90={_fmt_hours(report.large_team_ttm.p90_hours)} (n={report.large_team_ttm.count})",
    ]

    if report.teams:
        lines.append("")
        lines.append("--- Multi-Agent Teams ---")
        lines.append(
            f"{'Team ID':<22} {'Size':>4} {'PRs':>4} {'Merged':>6} {'Rate':>7} {'Med TTM':>8}"
        )
        for team in report.teams:
            tag = "*" if team.is_large_team else " "
            lines.append(
                f"{team.team_id:<21}{tag} {team.team_size:>4} {team.total_prs:>4} "
                f"{team.merged_prs:>6} {team.merge_rate_pct:>6.1f}% "
                f"{_fmt_hours(team.time_to_merge.median_hours):>8}"
            )

    if report.repositories:
        lines.append("")
        lines.append("--- Repositories ---")
        lines.append(
            f"{'Repository':<28} {'Total':>5} {'Agent%':>7} {'Ag Merge':>8} {'Hu Merge':>8}"
        )
        for repo in report.repositories:
            lines.append(
                f"{repo.repo:<28} {repo.total_prs:>5} {repo.agent_pr_share_pct:>6.1f}% "
                f"{repo.agent_merge_rate_pct:>7.1f}% {repo.human_merge_rate_pct:>7.1f}%"
            )

    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pr-telemetry",
        description="Track agent-vs-human PR ratios, multi-agent team activity, and time-to-merge.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # analyze
    analyze = subparsers.add_parser(
        "analyze",
        help="Analyze PR telemetry from JSON input, live GitHub repos, or built-in sample data.",
    )
    analyze.add_argument(
        "--input",
        type=Path,
        help="Path to a JSON file containing pull request records.",
    )
    analyze.add_argument(
        "--repo",
        action="append",
        default=[],
        help="GitHub repository in 'owner/name' format (repeatable).",
    )
    analyze.add_argument(
        "--token",
        help="GitHub personal access token (falls back to GITHUB_TOKEN env var).",
    )
    analyze.add_argument(
        "--max-pages",
        type=int,
        default=2,
        help="Max API pages to fetch per repository (default: 2).",
    )
    analyze.add_argument(
        "--sample",
        action="store_true",
        help="Use the built-in multi-agent sample PR dataset.",
    )
    analyze.add_argument(
        "--large-team-threshold",
        type=int,
        default=DEFAULT_LARGE_TEAM_THRESHOLD,
        help="Minimum agent count to classify a team as a large multi-agent team (default: 10).",
    )
    analyze.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )
    analyze.add_argument(
        "--out",
        type=Path,
        help="Optional output file path (writes report instead of stdout).",
    )

    # generate-sample
    gen = subparsers.add_parser(
        "generate-sample",
        help="Write the sample PR dataset JSON to disk.",
    )
    gen.add_argument(
        "--out",
        type=Path,
        default=Path("data/sample_prs.json"),
        help="Destination JSON path (default: data/sample_prs.json).",
    )

    # export-dashboard
    export = subparsers.add_parser(
        "export-dashboard",
        help="Generate a complete telemetry JSON bundle for the Next.js dashboard.",
    )
    export.add_argument(
        "--input",
        type=Path,
        help="Optional PR JSON input file (defaults to built-in sample data).",
    )
    export.add_argument(
        "--out",
        type=Path,
        default=Path("public/data/telemetry.json"),
        help="Destination JSON path (default: public/data/telemetry.json).",
    )
    export.add_argument(
        "--large-team-threshold",
        type=int,
        default=DEFAULT_LARGE_TEAM_THRESHOLD,
        help="Minimum team size for large-team classification (default: 10).",
    )

    return parser


def _load_prs_for_args(args: argparse.Namespace) -> list[PullRequest]:
    if getattr(args, "repo", None):
        collected: list[PullRequest] = []
        for repo in args.repo:
            collected.extend(
                fetch_repository_prs(
                    repo,
                    token=args.token,
                    max_pages=args.max_pages,
                )
            )
        return collected
    if getattr(args, "input", None):
        return load_pull_requests_from_json(args.input)
    return generate_sample_pull_requests()


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "generate-sample":
        written = write_sample_dataset(args.out)
        print(f"Wrote sample PR dataset to {written}")
        return 0

    if args.command == "export-dashboard":
        prs = (
            load_pull_requests_from_json(args.input)
            if args.input
            else generate_sample_pull_requests()
        )
        report = compute_telemetry_report(
            prs, large_team_threshold=args.large_team_threshold
        )
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report.to_dict(), indent=2) + "\n", encoding="utf-8")
        print(f"Exported dashboard telemetry ({report.total_prs} PRs) to {args.out}")
        return 0

    if args.command == "analyze":
        prs = _load_prs_for_args(args)
        report = compute_telemetry_report(
            prs, large_team_threshold=args.large_team_threshold
        )
        output = (
            json.dumps(report.to_dict(), indent=2)
            if args.format == "json"
            else format_text_report(report)
        )
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(output + "\n", encoding="utf-8")
            print(f"Wrote telemetry report to {args.out}")
        else:
            print(output)
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
