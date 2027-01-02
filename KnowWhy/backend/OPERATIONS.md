# Run KnowWhy Locally

Use a single local operator on macOS or Linux. Start Docker Desktop and follow
[the environment setup](../../RCA/environments/README.md) for the retail-rca
Compose project. Check the running PROD image before recreating containers.
A restart with an older image can undo a deployment.

Run `npm ci` in `KnowWhy/` and set up the [retail Python environment](../../RCA/retail-store/README.md#setup) with
FastAPI and Uvicorn installed. Keep the source under RCA clean for release
binding. Set LLM_MODEL and DEEPINFRA_API_KEY in the repository or retail-store
.env file. The retail-store file overrides the repository file.

Follow the [live startup instructions](../README.md#live-workflow).
The server listens only on loopback and issues an HttpOnly browser session.
Anyone with local access can start paid runs and approve changes. Keep
`.operator/` private.

## Investigations and Releases

Selecting Retail Support Agent captures synthetic retail scenarios. Detection, correction,
evaluation and retries can incur DeepInfra charges and send synthetic scenario
evidence. Keep real customer data out of this workspace. Only one operation
can run at a time. Reload the tab to reconnect to its progress stream.

New runs live under RCA/output/working. The archived benchmark allows
verification only. Review eligible fixes, verify your selection and test the
combined release. A new verification or retry supersedes the older candidate.
Click the KnowWhy logo on the home screen to review a pending candidate. Approval updates the local
simulated PROD container. Rollback in Release History also requires confirmation.

Use the operation ID in an error to find .operator/jobs/<id>/worker.log.
Keep the job directory and run evidence together for approvals and history.

## Maintenance

Run these commands from `KnowWhy/` after jobs finish.

- `npm run cleanup -- --dry-run` lists disposable Docker resources. Review the list before using `npm run cleanup` to remove them. Volumes and build cache are preserved.
- `npm run reset` restores the original simulated PROD image, archives working runs and jobs under `.operator/resets/`, and rebuilds the UI.
- `npm run recover` attempts to restore missing baseline resources. If releases exist, review history and restore the approved image before continuing.

## Checks

From `KnowWhy/`, run `../RCA/retail-store/.venv/bin/python -m pytest -q backend scripts` for backend and export tests.

Run `npm run build && npm test` for the offline workflow. Playwright needs Chromium or `CHROME_CHANNEL=chrome` for system Chrome. With the live server running, `npm run test:live` checks the shared UI using existing jobs when available. It never approves a deployment.
