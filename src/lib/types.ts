export type AuthorType = "agent" | "human";
export type PRState = "open" | "closed" | "merged";

export interface PullRequestRecord {
  id: string;
  number: number;
  repo: string;
  title: string;
  author: string;
  created_at: string;
  state: PRState;
  merged_at: string | null;
  closed_at: string | null;
  labels: string[];
  body?: string;
  additions: number;
  deletions: number;
  changed_files: number;
  review_comments: number;
  commits: number;
  author_type?: AuthorType | null;
  agent_team_id?: string | null;
  agent_team_size?: number | null;
  agent_role?: string | null;
  time_to_merge_hours?: number | null;
}

export interface TimeToMergeStats {
  count: number;
  mean_hours: number | null;
  median_hours: number | null;
  p90_hours: number | null;
  min_hours: number | null;
  max_hours: number | null;
}

export interface AgentTeamMetrics {
  team_id: string;
  team_size: number;
  is_large_team: boolean;
  total_prs: number;
  merged_prs: number;
  open_prs: number;
  closed_unmerged_prs: number;
  merge_rate_pct: number;
  avg_review_comments: number;
  total_lines_changed: number;
  time_to_merge: TimeToMergeStats;
  roles: string[];
  repos: string[];
}

export interface RepositoryMetrics {
  repo: string;
  total_prs: number;
  agent_prs: number;
  human_prs: number;
  agent_pr_share_pct: number;
  agent_merge_rate_pct: number;
  human_merge_rate_pct: number;
  agent_median_ttm_hours: number | null;
  human_median_ttm_hours: number | null;
}

export interface DailyTrendPoint {
  date: string;
  agent_opened: number;
  human_opened: number;
  agent_merged: number;
  human_merged: number;
}

export interface BenchmarkComparison {
  benchmark_large_team_agent_share_pct: number;
  observed_large_team_agent_share_pct: number;
  large_team_share_delta_pct: number;
  benchmark_agent_merge_rate_pct: number;
  observed_agent_merge_rate_pct: number;
  agent_merge_rate_delta_pct: number;
  large_team_threshold: number;
}

export interface TelemetryReport {
  generated_at: string;
  total_prs: number;
  agent_prs: number;
  human_prs: number;
  agent_vs_human_ratio: number | null;
  agent_share_pct: number;
  human_share_pct: number;
  agent_merged_prs: number;
  human_merged_prs: number;
  agent_merge_rate_pct: number;
  human_merge_rate_pct: number;
  overall_merge_rate_pct: number;
  large_team_agent_prs: number;
  small_or_solo_agent_prs: number;
  large_team_agent_share_pct: number;
  overall_ttm: TimeToMergeStats;
  agent_ttm: TimeToMergeStats;
  human_ttm: TimeToMergeStats;
  large_team_ttm: TimeToMergeStats;
  solo_or_small_team_ttm: TimeToMergeStats;
  teams: AgentTeamMetrics[];
  repositories: RepositoryMetrics[];
  daily_trend: DailyTrendPoint[];
  benchmarks: BenchmarkComparison;
  pull_requests: PullRequestRecord[];
}
