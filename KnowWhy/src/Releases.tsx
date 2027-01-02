import type { Session } from "./Live";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { cases as recorded, type Case } from "./data";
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
  reviewing: boolean;
  live?: Session;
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
  ring,
  step,
  total,
  release,
  issues,
  items,
  live,
}: {
  ring: React.RefObject<SVGCircleElement | null>;
  live?: Session;
  step: number;
  total: number;
  release?: Release;
  issues: string[];
  items: { label: string; status: string }[];
}) {
  const needsReview = issues.filter((issue) => issue === "Needs review").length;
  const job = live?.job;
  const building = job?.action === "build";
  const perFix = !release && !building;
  const stages = release
    ? deployment
    : building
      ? [
          "Verify selected fixes",
          "Compare workflows",
          "Bind the baseline",
          "Test the combined image",
        ]
      : items.map((item) => item.label);
  const blocked = release?.blocked && step >= 2;
  const completed = release
    ? live
      ? job?.state === "done"
        ? deployment.length
        : (job?.deployStep ?? 3)
      : blocked
        ? 1
        : step
    : building
      ? job?.message.startsWith("Building")
        ? 3
        : job?.message.startsWith("Binding")
          ? 2
          : 1
      : live
        ? (job?.checks?.length ?? 0)
        : Math.floor((total * step) / checks.length);
  const counts = building && !release ? job?.buildProgress : null;
  const amount = completed + (counts?.[1] ? counts[0] / counts[1] : 0);
  const max = perFix ? total : stages.length;
  return (
    <div className={"progressGrid" + (perFix ? " perFix" : "")}>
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
              ref={ring}
              pathLength="100"
              strokeDasharray="100"
              strokeDashoffset={100 - (100 * amount) / (max || 1)}
            />
          </svg>
          <strong>
            {completed} / {max}
          </strong>
          <span>{perFix ? "fixes checked" : "steps complete"}</span>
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
      <Card
        title={
          release
            ? "Deployment Progress"
            : building
              ? "Combined Release Checks"
              : "Sandbox Checks"
        }
      >
        {stages.map((label, i) => {
          const state = perFix
            ? live
              ? items[i].status
              : i < completed
                ? items[i].status
                : i === completed
                  ? "Running"
                  : "Pending"
            : i < completed
              ? "Complete"
              : blocked
                ? i === 1
                  ? "Blocked"
                  : "Skipped"
                : i === completed
                  ? "Running"
                  : "Pending";
          const tone =
            state === "Complete" || state === "Verified"
              ? "good"
              : state === "Running"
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
              <span>
                {label}
                {counts && i === completed && ` · ${counts[0]} / ${counts[1]}`}
              </span>
              <strong>{state}</strong>
            </div>
          );
        })}
      </Card>
    </div>
  );
}

