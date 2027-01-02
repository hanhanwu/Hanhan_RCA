import { prodVersion } from "./versions";
import { cases, type Case } from "./data";

// Offline demonstration only. The snapshot contains Step 4 evidence, not
// release authorization or results of application-level verification.
export const corrections: Record<string, string> = {
  "Stale policy": "Use the policy effective on the request date.",
  "Stale memory": "Restore the last confirmed preference.",
  "Wrong order": "Match the order ID before calling the tool.",
  "Backend result": "Prefer the latest matching order revision.",
  "Missing result": "Restore the missing order details.",
  "Wrong draft": "Check the draft against the tool response.",
  "Follow-up": "Use the most recently referenced order.",
  "Stale version": "Check the latest write across sessions.",
};

export function simulateVerification(item: Case) {
  switch (item.name) {
    case "Follow-up":
      return "Needs review";
    case "Stale version":
      return "Failed";
    default:
      return "Verified";
  }
}

export const checks = [
  "Replay the original failure",
  "Test independent inputs",
  "Replay healthy controls",
  "Run regression tests",
  "Compare with the PROD baseline",
  "Summarize verification results",
];
export const deployment = [
  "Combine selected fixes",
  "Check for conflicting changes",
  "Test the release artifact",
  "Deploy to simulated PROD",
  "Check deployment health",
  "Record release history",
];

export type Release = {
  baseline: string;
  version: string;
  fixes: string[];
  blocked: boolean;
};
export const historyKey = "knowwhy:simulated-releases:v1";
export function readHistory(): Release[] {
  const rows: Release[] = JSON.parse(
    sessionStorage.getItem(historyKey) ?? "[]",
  );
  let count = 0;
  return rows
    .reverse()
    .map((row) => ({
      ...row,
      baseline: prodVersion(count),
      version: row.blocked ? "—" : prodVersion(++count),
    }))
    .reverse();
}
export function production(history: Release[]) {
  const deployed = history.filter((r) => !r.blocked);
  return {
    baseline: prodVersion(deployed.length),
    version: prodVersion(deployed.length + 1),
    installed: new Set(deployed.flatMap((r) => r.fixes)),
  };
}

export function simulateRelease(history: Release[], batch: Case[]): Release {
  const { baseline, version } = production(history);
  const fixes = batch.map((c) => c.name);
  return {
    baseline,
    version,
    fixes,
    // The offline preview has no combined-check results.
    blocked: false,
  };
}

export function candidates(passed: Case[], history: Release[]) {
  const { installed } = production(history);
  return cases.filter(
    (item) =>
      passed.includes(item) &&
      !installed.has(item.name) &&
      item.attempts.some((a) => a.outcome === "passed"),
  );
}
