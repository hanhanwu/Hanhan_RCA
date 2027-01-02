import type { Session } from "./Live";
import Releases from "./Releases";
import { useEffect, useMemo, useState, useRef, type ReactNode } from "react";
import { cases as recorded, workflow, type Case } from "./data";
import logo from "../UI_design/KnowWhy_logo.png";
import "./style.css";

function titleCase(label: string) {
  return label.replace(/\b[a-z]+/g, (word, index) =>
    index > 0 && /^(a|an|the|and|at|for|in|of|on|per|to)$/.test(word)
      ? word
      : word[0].toUpperCase() + word.slice(1),
  );
}

function highlightCode(text: string) {
  // Match JSON field names, snake_case identifiers and dotted paths.
  const tokens = /("[a-zA-Z_]\w*"(?=\s*:)|\b[a-zA-Z]\w*(?:[._]\w+)+\b)/g;
  return text.split(tokens).map((part, i) =>
    i % 2 ? (
      <span className="code-token" key={i}>
        {part}
      </span>
    ) : (
      part
    ),
  );
}

function Bag() {
  return (
    <svg viewBox="0 0 84 84" className="bag" aria-hidden="true">
      <path
        d="M31 33V26a11 11 0 0 1 22 0v7"
        fill="none"
        stroke="#241608"
        strokeWidth="5"
      />
      <path d="M21 29H63L66 60Q66 68 58 68H26Q18 68 18 60Z" fill="#241608" />
      <path
        d="M31 48Q42 62 53 48"
        fill="none"
        stroke="#ffda42"
        strokeWidth="4"
        strokeLinecap="round"
      />
    </svg>
  );
}

function Detection({ count, live }: { count: number; live?: Session }) {
  const cases = live?.rows.length ? live.rows : recorded;
  const done = live ? !!live.rows.length : count === cases.length;
  const captured = live
    ? (live.job?.captured ?? 0)
    : Math.min(count + 1, cases.length);
  const checks = live ? (live.job?.deterministic ?? 0) : count;
  const stages = [
    {
      label: "Collecting Traces",
      started: true,
      complete: captured === cases.length,
    },
    {
      label: "Deterministic Checks",
      started: captured > 0,
      complete: checks === cases.length,
    },
    {
      label: "LLM Judge",
      started: checks > 0,
      complete: count === cases.length,
    },
  ];
  const checked =
    live && !done
      ? (live.job?.failures ?? [])
      : cases.slice(0, count).map((c) => c.failures);
  return (
    <section className="detection">
      <h1>{done ? "Detection Complete" : "Detecting Failures"}</h1>
      <div className="meter">
        {cases.map((c, i) => (
          <i
            key={c.name}
            className={i < count ? "lit" : i === count ? "pulse" : ""}
          />
        ))}
      </div>
      <div className="metrics" aria-live="polite">
        <div>
          <b>
            {count} / {cases.length}
          </b>
          Scenarios checked
        </div>
        <div>
          <b>{checked.filter(Boolean).length}</b>Scenarios flagged
        </div>
        <div>
          <b>{checked.reduce((sum, n) => sum + n, 0)}</b>Failed checks
        </div>
      </div>
      {stages.map(({ label, started, complete }) => (
        <div className="status" key={label}>
          {label}
          {done || complete ? (
            <span className="pass">Complete</span>
          ) : started && live?.job?.state !== "failed" ? (
            <span className="wait">Running</span>
          ) : null}
        </div>
      ))}
    </section>
  );
}

