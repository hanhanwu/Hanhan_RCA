# Run KnowWhy Locally

Use a single local operator on macOS or Linux. Start Docker Desktop and follow
[the environment setup](../../RCA_v2/environments/README.md) for the retail-rca
Compose project. Check the running PROD image before recreating containers.
A restart with an older image can undo a deployment.

From KnowWhy, install the npm dependencies and use the retail-store Python
environment at `../RCA_v2/retail-store/.venv` with its RCA dependencies,
FastAPI and Uvicorn installed. Keep the source under RCA_v2 clean for release
binding. Set LLM_MODEL and DEEPINFRA_API_KEY in the repository or retail-store
.env file. The retail-store file overrides the repository file.

Run `npm run dev -- --host 127.0.0.1` from KnowWhy to build the UI, start
Python and open [KnowWhy](http://127.0.0.1:8787/live) in the default browser.
The server listens only on loopback and issues an HttpOnly browser session.
Anyone with local access can start paid runs and approve changes. Keep
.operator private. Use `npm run demo` to open the offline Vite demo.

## Investigations and Releases

Selecting Retail Support Agent captures synthetic retail scenarios. Detection, correction,
evaluation and retries can incur DeepInfra charges and send synthetic scenario
evidence. Keep real customer data out of this workspace. Only one operation
can run at a time. Reload the tab to reconnect to its progress stream.

New runs live under RCA_v2/output/working. The archived benchmark allows
verification only. Review eligible fixes, verify your selection and test the
combined release. A new verification or retry supersedes the older candidate.
Click the KnowWhy logo on the home screen to review a pending candidate. Approval updates the local
simulated PROD container. Rollback in Release History also requires confirmation.

Use the operation ID in an error to find .operator/jobs/<id>/worker.log.
Keep the job directory and run evidence together for approvals and history.

## Checks

Run `npm test` for the offline workflow and `npm run test:live` with the server
running. Set CHROME_CHANNEL=chrome for system Chrome. The live test uses
existing jobs when available and never approves a deployment.
Run `../RCA_v2/retail-store/.venv/bin/python -m pytest -q backend/test_api.py`
for the API tests.
