import { TelemetryDashboard } from "@/components/TelemetryDashboard";
import { INITIAL_TELEMETRY_REPORT } from "@/lib/sampleData";

export default function HomePage() {
  return <TelemetryDashboard initialReport={INITIAL_TELEMETRY_REPORT} />;
}
