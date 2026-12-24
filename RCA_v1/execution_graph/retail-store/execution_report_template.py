"""HTML source for the standalone execution reports."""

REPORT_TEMPLATE = r'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Retail execution graphs</title>
<style>
:root {
  color-scheme: light;
  --ink: #182620;
  --muted: #506159;
  --line: #d9e2db;
  --accent: #315e49;
  --paper: #fbfcf9;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--paper); color: var(--ink); font: 15px/1.5 system-ui, sans-serif; }
main { max-width: 1120px; margin: auto; padding: 42px 28px 64px; }
h1, h2 { line-height: 1.14; font-weight: 650; letter-spacing: -.035em; }
h1 { font-size: clamp(2.1rem, 5vw, 3.5rem); margin: 0 0 21px; }
h2 { font-size: 1.5rem; margin: 0 0 16px; }
nav { display: flex; gap: 18px; flex-wrap: wrap; }
nav a { color: var(--accent); text-underline-offset: 4px; }
section { border-top: 1px solid var(--line); padding-top: 22px; margin-top: 28px; }
.scroll { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; text-align: left; }
.comparison { min-width: 700px; table-layout: fixed; }
.comparison thead th:first-child { width: 145px; }
th, td { border-bottom: 1px solid var(--line); padding: 8px 10px; vertical-align: middle; }
thead { background: #eaf0eb; }
thead th { font-weight: 650; }
tbody th { color: var(--muted); font-weight: 550; }
.comparison tbody th { border-left: 2px solid #779587; }
.comparison tr:last-child { background: #edf3ef; }
button, select { font: inherit; }
.evidence {
  color: var(--ink); border: 1px solid transparent; border-radius: 5px; text-align: left;
  background: transparent; padding: 4px 6px; margin: 0; cursor: pointer; white-space: pre-line;
}
.evidence:hover { border-color: #9fb7a9; background: #edf3ef; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
td .evidence, .flow .evidence { display: block; }
.evidence.flag { background: #f9e9e0; color: #813a21; }
.evidence.error { background: #fce5e7; border-color: #e6a0a8; color: #9b2538; }
.evidence.error:hover { background: #f9d7dc; border-color: #c65c6c; }
.error-label { display: block; font-size: .8rem; font-weight: 700; }
.evidence.pass { color: #2f6449; }
.flow {
  display: grid; grid-template-columns: repeat(6, 1fr); gap: 16px;
  list-style: none; padding: 0; margin: 0;
}
.flow li { position: relative; border: 1px solid var(--line); border-radius: 7px; padding: 10px; background: white; }
.flow li + li::before { content: "→"; position: absolute; left: -16px; top: 42%; color: var(--accent); }
.flow span { display: block; color: var(--muted); font-weight: 600; margin: 0 6px 3px; }
select { margin: 0 0 0 8px; padding: 5px 10px; border: 1px solid #9fb7a9; background: white; border-radius: 5px; color: var(--ink); }
.meta { color: var(--muted); font-size: .85rem; overflow-wrap: anywhere; }
.timeline { min-width: 600px; }
.timeline thead th:first-child { width: 34%; }
.timeline .ms { white-space: nowrap; text-align: right; font-variant-numeric: tabular-nums; width: 12%; }
.timeline th, .timeline td { padding: 4px 8px; }
.track { height: 13px; position: relative; background: #eef2ee; border-radius: 3px; }
.bar { position: absolute; top: 2px; bottom: 2px; left: var(--start); width: max(2px, var(--width)); border-radius: 3px; background: #567c65; pointer-events: none; }
.bar.event { background: #8a5846; }
.timeline [data-clock-node] .track { cursor: crosshair; }
.timeline [data-state="active"] { background: #e5f4e9; }
.timeline [data-state="active"] .bar { background: #146548; }
.timeline [data-state="upcoming"] .bar { opacity: .48; }
.timeline-playhead { position: absolute; left: var(--playhead, 0%); top: -4px; bottom: -4px; width: 1px; background: #223e30; pointer-events: none; }
.playback-timeline { max-height: min(45vh, 420px); border: 1px solid var(--line); border-radius: 8px; }
.playback-timeline thead { position: sticky; top: 0; z-index: 2; }
.playback { display: grid; gap: 9px; margin-top: 14px; padding: 11px 13px; background: white; border: 1px solid var(--line); border-radius: 8px; }
.playback-toolbar { display: flex; align-items: center; flex-wrap: wrap; gap: 7px; }
.playback-toolbar button { color: var(--ink); background: white; border: 1px solid #b9cbbd; border-radius: 6px; padding: 4px 9px; cursor: pointer; }
.playback-toolbar button:hover { background: #edf3ef; }
.playback-toolbar button:disabled { opacity: .55; cursor: default; }
.playback-toolbar .play-primary { color: white; background: #27654b; border-color: #27654b; min-width: 72px; }
.playback-toolbar .play-primary:hover { background: #194d37; }
.playback-toolbar select { margin: 0; }
.trace-loop { cursor: pointer; display: inline-flex; align-items: center; gap: 3px; }
#trace-seek, #trace-loop { accent-color: #27654b; }
#trace-seek { width: 100%; margin: 0; }
#trace-clock { margin-left: auto; font-variant-numeric: tabular-nums; font-size: .9rem; }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; border: 0; }
.workflow-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 8px; padding: 0 0 5px; }
.workflow-head h3 { margin: 0; font-size: 1rem; }
.workflow-head span { color: var(--muted); font-size: .8rem; }
.workflow-scroll { border: 1px solid var(--line); border-radius: 8px; background: white; margin-bottom: 13px; }
.workflow-graph { display: block; max-width: none; }
.workflow-edges { fill: none; stroke: #759883; stroke-width: 1.6; }
.workflow-node { cursor: pointer; }
.workflow-node rect { fill: #f0f3ef; stroke: #c0cdc3; stroke-width: 1.1; }
.workflow-node[data-state="complete"] rect { fill: #dceade; stroke: #9db5a3; }
.workflow-node[data-state="complete"][data-error="true"] rect { fill: #fce5e7; stroke: #ce8894; }
.workflow-node:hover rect, .workflow-node:focus-visible rect, .workflow-node[data-state="active"] rect { fill: #d9f4e5; stroke: #146548; stroke-width: 2.3; }
.workflow-label, .workflow-duration { text-anchor: middle; pointer-events: none; }
.workflow-label { font-size: 12px; font-weight: 670; fill: var(--ink); }
.workflow-duration { font-size: 10.5px; fill: var(--muted); font-variant-numeric: tabular-nums; }
.gaps .evidence { color: #813a21; margin-bottom: 6px; }
dialog { padding: 0; width: min(760px, 94vw); max-height: 86vh; border: 1px solid #91a69a; border-radius: 10px; color: var(--ink); background: white; }
dialog::backdrop { background: #15241c80; }
.dialog-head { position: sticky; top: 0; background: white; border-bottom: 1px solid var(--line); padding: 12px 18px; display: flex; align-items: center; justify-content: space-between; gap: 16px; }
.dialog-head h2 { margin: 0; overflow-wrap: anywhere; }
.dialog-body { padding: 14px 18px; }
.dialog-body pre { padding: 12px; margin: 8px 0; background: #eff3ef; border-radius: 5px; white-space: pre-wrap; overflow-wrap: anywhere; }
#relationships { padding-left: 22px; }
#relationships li + li { margin-top: 3px; }
summary { cursor: pointer; }
@media (max-width: 740px) {
  main { padding: 25px 16px 40px; }
  .flow { grid-template-columns: 1fr; }
  .flow li + li::before { content: "↓"; left: 16px; top: -19px; }
}
</style>
</head>
<body>
<main>
<h1>Retail execution graphs</h1>
<!-- BODY -->
</main>
<dialog id="details" aria-labelledby="record-name">
<div class="dialog-head">
  <h2 id="record-name" tabindex="-1"></h2>
  <form method="dialog"><button class="evidence" type="submit">Close</button></form>
</div>
<div class="dialog-body">
  <p class="meta" id="record-ref"></p>
  <details id="relationships-panel"><summary>Relationships</summary><ul id="relationships"></ul></details>
  <pre id="record-payload"></pre>
</div>
</dialog>
<script type="application/json" id="evidence-data"><!-- RECORDS --></script>
<script>
const dialog = document.querySelector("#details");
const recordName = document.querySelector("#record-name");
const recordRef = document.querySelector("#record-ref");
const recordPayload = document.querySelector("#record-payload");
const relationshipsPanel = document.querySelector("#relationships-panel");
const relationships = document.querySelector("#relationships");
let records;

function showRecord(id) {
  records ??= JSON.parse(document.querySelector("#evidence-data").textContent);
  const {name, raw_ref: ref, attributes, relationships: edges, ...metadata} = records[id];
  recordName.textContent = name;
  recordRef.textContent = ref
    ? `${ref.file} · ${ref.line === undefined ? `span[${ref.span_index}]` : `line ${ref.line}`}${ref.event_index === undefined ? "" : ` · event[${ref.event_index}]`}`
    : `Span ID ${metadata.span_id}`;
  relationshipsPanel.hidden = edges.length === 0;
  relationships.replaceChildren();
  for (const edge of edges) {
    const item = document.createElement("li");
    const link = document.createElement("button");
    link.type = "button";
    link.className = "evidence";
    link.dataset.node = edge.node;
    link.textContent = `${edge.direction} ${edge.kind.replaceAll("_", " ")} · ${edge.name}`;
    item.append(link);
    const proof = Object.entries(edge.evidence)
      .filter(([, value]) => typeof value !== "object")
      .map(([key, value]) => `${key.replaceAll("_", " ")}: ${value}`);
    if (proof.length) {
      const note = document.createElement("small");
      note.textContent = proof.join(" · ");
      item.append(" ", note);
    }
    relationships.append(item);
  }
  recordPayload.textContent = JSON.stringify({...metadata, attributes}, null, 2);
  if (!dialog.open) dialog.showModal();
  recordName.focus();
}

document.addEventListener("click", event => {
  const button = event.target.closest("button[data-node]");
  if (button) {
    stopPlayback();
    showRecord(button.dataset.node);
  }
});

const picker = document.querySelector("#trace-picker");
const tracePanels = [...document.querySelectorAll("[data-trace]")];
const seek = document.querySelector("#trace-seek");
const playButton = document.querySelector("#trace-play");
const previousButton = document.querySelector("#trace-previous");
const nextButton = document.querySelector("#trace-next");
const speed = document.querySelector("#trace-speed");
const loop = document.querySelector("#trace-loop");
const clock = document.querySelector("#trace-clock");
const clockFormat = new Intl.NumberFormat("en-US", {minimumFractionDigits: 1, maximumFractionDigits: 1});
let tracePanel;
let clockNodes = [];
let timelineRows = new Map();
let boundaries = [];
let checkpoints = [];
let duration = 0;
let time = 0;
let frame = null;
let previousFrame = null;
let holdUntil = 0;

function stopPlayback() {
  if (frame !== null) cancelAnimationFrame(frame);
  frame = null;
  playButton.textContent = "Play";
}

function paintPlayback(follow = false) {
  seek.value = time;
  seek.setAttribute("aria-valuetext", clockFormat.format(time) + " milliseconds");
  clock.textContent = `${clockFormat.format(time)} / ${clockFormat.format(duration)} ms`;
  previousButton.disabled = time <= 0;
  nextButton.disabled = time >= duration;
  tracePanel.style.setProperty("--playhead", (duration ? 100 * time / duration : 0) + "%");
  const activeSteps = [];
  for (const {element, start, end, workflow} of clockNodes) {
    const active = start === end ? Math.abs(time - start) < 0.0001 : start <= time && time < end;
    const state = active ? "active" : (time < start ? "upcoming" : "complete");
    if (element.dataset.state !== state) element.dataset.state = state;
    if (active && workflow) activeSteps.push(element);
  }
  if (follow && activeSteps.length) {
    const activeStep = activeSteps.at(-1);
    const scroller = activeStep.closest(".workflow-scroll");
    const visible = scroller.getBoundingClientRect();
    const node = activeStep.getBoundingClientRect();
    if (node.right > visible.right) scroller.scrollLeft += node.right - visible.right + 12;
    if (node.left < visible.left) scroller.scrollLeft -= visible.left - node.left + 12;

    const row = timelineRows.get(activeStep.dataset.clockNode);
    const timeline = row.closest(".playback-timeline");
    const table = timeline.getBoundingClientRect();
    const top = timeline.querySelector("thead").getBoundingClientRect().bottom;
    const last = row.getBoundingClientRect();
    const first = timelineRows.get(activeSteps[0].dataset.clockNode).getBoundingClientRect();
    if (last.bottom > table.bottom) timeline.scrollTop += last.bottom - table.bottom + 12;
    else if (last.top < top) timeline.scrollTop -= top - last.top + 12;
    else if (first.top < top && last.bottom - first.top + 12 <= table.bottom - top) {
      timeline.scrollTop -= top - first.top + 12;
    }
  } else if (follow && time === 0) {
    const scroller = tracePanel.querySelector(".workflow-scroll");
    const timeline = tracePanel.querySelector(".playback-timeline");
    if (scroller) scroller.scrollLeft = 0;
    if (timeline) timeline.scrollTop = 0;
  }
}

function selectTrace(value) {
  stopPlayback();
  for (const panel of tracePanels) panel.hidden = panel.dataset.trace !== value;
  tracePanel = tracePanels.find(panel => !panel.hidden);
  playButton.disabled = seek.disabled = !tracePanel || Number(tracePanel.dataset.duration) === 0;
  if (!tracePanel) return;
  const workflowScroller = tracePanel.querySelector(".workflow-scroll");
  const timeline = tracePanel.querySelector(".playback-timeline");
  if (workflowScroller) workflowScroller.scrollLeft = 0;
  if (timeline) timeline.scrollTop = 0;
  duration = Number(tracePanel.dataset.duration);
  time = 0;
  seek.max = duration;
  clockNodes = [...tracePanel.querySelectorAll("[data-clock-node]")].map(element => ({
    element, start: Number(element.dataset.start), end: Number(element.dataset.end),
    workflow: element.classList.contains("workflow-node"),
  }));
  timelineRows = new Map(clockNodes.filter(record => !record.workflow)
    .map(record => [record.element.dataset.clockNode, record.element]));
  const workflowNodes = clockNodes.filter(record => record.workflow);
  boundaries = [...new Set([0, ...workflowNodes.map(record => record.start), duration])].sort((a, b) => a - b);
  const edges = [...new Set(workflowNodes.flatMap(record => [record.start, record.end]))].sort((a, b) => a - b);
  checkpoints = workflowNodes.filter(record => record.start === record.end)
    .map(record => ({at: record.start, length: 0}));
  for (let index = 1; index < edges.length; index++) {
    const start = edges[index - 1];
    const end = edges[index];
    const at = (start + end) / 2;
    if (workflowNodes.some(record => record.start <= at && at < record.end)) {
      checkpoints.push({at, length: end - start});
    }
  }
  checkpoints.sort((a, b) => a.at - b.at);
  paintPlayback();
}

function seekTo(value) {
  stopPlayback();
  time = Math.min(duration, Math.max(0, value));
  paintPlayback(true);
}

function playbackFrame(now) {
  const elapsed = previousFrame === null ? 0 : now - previousFrame;
  previousFrame = now;
  if (now >= holdUntil) {
    if (time >= duration && loop.checked) {
      time = 0;
    } else {
      const rate = Number(speed.value);
      const target = Math.min(duration, time + elapsed * rate);
      // Hold briefly on short recorded intervals so even sub-frame calls
      // and point events can be seen without stretching the timeline.
      const shortStep = checkpoints.find(point =>
        time < point.at && point.at <= target && point.length / rate < 100
      );
      time = shortStep ? shortStep.at : target;
      if (shortStep) holdUntil = now + 130;
      else if (time >= duration && loop.checked) holdUntil = now + 180;
    }
  }
  paintPlayback(true);
  if (time >= duration && !loop.checked) stopPlayback();
  else frame = requestAnimationFrame(playbackFrame);
}

playButton.addEventListener("click", () => {
  if (frame !== null) {
    stopPlayback();
    return;
  }
  if (time >= duration) time = 0;
  previousFrame = null;
  holdUntil = 0;
  playButton.textContent = "Pause";
  frame = requestAnimationFrame(playbackFrame);
});
picker.addEventListener("change", () => selectTrace(picker.value));
seek.addEventListener("input", () => seekTo(Number(seek.value)));
previousButton.addEventListener("click", () => seekTo(
  boundaries.findLast(point => point < time - 0.0001) ?? 0
));
nextButton.addEventListener("click", () => seekTo(
  boundaries.find(point => point > time + 0.0001) ?? duration
));

document.querySelector("#traces").addEventListener("click", event => {
  const related = event.target.closest("[data-related-turn]");
  if (related) {
    picker.value = related.dataset.relatedTurn;
    selectTrace(picker.value);
    picker.focus();
    return;
  }
  const node = event.target.closest(".workflow-node");
  if (node) {
    seekTo((Number(node.dataset.start) + Number(node.dataset.end)) / 2);
  } else if (event.target.matches(".timeline [data-clock-node] .track")) {
    const track = event.target.getBoundingClientRect();
    seekTo(duration * (event.clientX - track.left) / track.width);
  }
});
document.querySelector("#traces").addEventListener("keydown", event => {
  if (event.target.matches(".workflow-node") && (event.key === "Enter" || event.key === " ")) {
    event.preventDefault();
    seekTo((Number(event.target.dataset.start) + Number(event.target.dataset.end)) / 2);
  }
});
selectTrace(picker.value);
</script>
</body>
</html>
'''
