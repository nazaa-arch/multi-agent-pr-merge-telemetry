import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "Multi-Agent PR Merge & Team Telemetry Tracker",
  description:
    "GitHub telemetry dashboard tracking agent-vs-human PR ratios, multi-agent team activity, and time-to-merge.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
