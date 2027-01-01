import { useEffect, useRef, useState, type ReactNode } from "react";
import { cases, type Case } from "./data";
import {
  candidates,
  checks,
  corrections,
  deployment,
  historyKey,
  production,
  readHistory,
  simulateRelease,
  simulateVerification,
  type Release,
} from "./releaseSimulation";
import "./releases.css";

const titles = {
  prepare: "Prepare PROD Update",
  verify: "Verifying Fixes",
  approve: "Ready for Release",
  deploy: "Updating PROD",
  result: "Release Deployed",
  history: "Release History",
};
type Page = keyof typeof titles;
type Props = {
  passed: Case[];
  titleCase: (s: string) => string;
  inspect: (title: string, content: ReactNode) => void;
  back: () => void;
};
function Badge({ text }: { text: string }) {
  const good = ["Passed", "Verified", "Deployed", "Healthy"].includes(text);
  return (
    <span
      className={
        "badge " +
        (good ? "good" : text === "Needs review" ? "warn" : "badResult")
      }
    >
      {good ? "✓ " : ""}
      {text}
    </span>
  );
}
function Card({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="card">
      <h2>{title}</h2>
      {children}
    </section>
  );
}
function Pair({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="pair">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}
function Progress({
  step,
  total,
  release,
  issues,
}: {
  step: number;
  total: number;
  release?: Release;
  issues: string[];
}) {
  const needsReview = issues.filter((issue) => issue === "Needs review").length;
  const stages = release ? deployment : checks;
  const blocked = release?.blocked && step >= 2;
  const completed = blocked ? 1 : step;
  const amount = release
    ? completed
    : Math.floor((total * step) / stages.length);
  const max = release ? stages.length : total;
  return (
    <div className="progressGrid">
      <section className="card gauge">
        <div
          className="ring"
          role="progressbar"
          aria-label={release ? "Deployment" : "Verification"}
          aria-valuenow={amount}
          aria-valuemin={0}
          aria-valuemax={max}
        >
          <svg viewBox="0 0 200 200" aria-hidden="true">
            <circle cx="100" cy="100" r="94" />
            <circle
              cx="100"
              cy="100"
              r="94"
              pathLength="100"
              strokeDasharray="100"
              strokeDashoffset={100 - (100 * amount) / max}
            />
          </svg>
          <strong>
            {amount} / {max}
          </strong>
          <span>{release ? "steps complete" : "fixes checked"}</span>
        </div>
        <h2>
          {release
            ? release.baseline + " → " + release.version
            : "Retail Support Agent"}
        </h2>
        {!release && step === checks.length && (
          <span>
            {total - issues.length} verified · {needsReview}{" "}
            {needsReview === 1 ? "needs" : "need"} review ·{" "}
            {issues.length - needsReview} failed
          </span>
        )}
      </section>
      <Card title={release ? "Deployment Progress" : "Sandbox Checks"}>
        {stages.map((label, i) => {
          const issue =
            !release && i === 1 && issues.includes("Needs review")
              ? "Needs review"
              : !release && i === 2 && issues.includes("Failed")
                ? "Failed"
                : "";
          const state =
            i < completed
              ? issue || "Complete"
              : blocked
                ? i === 1
                  ? "Blocked"
                  : "Skipped"
                : i === step
                  ? "In progress"
                  : "Pending";
          const tone =
            state === "Complete"
              ? "good"
              : state === "In progress"
                ? "active"
                : state === "Failed" || state === "Blocked"
                  ? "badResult"
                  : state === "Needs review"
                    ? "warn"
                    : "";
          return (
            <div key={label} className={"check " + tone}>
              <b>
                {tone === "good"
                  ? "✓"
                  : tone === "active"
                    ? "◉"
                    : tone
                      ? "!"
                      : "○"}
              </b>
              <span>{label}</span>
              <strong>{state}</strong>
            </div>
          );
        })}
      </Card>
    </div>
  );
}

export default function Releases({ passed, titleCase, inspect, back }: Props) {
  const [history, setHistory] = useState(readHistory);
  const [page, setPage] = useState<Page>("prepare");
  const [choices, setSelected] = useState(() => candidates(passed, history));
  const [batch, setBatch] = useState<Case[]>([]);
  const [release, setRelease] = useState<Release>();
  const [step, setStep] = useState(0);
  const heading = useRef<HTMLHeadingElement>(null);
  const available = candidates(passed, history);
  const { baseline, version, installed } = production(history);
  const approving = page === "approve";
  const items = approving
    ? batch.filter((c) => simulateVerification(c) === "Verified")
    : available;
  const excluded = batch.filter((c) => simulateVerification(c) !== "Verified");
  const selected = items.filter((item) => choices.includes(item));
  const all = items.length > 0 && selected.length === items.length;
  const done = page === "verify" && step === checks.length;
  const stage =
    page === "result"
      ? 5
      : page === "deploy"
        ? 4
        : approving
          ? 3
          : page === "verify"
            ? 2
            : 1;
  const toggle = (item: Case) =>
    setSelected((prev) =>
      prev.includes(item) ? prev.filter((c) => c !== item) : [...prev, item],
    );
  function navigate(next: Page) {
    setPage(next);
    setStep(0);
  }
  useEffect(() => {
    window.scrollTo(0, 0);
    heading.current?.focus({ preventScroll: true });
  }, [page]);
  useEffect(() => {
    if (page !== "deploy" && page !== "verify") return;
    const deploying = page === "deploy";
    const end = deploying
      ? release?.blocked
        ? 2
        : deployment.length
      : checks.length;
    if (step === end && !deploying) return;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const timer = setTimeout(
      () => {
        if (step < end) {
          setStep(reduced ? end : step + 1);
          return;
        }
        if (release) {
          const updated = [release, ...history];
          sessionStorage.setItem(historyKey, JSON.stringify(updated));
          setHistory(updated);
          setPage("result");
        }
      },
      reduced ? 0 : step === end ? 850 : 1200,
    );
    return () => clearTimeout(timer);
  }, [page, step, release, history]);
  function verify() {
    setBatch(selected);
    navigate("verify");
  }
  function prepareRemaining() {
    setSelected(available);
    setRelease(undefined);
    setBatch([]);
    navigate("prepare");
  }
  function review() {
    setSelected(selected);
    navigate("prepare");
  }
  function evidence(item: Case) {
    const attempt = item.attempts.find((a) => a.outcome === "passed")!;
    inspect(
      item.name,
      <>
        <h3>Root Cause</h3>
        <p>{item.cause}</p>
        <h3>Passed Correction · {titleCase(attempt.stage)}</h3>
        <p>{attempt.proposal}</p>
        <h3>Recorded Reply</h3>
        <p>{item.actual}</p>
      </>,
    );
  }
  const result = page === "result" ? release : undefined;
  const title = result?.blocked
    ? "Release Blocked"
    : done
      ? "Verification Complete"
      : titles[page];
  const previous = (label: string, action: () => void) => (
    <button onClick={action}>← {label}</button>
  );
  const primary = (label: string, action: () => void, disabled = false) => (
    <button className="primary" disabled={disabled} onClick={action}>
      {label}
    </button>
  );
  return (
    <main className="releases">
      <div className="releaseHeading">
        <h1 aria-live="polite" ref={heading} tabIndex={-1}>
          {title}
        </h1>
        {page !== "history" && !result?.blocked && (
          <ol>
            {["Select", "Verify", "Approve", "Deploy"].map((label, i) => (
              <li
                key={label}
                className={
                  i + 1 < stage || (done && i === 1)
                    ? "good"
                    : i + 1 === stage
                      ? "warn"
                      : ""
                }
              >
                {i + 1 < stage || (done && i === 1) ? "✓" : i + 1} {label}
              </li>
            ))}
          </ol>
        )}
      </div>
      {(page === "prepare" || approving) && (
        <div className="selectionGrid">
          <section className="card fixList">
            <div className="fixRow labels">
              <input
                type="checkbox"
                aria-label="Select All"
                checked={all}
                disabled={!items.length}
                ref={(el) => {
                  if (el) el.indeterminate = !all && selected.length > 0;
                }}
                onChange={() => setSelected(all ? [] : items)}
              />
              <span>Scenario</span>
              <span>Correction</span>
              <span>Step {approving ? 5 : 4}</span>
            </div>
            {!items.length && (
              <p>
                {approving
                  ? "No fixes passed verification."
                  : "All passed fixes are already in simulated PROD."}
              </p>
            )}
            {items.map((item) => (
              <div key={item.name} className="fixRow">
                <input
                  aria-label={titleCase(item.name)}
                  type="checkbox"
                  checked={selected.includes(item)}
                  onChange={() => toggle(item)}
                />
                <button className="scenario" onClick={() => evidence(item)}>
                  <small>
                    {String(cases.indexOf(item) + 1).padStart(2, "0")}
                  </small>
                  {titleCase(item.name)}
                </button>
                <span>{corrections[item.name] ?? item.solution}</span>
                <Badge text={approving ? "Verified" : "Passed"} />
              </div>
            ))}
            {approving && excluded.length > 0 && (
              <>
                <h3>Excluded from This Release</h3>
                {excluded.map((item) => (
                  <div className="fixRow excluded" key={item.name}>
                    <button className="scenario" onClick={() => evidence(item)}>
                      {titleCase(item.name)}
                    </button>
                    <span>
                      {simulateVerification(item) === "Failed"
                        ? "Healthy control failed."
                        : "Independent replay was inconclusive."}
                    </span>
                    <Badge text={simulateVerification(item)} />
                  </div>
                ))}
              </>
            )}
          </section>
          <aside>
            <Card title="Selected Fixes">
              <strong className="count">
                {selected.length} of {items.length}
              </strong>
              <Pair
                label="PROD Version"
                value={approving ? baseline + " → " + version : baseline}
              />
            </Card>
            {approving ? (
              <Card title="Verification Results">
                <Pair label="Baseline" value="Current" />
                <Pair
                  label="New Regressions"
                  value={
                    excluded.some((c) => simulateVerification(c) === "Failed")
                      ? "0 in verified fixes"
                      : "0"
                  }
                />
                <Pair label="Restore Point" value={baseline} />
              </Card>
            ) : (
              <Card title="Other Outcomes">
                {cases
                  .filter(
                    (c) => !c.attempts.some((a) => a.outcome === "passed"),
                  )
                  .map((c) => (
                    <Pair
                      key={c.name}
                      label={titleCase(c.name)}
                      value={
                        c.attempts.some((a) => a.outcome === "recovered")
                          ? "Recovered"
                          : "No fix needed"
                      }
                    />
                  ))}
              </Card>
            )}
          </aside>
        </div>
      )}
      {(page === "verify" || page === "deploy") && (
        <Progress
          step={step}
          total={batch.length}
          release={page === "deploy" ? release : undefined}
          issues={excluded.map(simulateVerification)}
        />
      )}
      {result && (
        <div className="outcome">
          <section className="card verdict">
            <span className={result.blocked ? "badResult" : "good"}>
              {result.blocked ? "×" : "✓"}
            </span>
            <h2>
              {result.blocked
                ? "Two Fixes Conflict"
                : result.version + " Is Healthy"}
            </h2>
          </section>
          <div className="stats">
            {[
              ["Current PROD", baseline],
              [
                "Fixes Deployed",
                (result.blocked ? 0 : result.fixes.length) +
                  " of " +
                  result.fixes.length,
              ],
              ["Deployment Health", result.blocked ? "Unchanged" : "Healthy"],
            ].map(([label, value]) => (
              <Card key={label} title={label}>
                <strong>{value}</strong>
              </Card>
            ))}
          </div>
        </div>
      )}
      {page === "history" && (
        <div className="ledger">
          <Card title={baseline + " · Current PROD"}>
            <Badge text="Healthy" />{" "}
            <span> {installed.size} fixes deployed</span>
          </Card>
          <section className="card">
            <div className="record labels">
              <span>Version</span>
              <span>Outcome</span>
              <span>Changes</span>
              <span>Baseline</span>
              <span>Action</span>
            </div>
            {history.map((r, i) => (
              <div className="record" key={i}>
                <strong>{r.version}</strong>
                <Badge text={r.blocked ? "Blocked" : "Deployed"} />
                <span>
                  {r.blocked ? "Stage conflict" : r.fixes.length + " fixes"}
                </span>
                <span>{r.baseline}</span>
                <button
                  className="textLink"
                  onClick={() =>
                    inspect(
                      r.version + " · " + (r.blocked ? "Blocked" : "Deployed"),
                      <>
                        <p>
                          {r.baseline} → {r.version}
                        </p>
                        <ul>
                          {r.fixes.map((f) => (
                            <li key={f}>{titleCase(f)}</li>
                          ))}
                        </ul>
                        <p>
                          {r.blocked
                            ? "The combined release check failed. PROD stayed unchanged."
                            : r.version === baseline
                              ? "Rollback to " +
                                r.baseline +
                                " requires authorization."
                              : "Superseded release · Read only"}
                        </p>
                      </>,
                    )
                  }
                >
                  {r.blocked ? "View Conflict" : "View Result"} ↗
                </button>
              </div>
            ))}
          </section>
        </div>
      )}
      {(page !== "verify" || done) && page !== "deploy" && (
        <footer>
          {page === "prepare" && (
            <>
              {previous("Previous", back)}
              {primary("Verify in Sandbox →", verify, !selected.length)}
            </>
          )}
          {done && (
            <>
              {previous("Back to Review", () => navigate("prepare"))}
              {primary(
                "Ready for Release",
                () => {
                  setSelected(batch.filter((item) => !excluded.includes(item)));
                  navigate("approve");
                },
                excluded.length === batch.length,
              )}
            </>
          )}
          {approving && (
            <>
              {previous("Previous", review)}
              {primary(
                "Approve & Update PROD",
                () => {
                  setRelease(simulateRelease(history, selected));
                  navigate("deploy");
                },
                !selected.length,
              )}
            </>
          )}
          {result && (
            <>
              {result.blocked
                ? previous("Back to Analysis", back)
                : previous("Back to Preparation", prepareRemaining)}
              {result.blocked
                ? primary("Review Selection →", () => navigate("prepare"))
                : primary("Release History →", () => navigate("history"))}
            </>
          )}
          {page === "history" && previous("Back to Analysis", back)}
        </footer>
      )}
    </main>
  );
}
