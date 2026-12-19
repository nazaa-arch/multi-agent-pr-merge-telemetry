import type {
  AgentTeamMetrics,
  AuthorType,
  DailyTrendPoint,
  PullRequestRecord,
  RepositoryMetrics,
  TelemetryReport,
  TimeToMergeStats,
} from "./types";

export const BENCHMARK_LARGE_TEAM_SHARE_PCT = 72.0;
export const BENCHMARK_AGENT_MERGE_RATE_PCT = 90.0;
export const DEFAULT_LARGE_TEAM_THRESHOLD = 10;

const AGENT_PATTERNS: RegExp[] = [
  /\[bot\]$/i,
  /^claude[-_]/i,
  /^anthropic[-_]/i,
  /^devin([-_]|$)/i,
  /^copilot([-_]|$)/i,
  /^codex([-_]|$)/i,
  /^cursor[-_]agent/i,
  /^sweep[-_]ai/i,
  /^jules([-_]|$)/i,
  /^openhands([-_]|$)/i,
  /^dependabot/i,
  /^renovate/i,
  /[-_]agent$/i,
  /[-_]bot$/i,
];

const AGENT_LABELS = new Set([
  "agent",
  "agent-authored",
  "ai-agent",
  "multi-agent",
  "autonomous-agent",
  "bot",
  "claude-code",
  "swarm",
]);

export function computeTimeToMergeHours(pr: PullRequestRecord): number | null {
  if (typeof pr.time_to_merge_hours === "number") {
    return pr.time_to_merge_hours;
  }
  if (!pr.merged_at) {
    return null;
  }
  const createdMs = Date.parse(pr.created_at);
  const mergedMs = Date.parse(pr.merged_at);
  if (Number.isNaN(createdMs) || Number.isNaN(mergedMs)) {
    return null;
  }
  return Math.max(0, Math.round(((mergedMs - createdMs) / 3_600_000) * 100) / 100);
}

export function classifyAuthorType(pr: PullRequestRecord): AuthorType {
  if (pr.author_type === "agent" || pr.author_type === "human") {
    return pr.author_type;
  }
  const lowerLabels = pr.labels.map((lbl) => lbl.toLowerCase());
  if (lowerLabels.includes("human-authored") || lowerLabels.includes("manual-pr")) {
    return "human";
  }
  if (lowerLabels.some((lbl) => AGENT_LABELS.has(lbl))) {
    return "agent";
  }
  if (AGENT_PATTERNS.some((pattern) => pattern.test(pr.author))) {
    return "agent";
  }
  if (pr.agent_team_id || pr.agent_team_size) {
    return "agent";
  }
  return "human";
}

function round1(value: number): number {
  return Math.round(value * 10) / 10;
}

function round2(value: number): number {
  return Math.round(value * 100) / 100;
}

function pct(numerator: number, denominator: number): number {
  if (denominator <= 0) return 0;
  return round1((numerator / denominator) * 100);
}

function percentile(sorted: number[], p: number): number {
  if (sorted.length === 1) return round2(sorted[0]);
  const rank = (p / 100) * (sorted.length - 1);
  const low = Math.floor(rank);
  const high = Math.ceil(rank);
  if (low === high) return round2(sorted[low]);
  const fraction = rank - low;
  return round2(sorted[low] + fraction * (sorted[high] - sorted[low]));
}

export function computeTimeToMergeStats(prs: PullRequestRecord[]): TimeToMergeStats {
  const durations = prs
    .map(computeTimeToMergeHours)
    .filter((v): v is number => v !== null)
    .sort((a, b) => a - b);

  if (durations.length === 0) {
    return {
      count: 0,
      mean_hours: null,
      median_hours: null,
      p90_hours: null,
      min_hours: null,
      max_hours: null,
    };
  }

  const sum = durations.reduce((acc, v) => acc + v, 0);
  return {
    count: durations.length,
    mean_hours: round2(sum / durations.length),
    median_hours: percentile(durations, 50),
    p90_hours: percentile(durations, 90),
    min_hours: round2(durations[0]),
    max_hours: round2(durations[durations.length - 1]),
  };
}

