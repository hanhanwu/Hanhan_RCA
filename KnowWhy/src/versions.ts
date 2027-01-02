import type { RecordRow } from "./liveApi";

export function isDeployed(row: RecordRow) {
  return row.events.at(-1)?.status === "deployed";
}

export function prodVersion(index: number) {
  return `v${Math.floor(index / 10)}.${index % 10}`;
}

// The API's version is an immutable build ID. Only deployment events
// allocate PROD numbers, in deployment order across all runs.
export function releaseVersions(history: RecordRow[]) {
  const deployed = history
    .flatMap((row) => {
      const event = row.events.find((e) => e.status === "deployed");
      return event ? [{ row, time: Date.parse(event.time) }] : [];
    })
    .sort((a, b) => a.time - b.time);
  const builds = new Map<string, string>();
  const images = new Map<string, string>();
  if (deployed.length) images.set(deployed[0].row.baseline, prodVersion(0));
  deployed.forEach(({ row }, i) => {
    const version = prodVersion(i + 1);
    builds.set(row.version, version);
    images.set(row.image, version);
  });
  return {
    next: prodVersion(deployed.length + 1),
    builds,
    image: (id?: string | null) =>
      id
        ? (images.get(id) ?? (deployed.length ? "Unknown" : prodVersion(0)))
        : "Unavailable",
  };
}
