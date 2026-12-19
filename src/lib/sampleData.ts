import sampleTelemetry from "../../public/data/telemetry.json";
import type { PullRequestRecord, TelemetryReport } from "./types";

export const INITIAL_TELEMETRY_REPORT = sampleTelemetry as TelemetryReport;

export const INITIAL_PULL_REQUESTS: PullRequestRecord[] =
  INITIAL_TELEMETRY_REPORT.pull_requests;