// Keep internal event keys for lookup, but describe the evidence in the UI.
function describeEvents(c: Case, text: string) {
  return text
    .replace(/ \(\bE\d+(?:\/E\d+)*\)/g, "")
    .replace(/\(E\d+[:,] /g, "(")
    .replace(/ stage at E\d+\b/g, " stage")
    .replace(/(tool result|Memory storage) E\d+\b/g, "$1")
    .replace(
      /\bE\d+(?:\/E\d+)* (?=open-orders record|tool result|order data|tool request)/g,
      "",
    )
    .replace(/\bE\d+(?:\/E\d+)*\b/g, (refs) =>
      refs
        .split("/")
        .map((id) => "the " + (c.events[id]?.stage.toLowerCase() ?? id))
        .join(" and "),
    );
}

type Inspect = (title: string, body: ReactNode) => void;
function Evidence({ c, ids }: { c: Case; ids: string[] }) {
  return (
    <>
      {ids.map((id) => (
        <div key={id}>
          <strong>
            {c.events[id].stage}
            {c.requests.length > 1 &&
              " · Turn " + (Number(c.events[id].path.match(/\d+/)?.[0]) + 1)}
          </strong>
          <pre>
            {highlightCode(JSON.stringify(c.events[id].value, null, 2))}
          </pre>
        </div>
      ))}
    </>
  );
}

function Analysis({
  c,
  page,
  tick,
  inspect,
  navigate,
  processing,
  waiting,
  startedAttempts,
}: {
  c: Case;
  page: number;
  tick: number;
  inspect: Inspect;
  navigate: (page: 3) => void;
  processing: boolean;
  waiting: boolean;
  startedAttempts?: string[];
}) {
  const rows = useMemo(() => workflow(c), [c]);
  const running = page === 4 && (waiting || tick < c.attempts.length);
  const success = c.attempts.find((a) => a.outcome === "passed");
  const fallback = c.attempts.find((a) => a.outcome === "recovered");

  const headings =
    page === 2
      ? ["Deterministic Judge", "LLM Judge"]
      : page === 3
        ? ["Rank", "Reasons", "Evidence"]
        : running
          ? []
          : ["Root Cause Location", "Summary"];
  const history = (
    <>
      {c.attempts.map((a, i) => (
        <article key={i}>
          <strong>
            {i + 1} · {titleCase(a.stage)} ·{" "}
            <span className={a.outcome}>{a.outcome}</span>
          </strong>
          <p>{highlightCode(describeEvents(c, a.proposal))}</p>
        </article>
      ))}
    </>
  );
  return (
    <section className={"table p" + page}>
      {["Workflow", ...headings].map((h) => (
        <div className="heading" key={h}>
          {h}
        </div>
      ))}
      {rows.map(
        ({ title, subtitle, functionName, checks, eventIds, suspects }, i) => {
          const failed = checks.some((x) => x.status === "fail");
          return (
            <div className="row" key={title}>
              <div className="step">
                <button
                  className={
                    failed &&
                    !(page === 4 && !running && (success || c.prevention))
                      ? "bad"
                      : ""
                  }
                  onClick={() =>
                    inspect(
                      title,
                      <>
                        {i === 1 ? <p>{c.requests.join(" → ")}</p> : null}
                        <Evidence c={c} ids={eventIds} />
                      </>,
                    )
                  }
                >
                  <b>0{i + 1}</b>
                  {(i === 0 || i === 6) && (
                    <svg
                      viewBox="0 0 28 28"
                      width="28"
                      fill="none"
                      stroke="white"
                      strokeWidth="2"
                    >
                      {i === 0 ? (
                        <>
                          <circle cx="14" cy="8" r="6" />
                          <path d="M2 26a12 10 0 0 1 24 0Z" />
                        </>
                      ) : (
                        <>
                          <rect x="2" y="6" width="24" height="19" rx="4" />
                          <path d="M14 6V1M9 13v4m10-4v4M10 22h8" />
                        </>
                      )}
                    </svg>
                  )}
                  <span>
                    {titleCase(title)}
                    <small>
                      {functionName && (
                        <span className="code-token">{functionName}</span>
                      )}
                      {highlightCode(subtitle)}
                    </small>
                  </span>
                </button>
              </div>
              {page === 2 &&
                ["deterministic", "lm_judge"].map((j) => {
                  const items = checks.filter((x) => x.judge === j),
                    n = items.filter((x) => x.status === "fail").length;
                  return (
                    <div
                      className="judge"
                      data-label={
                        j === "lm_judge" ? "LLM Judge" : "Deterministic Judge"
                      }
                      key={j}
                    >
                      {items.length ? (
                        <button
                          className={n ? "fail" : "pass"}
                          onClick={() =>
                            inspect(
                              title +
                                " · " +
                                (j === "lm_judge" ? "LLM" : "Deterministic") +
                                " Judge",
                              items.map((x, k) => (
                                <article key={k}>
                                  <strong>
                                    {x.status.toUpperCase()} ·{" "}
                                    {x.label.replaceAll("_", " ")}
                                  </strong>
                                  <p>
                                    {highlightCode(describeEvents(c, x.reason))}
                                  </p>
                                </article>
                              )),
                            )
                          }
                        >
                          {n ? (
                            <>
                              {n === 1 ? "× Fail" : "× " + n + " failed"}
                              <em>⌄</em>
                            </>
                          ) : (
                            "✓ Pass"
                          )}
                        </button>
                      ) : (
                        "—"
                      )}
                    </div>
                  );
                })}
              {page === 3 && (
                <div className="ranks">
                  {suspects.map((s) => {
                    const stage = c.events[s.location].stage;
                    return (
                      <div className="rank" key={s.rank}>
                        <div>
                          <em>{s.rank}</em>
                        </div>
                        <button
                          onClick={() =>
                            inspect(
                              stage,
                              <p>
                                {highlightCode(describeEvents(c, s.reason))}
                              </p>,
                            )
                          }
                        >
                          {titleCase(stage)}
                          <em>⌄</em>
                        </button>
                        <button
                          onClick={() =>
                            inspect(
                              "Evidence · " + stage,
                              <Evidence c={c} ids={s.evidence} />,
                            )
                          }
                        >
                          <span>View {s.evidence.length} Events</span>
                          <em>⌄</em>
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          );
        },
      )}
      {page === 3 && !c.suspects.length && (
        <div className="panel">
          {c.prevention || c.failures > 0
            ? "The draft was corrected during review."
            : "No faults detected."}
        </div>
      )}
      {page === 4 && (
        <div className={"panel " + (running ? "running" : "")}>
          {!running &&
            rows.map((row, i) => (
              <div
                className="result-line"
                key={row.title}
                style={{ gridRow: i + 1 }}
                aria-hidden="true"
              />
            ))}
          {running ? (
            <div>
              <h2>Running RCA Attempts</h2>
              <progress
                aria-label="RCA attempts completed"
                value={waiting ? undefined : tick}
                max={c.attempts.length || 1}
              />
              {c.attempts.map((a, i) => {
                const finished =
                  !waiting && (startedAttempts ? !!a.outcome : i < tick);
                const active = startedAttempts
                  ? startedAttempts.includes("attempt_" + (i + 1))
                  : i === tick;
                return (
                  <div className="attempt" key={i}>
                    <span>Attempt on Location {i + 1}</span>
                    {titleCase(a.stage)}
                    <strong
                      className={finished ? a.outcome : active ? "gold" : ""}
                    >
                      {finished ? a.outcome : active ? "Running…" : "Pending"}
                    </strong>
                  </div>
                );
              })}
            </div>
          ) : success ? (
            <div
              className="summary"
              style={{
                gridRow:
                  rows.findIndex((row) =>
                    row.suspects.some((s) => s.location === success.location),
                  ) + 1,
              }}
            >
              <button onClick={() => inspect("Recorded Attempts", history)}>
                <strong>✓ {titleCase(success.stage)}</strong>
                <small>
                  Attempt on Location {c.attempts.indexOf(success) + 1}
                </small>
              </button>
              <button
                onClick={() =>
                  inspect(
                    c.name,
                    <>
                      <p>{highlightCode(describeEvents(c, c.cause))}</p>
                      <p>{highlightCode(describeEvents(c, c.solution))}</p>
                      {history}
                    </>,
                  )
                }
              >
                <span>{highlightCode(describeEvents(c, c.cause))}</span>
                <em>⌄</em>
              </button>
            </div>
          ) : c.attempts.length > 0 ? (
            <div className="retry">
              <h2>No Successful Attempts</h2>
              <p>Try a different location in this workflow.</p>
              {fallback && !processing && (
                <button
                  className="link"
                  onClick={() =>
                    inspect(
                      "Recorded Fallback",
                      <>
                        <strong>
                          Fallback at Location{" "}
                          {c.attempts.indexOf(fallback) + 1} ·{" "}
                          {titleCase(fallback.stage)}
                        </strong>
                        <p>
                          {highlightCode(describeEvents(c, fallback.proposal))}
                        </p>
                      </>,
                    )
                  }
                >
                  View Recorded Fallback
                </button>
              )}
              <button
                className="link"
                onClick={() => inspect("Recorded Attempts", history)}
              >
                View Attempts
              </button>
            </div>
          ) : (
            <div className="control-result">
              <h2>
                {c.prevention
                  ? "Prevention Check Passed"
                  : c.failures
                    ? "Recovered During Review"
                    : "Healthy Control"}
              </h2>
              <p>{highlightCode(c.actual)}</p>
            </div>
          )}
          {!processing && !running && !success && c.attempts.length > 0 && (
            <button className="explore" onClick={() => navigate(3)}>
              Explore New Fault Locations →
            </button>
          )}
        </div>
      )}
    </section>
  );
}

// The outcomes already live in cases.json. Only remember which replay finished.
const resultKey = (item: Case) => "traceshark:rca:v1:" + item.name;
export default function App({ live }: { live?: Session }) {
  const job = live?.job;
  const cases: Case[] = live ? live.rows : recorded;
  const flagged = cases.filter((item) => item.failures);
  const releaseMode =
    !!job && ["verify", "build", "approve", "rollback"].includes(job.action);
  const correcting = job?.action === "attempts" || job?.action === "retry";
  const [preparing, setPreparing] = useState(releaseMode);
  const [reviewing, setReviewing] = useState(false);
  const [completed, setCompleted] = useState(() => {
    const saved = new Set<Case>();
    if (live) return saved;
    for (const item of cases) {
      const result = Number(sessionStorage.getItem(resultKey(item)));
      if (result === 4 || result === 5) saved.add(item);
    }
    return saved;
  });
  const [queue, setQueue] = useState<Case[]>([]);
  const processing = live ? correcting && live.busy : queue.length > 0;
  const activeTab = useRef<HTMLButtonElement>(null);
  const [page, setPage] = useState(
      job ? (correcting || releaseMode ? 4 : 1) : 0,
    ),
    [chosen, select] = useState<Case | undefined>(
      live ? undefined : cases.find((item) => item.name === "Wrong order"),
    ),
    [clock, setTick] = useState(0);
  const [pinned, pin] = useState<string>();
  const [following, followCase] = useState<string>();
  const byName = new Map(live?.rows.map((row) => [row.name, row]));
  function caseProgress(item: Case) {
    const row = byName.get(item.name);
    const target =
      row &&
      (job?.action === "attempts"
        ? row.failed && row.suspects.length > 0
        : row.id === job?.scenario);
    const liveAttempts =
      target && row ? job?.attemptsByCase?.[row.id] : undefined;
    // Step 3 already identified the locations. Retry rankings are only known
    // once the backend publishes them, so never show old attempts as new ones.
    const attempts =
      processing && target
        ? (liveAttempts ??
          (job?.action === "attempts"
            ? item.suspects.map(({ location }) => ({
                location,
                stage: item.events[location]?.stage ?? "",
                proposal: "",
                outcome: "",
              }))
            : []))
        : item.attempts;
    const complete = live
      ? processing && target
        ? !!liveAttempts?.length && liveAttempts.every((a) => !!a.outcome)
        : !!attempts.length || (page === 4 && !row?.failed)
      : completed.has(item);
    const started = row ? job?.launched?.[row.id] : undefined;
    const running =
      processing && !complete && (live ? !!started?.length : queue[0] === item);
    return { complete, running, attempts, started, target };
  }
  const tracked = live
    ? flagged.filter(
        (item) => job?.action === "attempts" || caseProgress(item).target,
      )
    : flagged;
  const countDone = tracked.filter(
    (item) => caseProgress(item).complete,
  ).length;
  const nextRunning =
    tracked.find((item) => caseProgress(item).running) ??
    tracked.find((item) => !caseProgress(item).complete);
  const engine =
    cases.find((item) => item.name === chosen?.name) ??
    flagged[0] ??
    cases[0] ??
    recorded[0];
  const selectedName =
    page === 4 ? (pinned ?? (live ? following : undefined)) : undefined;
  const current =
    cases.find((item) => item.name === selectedName) ??
    (processing && live ? nextRunning : undefined) ??
    engine;
  const view = caseProgress(current);
  // The browser owns focus. Arriving results only update the case they belong to.
  useEffect(() => {
    if (!processing || !live || pinned || page !== 4) return;
    if (!following) {
      if (nextRunning) followCase(nextRunning.name);
      return;
    }
    if (!view.complete || !nextRunning) return;
    const timer = setTimeout(() => followCase(nextRunning.name), 2000);
    return () => clearTimeout(timer);
  }, [
    processing,
    !!live,
    pinned,
    page,
    following,
    view.complete,
    nextRunning?.name,
  ]);
  const winner = view.attempts.find((a) => a.outcome === "passed");
  const c: Case =
    processing && live && view.target
      ? {
          ...current,
          attempts: view.attempts,
          cause:
            current.suspects.find((s) => s.location === winner?.location)
              ?.reason ?? current.cause,
          solution: winner?.proposal ?? current.solution,
        }
      : current;
  const tick = live
    ? page === 1
      ? cases.length || job?.count || 0
      : c.attempts.filter((a) => a.outcome).length
    : clock;
  const finished = (item: Case) => caseProgress(item).complete;
  const waiting = processing && !view.complete && !view.running;
  const [details, setDetails] = useState<ReactNode>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const limit =
    page === 1 ? cases.length : page === 4 ? engine.attempts.length : 0;
  const busy = live ? live.busy || (page === 1 && !cases.length) : tick < limit;
  useEffect(() => {
    if (live || !busy) return;
    const timer = setTimeout(
      () => setTick((t) => t + 1),
      matchMedia("(prefers-reduced-motion: reduce)").matches
        ? 0
        : page === 1
          ? 480
          : 1450,
    );
    return () => clearTimeout(timer);
  }, [busy, tick, page, engine]);
  useEffect(() => {
    if (live || busy) return;
    if (page === 1) sessionStorage.setItem("traceshark:detection", "done");
    if (page !== 4) return;
    if (!completed.has(engine)) {
      sessionStorage.setItem(resultKey(engine), String(page));
      setCompleted((prev) => new Set(prev).add(engine));
    }
  }, [page, engine, busy, completed]);

  useEffect(() => {
    if (page === 4)
      activeTab.current?.scrollIntoView({
        block: "nearest",
        inline: "nearest",
      });
  }, [page, current]);

  useEffect(() => {
    if (live || !processing || busy) return;
    const timer = setTimeout(
      () => {
        const remaining = queue.slice(1);
        setQueue(remaining);
        if (remaining.length) {
          select(remaining[0]);
          setTick(0);
        }
      },
      matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 2000,
    );
    return () => clearTimeout(timer);
  }, [queue, processing, busy]);

  function go(p: number, item = current, complete = false) {
    pin(undefined);
    followCase(undefined);
    if (live) {
      dialog.current?.close();
      if (live.busy) return;
      if (p === 0) {
        live.home();
        setPage(0);
        return;
      }
      if (p === 1 && !job) {
        live.start("runs");
        return;
      }
      if (p === 4 && job && !cases.some((row) => row.attempts.length)) {
        live.start("runs/" + job.run + "/attempts");
        return;
      }
      select(cases.includes(item) ? item : (flagged[0] ?? cases[0]));
      setPreparing(false);
      setPage(p);
      window.scrollTo(0, 0);
      return;
    }
    if (p === 1 && sessionStorage.getItem("traceshark:detection"))
      complete = true;
    // Run only unfinished tabs. Keep explicitly opened non-tab cases accessible.
    const pending =
      p === 4 && !complete
        ? [...flagged, ...(flagged.includes(item) ? [] : [item])].filter(
            (candidate) => !completed.has(candidate),
          )
        : [];
    setQueue(pending);
    if (pending.length) item = pending[0];
    else if (p === 4 && !complete && completed.has(item)) {
      complete = true;
    }
    setPreparing(false);
    select(item);
    setPage(p);
    setTick(complete ? (p === 1 ? cases.length : item.attempts.length) : 0);
    dialog.current?.close();
    document.querySelector("main")?.scrollTo(0, 0);
    window.scrollTo(0, 0);
  }
  const inspect: Inspect = (title, body) => {
    setDetails(
      <>
        <h2>{titleCase(title)}</h2>
        {body}
      </>,
    );
    dialog.current?.showModal();
  };
  const passed = live
    ? live.rows.filter((r) => r.fix)
    : [...completed].filter((item) =>
        item.attempts.some((attempt) => attempt.outcome === "passed"),
      );
  return (
    <>
      <header>
        <button
          disabled={live?.busy}
          title={page === 0 && live?.pending ? "Review Candidate" : undefined}
          onClick={() =>
            page === 0 && live?.pending
              ? inspect(
                  "Ready for Release",
                  <button
                    className="option"
                    onClick={() => live.resume(live.pending!.id)}
                  >
                    Review Candidate <span>{live.pending.version}</span>
                  </button>,
                )
              : go(0)
          }
        >
          <img src={logo} alt="" />
          KnowWhy
        </button>
        {page > 0 && (
          <button
            disabled={live?.busy}
            className="agent"
            onClick={() =>
              inspect(
                "Retail Support Agent",
                <>
                  <p>
                    {live
                      ? "All scenarios"
                      : "Recorded benchmark · All scenarios"}
                  </p>
                  {live?.pending && (
                    <button
                      className="option"
                      onClick={() => live.resume(live.pending!.id)}
                    >
                      Review Candidate <span>{live.pending.version}</span>
                    </button>
                  )}
                  {cases.map((item) => (
                    <button
                      className="option"
                      key={item.name}
                      onClick={() => go(2, item)}
                    >
                      {titleCase(item.name)}{" "}
                      <span>{item.failures} failed checks</span>
                    </button>
                  ))}
                  <button className="link" onClick={() => go(0)}>
                    Choose an Agent
                  </button>
                </>,
              )
            }
          >
            <Bag />
            Retail Support Agent <span>⌄</span>
          </button>
        )}
      </header>
      {live?.error && !preparing && <p role="alert">{live.error}</p>}
      {preparing ? (
        <Releases
          key={job?.state + String(live?.busy) + String(job?.ids?.length)}
          reviewing={reviewing}
          live={live}
          passed={passed}
          titleCase={titleCase}
          inspect={inspect}
          back={() => setPreparing(false)}
        />
      ) : page === 0 ? (
        <main className="home">
          <img src={logo} alt="KnowWhy" />
          <h1>Choose an Agent</h1>
          <button disabled={live?.busy} onClick={() => go(1)}>
            <Bag />
            Retail Support Agent<em>→</em>
          </button>
        </main>
      ) : (
        <main>
          {page === 1 ? (
            <Detection count={tick} live={live} />
          ) : (
            <>
              <h1>
                {page === 2
                  ? "Failure Detection"
                  : page === 3
                    ? "Suspected Fault Locations"
                    : "Root Cause Analysis"}{" "}
                per Case
                {!c.failures && " · " + titleCase(c.name)}
              </h1>
              {page === 4 && processing && tracked.length > 0 && (
                <div className="caseProgress">
                  <progress
                    aria-label="Scenarios completed"
                    max={tracked.length}
                    value={countDone}
                  />
                  <span aria-live="polite">
                    {countDone} / {tracked.length} scenarios completed
                  </span>
                  {pinned && (
                    <button
                      onClick={() => {
                        pin(undefined);
                        followCase(nextRunning?.name);
                      }}
                    >
                      Resume Auto-Follow
                    </button>
                  )}
                </div>
              )}
              <nav>
                {flagged.map((item) => (
                  <button
                    key={item.name}
                    ref={item === current ? activeTab : null}
                    aria-pressed={item === current}
                    onClick={() =>
                      processing ? pin(item.name) : go(page, item)
                    }
                  >
                    {titleCase(item.name)}
                    {caseProgress(item).running ? (
                      <b
                        className="processing"
                        role="img"
                        aria-label="Processing"
                      >
                        ◌
                      </b>
                    ) : processing && !finished(item) ? (
                      <b className="pending" role="img" aria-label="Pending">
                        ○
                      </b>
                    ) : page === 4 &&
                      finished(item) &&
                      !item.prevention &&
                      (!caseProgress(item).attempts.length ||
                        (caseProgress(item).attempts.some(
                          (a) => a.outcome === "recovered",
                        ) &&
                          !caseProgress(item).attempts.some(
                            (a) => a.outcome === "passed",
                          ))) ? (
                      <b
                        className="recovered"
                        role="img"
                        aria-label="Recovered"
                      >
                        ↺
                      </b>
                    ) : finished(item) &&
                      (item.prevention ||
                        caseProgress(item).attempts.some(
                          (a) => a.outcome === "passed",
                        )) ? (
                      <b className="resolved" aria-label="Resolved" role="img">
                        ✓
                      </b>
                    ) : page === 4 && finished(item) ? (
                      <b
                        className="unsuccessful"
                        role="img"
                        aria-label="Failed"
                      >
                        ×
                      </b>
                    ) : (
                      <b>{item.failures}</b>
                    )}
                  </button>
                ))}
              </nav>
              <Analysis
                key={c.name}
                {...{ c, page, inspect, processing }}
                tick={
                  processing && view.complete
                    ? c.attempts.length
                    : waiting
                      ? 0
                      : tick
                }
                startedAttempts={
                  processing && (live || waiting)
                    ? (view.started ?? [])
                    : undefined
                }
                waiting={waiting}
                navigate={(target) =>
                  live && job
                    ? live.start("runs/" + job.run + "/retry", {
                        scenario: live.rows.find((row) => row.name === c.name)
                          ?.id,
                      })
                    : go(target)
                }
              />
            </>
          )}
          <footer>
            <button
              disabled={live?.busy}
              onClick={() => go(page - 1, current, true)}
            >
              ← Previous
            </button>
            {page < 4 && (
              <button disabled={busy} onClick={() => go(page + 1)}>
                Next →
              </button>
            )}
            {page === 4 && !processing && passed.length > 0 && (
              <>
                <span className="passed">
                  {passed.length} {passed.length === 1 ? "fix" : "fixes"} passed
                </span>
                <button
                  className="prepare"
                  onClick={() => {
                    setReviewing(true);
                    setPreparing(true);
                  }}
                >
                  Prepare PROD Update →
                </button>
              </>
            )}
          </footer>
        </main>
      )}
      <dialog
        ref={dialog}
        onClick={(e) => {
          if (e.target === e.currentTarget) dialog.current?.close();
        }}
      >
        <section>
          <button
            className="close"
            aria-label="Close"
            onClick={() => dialog.current?.close()}
          >
            ×
          </button>
          {details}
        </section>
      </dialog>
    </>
  );
}
