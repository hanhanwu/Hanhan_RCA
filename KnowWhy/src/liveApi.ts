import type { Case } from "./data";

export type Scenario = Case & {
  id: string;
  failed: boolean;
  fix: null | {
    id: string;
    stage: string;
    proposal: string;
    program: unknown;
    digest: string;
    programDigest: string;
  };
};
export type Job = {
  id: string;
  run: string;
  action: string;
  state: "running" | "done" | "failed";
  message: string;
  existingFailures?: string[];
  superseded?: boolean;
  scenario?: string;
  attempt?: string;
  count?: number;
  captured?: number;
  failures?: number[];
  deterministic?: number;
  total?: number;
  launched?: Record<string, string[]>;
  attemptsByCase?: Record<string, Case["attempts"]>;
  deployStep?: number;
  buildProgress?: [number, number] | null;
  verifying?: string[];
  verification?: string;
  checks?: { id: string; status: string; reason?: string; checks?: unknown }[];
  image?: string;
  baseline?: string;
  version?: string;
  ids?: string[];
};
export type RecordRow = {
  run: string;
  version: string;
  image: string;
  baseline: string;
  status: string;
  candidate?: string;
  changes?: { added: string[]; retained: string[] };
  events: { status: string; time: string }[];
  lineage: { step4: string; program: string }[];
};

export async function api<T>(
  path: string,
  body?: object,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch("/api/" + path, {
    method: body ? "POST" : "GET",
    headers: {
      "X-KnowWhy": "local",
      "Content-Type": "application/json",
    },
    body: body
      ? JSON.stringify({ ...body, request_id: crypto.randomUUID() })
      : undefined,
    signal,
    cache: "no-store",
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));

    throw new Error(
      typeof error.detail === "string"
        ? error.detail
        : "Operation failed (" + response.status + ")",
    );
  }
  return response.json();
}
export async function follow(
  job: Job,
  update: (value: Job) => void,
  signal: AbortSignal,
) {
  const response = await fetch(
    "/api/runs/" + job.run + "/events?job=" + job.id,
    {
      headers: { "X-KnowWhy": "local" },
      signal,
    },
  );
  if (!response.ok || !response.body)
    throw Error("Cannot connect to progress stream. Reload to reconnect.");
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) throw Error("Progress stream interrupted. Reload to reconnect.");
    buffer += value;
    const events = buffer.split("\n\n");
    buffer = events.pop()!;
    for (const event of events) {
      if (!event.startsWith("data: ")) continue;
      const row: Job = JSON.parse(event.slice(6));
      update(row);
      if (row.state !== "running") return row;
    }
  }
}