export default function Releases({
  reviewing,
  live,
  passed,
  titleCase,
  inspect,
  back,
}: Props) {
  const cases: Case[] = live?.rows ?? recorded;
  const job = live?.job;
  const verification = job?.action === "verify" ? job : live?.verification;
  const fix = (c: Case) => live?.rows.find((row) => row.name === c.name)?.fix;
  const current = live?.history.find(
    (r) => r.image && r.image === live.prod.image,
  );
  const changes = current?.changes;
  const active = new Set([
    ...(changes?.added ?? []),
    ...(changes?.retained ?? []),
  ]);
  const [offlineHistory, setHistory] = useState(() =>
    live ? [] : readHistory(),
  );
  const history: Release[] = live
    ? live.history.map((r) => ({
        baseline: live.versions.image(r.baseline),
        version: live.versions.builds.get(r.version) ?? "—",
        blocked: r.status === "blocked",
        fixes: r.lineage.map(
          (line) =>
            cases.find((c) => line.step4.endsWith("/" + fix(c)?.id))?.name ??
            line.step4,
        ),
      }))
    : offlineHistory;
  const available = live
    ? passed.filter((c) => !active.has(fix(c)!.programDigest))
    : candidates(passed, history);
  const { baseline, version, installed } = live
    ? {
        baseline: live.versions.image(live.prod.image),
        version:
          live.versions.builds.get(job?.version ?? "") ?? live.versions.next,
        installed: active,
      }
    : production(history);
  const progress = job?.state === "running" || live?.busy;
  const initial: Page = reviewing
    ? "prepare"
    : job?.action === "rollback"
      ? progress
        ? "deploy"
        : "history"
      : job?.action === "approve"
        ? progress
          ? "deploy"
          : "result"
        : job?.action === "build"
          ? progress
            ? "verify"
            : job.state === "done"
              ? "approve"
              : "result"
          : job?.action === "verify" && job.state !== "failed"
            ? "verify"
            : "prepare";
  const [page, setPage] = useState<Page>(initial);
  const ids = job?.ids ?? job?.checks?.map((r) => r.id);
  const included = passed.filter((c) => ids?.includes(fix(c)?.id ?? ""));
  const [choices, setSelected] = useState(() =>
    initial === "approve" || initial === "verify" ? included : available,
  );
  const [batch, setBatch] = useState<Case[]>(() =>
    live
      ? passed.filter(
          (c) =>
            verification?.checks?.some((r) => r.id === fix(c)?.id) ||
            included.includes(c),
        )
      : [],
  );
  const [release, setRelease] = useState<Release | undefined>(() =>
    live
      ? {
          baseline: job?.baseline
            ? live.versions.image(job.baseline)
            : baseline,
          version,
          fixes: included.map((c) => c.name),
          blocked: job?.state === "failed",
        }
      : undefined,
  );
  const [step, setStep] = useState(
    live && !progress && job?.action === "verify" ? checks.length : 0,
  );
  const heading = useRef<HTMLHeadingElement>(null);
  function outcome(c: Case) {
    if (!live) return simulateVerification(c);
    const status = verification?.checks?.find(
      (r) => r.id === fix(c)?.id,
    )?.status;
    return status === "benchmark_passed"
      ? "Verified"
      : status === "review" || status === "needs_review"
        ? "Needs review"
        : "Failed";
  }
  const approving = page === "approve";
  const items = approving
    ? batch.filter((c) => outcome(c) === "Verified")
    : available;
  const excluded = batch.filter((c) => outcome(c) !== "Verified");
  const selected = items.filter((item) => choices.includes(item));
  const changed =
    !!live &&
    approving &&
    (selected.length !== job?.ids?.length ||
      selected.some((item) => !job?.ids?.includes(fix(item)!.id)));
  const all = items.length > 0 && selected.length === items.length;
  const done = page === "verify" && step === checks.length;
  const ring = useRef<SVGCircleElement>(null);
  const [ringFinished, setRingFinished] = useState(false);
  useLayoutEffect(() => {
    setRingFinished(false);
    if (!done) return;
    let active = true;
    const transitions = ring.current?.getAnimations() ?? [];
    Promise.allSettled(transitions.map((animation) => animation.finished)).then(() => {
      if (active) setRingFinished(true);
    });
    return () => {
      active = false;
    };
  }, [done]);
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
    if (live) return;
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
    if (live && job) {
      live.start("fixes/prepare", {
        run: job.run,
        ids: selected.map((c) => fix(c)!.id),
      });
      return;
    }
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
  const otherOutcomes = cases.flatMap((item) => {
    if (item.attempts.some((a) => a.outcome === "passed")) return [];
    const failed = live?.rows.find((r) => r.name === item.name)?.failed;
    const recovered =
      item.attempts.some((a) => a.outcome === "recovered") ||
      (failed === false && item.failures > 0);
    if (!recovered && !failed && !item.attempts.length) return [];
    return [{ item, recovered }];
  });
  function evidence(item: Case) {
    const attempt =
      fix(item) ?? item.attempts.find((a) => a.outcome === "passed")!;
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
  const title =
    page === "verify" && job?.action === "build"
      ? "Testing Combined Release"
      : page === "deploy" && job?.action === "rollback"
        ? "Rolling Back PROD"
        : result?.blocked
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
      {live?.error && !result && <p role="alert">{live.error}</p>}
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
                <span className={live ? "proposal" : undefined}>
                  {live
                    ? fix(item)?.proposal
                    : (corrections[item.name] ?? item.solution)}
                </span>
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
                      {live
                        ? (verification?.checks?.find(
                            (r) => r.id === fix(item)?.id,
                          )?.reason ?? "Sandbox checks did not pass.")
                        : outcome(item) === "Failed"
                          ? "Healthy control failed."
                          : "Independent replay was inconclusive."}
                    </span>
                    <Badge text={outcome(item)} />
                  </div>
                ))}
              </>
            )}
          </section>
          <aside
            className={
              approving && (job?.existingFailures?.length ?? 0) > 3
                ? "compactResults"
                : undefined
            }
          >
            <Card title="Selected Fixes">
              <strong className="count">
                {selected.length} of {items.length}
              </strong>
              <Pair
                label="PROD Version"
                value={
                  approving && !changed ? baseline + " → " + version : baseline
                }
              />
            </Card>
            {approving ? (
              <Card title="Verification Results">
                <Pair
                  label="Baseline"
                  value={
                    live && job?.baseline !== live.prod.image ? (
                      <span className="warn">Changed</span>
                    ) : (
                      "Current"
                    )
                  }
                />
                {live &&
                  job?.existingFailures?.map((id) => (
                    <Pair
                      key={id}
                      label={titleCase(
                        live.rows.find((r) => r.id === id)?.name ?? id,
                      )}
                      value={<span className="badResult">Still failing</span>}
                    />
                  ))}
                <Pair
                  label="New Regressions"
                  value={
                    changed ? (
                      <span className="warn">Pending</span>
                    ) : excluded.some((c) => outcome(c) === "Failed") ? (
                      "0 in verified fixes"
                    ) : (
                      "0"
                    )
                  }
                />
                <Pair label="Restore Point" value={baseline} />
              </Card>
            ) : (
              otherOutcomes.length > 0 && (
                <Card title="Other Outcomes">
                  {otherOutcomes.map(({ item, recovered }) => (
                    <Pair
                      key={item.name}
                      label={titleCase(item.name)}
                      value={
                        recovered ? (
                          <span className="warn">Recovered</span>
                        ) : (
                          <span className="badResult">Unresolved</span>
                        )
                      }
                    />
                  ))}
                </Card>
              )
            )}
          </aside>
        </div>
      )}
      {(page === "verify" || page === "deploy") && (
        <Progress
          ring={ring}
          live={live}
          step={step}
          total={
            live && job?.action === "build" ? included.length : batch.length
          }
          release={page === "deploy" ? release : undefined}
          items={batch.map((c) => {
            const id = fix(c)?.id;
            const checked = job?.checks?.find((r) => r.id === id);
            return {
              label: titleCase(c.name),
              status:
                !live || checked
                  ? outcome(c)
                  : id && job?.verifying?.includes(id)
                    ? "Running"
                    : "Pending",
            };
          })}
          issues={excluded.map(outcome)}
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
                ? live
                  ? job?.action === "approve"
                    ? "Deployment Failed"
                    : "Release Check Failed"
                  : "Two Fixes Conflict"
                : result.version +
                  (live && !live.prod.healthy
                    ? " · Health Unavailable"
                    : " Is Healthy")}
            </h2>
            {live?.error && <p role="alert">{live.error}</p>}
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
              [
                "Deployment Health",
                live
                  ? live.prod.healthy
                    ? "Healthy"
                    : "Unavailable"
                  : result.blocked
                    ? "Unchanged"
                    : "Healthy",
              ],
            ].map(([label, value]) => (
              <Card key={label} title={label}>
                <strong
                  className={
                    label === "Current PROD" && live ? "prodVersion" : undefined
                  }
                >
                  {value}
                </strong>
              </Card>
            ))}
          </div>
        </div>
      )}
      {page === "history" && (
        <div className="ledger">
          <Card title={baseline + " · Current PROD"}>
            <Badge
              text={live && !live.prod.healthy ? "Unavailable" : "Healthy"}
            />{" "}
            <span>
              {" "}
              {installed.size} {live ? "programs" : "fixes"} deployed
            </span>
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
                <Badge
                  text={
                    live
                      ? titleCase(
                          live.history[i].events.at(-1)?.status ??
                            live.history[i].status,
                        )
                      : r.blocked
                        ? "Blocked"
                        : "Deployed"
                  }
                />
                <span>
                  {r.blocked
                    ? live
                      ? "Check failed"
                      : "Stage conflict"
                    : r.fixes.length + " fixes"}
                </span>
                <span>{r.baseline}</span>
                <button
                  className="textLink"
                  onClick={() =>
                    inspect(
                      r.version +
                        " · " +
                        (live
                          ? (live.history[i].events.at(-1)?.status ??
                            live.history[i].status)
                          : r.blocked
                            ? "Blocked"
                            : "Deployed"),
                      <>
                        <p>
                          {r.baseline} → {r.version}
                        </p>
                        <ul>
                          {r.fixes.map((f) => (
                            <li key={f}>{titleCase(f)}</li>
                          ))}
                        </ul>
                        {live ? (
                          current === live.history[i] &&
                          current.candidate &&
                          current.events.at(-1)?.status === "deployed" && (
                            <button
                              onClick={() => {
                                if (
                                  window.confirm(
                                    "Roll back simulated PROD to " +
                                      r.baseline +
                                      "?",
                                  )
                                ) {
                                  document.querySelector("dialog")?.close();
                                  live.start(
                                    "releases/" +
                                      current.candidate +
                                      "/rollback",
                                    { image: current.baseline },
                                  );
                                }
                              }}
                            >
                              Roll Back PROD
                            </button>
                          )
                        ) : (
                          <p>
                            {r.blocked
                              ? "The combined release check failed. PROD stayed unchanged."
                              : r.version === baseline
                                ? "Rollback to " +
                                  r.baseline +
                                  " requires authorization."
                                : "Superseded release · Read only"}
                          </p>
                        )}
                      </>,
                    )
                  }
                >
                  {r.blocked && !live ? "View Conflict" : "View Result"} ↗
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
              {ringFinished && primary(
                "Ready for Release",
                () => {
                  if (live && job) {
                    live.start("releases/prepare", {
                      run: job.run,
                      verification: job.id,
                      baseline: live.prod.image,
                      ids: batch
                        .filter((c) => !excluded.includes(c))
                        .map((c) => fix(c)!.id),
                    });
                    return;
                  }
                  setSelected(batch.filter((item) => !excluded.includes(item)));
                  navigate("approve");
                },
                excluded.length === batch.length ||
                  (!!live && !live.prod.healthy),
              )}
            </>
          )}
          {approving && (
            <>
              {previous("Previous", review)}
              {primary(
                changed ? "Ready for Release" : "Approve & Update PROD",
                () => {
                  if (live && job) {
                    if (changed) {
                      live.start("releases/prepare", {
                        run: job.run,
                        verification: job.verification,
                        baseline: live.prod.image,
                        ids: selected.map((item) => fix(item)!.id),
                      });
                      return;
                    }
                    live.start("releases/" + job.id + "/approve", {
                      image: job.image,
                    });
                    return;
                  }
                  setRelease(simulateRelease(history, selected));
                  navigate("deploy");
                },
                !selected.length ||
                  (!!live &&
                    (job?.baseline !== live.prod.image || !live.prod.healthy)),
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
