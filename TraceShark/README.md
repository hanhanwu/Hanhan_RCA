# TraceShark

Run these commands from the repository root, then open the local URL shown in the terminal.

```sh
cd TraceShark
npm run dev -- --host 127.0.0.1
```

TraceShark uses the bundled `src/cases.json`. To refresh it from the [RCA v2 benchmark](../RCA_v2/PLAN.md), run `npm run data` inside `TraceShark`. This requires the original local run files under `RCA_v2/output/2026-12-30T05-49-09.388520Z/` for Model 1.

Kill any running processes:

```sh
lsof -tiTCP:5173 -sTCP:LISTEN | xargs kill -9
```
