"""Unit tests for PR author classification and multi-agent team extraction."""

from __future__ import annotations

import unittest

from pr_telemetry.classifier import classify_pull_request, enrich_pull_request
from pr_telemetry.models import PullRequest


def _make_pr(**overrides: object) -> PullRequest:
    base = {
        "id": "acme/repo#1",
        "number": 1,
        "repo": "acme/repo",
        "title": "chore: update config",
        "author": "alice-dev",
        "created_at": "2026-12-10T10:00:00Z",
        "state": "merged",
        "merged_at": "2026-12-10T12:00:00Z",
    }
    base.update(overrides)
    return PullRequest.from_dict(base)


class TestClassifier(unittest.TestCase):
    def test_explicit_author_type_human_overrides_heuristics_and_clears_team(self) -> None:
        pr = _make_pr(
            author="claude-coder-01",
            labels=["agent-authored", "team:swarm-core-14", "team-size:14"],
            author_type="human",
            agent_team_id="swarm-core-14",
            agent_team_size=14,
            agent_role="implementer",
        )
        result = classify_pull_request(pr)
        self.assertEqual(result.author_type, "human")
        self.assertIsNone(result.agent_team_id)
        self.assertIsNone(result.agent_team_size)
        self.assertIsNone(result.agent_role)
        self.assertIn("explicit_author_type:human", result.confidence_reasons)

    def test_explicit_author_type_agent_preserved(self) -> None:
        pr = _make_pr(
            author="alice-dev",
            author_type="agent",
            agent_team_id="swarm-alpha",
            agent_team_size=12,
            agent_role="planner",
        )
        result = classify_pull_request(pr)
        self.assertEqual(result.author_type, "agent")
        self.assertEqual(result.agent_team_id, "swarm-alpha")
        self.assertEqual(result.agent_team_size, 12)
        self.assertEqual(result.agent_role, "planner")
        self.assertIn("explicit_author_type:agent", result.confidence_reasons)

    def test_human_override_label_beats_agent_handle_and_agent_label(self) -> None:
        pr = _make_pr(
            author="copilot-swe-agent[bot]",
            labels=["Manual-PR", "agent-authored"],
        )
        result = classify_pull_request(pr)
        self.assertEqual(result.author_type, "human")
        self.assertIn("human_override_label", result.confidence_reasons)

    def test_agent_label_triggers_agent_classification(self) -> None:
        pr = _make_pr(
            author="neutral-user",
            labels=["Claude-Code", "backend"],
        )
        result = classify_pull_request(pr)
        self.assertEqual(result.author_type, "agent")
        self.assertIn("agent_label", result.confidence_reasons)

    def test_default_agent_author_patterns(self) -> None:
        handles = [
            "dependabot[bot]",
            "claude-planner-01",
            "anthropic_worker",
            "devin-ingest-01",
            "copilot",
            "codex-ui-02",
            "cursor-agent",
            "sweep-ai",
            "jules",
            "openhands-01",
            "coderabbitai",
            "renovate",
            "qa_agent",
            "release-bot",
        ]
        for handle in handles:
            with self.subTest(handle=handle):
                result = classify_pull_request(_make_pr(author=handle))
                self.assertEqual(result.author_type, "agent")
                self.assertTrue(
                    any(r.startswith("author_pattern:") for r in result.confidence_reasons)
                )

    def test_extra_agent_patterns(self) -> None:
        pr = _make_pr(author="autofix-worker-9")
        self.assertEqual(classify_pull_request(pr).author_type, "human")

        result = classify_pull_request(pr, extra_agent_patterns=(r"^autofix-worker-",))
        self.assertEqual(result.author_type, "agent")
        self.assertIn("author_pattern:^autofix-worker-", result.confidence_reasons)

    def test_co_authored_agent_trailer_in_body(self) -> None:
        pr = _make_pr(
            author="alice-dev",
            body="Implemented feature.\n\nCo-authored-by: Claude <noreply@anthropic.com>",
        )
        result = classify_pull_request(pr)
        self.assertEqual(result.author_type, "agent")
        self.assertIn("co_authored_agent_trailer", result.confidence_reasons)

    def test_team_metadata_extracted_from_labels_title_and_body(self) -> None:
        pr = _make_pr(
            author="neutral-user",
            labels=["team:swarm-core-14"],
            title="feat: optimize scheduler [team-size=14]",
            body="Executed by role:verifier in automated pipeline.",
        )
        result = classify_pull_request(pr)
        self.assertEqual(result.author_type, "agent")
        self.assertEqual(result.agent_team_id, "swarm-core-14")
        self.assertEqual(result.agent_team_size, 14)
        self.assertEqual(result.agent_role, "verifier")
        self.assertIn("team_metadata_signal", result.confidence_reasons)

    def test_team_id_without_size_defaults_size_to_one(self) -> None:
        pr = _make_pr(
            author="claude-coder-01",
            body="agent-team=solo-alpha",
        )
        result = classify_pull_request(pr)
        self.assertEqual(result.author_type, "agent")
        self.assertEqual(result.agent_team_id, "solo-alpha")
        self.assertEqual(result.agent_team_size, 1)

    def test_team_size_without_id_generates_repo_swarm_id(self) -> None:
        pr = _make_pr(
            repo="acme/telemetry-pipeline",
            author="devin-01",
            body="agents: 11",
        )
        result = classify_pull_request(pr)
        self.assertEqual(result.author_type, "agent")
        self.assertEqual(result.agent_team_id, "swarm-telemetry-pipeline")
        self.assertEqual(result.agent_team_size, 11)

    def test_default_human_when_no_signals_present(self) -> None:
        pr = _make_pr(author="maya-chen", labels=["design-system"], body="Updated tokens.")
        result = classify_pull_request(pr)
        self.assertEqual(result.author_type, "human")
        self.assertIsNone(result.agent_team_id)
        self.assertIsNone(result.agent_team_size)
        self.assertIn("default_human", result.confidence_reasons)

    def test_enrich_pull_request_populates_fields_immutably(self) -> None:
        pr = _make_pr(
            author="codex-ui-02",
            labels=["team:swarm-frontend-12", "team-size:12", "role:frontend"],
        )
        enriched = enrich_pull_request(pr)
        self.assertIsNone(pr.author_type)
        self.assertEqual(enriched.author_type, "agent")
        self.assertEqual(enriched.agent_team_id, "swarm-frontend-12")
        self.assertEqual(enriched.agent_team_size, 12)
        self.assertEqual(enriched.agent_role, "frontend")
        self.assertEqual(enriched.id, pr.id)


if __name__ == "__main__":
    unittest.main()