export function isMergedPr(pr: PullRequestRecord): boolean {
  return pr.state === "merged" || pr.merged_at !== null;
}

export function buildTelemetryReport(
  records: PullRequestRecord[],
  largeTeamThreshold = DEFAULT_LARGE_TEAM_THRESHOLD
): TelemetryReport {
  const enriched = records.map((pr) => {
    const authorType = classifyAuthorType(pr);
    return {
      ...pr,
      author_type: authorType,
      time_to_merge_hours: computeTimeToMergeHours(pr),
      agent_team_id:
        authorType === "agent" ? pr.agent_team_id ?? `solo:${pr.author}` : null,
      agent_team_size:
        authorType === "agent" ? pr.agent_team_size ?? 1 : null,
    };
  });

  const agentPrs = enriched.filter((pr) => pr.author_type === "agent");
  const humanPrs = enriched.filter((pr) => pr.author_type === "human");
  const agentMerged = agentPrs.filter(isMergedPr);
  const humanMerged = humanPrs.filter(isMergedPr);

  const largeTeamPrs = agentPrs.filter(
    (pr) => (pr.agent_team_size ?? 1) >= largeTeamThreshold
  );
  const smallOrSoloPrs = agentPrs.filter(
    (pr) => (pr.agent_team_size ?? 1) < largeTeamThreshold
  );

  const agentMergeRate = pct(agentMerged.length, agentPrs.length);
  const humanMergeRate = pct(humanMerged.length, humanPrs.length);
  const largeTeamShare = pct(largeTeamPrs.length, agentPrs.length);

  // Teams
  const teamBuckets = new Map<string, PullRequestRecord[]>();
  for (const pr of agentPrs) {
    const key = pr.agent_team_id ?? `solo:${pr.author}`;
    const list = teamBuckets.get(key) ?? [];
    list.push(pr);
    teamBuckets.set(key, list);
  }

  const teams: AgentTeamMetrics[] = [];
  for (const [teamId, prs] of teamBuckets.entries()) {
    const teamSize = Math.max(...prs.map((p) => p.agent_team_size ?? 1));
    const mergedCount = prs.filter(isMergedPr).length;
    const openCount = prs.filter((p) => p.state === "open" && !p.merged_at).length;
    const closedCount = prs.length - mergedCount - openCount;
    const avgComments = round1(
      prs.reduce((acc, p) => acc + p.review_comments, 0) / prs.length
    );
    const linesChanged = prs.reduce((acc, p) => acc + p.additions + p.deletions, 0);
    const roles = Array.from(
      new Set(prs.map((p) => p.agent_role).filter((r): r is string => Boolean(r)))
    ).sort();
    const repos = Array.from(new Set(prs.map((p) => p.repo))).sort();

    teams.push({
      team_id: teamId,
      team_size: teamSize,
      is_large_team: teamSize >= largeTeamThreshold,
      total_prs: prs.length,
      merged_prs: mergedCount,
      open_prs: openCount,
      closed_unmerged_prs: closedCount,
      merge_rate_pct: pct(mergedCount, prs.length),
      avg_review_comments: avgComments,
      total_lines_changed: linesChanged,
      time_to_merge: computeTimeToMergeStats(prs),
      roles,
      repos,
    });
  }

  teams.sort(
    (a, b) =>
      b.total_prs - a.total_prs ||
      b.team_size - a.team_size ||
      a.team_id.localeCompare(b.team_id)
  );

  // Repositories
  const repoBuckets = new Map<string, PullRequestRecord[]>();
  for (const pr of enriched) {
    const list = repoBuckets.get(pr.repo) ?? [];
    list.push(pr);
    repoBuckets.set(pr.repo, list);
  }

  const repositories: RepositoryMetrics[] = Array.from(repoBuckets.entries())
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([repo, prs]) => {
      const rAgent = prs.filter((p) => p.author_type === "agent");
      const rHuman = prs.filter((p) => p.author_type === "human");
      return {
        repo,
        total_prs: prs.length,
        agent_prs: rAgent.length,
        human_prs: rHuman.length,
        agent_pr_share_pct: pct(rAgent.length, prs.length),
        agent_merge_rate_pct: pct(rAgent.filter(isMergedPr).length, rAgent.length),
        human_merge_rate_pct: pct(rHuman.filter(isMergedPr).length, rHuman.length),
        agent_median_ttm_hours: computeTimeToMergeStats(rAgent).median_hours,
        human_median_ttm_hours: computeTimeToMergeStats(rHuman).median_hours,
      };
    });

  // Daily trend
  const trendMap = new Map<string, DailyTrendPoint>();
  const ensureDay = (day: string): DailyTrendPoint => {
    const existing = trendMap.get(day);
    if (existing) return existing;
    const created: DailyTrendPoint = {
      date: day,
      agent_opened: 0,
      human_opened: 0,
      agent_merged: 0,
      human_merged: 0,
    };
    trendMap.set(day, created);
    return created;
  };

  for (const pr of enriched) {
    const createdDay = pr.created_at.slice(0, 10);
    if (createdDay) {
      const bucket = ensureDay(createdDay);
      if (pr.author_type === "agent") bucket.agent_opened += 1;
      else bucket.human_opened += 1;
    }
    if (pr.merged_at) {
      const mergedDay = pr.merged_at.slice(0, 10);
      if (mergedDay) {
        const bucket = ensureDay(mergedDay);
        if (pr.author_type === "agent") bucket.agent_merged += 1;
        else bucket.human_merged += 1;
      }
    }
  }

  const daily_trend = Array.from(trendMap.values()).sort((a, b) =>
    a.date.localeCompare(b.date)
  );

  const sortedPrs = [...enriched].sort((a, b) =>
    b.created_at.localeCompare(a.created_at)
  );

  return {
    generated_at: new Date().toISOString(),
    total_prs: enriched.length,
    agent_prs: agentPrs.length,
    human_prs: humanPrs.length,
    agent_vs_human_ratio:
      humanPrs.length > 0 ? round2(agentPrs.length / humanPrs.length) : null,
    agent_share_pct: pct(agentPrs.length, enriched.length),
    human_share_pct: pct(humanPrs.length, enriched.length),
    agent_merged_prs: agentMerged.length,
    human_merged_prs: humanMerged.length,
    agent_merge_rate_pct: agentMergeRate,
    human_merge_rate_pct: humanMergeRate,
    overall_merge_rate_pct: pct(
      agentMerged.length + humanMerged.length,
      enriched.length
    ),
    large_team_agent_prs: largeTeamPrs.length,
    small_or_solo_agent_prs: smallOrSoloPrs.length,
    large_team_agent_share_pct: largeTeamShare,
    overall_ttm: computeTimeToMergeStats(enriched),
    agent_ttm: computeTimeToMergeStats(agentPrs),
    human_ttm: computeTimeToMergeStats(humanPrs),
    large_team_ttm: computeTimeToMergeStats(largeTeamPrs),
    solo_or_small_team_ttm: computeTimeToMergeStats(smallOrSoloPrs),
    teams,
    repositories,
    daily_trend,
    benchmarks: {
      benchmark_large_team_agent_share_pct: BENCHMARK_LARGE_TEAM_SHARE_PCT,
      observed_large_team_agent_share_pct: largeTeamShare,
      large_team_share_delta_pct: round1(
        largeTeamShare - BENCHMARK_LARGE_TEAM_SHARE_PCT
      ),
      benchmark_agent_merge_rate_pct: BENCHMARK_AGENT_MERGE_RATE_PCT,
      observed_agent_merge_rate_pct: agentMergeRate,
      agent_merge_rate_delta_pct: round1(
        agentMergeRate - BENCHMARK_AGENT_MERGE_RATE_PCT
      ),
      large_team_threshold: largeTeamThreshold,
    },
    pull_requests: sortedPrs,
  };
}
