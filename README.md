# Multi-Agent PR Merge & Team Telemetry Tracker

[![CI](https://github.com/nazaa-arch/multi-agent-pr-merge-telemetry/actions/workflows/ci.yml/badge.svg)](https://github.com/nazaa-arch/multi-agent-pr-merge-telemetry/actions/workflows/ci.yml) ![Update](https://img.shields.io/badge/label-update%20%7C%202026--12--19-2ea44f) ![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)

A zero-dependency Python telemetry engine and interactive Next.js dashboard for tracking **AI agent vs. human pull request ratios**, **multi-agent team (10+ agent swarm) activity**, **merge rates**, and **time-to-merge (TTM)** across GitHub repositories.

Inspired by Anthropic's multi-agent engineering findings—where **72% of agents operate in teams of 10+ agents** and **90%+ of agent-authored code gets merged**—this toolkit lets engineering teams benchmark their own repositories against those reference baselines.

## Features

- **Automatic PR Author Classification**: Distinguishes AI agents from human engineers using explicit metadata, label overrides (`human-authored`, `agent-authored`, `multi-agent`, etc.), author handle patterns (`claude-*`, `devin-*`, `codex-*`, `copilot-*`, `cursor-agent`, `*[bot]`, etc.), `Co-authored-by:` trailers, and custom regexes.
- **Multi-Agent Team Attribution**: Extracts team IDs, team sizes, and agent roles from PR metadata, labels, titles, or bodies (`team:<id>`, `team-size:<n>`, `role:<name>`), and segments 10+ agent swarms from smaller/solo agent runs.
- **Time-to-Merge & Velocity Analytics**: Computes `mean`, `median`, `p90`, `min`, and `max` time-to-merge (in hours) overall, by author type, by team size tier, and per repository.
- **Benchmark Delta Tracking**: Compares observed 10+ team share and agent merge rate against Anthropic reference benchmarks (configurable threshold).
- **Zero-Dependency Python Core & CLI**: Uses only the Python standard library (`urllib`, `dataclasses`, `argparse`, `json`, `statistics`), with live GitHub REST API v3 ingestion and deterministic sample data.
- **Interactive Next.js Dashboard**: Visualizes agent-vs-human ratios, daily activity trends, multi-agent team tables, repository breakdowns, and benchmark comparisons from exported JSON telemetry.

## Project Structure

```text
multi-agent-pr-merge-telemetry/
├── pr_telemetry/          # Zero-dependency Python package & CLI
│   ├── models.py          # Dataclasses for PRs, TTM stats, teams, repos, reports
│   ├── classifier.py      # Agent vs. human classifier & team metadata extractor
│   ├── metrics.py         # Telemetry aggregation & benchmark comparison engine
│   ├── github_client.py   # GitHub REST API v3 pull request fetcher
│   ├── sample_data.py     # Deterministic multi-repo sample dataset & JSON loader
│   ├── cli.py             # `pr-telemetry` CLI commands
│   └── __main__.py        # `python -m pr_telemetry` entrypoint
├── src/                   # Next.js 15 + React 19 + TypeScript dashboard
│   ├── app/               # App Router pages & styles
│   ├── components/        # TelemetryDashboard UI components
│   └── lib/               # Dashboard types, sample data, and helpers
├── data/                  # Sample PR input dataset (`sample_prs.json`)
├── public/data/           # Exported dashboard bundle (`telemetry.json`)
├── tests/                 # Stdlib `unittest` test suite
├── pyproject.toml         # Python package configuration
└── package.json           # Next.js scripts and dependencies
```

## Installation

### Python CLI & Library (Python 3.10+)

No third-party Python dependencies are required. You can run directly via `python -m pr_telemetry` or install in editable mode to expose the `pr-telemetry` command:

```bash
pip install -e .
```

### Next.js Dashboard (Node.js 20+)

```bash
npm install
```

## Usage

### 1. Analyze Built-In Sample Data

Print a terminal telemetry summary:

```bash
python -m pr_telemetry analyze --sample
```

Export a JSON report to a file with a custom large-team threshold:

```bash
python -m pr_telemetry analyze --sample --large-team-threshold 8 --format json --out report.json
```

### 2. Analyze Live GitHub Repositories

Set `GITHUB_TOKEN` (or `GH_TOKEN`) to avoid unauthenticated rate limits, then pass one or more `--repo` flags:

```bash
export GITHUB_TOKEN=ghp_your_token_here
python -m pr_telemetry analyze --repo owner/repo-one --repo owner/repo-two --max-pages 3
```

### 3. Generate Sample Data or Export for the Dashboard

Write the deterministic sample PR dataset:

```bash
python -m pr_telemetry generate-sample --out data/sample_prs.json
```

Analyze a local JSON file:

```bash
python -m pr_telemetry analyze --input data/sample_prs.json --format text
```

Generate/refresh the telemetry bundle consumed by the Next.js dashboard:

```bash
npm run telemetry:export
# equivalent to:
python -m pr_telemetry export-dashboard --out public/data/telemetry.json
```

### 4. Run the Next.js Dashboard

```bash
npm run dev
```

Open `http://localhost:3000` in your browser to explore the interactive telemetry dashboard. For a production build or static typecheck:

```bash
npm run typecheck
npm run build
```

## Testing

Run the Python unit test suite using the standard library test runner:

```bash
python -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE) for details.
