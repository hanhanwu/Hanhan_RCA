import "./live.css";
import { releaseVersions } from "./versions";
import { useEffect, useRef, useState } from "react";
import App from "./App";
import {
  api,
  follow,
  type Job,
  type Scenario,
  type RecordRow,
} from "./liveApi";

const last = "knowwhy:live:job";
type Prod = { healthy: boolean; image: string | null };
export type Session = {
  rows: Scenario[];
  prod: Prod;
  history: RecordRow[];
  versions: ReturnType<typeof releaseVersions>;
  job?: Job;
  verification?: Job;
  busy: boolean;
  error: string;
  start: (path: string, body?: object) => void;
  resume: (id: string) => void;
  home: () => void;
  pending?: Job;
};

export default function Live() {
  const [rows, setRows] = useState<Scenario[]>([]);
  const [prod, setProd] = useState<Prod>({ healthy: false, image: null });
  const [history, setHistory] = useState<RecordRow[]>([]);
  const [job, setJob] = useState<Job>();
  const [pending, setPending] = useState<Job>();
  const [verification, setVerification] = useState<Job>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  const currentRun = useRef("");
  async function refresh() {
    const [runtime, ledger, jobs] = await Promise.all([
      api<Prod>("production"),
      api<{ releases: RecordRow[] }>("releases"),
      api<Job[]>("jobs"),
    ]);
    setProd(runtime);
    setHistory(ledger.releases);
    setPending(
      jobs.find(
        (j) =>
          j.action === "build" &&
          j.state === "done" &&
          !j.superseded &&
          j.baseline === runtime.image &&
          ledger.releases.some((r) => r.candidate === j.id && !r.events.length),
      ),
    );
  }
  async function load(run: string) {
    const data = await api<Scenario[]>("runs/" + run + "/scenarios");
    setRows(
      data.map((c) => ({
        ...c,
        failures: c.checks.filter((check) => check.status === "fail").length,
      })),
    );
    currentRun.current = run;
  }
  async function run(request: Promise<Job>) {
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      const initial = await request;
      sessionStorage.setItem(last, initial.id);
      if (initial.action !== "detect" && currentRun.current !== initial.run)
        await load(initial.run);
      setJob(initial);
      const result =
        initial.state === "running"
          ? await follow(initial, setJob, new AbortController().signal)
          : initial;
      setJob(result);
      if (result.state === "failed") {
        setError(result.message);
        sessionStorage.removeItem(last);
      } else if (["detect", "attempts", "retry"].includes(result.action)) {
        await load(result.run);
      } else if (result.action === "verify") setVerification(result);
      else if (result.verification)
        setVerification(await api<Job>("jobs/" + result.verification));
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Cannot connect to KnowWhy");
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  function start(path: string, body: object = {}) {
    if (!lock.current)
      void run(api<Job>(path, body).then((job) => ({ ...body, ...job })));
  }
  function resume(id: string) {
    if (!lock.current) void run(api<Job>("jobs/" + id));
  }
  function home() {
    if (lock.current) return;
    sessionStorage.removeItem(last);
    setJob(undefined);
    setRows([]);
    currentRun.current = "";
    setVerification(undefined);
    setError("");
  }
  useEffect(() => {
    const id = sessionStorage.getItem(last);
    if (id) resume(id);
    else
      void refresh().catch(() =>
        setError("Cannot connect to the local backend."),
      );
  }, []);
  return (
    <App
      key={job?.id ?? "home"}
      live={{
        rows,
        prod,
        history,
        versions: releaseVersions(history),
        job,
        verification,
        busy,
        error,
        start,
        resume,
        home,
        pending,
      }}
    />
  );
}
