# KnowWhy

Explore detection, localization and correction for 11 retail workflows. The app ships with a [Model 1 benchmark](../RCA_v2/PLAN.md#benchmark-results) snapshot in `src/cases.json`. Browsing it requires no API key or local RCA run.

## Run locally

From the repository root, install Node dependencies and start Vite.

```sh
cd KnowWhy
npm ci
npm run dev -- --host 127.0.0.1
```

Open the URL Vite prints. Press Ctrl+C in that terminal to stop it.

## Verify changes

From `KnowWhy`, build before testing because Playwright serves the production build.

```sh
npm run build
npx playwright install chromium
npm test
python3 -m unittest discover -s scripts
```

With Google Chrome already installed, skip the Chromium download and use `CHROME_CHANNEL=chrome npm test`. The browser checks expect the published benchmark and save screenshots in `.screens/`.

## Refresh the snapshot

The [local run files](../RCA_v2/PLAN.md#iteration-1) must include both Step 2 detectors and Model 1 localization and experiment results. The tracked HTML reports alone are insufficient.

```sh
npm run data -- --run "../RCA_v2/output/<run-id>" --output /tmp/knowwhy-preview.json
```

Replace `<run-id>` with a completed run of the same 11 scenarios in the same order. Review the exported evidence before publishing. Omit `--output` to replace `src/cases.json`. Plain `npm run data` uses the published benchmark run.
