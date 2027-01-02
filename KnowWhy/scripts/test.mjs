import { chromium } from "playwright";
import { preview } from "vite";
import assert from "node:assert/strict";
import fs from "node:fs";
const server = await preview({ preview: { host: "127.0.0.1", port: 0 } });
let browser;
try {
  browser = await chromium.launch(
    process.env.CHROME_CHANNEL ? { channel: process.env.CHROME_CHANNEL } : {},
  );
  const p = await browser.newPage({
    viewport: { width: 1536, height: 1080 },
    deviceScaleFactor: 0.4,
  });
  p.setDefaultTimeout(5000);
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  await p.goto(server.resolvedUrls.local[0]);
  fs.mkdirSync(".screens", { recursive: true });
  const shot = (name) => p.screenshot({ path: ".screens/" + name + ".png" });
  const click = (s) => p.locator(s).first().click();
  const nextButton = p.getByRole("button", { name: /Next/ });
  const next = () => nextButton.click();
  await shot("home");
  await click(".home button");
  const stages = p.locator(".detection .status");
  assert.deepEqual(
    await stages.evaluateAll((rows) =>
      rows.map((row) => row.firstChild.textContent),
    ),
    ["Collecting Traces", "Deterministic Checks", "LLM Judge"],
  );
  assert.equal(await stages.first().locator("span").innerText(), "Running");
  await shot("detect");
  await p.getByText("Detection Complete").waitFor({ timeout: 10000 });
  assert.deepEqual(await stages.locator("span").allTextContents(), [
    "Complete",
    "Complete",
    "Complete",
  ]);
  await p.waitForFunction(
    () =>
      document.querySelector(".detection").getBoundingClientRect().bottom >=
      document.querySelector(".status:last-child").getBoundingClientRect()
        .bottom,
  );
  assert.deepEqual(await p.locator(".metrics b").allTextContents(), [
    "11 / 11",
    "9",
    "30",
  ]);
  await next();
  await shot("analysis");
  await click(".fail");
  await p.keyboard.press("Escape");
  await next();
  await shot("local");
  await click(".rank button:last-child");
  assert.match(await p.locator("dialog").innerText(), /5678/);
  await p.keyboard.press("Escape");
  await next();
  const activeTab = p.locator('nav [aria-pressed="true"]');
  assert.match(await activeTab.innerText(), /Stale Policy/);
  assert.equal(await p.locator("nav button:disabled").count(), 0);
  assert.equal(await p.locator("nav .processing").count(), 1);
  await shot("run");
  assert.match(
    await p.locator(".caseProgress").innerText(),
    /0 \/ 9 scenarios completed/,
  );
  await p.locator("nav button").last().click();
  assert.match(await activeTab.innerText(), /Stale Version/);
  await p.getByRole("button", { name: "Resume Auto-Follow" }).click();
  assert.match(await activeTab.innerText(), /Stale Policy/);
  assert.equal(await p.locator(".prepare").count(), 0);
  await p.locator(".summary").waitFor({ timeout: 7000 });
  const badges = () => p.locator("nav .resolved").count();
  await shot("result");
  assert.equal(await nextButton.count(), 0);
  assert.equal(await badges(), 1);
  assert.equal(await p.locator(".bad").count(), 0);
  const lines = await p
    .locator(".result-line")
    .evaluateAll((nodes) => nodes.map((n) => n.getBoundingClientRect().top));
  assert.deepEqual(
    lines,
    await p
      .locator(".step")
      .evaluateAll((nodes) => nodes.map((n) => n.getBoundingClientRect().top)),
  );
  assert.equal(await p.locator(".prepare").count(), 0);
  await p.locator("nav .processing").waitFor();
  assert.match(await activeTab.innerText(), /Stale Memory/);
  await click("footer button");
  assert.ok(await p.locator(".bad").count());
  await p.emulateMedia({ reducedMotion: "reduce" });
  await p.evaluate(() => {
    const nav = document.querySelector("nav");
    window.visited = [];
    new MutationObserver(() => {
      const name = nav.querySelector('[aria-pressed="true"]').firstChild
        .textContent;
      if (window.visited.at(-1) !== name) window.visited.push(name);
    }).observe(nav, { attributes: true, subtree: true, childList: true });
  });
  await next();
  await p.locator(".prepare").waitFor();
  assert.deepEqual(await p.evaluate(() => window.visited), [
    "Stale Memory",
    "Wrong Order",
    "Backend Result",
    "Timeout",
    "Missing Result",
    "Wrong Draft",
    "Recovery",
    "Stale Version",
  ]);
  assert.equal(await p.locator("nav button:disabled").count(), 0);
  assert.equal(await p.locator("nav .recovered").count(), 2);
  assert.equal(await badges(), 7);
  assert.equal(
    await p.locator("footer .passed").textContent(),
    "7 fixes passed",
  );
  await shot("all-tabs");
  await click("footer button");
  await next();
  assert.ok(await p.locator(".summary").isVisible());
  assert.equal(
    await p.getByText(/Replay Attempts|Explore New Fault Locations/).count(),
    0,
  );
  await click(".prepare");
  const primary = () => click(".releases .primary");
  const previous = () => click("footer button");
  const toggle = (name) =>
    p.getByRole("checkbox", { name, exact: true }).click();
  const heading = (name) =>
    p.getByRole("heading", { name, exact: true }).waitFor({ timeout: 10000 });
  await heading("Prepare PROD Update");
  assert.equal(await p.getByText("No fix needed", { exact: true }).count(), 0);
  assert.equal(await p.locator(".scenario").count(), 7);
  await click(".scenario");
  await p.getByText(/Passed Correction/).waitFor();
  await click("dialog .close");
  await toggle("Select All");
  assert.ok(await p.locator(".primary").isDisabled());
  await toggle("Wrong Order");
  await previous();
  await p.emulateMedia({ reducedMotion: "reduce" });
  await p.getByRole("button", { name: /Timeout/ }).click();
  await p.getByText("No Successful Attempts").waitFor();
  await shot("retry");
  assert.equal(await nextButton.count(), 0);
  assert.equal(await badges(), 7);
  await click(".explore");
  await p.getByText(/Suspected Fault Locations/).waitFor();
  await next();
  await p.getByRole("button", { name: "View Recorded Fallback" }).click();
  await p
    .locator("dialog")
    .getByText(/Fallback at Location/)
    .waitFor();
  await click("dialog .close");
  await previous();
  await p.getByText(/Suspected Fault Locations/).waitFor();
  await next();
  await p.getByRole("button", { name: /Wrong Order/ }).click();
  assert.ok(await p.locator(".summary").isVisible());
  await p.getByRole("button", { name: /Timeout/ }).click();
  assert.ok(await p.getByText("No Successful Attempts").isVisible());
  assert.equal(await badges(), 7);
  assert.equal(
    await p.locator("footer .passed").textContent(),
    "7 fixes passed",
  );
  for (let i = 0; i < 11; i++) {
    await click(".agent");
    await p.locator(".option").nth(i).click();
    assert.equal(await p.locator(".step").count(), 7);
    await next();
    await next();
    await p.locator(".result-line").first().waitFor();
    assert.equal(await nextButton.count(), 0);
  }
  // The detector missed Follow-up. Recovery has no prevention trial in this run.
  assert.equal(await badges(), 7);
  await p
    .getByRole("button", { name: /Recovery/ })
    .first()
    .click();
  await p.getByText("Recovered During Review", { exact: true }).waitFor();
  assert.equal(await badges(), 7);
  await click(".prepare");
  await heading("Prepare PROD Update");
  await shot("prepare");
  assert.equal(await p.locator(".scenario").count(), 8);
  assert.equal(await p.getByRole("checkbox", { name: "Timeout" }).count(), 0);
  await p.setViewportSize({ width: 390, height: 800 });
  const checkWidth = async () =>
    assert.equal(
      await p.evaluate(() => document.documentElement.scrollWidth),
      390,
    );
  await checkWidth();
  await shot("prepare-mobile");
  assert.ok(
    await p
      .locator(".primary")
      .evaluate((el) => el.getBoundingClientRect().bottom <= innerHeight),
  );
  await toggle("Select All");
  await toggle("Stale Version");
  await primary();
  await heading("Verification Complete");
  assert.ok(await p.locator(".primary").isDisabled());
  await previous();
  await toggle("Select All");
  await p.emulateMedia({ reducedMotion: "no-preference" });
  await primary();
  await heading("Verifying Fixes");
  await checkWidth();
  await p.setViewportSize({ width: 1536, height: 1080 });
  assert.equal(await p.locator("footer").count(), 0);
  await p.locator(".check.good").first().waitFor();
  await shot("verification");
  await heading("Verification Complete");
  await p.locator(".primary").waitFor();
  assert.equal(await p.locator(".ring circle:last-child").evaluate(
    (el) => parseFloat(getComputedStyle(el).strokeDashoffset),
  ), 0);
  await primary();
  await heading("Ready for Release");
  assert.equal(await p.locator(".excluded").count(), 2);
  assert.equal(await p.locator(".count").textContent(), "6 of 6");
  await toggle("Select All");
  assert.ok(await p.locator(".primary").isDisabled());
  await toggle("Select All");
  await shot("approval");
  await p.setViewportSize({ width: 390, height: 800 });
  await toggle("Wrong Draft");
  assert.equal(await p.locator(".count").textContent(), "5 of 6");
  await toggle("Wrong Draft");
  await checkWidth();
  await primary();
  await heading("Updating PROD");
  await shot("deployment");
  await checkWidth();
  await heading("Release Deployed");
  await p.emulateMedia({ reducedMotion: "reduce" });
  await checkWidth();
  await p.setViewportSize({ width: 1536, height: 1080 });
  await shot("success");
  await primary();
  await heading("Release History");
  await shot("history");
  assert.equal(await p.locator("footer button").count(), 1);
  assert.equal(await p.locator(".record:not(.labels)").count(), 1);
  await click(".record button");
  assert.deepEqual(await p.locator("dialog li").allTextContents(), [
    "Stale Policy",
    "Stale Memory",
    "Wrong Order",
    "Backend Result",
    "Missing Result",
    "Wrong Draft",
  ]);
  await click("dialog .close");
  await p.setViewportSize({ width: 390, height: 800 });
  await checkWidth();
  await previous();
  await click(".prepare");
  assert.equal(await p.locator(".scenario").count(), 2);
  await previous();
  for (const width of [1280, 390]) {
    await p.setViewportSize({ width, height: 800 });
    await click("footer button");
    await shot("size" + width);
    assert.equal(
      await p.evaluate(() => document.documentElement.scrollWidth),
      width,
    );
  }
  // Split a fresh simulated release into five fixes and one remaining verified fix.
  await p.evaluate(() =>
    sessionStorage.removeItem("knowwhy:simulated-releases:v1"),
  );
  await p.reload();
  await click(".home button");
  await next();
  await next();
  await next();
  await click(".prepare");
  await primary();
  await heading("Verification Complete");
  await primary();
  await toggle("Wrong Draft");
  await primary();
  await heading("Release Deployed");
  await previous();
  await heading("Prepare PROD Update");
  assert.equal(await p.locator(".count").textContent(), "3 of 3");
  assert.equal(
    await p.locator(".fixRow:not(.labels) input:checked").count(),
    3,
  );
  await primary();
  await heading("Verification Complete");
  await primary();
  await heading("Ready for Release");
  assert.equal(await p.locator(".count").textContent(), "1 of 1");
  assert.ok(await p.getByRole("checkbox", { name: "Wrong Draft" }).isChecked());
  await primary();
  await heading("Release Deployed");
  await primary();
  await heading("Release History");
  assert.equal(await p.locator(".record:not(.labels)").count(), 2);
  await click(".record button");
  assert.deepEqual(await p.locator("dialog li").allTextContents(), [
    "Wrong Draft",
  ]);
  assert.deepEqual(errors, []);
  console.log("All scenarios passed");
} finally {
  await browser?.close();
  await server.close();
}
