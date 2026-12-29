# TraceShark

Run the recorded retail support investigation in a browser. Use a recent Node.js release (tested with Node 26).

```sh
npm ci
npm run dev
```

Open the local address printed by Vite. Choose Retail Support Agent and wait for detection to finish. Select one of the nine flagged cases or open the agent menu for all 11. Select workflow steps, verdicts, suspected locations and evidence to inspect the records. Select a result to see the solution and individual attempts. Timeout demonstrates the retry screen. Next reveals its recorded fallback. After a completed analysis Next opens the following scenario.

## Data

The app replays saved results. Progress timing is illustrative. No live model calls, edits to the benchmark or new experiments occur. Run `npm run data` with Python 3 to regenerate src/cases.json from the pinned sibling RCV_v2/output runs in scripts/export.py. The browser only needs the exported snapshot. Workflow rows summarize the final turn. Event details include earlier turns. The detection totals count failed checks, including recovered errors. Recovery passed its prevention check. Follow-up reached localization despite no failed detection checks.

## Verification and deployment

```sh
npm run build
CHROME_CHANNEL=chrome npm test
```

The Playwright test uses the built dist directory and installed Chrome. For bundled Chromium run `npx playwright install chromium` then `npm test`. Screenshots go to .screens/. Serve dist at the root of a static web server. The exported benchmark data is visible to anyone with access to that site.
