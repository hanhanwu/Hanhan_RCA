import { useEffect, useMemo, useState, useRef, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { cases, flagged, failures, workflow, type Case } from "./data";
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

function Detection({ count }: { count: number }) {
  const checked = cases.slice(0, count),
    done = count === cases.length;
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
          <b>{checked.filter((c) => c.failures).length}</b>Scenarios flagged
        </div>
        <div>
          <b>{failures(checked)}</b>Failed checks
        </div>
      </div>
      {["Deterministic checks", "LLM judge"].map((label, i) => {
        const complete = i ? done : count >= 5;
        return (
          <div className="status" key={label}>
            {label}
            <span className={complete ? "pass" : "wait"}>
              {complete
                ? "Complete"
                : i
                  ? count < 5
                    ? "Pending"
                    : "Evaluating…"
                  : "Checking…"}
            </span>
          </div>
        );
      })}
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
        .map((id) => "the " + c.events[id].stage.toLowerCase())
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
}: {
  c: Case;
  page: number;
  tick: number;
  inspect: Inspect;
  navigate: (page: 3 | 5) => void;
}) {
  const rows = useMemo(() => workflow(c), [c]);
  const running = page === 4 && tick < c.attempts.length;
  const winner = c.attempts.find((a) => a.outcome === "passed");
  const fallback = c.attempts.find((a) => a.outcome === "recovered");
  const success = winner ?? (page === 5 ? fallback : undefined);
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
                    !(page >= 4 && !running && (success || c.prevention))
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
      {page >= 4 && (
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
              <progress value={tick} max={c.attempts.length} />
              {c.attempts.map((a, i) => (
                <div className="attempt" key={i}>
                  <span>Attempt on Location {i + 1}</span>
                  {titleCase(a.stage)}
                  <strong
                    className={i === tick ? "gold" : i > tick ? "" : a.outcome}
                  >
                    {i > tick ? "Pending" : i === tick ? "Running…" : a.outcome}
                  </strong>
                </div>
              ))}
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
                  {winner ? "Attempt on Location" : "Fallback at Location"}{" "}
                  {c.attempts.indexOf(success) + 1}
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
              {fallback && (
                <button className="link" onClick={() => navigate(5)}>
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
          {!running && !success && c.attempts.length > 0 && (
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
function resolved(item: Case, page: number) {
  return (
    page >= 4 &&
    (item.prevention ||
      item.attempts.some(
        (a) =>
          a.outcome === "passed" || (page === 5 && a.outcome === "recovered"),
      ))
  );
}
function App() {
  const [fixed, setFixed] = useState(
    () =>
      new Set(
        cases.filter((item) =>
          resolved(item, Number(sessionStorage.getItem(resultKey(item)))),
        ),
      ),
  );
  const [page, setPage] = useState(0),
    [c, select] = useState(
      cases.find((item) => item.name === "Wrong order") ?? cases[0],
    ),
    [tick, setTick] = useState(0);
  const [details, setDetails] = useState<ReactNode>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const limit = page === 1 ? cases.length : page === 4 ? c.attempts.length : 0;
  const busy = tick < limit;
  useEffect(() => {
    if (!busy) return;
    const timer = setTimeout(
      () => setTick((t) => t + 1),
      matchMedia("(prefers-reduced-motion: reduce)").matches
        ? 0
        : page === 1
          ? 480
          : 1450,
    );
    return () => clearTimeout(timer);
  }, [busy, tick, page, c]);
  useEffect(() => {
    if (!busy && resolved(c, page))
      setFixed((previous) =>
        previous.has(c) ? previous : new Set(previous).add(c),
      );
    if (page === 1 && !busy)
      sessionStorage.setItem("traceshark:detection", "done");
    if (
      page === 5 ||
      (page === 4 && !busy && !sessionStorage.getItem(resultKey(c)))
    )
      sessionStorage.setItem(resultKey(c), String(page));
  }, [page, c, busy]);
  function go(p: number, item = c, complete = false) {
    if (p === 1 && sessionStorage.getItem("traceshark:detection"))
      complete = true;
    if (p === 4 && !complete) {
      const saved = sessionStorage.getItem(resultKey(item));
      if (saved) {
        complete = true;
        p = saved === "5" ? 5 : 4;
      }
    }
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
  const passed = [...fixed].filter((item) =>
    item.attempts.some((attempt) => attempt.outcome === "passed"),
  );
  return (
    <>
      <header>
        <button onClick={() => go(0)}>
          <img src={logo} alt="" />
          KnowWhy
        </button>
        {page > 0 && (
          <button
            className="agent"
            onClick={() =>
              inspect(
                "Retail Support Agent",
                <>
                  <p>Recorded benchmark · All scenarios</p>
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
      {page === 0 ? (
        <main className="home">
          <img src={logo} alt="KnowWhy" />
          <h1>Choose an Agent</h1>
          <button onClick={() => go(1)}>
            <Bag />
            Retail Support Agent<em>→</em>
          </button>
        </main>
      ) : (
        <main>
          {page === 1 ? (
            <Detection count={tick} />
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
              <nav>
                {flagged.map((item) => (
                  <button
                    key={item.name}
                    aria-pressed={item === c}
                    onClick={() => go(Math.min(page, 4), item)}
                  >
                    {titleCase(item.name)}
                    {fixed.has(item) ? (
                      <b className="resolved" aria-label="Resolved" role="img">
                        ✓
                      </b>
                    ) : (
                      <b>{item.failures}</b>
                    )}
                  </button>
                ))}
              </nav>
              <Analysis
                {...{ c, page, tick, inspect }}
                navigate={(target) => go(target)}
              />
            </>
          )}
          <footer>
            <button onClick={() => go(page - 1, c, true)}>← Previous</button>
            {page < 4 && (
              <button disabled={busy} onClick={() => go(page + 1)}>
                Next →
              </button>
            )}
            {page >= 4 && passed.length > 0 && (
              <>
                <span className="passed">
                  {passed.length} {passed.length === 1 ? "fix" : "fixes"} passed
                </span>
                <button
                  className="prepare"
                  onClick={() =>
                    inspect(
                      "Prepare PROD Update",
                      <>
                        <p>
                          Offline benchmark · Verification and PROD updates are
                          unavailable.
                        </p>
                        <ul>
                          {passed.map((item) => (
                            <li key={item.name}>{item.name}</li>
                          ))}
                        </ul>
                      </>,
                    )
                  }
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
createRoot(document.getElementById("root")!).render(<App />);
