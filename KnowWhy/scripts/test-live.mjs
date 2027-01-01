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
    await shot("prepare");
    await page.getByRole("checkbox", { name: "Select All" }).click();
    assert.ok(
      await page
        .getByRole("button", { name: /Verify in Sandbox/ })
        .isDisabled(),
    );
    const verify = jobs.find(
      (j) =>
        j.run === attempts.run && j.action === "verify" && j.state === "done",
    );
    if (verify) {
      await resume(verify);
      await heading("Verification Complete");
      await shot("verified");
      await click(/Back to Review/);
      await heading("Prepare PROD Update");
    }
  }
  const candidate = jobs.find(
    (j) => !j.superseded && j.action === "build" && j.state === "done",
  );
  if (candidate) {
    await resume(candidate);
    await heading("Ready for Release");
    await shot("ready");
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
  assert.deepEqual(errors, []);
  console.log("Live integration passed");
} finally {
  await browser.close();
}
