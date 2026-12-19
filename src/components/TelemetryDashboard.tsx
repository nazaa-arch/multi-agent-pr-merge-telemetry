"use client";

import { useMemo, useState } from "react";
import { buildTelemetryReport } from "@/lib/telemetry";
import type {
  AgentTeamMetrics,
  AuthorType,
  PullRequestRecord,
  TelemetryReport,
} from "@/lib/types";

type TeamSortKey =
  | "team_id"
  | "team_size"
  | "total_prs"
  | "merge_rate_pct"
  | "median_ttm";

type PrSortKey =
  | "created_at"
  | "repo"
  | "author"
  | "author_type"
  | "time_to_merge_hours";

type SortDirection = "ascending" | "descending";

interface Props {
  initialReport: TelemetryReport;
}

function formatHours(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return `${value.toFixed(2)}h`;
}

export function TelemetryDashboard({ initialReport }: Props) {
  const [selectedRepo, setSelectedRepo] = useState<string>("all");
  const [selectedAuthorType, setSelectedAuthorType] = useState<"all" | AuthorType>("all");
  const [teamSort, setTeamSort] = useState<{
    key: TeamSortKey;
    direction: SortDirection;
  }>({ key: "total_prs", direction: "descending" });
  const [prSort, setPrSort] = useState<{
    key: PrSortKey;
    direction: SortDirection;
  }>({ key: "created_at", direction: "descending" });
  const [sortStatus, setSortStatus] = useState<string>("");

  const allRepos = useMemo(
    () =>
      Array.from(
        new Set(initialReport.pull_requests.map((pr) => pr.repo))
      ).sort(),
    [initialReport.pull_requests]
  );

  const filteredReport = useMemo(() => {
    const filteredPrs = initialReport.pull_requests.filter((pr) => {
      if (selectedRepo !== "all" && pr.repo !== selectedRepo) return false;
      if (
        selectedAuthorType !== "all" &&
        pr.author_type !== selectedAuthorType
      ) {
        return false;
      }
      return true;
    });
    return buildTelemetryReport(
      filteredPrs,
      initialReport.benchmarks.large_team_threshold
    );
  }, [
    initialReport.pull_requests,
    initialReport.benchmarks.large_team_threshold,
    selectedRepo,
    selectedAuthorType,
  ]);

  const sortedTeams = useMemo(() => {
    const collator = new Intl.Collator(undefined, {
      numeric: true,
      sensitivity: "base",
    });
    const factor = teamSort.direction === "ascending" ? 1 : -1;
    const rows = [...filteredReport.teams];
    rows.sort((a: AgentTeamMetrics, b: AgentTeamMetrics) => {
      if (teamSort.key === "team_id") {
        return factor * collator.compare(a.team_id, b.team_id);
      }
      if (teamSort.key === "median_ttm") {
        const av = a.time_to_merge.median_hours ?? Number.POSITIVE_INFINITY;
        const bv = b.time_to_merge.median_hours ?? Number.POSITIVE_INFINITY;
        return factor * (av - bv);
      }
      return factor * (a[teamSort.key] - b[teamSort.key]);
    });
    return rows;
  }, [filteredReport.teams, teamSort]);

  const sortedPrs = useMemo(() => {
    const collator = new Intl.Collator(undefined, {
      numeric: true,
      sensitivity: "base",
    });
    const factor = prSort.direction === "ascending" ? 1 : -1;
    const rows = [...filteredReport.pull_requests];
    rows.sort((a: PullRequestRecord, b: PullRequestRecord) => {
      if (prSort.key === "time_to_merge_hours") {
        const av = a.time_to_merge_hours ?? Number.POSITIVE_INFINITY;
        const bv = b.time_to_merge_hours ?? Number.POSITIVE_INFINITY;
        return factor * (av - bv);
      }
      return factor * collator.compare(String(a[prSort.key] ?? ""), String(b[prSort.key] ?? ""));
    });
    return rows;
  }, [filteredReport.pull_requests, prSort]);

  const maxDailyTotal = useMemo(() => {
    const peaks = filteredReport.daily_trend.map((d) =>
      Math.max(d.agent_opened + d.agent_merged, d.human_opened + d.human_merged, 1)
    );
    return Math.max(1, ...peaks);
  }, [filteredReport.daily_trend]);

  function toggleTeamSort(key: TeamSortKey, label: string) {
    const nextDirection: SortDirection =
      teamSort.key === key && teamSort.direction === "ascending"
        ? "descending"
        : "ascending";
    setTeamSort({ key, direction: nextDirection });
    setSortStatus(
      `Sorted teams by ${label}, ${nextDirection}, ${sortedTeams.length} rows`
    );
  }

  function togglePrSort(key: PrSortKey, label: string) {
    const nextDirection: SortDirection =
      prSort.key === key && prSort.direction === "ascending"
        ? "descending"
        : "ascending";
    setPrSort({ key, direction: nextDirection });
    setSortStatus(
      `Sorted pull requests by ${label}, ${nextDirection}, ${sortedPrs.length} rows`
    );
  }

  const ratioLabel =
    filteredReport.agent_vs_human_ratio !== null
      ? `${filteredReport.agent_vs_human_ratio.toFixed(2)}:1`
      : "Agent-only";

  const { benchmarks } = filteredReport;

  return (
    <main className="page-shell">
      <div role="status" className="sr-only">
        {sortStatus}
      </div>

      <header className="header-bar">
        <div>
          <div className="eyebrow">GitHub Multi-Agent Telemetry</div>
          <h1 className="page-title">
            Multi-Agent PR Merge &amp; Team Telemetry Tracker
          </h1>
          <p className="page-subtitle">
            Tracking agent-vs-human PR ratios, 10+ agent team coordination share,
            and time-to-merge against Anthropic ecosystem benchmarks (72% in
            10+ agent teams, 90%+ merge rate).
          </p>
        </div>

        <div className="controls-row">
          <div className="control-group">
            <label htmlFor="repo-filter" className="control-label">
              Repository
            </label>
            <select
              id="repo-filter"
              className="control-select"
              value={selectedRepo}
              onChange={(e) => setSelectedRepo(e.target.value)}
            >
              <option value="all">All repositories ({allRepos.length})</option>
              {allRepos.map((repo) => (
                <option key={repo} value={repo}>
                  {repo}
                </option>
              ))}
            </select>
          </div>

          <div className="control-group">
            <label htmlFor="author-filter" className="control-label">
              Author Type
            </label>
            <select
              id="author-filter"
              className="control-select"
              value={selectedAuthorType}
              onChange={(e) =>
                setSelectedAuthorType(e.target.value as "all" | AuthorType)
              }
            >
              <option value="all">All authors</option>
              <option value="agent">Agents only</option>
              <option value="human">Humans only</option>
            </select>
          </div>
        </div>
      </header>

      <section aria-label="Key telemetry metrics" className="kpi-grid">
        <article className="card">
          <div className="kpi-label">Agent vs Human PR Ratio</div>
          <div className="kpi-value">{ratioLabel}</div>
          <div className="kpi-meta">
            <span className="badge badge-agent">
              {filteredReport.agent_prs} Agent ({filteredReport.agent_share_pct}%)
            </span>{" "}
            <span className="badge badge-human">
              {filteredReport.human_prs} Human ({filteredReport.human_share_pct}%)
            </span>
          </div>
        </article>

        <article className="card">
          <div className="kpi-label">Agent Merge Rate</div>
          <div className="kpi-value">{filteredReport.agent_merge_rate_pct}%</div>
          <div className="kpi-meta">
            {filteredReport.agent_merged_prs}/{filteredReport.agent_prs} merged
            (Human: {filteredReport.human_merge_rate_pct}%)
          </div>
        </article>

        <article className="card">
          <div className="kpi-label">
            PRs in {benchmarks.large_team_threshold}+ Agent Teams
          </div>
          <div className="kpi-value">
            {filteredReport.large_team_agent_share_pct}%
          </div>
          <div className="kpi-meta">
            {filteredReport.large_team_agent_prs} of {filteredReport.agent_prs}{" "}
            agent PRs (Ref: {benchmarks.benchmark_large_team_agent_share_pct}%)
          </div>
        </article>

        <article className="card">
          <div className="kpi-label">Median Time to Merge</div>
          <div className="kpi-value">
            {formatHours(filteredReport.agent_ttm.median_hours)}
          </div>
          <div className="kpi-meta">
            Agent median vs Human{" "}
            {formatHours(filteredReport.human_ttm.median_hours)} (p90:{" "}
            {formatHours(filteredReport.agent_ttm.p90_hours)})
          </div>
        </article>
      </section>

      <section className="panels-grid" aria-label="Benchmarks and daily activity">
        <article className="card">
          <h2 className="section-title">Anthropic Multi-Agent Benchmarks</h2>
          <p className="section-caption">
            White markers show reference baselines (72% large-team share, 90%
            agent merge rate).
          </p>

          <div className="meter-stack">
            <div>
              <div className="meter-header">
                <span>Agents operating in 10+ agent teams</span>
                <span className="mono">
                  {benchmarks.observed_large_team_agent_share_pct}% (
                  {benchmarks.large_team_share_delta_pct >= 0 ? "+" : ""}
                  {benchmarks.large_team_share_delta_pct}%)
                </span>
              </div>
              <div className="meter-track" role="img" aria-label="Large team agent share progress bar">
                <div
                  className="meter-fill-agent"
                  style={{
                    inlineSize: `${Math.min(
                      100,
                      benchmarks.observed_large_team_agent_share_pct
                    )}%`,
                  }}
                />
                <div
                  className="meter-benchmark"
                  style={{
                    insetInlineStart: `${benchmarks.benchmark_large_team_agent_share_pct}%`,
                  }}
                />
              </div>
            </div>

            <div>
              <div className="meter-header">
                <span>Agent PR merge completion rate</span>
                <span className="mono">
                  {benchmarks.observed_agent_merge_rate_pct}% (
                  {benchmarks.agent_merge_rate_delta_pct >= 0 ? "+" : ""}
                  {benchmarks.agent_merge_rate_delta_pct}%)
                </span>
              </div>
              <div className="meter-track" role="img" aria-label="Agent merge rate progress bar">
                <div
                  className="meter-fill-success"
                  style={{
                    inlineSize: `${Math.min(
                      100,
                      benchmarks.observed_agent_merge_rate_pct
                    )}%`,
                  }}
                />
                <div
                  className="meter-benchmark"
                  style={{
                    insetInlineStart: `${benchmarks.benchmark_agent_merge_rate_pct}%`,
                  }}
                />
              </div>
            </div>
          </div>
        </article>

        <article className="card">
          <h2 className="section-title">Daily PR Throughput (Opened + Merged)</h2>
          <p className="section-caption">
            Cyan bars represent AI agent activity; violet bars represent human
            engineers.
          </p>

          <div className="trend-chart">
            {filteredReport.daily_trend.map((point) => {
              const agentTotal = point.agent_opened + point.agent_merged;
              const humanTotal = point.human_opened + point.human_merged;
              const agentHeight = Math.round((agentTotal / maxDailyTotal) * 100);
              const humanHeight = Math.round((humanTotal / maxDailyTotal) * 100);
              return (
                <div key={point.date} className="trend-col">
                  <div
                    className="trend-bars"
                    title={`${point.date}: Agent ${agentTotal} events, Human ${humanTotal} events`}
                  >
                    <div
                      className="trend-bar trend-bar-agent"
                      style={{ blockSize: `${Math.max(4, agentHeight)}%` }}
                    />
                    <div
                      className="trend-bar trend-bar-human"
                      style={{ blockSize: `${Math.max(4, humanHeight)}%` }}
                    />
                  </div>
                  <span className="trend-date">{point.date.slice(5)}</span>
                </div>
              );
            })}
          </div>
        </article>
      </section>

      <section className="table-section">
        <div
          tabIndex={0}
          role="region"
          aria-labelledby="teams-table-caption"
          className="table-wrapper"
        >
          <table className="data-table">
            <caption id="teams-table-caption">
              Multi-Agent Team Activity &amp; Merge Velocity
            </caption>
            <thead>
              <tr>
                <th
                  scope="col"
                  aria-sort={
                    teamSort.key === "team_id" ? teamSort.direction : undefined
                  }
                >
                  <button
                    type="button"
                    className="sort-button"
                    aria-description="Sortable"
                    onClick={() => toggleTeamSort("team_id", "Team ID")}
                  >
                    Team ID <span className="sort-indicator" aria-hidden="true" />
                  </button>
                </th>
                <th
                  scope="col"
                  aria-sort={
                    teamSort.key === "team_size" ? teamSort.direction : undefined
                  }
                >
                  <button
                    type="button"
                    className="sort-button"
                    aria-description="Sortable"
                    onClick={() => toggleTeamSort("team_size", "Agents")}
                  >
                    Agents <span className="sort-indicator" aria-hidden="true" />
                  </button>
                </th>
                <th scope="col">Tier</th>
                <th
                  scope="col"
                  aria-sort={
                    teamSort.key === "total_prs" ? teamSort.direction : undefined
                  }
                >
                  <button
                    type="button"
                    className="sort-button"
                    aria-description="Sortable"
                    onClick={() => toggleTeamSort("total_prs", "Total PRs")}
                  >
                    PRs <span className="sort-indicator" aria-hidden="true" />
                  </button>
                </th>
                <th
                  scope="col"
                  aria-sort={
                    teamSort.key === "merge_rate_pct"
                      ? teamSort.direction
                      : undefined
                  }
                >
                  <button
                    type="button"
                    className="sort-button"
                    aria-description="Sortable"
                    onClick={() => toggleTeamSort("merge_rate_pct", "Merge Rate")}
                  >
                    Merge Rate{" "}
                    <span className="sort-indicator" aria-hidden="true" />
                  </button>
                </th>
                <th
                  scope="col"
                  aria-sort={
                    teamSort.key === "median_ttm" ? teamSort.direction : undefined
                  }
                >
                  <button
                    type="button"
                    className="sort-button"
                    aria-description="Sortable"
                    onClick={() => toggleTeamSort("median_ttm", "Median TTM")}
                  >
                    Median TTM{" "}
                    <span className="sort-indicator" aria-hidden="true" />
                  </button>
                </th>
                <th scope="col">Roles</th>
              </tr>
            </thead>
            <tbody>
              {sortedTeams.map((team) => (
                <tr key={team.team_id}>
                  <th scope="row" className="mono">
                    {team.team_id}
                  </th>
                  <td>{team.team_size}</td>
                  <td>
                    <span
                      className={`badge ${
                        team.is_large_team ? "badge-success" : "badge-warn"
                      }`}
                    >
                      {team.is_large_team ? "10+ Swarm" : "Small / Solo"}
                    </span>
                  </td>
                  <td>
                    {team.merged_prs}/{team.total_prs}
                  </td>
                  <td>{team.merge_rate_pct.toFixed(1)}%</td>
                  <td>{formatHours(team.time_to_merge.median_hours)}</td>
                  <td>{team.roles.join(", ") || "general"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="table-section">
        <div
          tabIndex={0}
          role="region"
          aria-labelledby="prs-table-caption"
          className="table-wrapper"
        >
          <table className="data-table">
            <caption id="prs-table-caption">
              Pull Request Telemetry Ledger ({sortedPrs.length} PRs)
            </caption>
            <thead>
              <tr>
                <th
                  scope="col"
                  aria-sort={
                    prSort.key === "repo" ? prSort.direction : undefined
                  }
                >
                  <button
                    type="button"
                    className="sort-button"
                    aria-description="Sortable"
                    onClick={() => togglePrSort("repo", "Repository")}
                  >
                    PR <span className="sort-indicator" aria-hidden="true" />
                  </button>
                </th>
                <th scope="col">Title</th>
                <th
                  scope="col"
                  aria-sort={
                    prSort.key === "author" ? prSort.direction : undefined
                  }
                >
                  <button
                    type="button"
                    className="sort-button"
                    aria-description="Sortable"
                    onClick={() => togglePrSort("author", "Author")}
                  >
                    Author <span className="sort-indicator" aria-hidden="true" />
                  </button>
                </th>
                <th
                  scope="col"
                  aria-sort={
                    prSort.key === "author_type" ? prSort.direction : undefined
                  }
                >
                  <button
                    type="button"
                    className="sort-button"
                    aria-description="Sortable"
                    onClick={() => togglePrSort("author_type", "Type")}
                  >
                    Type <span className="sort-indicator" aria-hidden="true" />
                  </button>
                </th>
                <th scope="col">State</th>
                <th
                  scope="col"
                  aria-sort={
                    prSort.key === "time_to_merge_hours"
                      ? prSort.direction
                      : undefined
                  }
                >
                  <button
                    type="button"
                    className="sort-button"
                    aria-description="Sortable"
                    onClick={() =>
                      togglePrSort("time_to_merge_hours", "Time to Merge")
                    }
                  >
                    Time to Merge{" "}
                    <span className="sort-indicator" aria-hidden="true" />
                  </button>
                </th>
                <th
                  scope="col"
                  aria-sort={
                    prSort.key === "created_at" ? prSort.direction : undefined
                  }
                >
                  <button
                    type="button"
                    className="sort-button"
                    aria-description="Sortable"
                    onClick={() => togglePrSort("created_at", "Created")}
                  >
                    Created <span className="sort-indicator" aria-hidden="true" />
                  </button>
                </th>
              </tr>
            </thead>
            <tbody>
              {sortedPrs.map((pr) => (
                <tr key={pr.id}>
                  <th scope="row" className="mono">
                    {pr.repo}#{pr.number}
                  </th>
                  <td className="pr-title-cell" title={pr.title}>
                    {pr.title}
                  </td>
                  <td className="mono">{pr.author}</td>
                  <td>
                    <span
                      className={`badge ${
                        pr.author_type === "agent"
                          ? "badge-agent"
                          : "badge-human"
                      }`}
                    >
                      {pr.author_type === "agent"
                        ? pr.agent_team_id ?? "agent"
                        : "human"}
                    </span>
                  </td>
                  <td>{pr.state}</td>
                  <td>{formatHours(pr.time_to_merge_hours)}</td>
                  <td className="mono">{pr.created_at.slice(0, 10)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}
