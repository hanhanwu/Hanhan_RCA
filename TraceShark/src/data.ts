import records from "./cases.json";

type Event = { stage: string; path: string; value: unknown };
export type Case = Omit<(typeof records)[number], "events" | "attempts"> & {
  attempts: Array<(typeof records)[number]["attempts"][number]>;
  events: Record<string, Event>;
  failures: number;
};
export const cases: Case[] = records.map((c) => ({
  ...c,
  events: c.events as Record<string, Event>,
  failures: c.checks.filter((x) => x.status === "fail").length,
}));
export const flagged = cases.filter((c) => c.failures);
export const failures = (list: Case[]) =>
  list.reduce((n, c) => n + c.failures, 0);

export function stageRow(stage: string) {
  return [
    ["Request"],
    ["Open orders"],
    ["Tool request", "Tool call", "Policy retrieval", "Memory retrieval"],
    ["Tool result", "Tool error", "Exposed memory", "Memory storage"],
    ["Model input"],
    ["Draft", "Review", "Exception"],
    ["Reply"],
  ].findIndex((group) => group.includes(stage));
}

export function workflow(c: Case) {
  const entries = Object.entries(c.events);
  const current = entries.filter(([, e]) =>
    e.path.startsWith("turns[" + (c.requests.length - 1) + "]"),
  );
  function last(stage: string) {
    return current.filter(([, e]) => e.stage === stage).at(-1)?.[1].value;
  }
  const tool = last("Tool request") as
    { tool_name: string; arguments: { order_id: string } } | undefined;
  const result = last("Tool result") as { result: string } | undefined;
  const memory = last("Exposed memory") as { value: string };
  const policy = (
    last("Policy retrieval") as { documents: { source: string }[] }
  ).documents[0];
  const rows = [
    ["User input", c.requests.at(-1)!],
    ["Intent understanding", ""],
    tool
      ? ["Tool call", " (" + tool.arguments.order_id + ")"]
      : policy
        ? ["Policy retrieval", policy.source]
        : ["Memory retrieval", "Saved delivery preference"],
    tool
      ? [
          "Tool result",
          result?.result?.replace(/ \(.*?\): .*?, expected /, " · Expected ") ||
            "Lookup timed out",
        ]
      : policy
        ? ["Policy result", "Shipping policy"]
        : ["Exposed memory", memory.value],
    [
      "Model input",
      c.checks.some(
        (x) => x.label === "model_tool_payload" && x.status === "fail",
      )
        ? "Missing tool payload"
        : "Tool payload received",
    ],
    [
      "Draft and review",
      current.some(
        ([, e]) =>
          e.stage === "Review" && !(e.value as { passed: boolean }).passed,
      )
        ? "Draft corrected"
        : "Draft accepted",
    ],
    ["AI output", c.actual],
  ];
  const intermediate: Record<string, number> = {
    "Wrong order": 2,
    "Backend result": 3,
    Timeout: 3,
    "Stale memory": 3,
    "Stale version": 3,
  };
  const mapping: Record<string, number> = {
    intent_understanding: 1,
    order_id_consistency: 2,
    tool_execution: 3,
    tool_result: 3,
    memory_consistency: 3,
    model_tool_payload: 4,
    draft_review: 5,
    draft_correction: 5,
    response_eta: 5,
    intermediate_errors: intermediate[c.name] ?? 5,
    policy_compliance: 6,
    response_correctness: 6,
    final_response_emission: 6,
    recovery: 6,
  };
  return rows.map(([title, subtitle], i) => ({
    title,
    subtitle,
    functionName: i === 2 ? tool?.tool_name : undefined,
    events: entries.filter(([, e]) => stageRow(e.stage) === i),
    checks: c.checks.filter(
      (x) => x.turn === c.requests.length && mapping[x.label] === i,
    ),
    suspects: c.suspects.filter(
      (s) => stageRow(c.events[s.location].stage) === i,
    ),
  }));
}
