// Exercise the shared UI against local jobs. No paid calls or deployment.
import assert from "node:assert/strict";
import fs from "node:fs";
import { chromium } from "playwright";
const browser = await chromium.launch(
  process.env.CHROME_CHANNEL ? { channel: process.env.CHROME_CHANNEL } : {},
);
try {
  const page = await browser.newPage({
    viewport: { width: 1536, height: 1080 },
    deviceScaleFactor: 0.5,
  });
  page.setDefaultTimeout(9000);
  const errors = [];
  page.on("pageerror", (e) => {
    errors.push(e.message);
    console.log(e.message);
  });
  const heading = (name) =>
    page.getByRole("heading", { name, exact: true }).waitFor();
  const click = (name) => page.getByRole("button", { name }).first().click();
  const shot = (name) =>
    page.screenshot({ path: ".screens/live-" + name + ".png" });
  fs.mkdirSync(".screens", { recursive: true });
  await page.goto("http://127.0.0.1:8787/");
  await heading("Choose an Agent");
  await page.waitForLoadState("networkidle");
  const offline = await page.screenshot({
    path: ".screens/ref.png",
    animations: "disabled",
  });
  await page.goto("http://127.0.0.1:8787/live");
  await heading("Choose an Agent");
  await page.waitForLoadState("networkidle");
  const connected = await page.screenshot({
    path: ".screens/new.png",
    animations: "disabled",
  });
  const diff = await page.evaluate(
    async (sources) => {
      const [a, b] = await Promise.all(
        sources.map(async (source) => {
          const img = new Image();
          img.src = "data:image/png;base64," + source;
          await img.decode();
          const ctx = new OffscreenCanvas(img.width, img.height).getContext(
            "2d",
          );
          ctx.drawImage(img, 0, 0);
          return ctx.getImageData(0, 0, img.width, img.height).data;
        }),
      );
      return a.reduce((n, v, i) => n + (v !== b[i] ? 1 : 0), 0);
    },
    [offline.toString("base64"), connected.toString("base64")],
  );
  // Allow small font rasterization differences between consecutive captures.
  assert.ok(diff < 1000, "Agent picker differs from the offline UI");
  const jobs = await page.evaluate(async () => {
    const res = await fetch("/api/jobs", { headers: { "X-KnowWhy": "local" } });
    if (!res.ok) throw Error(String(res.status));
    return res.json();
  });
  async function resume(job) {
    await page.evaluate(
      (id) => sessionStorage.setItem("knowwhy:live:job", id),
      job.id,
    );
    await page.reload();
    await page.waitForLoadState("networkidle");
    assert.equal(await page.locator("[role=alert]").count(), 0);
  }
  const detection = jobs.find(
    (j) => j.action === "detect" && j.state === "done",
  );
  if (detection) {
    await resume(detection);
    await heading("Detection Complete");
    assert.deepEqual(
      await page.locator(".detection .status span").allTextContents(),
      ["Complete", "Complete", "Complete"],
    );
    await click(/Next/);
    await heading("Failure Detection per Case");
    await click(/Next/);
    await heading("Suspected Fault Locations per Case");
  }
  const attempts = jobs.find(
    (j) => j.action === "attempts" && j.state === "done",
  );
  if (attempts) {
    // Use the recorded rankings and replay the two setup phases without
    // submitting a new correction request.
    for (const message of [
      "Generating and validating correction programs",
      "Compiling correction programs",
    ]) {
      const setup = {
        id: "setup",
        run: attempts.run,
        action: "attempts",
        state: "running",
        message,
      };
      await page.route("**/api/jobs/setup", (route) =>
        route.fulfill({ json: setup }),
      );
      let finish;
      const hold = new Promise((resolve) => {
        finish = resolve;
      });
      await page.route("**/events?job=setup", async (route) => {
        await hold;
        await route.fulfill({
          contentType: "text/event-stream",
          body: "data: " + JSON.stringify(attempts) + "\n\n",
        });
      });
      await page.evaluate(() =>
        sessionStorage.setItem("knowwhy:live:job", "setup"),
      );
      await page.reload();
      await heading("Running RCA Attempts");
      assert.equal(await page.getByText(message).count(), 0);
      assert.ok((await page.locator(".attempt").count()) > 0);
      assert.ok(
        (await page.locator(".attempt strong").allTextContents()).every(
          (label) => label === "Pending",
        ),
      );
      await shot("setup");
      finish();
      await page.waitForLoadState("networkidle");
      await page.unroute("**/api/jobs/setup");
      await page.unroute("**/events?job=setup");
    }
    await resume(attempts);
    await heading("Root Cause Analysis per Case");
    await shot("results");
    await click(/Previous/);
    await heading("Suspected Fault Locations per Case");
    await click(/Previous/);
    await heading("Failure Detection per Case");
    await click(/Previous/);
    await heading("Detection Complete");
    await click(/Next/);
    await click(/Next/);
    await click(/Next/);
    await click(/Prepare PROD Update/);
    await heading("Prepare PROD Update");
    assert.equal(
      await page.getByText("No fix needed", { exact: true }).count(),
      0,
    );
    await shot("prepare");
    assert.ok(
      await page
        .locator(".proposal")
        .evaluateAll((nodes) =>
          nodes.every((node) => node.scrollHeight <= node.clientHeight + 1),
        ),
    );
    for (const item of await page
      .getByText("Unresolved", { exact: true })
      .all()) {
      assert.ok(
        await item.evaluate((el) => el.classList.contains("badResult")),
      );
    }
    await page.getByRole("checkbox", { name: "Select All" }).click();
    assert.ok(
      await page
        .getByRole("button", { name: /Verify in Sandbox/ })
        .isDisabled(),
    );
    const verify = jobs.find(
      (j) =>
        j.action === "verify" &&
        j.state === "done" &&
        jobs.some((a) => a.action === "attempts" && a.run === j.run),
    );
    if (verify) {
      await resume(verify);
      await heading("Verification Complete");
      await shot("verified");
      assert.equal(await page.locator(".check").count(), verify.checks.length);
      assert.equal(
        await page.locator(".check.good").count(),
        verify.checks.filter((item) => item.status === "benchmark_passed")
          .length,
      );
      await click(/Back to Review/);
      await heading("Prepare PROD Update");
    }
  }
  const candidate = jobs.find(
    (j) => !j.superseded && j.action === "build" && j.state === "done",
  );
  const build = candidate ?? jobs.find((j) => j.action === "build");
  if (build) {
    for (const [message, buildProgress, amount] of [
      ["Comparing workflows", [4, 11], 1 + 4 / 11],
      ["Building and testing the combined candidate", [13, 22], 3 + 13 / 22],
    ]) {
      const job = {
        ...build,
        id: "combined",
        state: "running",
        message,
        buildProgress,
      };
      await page.route("**/api/jobs/combined", (route) =>
        route.fulfill({ json: job }),
      );
      let finish;
      const hold = new Promise((resolve) => {
        finish = resolve;
      });
      await page.route("**/events?job=combined", async (route) => {
        await hold;
        await route.fulfill({
          contentType: "text/event-stream",
          body: "data: " + JSON.stringify(build) + "\n\n",
        });
      });
      await page.evaluate(() =>
        sessionStorage.setItem("knowwhy:live:job", "combined"),
      );
      await page.reload();
      await heading("Testing Combined Release");
      assert.ok(
        (await page.locator(".check.active").innerText()).includes(
          buildProgress.join(" / "),
        ),
      );
      assert.equal(
        Number(
          await page.getByRole("progressbar").getAttribute("aria-valuenow"),
        ),
        amount,
      );
      finish();
      await page.waitForLoadState("networkidle");
      await page.unroute("**/api/jobs/combined");
      await page.unroute("**/events?job=combined");
    }
  }
  if (candidate) {
    await resume(candidate);
    await heading("Ready for Release");
    await shot("ready");
    assert.ok(
      await page
        .locator("footer .primary")
        .evaluate((el) => el.getBoundingClientRect().bottom <= innerHeight + 1),
    );
    await page.setViewportSize({ width: 390, height: 800 });
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    await page.setViewportSize({ width: 1536, height: 1080 });
    assert.equal(
      await page.getByRole("checkbox", { checked: true }).count(),
      candidate.ids.length + 1,
    );
    const approval = page.getByRole("button", {
      name: /Approve & Update PROD/,
    });
    await approval.waitFor();
    const first = page.getByRole("checkbox").nth(1);
    await first.click();
    assert.equal(await approval.count(), 0);
    await first.click();
    await approval.waitFor();
    await click(/Previous/);
    await heading("Prepare PROD Update");
  }
  // Exercise post-approval screens using local responses only. No mutation
  // requests leave the browser, even if the UI regresses.
  if (candidate) {
    const deployment = {
      ...candidate,
      action: "approve",
      id: "mock-deployment",
      state: "running",
      deployStep: 3,
    };
    const event = { ...deployment, state: "done" };
    const ledger = {
      releases: [
        {
          ...candidate,
          lineage: candidate.ids.map((id) => ({
            step4: "model4_lambdamart/" + id,
            program: id,
          })),
          changes: { added: candidate.ids, retained: [] },
          candidate: candidate.id,
          status: "verified",
          events: [{ status: "deployed", time: "2027-01-01T00:00:00Z" }],
        },
      ],
      issues: [],
    };
    let deployed = false;
    await page.route("**/api/**", async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      assert.equal(request.method(), "GET");
      if (path.endsWith("/jobs/mock-deployment"))
        return route.fulfill({ json: deployment });
      if (path.endsWith("/events")) {
        await new Promise((resolve) => setTimeout(resolve, 1400));
        deployed = true;
        return route.fulfill({
          contentType: "text/event-stream",
          body: "data: " + JSON.stringify(event) + "\n\n",
        });
      }
      if (path.endsWith("/releases") && deployed)
        return route.fulfill({ json: ledger });
      if (path.endsWith("/production") && deployed)
        return route.fulfill({
          json: { image: candidate.image, healthy: true },
        });
      return route.continue();
    });
    await page.evaluate(() =>
      sessionStorage.setItem("knowwhy:live:job", "mock-deployment"),
    );
    await page.reload();
    await heading("Updating PROD");
    await shot("deploy");
    assert.equal(await page.locator(".check").count(), 6);
    await heading("Release Deployed");
    await shot("success");
    await click(/Release History/);
    await heading("Release History");
    await shot("history");
    await click(/View Result/);
    await page.getByRole("button", { name: /Roll Back PROD/ }).waitFor();
    await page.keyboard.press("Escape");
    await page.unroute("**/api/**");
  }
  const blocked = jobs.find(
    (j) => j.action === "build" && j.state === "failed",
  );
  if (blocked) {
    await page.evaluate(
      (id) => sessionStorage.setItem("knowwhy:live:job", id),
      blocked.id,
    );
    await page.reload();
    await heading("Release Blocked");
    await page.waitForTimeout(400);
    await shot("blocked");
    assert.doesNotMatch(await page.locator(".stats").innerText(), /0 of 0/);
  }
  assert.deepEqual(errors, []);
  console.log("Live integration passed");
} finally {
  await browser.close();
}
