# KnowWhy

Explore the [retail RCA benchmark](../RCA/PLAN.md) or investigate new runs against local simulated PROD.

## Offline demo

From the repository root, install dependencies once and start Vite.

```sh
cd KnowWhy
npm ci
npm run demo -- --host 127.0.0.1
```

The demo uses the bundled Model 1 results for 11 scenarios. Release actions are simulated in the browser. Stop the server with Ctrl+C in its terminal.

## Live workflow

Complete the [operator setup](backend/OPERATIONS.md) first. Live investigations can incur inference charges. Approving a release changes the local simulated PROD container.

From `KnowWhy/`, run `npm run dev` to build and open [the live UI](http://127.0.0.1:8787/live). Use `npm run live` to start it without opening a browser. The same server serves the offline demo at [the root URL](http://127.0.0.1:8787/).

See [maintenance](backend/OPERATIONS.md#maintenance) for recovery, reset and Docker cleanup, and [checks](backend/OPERATIONS.md#checks) for tests.
