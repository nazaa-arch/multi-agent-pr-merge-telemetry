"""Unit tests for the PR telemetry CLI and GitHub API payload adapter."""

from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pr_telemetry.cli import main
from pr_telemetry.github_client import fetch_repository_prs, github_api_pr_to_model
from pr_telemetry.models import PullRequest


class TestCLI(unittest.TestCase):
    def test_analyze_sample_text_output(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["analyze", "--sample", "--format", "text"])
        output = buf.getvalue()

        self.assertEqual(code, 0)
        self.assertIn("=== Multi-Agent PR Merge & Team Telemetry ===", output)
        self.assertIn("Total Pull Requests     : 26", output)
        self.assertIn("Agent Merge Rate        : 90.0%", output)
        self.assertIn("--- Time to Merge (hours) ---", output)
        self.assertIn("--- Multi-Agent Teams ---", output)
        self.assertIn("swarm-core-14", output)
        self.assertIn("--- Repositories ---", output)

    def test_analyze_sample_custom_threshold_in_text(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(
                ["analyze", "--sample", "--large-team-threshold", "4", "--format", "text"]
            )
        output = buf.getvalue()

        self.assertEqual(code, 0)
        self.assertIn("Agents in 4+ Teams", output)
        self.assertIn("4+ Team:", output)

    def test_analyze_sample_json_to_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = Path(tmpdir) / "report.json"
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(
                    ["analyze", "--sample", "--format", "json", "--out", str(out_path)]
                )

            self.assertEqual(code, 0)
            self.assertTrue(out_path.exists())
            payload = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["total_prs"], 26)
            self.assertEqual(payload["agent_prs"], 20)
            self.assertEqual(payload["human_prs"], 6)

    def test_generate_sample_and_analyze_input_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            sample_path = Path(tmpdir) / "sample_prs.json"
            buf = io.StringIO()
            with redirect_stdout(buf):
                gen_code = main(["generate-sample", "--out", str(sample_path)])
            self.assertEqual(gen_code, 0)
            self.assertTrue(sample_path.exists())

            analyze_buf = io.StringIO()
            with redirect_stdout(analyze_buf):
                analyze_code = main(
                    ["analyze", "--input", str(sample_path), "--format", "json"]
                )
            self.assertEqual(analyze_code, 0)
            payload = json.loads(analyze_buf.getvalue())
            self.assertEqual(payload["total_prs"], 26)
            self.assertEqual(payload["agent_merge_rate_pct"], 90.0)

    def test_export_dashboard_writes_valid_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bundle_path = Path(tmpdir) / "public" / "data" / "telemetry.json"
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(["export-dashboard", "--out", str(bundle_path)])

            self.assertEqual(code, 0)
            self.assertTrue(bundle_path.exists())
            data = json.loads(bundle_path.read_text(encoding="utf-8"))
            self.assertIn("benchmarks", data)
            self.assertIn("daily_trend", data)
            self.assertIn("teams", data)
            self.assertIn("repositories", data)
            self.assertEqual(data["total_prs"], 26)

    def test_analyze_repo_uses_github_client(self) -> None:
        mocked_prs = [
            PullRequest.from_dict(
                {
                    "number": 7,
                    "repo": "acme/demo",
                    "title": "feat: automated fix",
                    "author": "claude-coder-01",
                    "created_at": "2026-12-10T10:00:00Z",
                    "merged_at": "2026-12-10T11:00:00Z",
                    "state": "merged",
                    "labels": ["agent-authored", "team:swarm-demo", "team-size:10"],
                }
            )
        ]
        buf = io.StringIO()
        with patch("pr_telemetry.cli.fetch_repository_prs", return_value=mocked_prs) as mock_fetch:
            with redirect_stdout(buf):
                code = main(
                    ["analyze", "--repo", "acme/demo", "--max-pages", "1", "--format", "json"]
                )

        self.assertEqual(code, 0)
        mock_fetch.assert_called_once_with("acme/demo", token=None, max_pages=1)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["total_prs"], 1)
        self.assertEqual(payload["agent_prs"], 1)
        self.assertEqual(payload["large_team_agent_share_pct"], 100.0)

    def test_github_api_adapter_and_repo_validation(self) -> None:
        raw = {
            "number": 42,
            "title": "fix: handle null payload",
            "user": {"login": "devin-02"},
            "state": "closed",
            "created_at": "2026-12-10T08:00:00Z",
            "merged_at": "2026-12-10T09:00:00Z",
            "closed_at": "2026-12-10T09:00:00Z",
            "labels": [{"name": "agent-authored"}, {"name": "team:swarm-10"}],
            "body": "team-size: 10",
            "additions": 30,
            "deletions": 5,
            "changed_files": 2,
            "review_comments": 1,
            "commits": 2,
        }
        pr = github_api_pr_to_model(raw, "acme/service")
        self.assertEqual(pr.id, "acme/service#42")
        self.assertEqual(pr.author, "devin-02")
        self.assertEqual(pr.state, "merged")
        self.assertEqual(pr.time_to_merge_hours, 1.0)
        self.assertEqual(pr.labels, ("agent-authored", "team:swarm-10"))

        with self.assertRaises(ValueError):
            fetch_repository_prs("invalid-repo-name")


if __name__ == "__main__":
    unittest.main()
