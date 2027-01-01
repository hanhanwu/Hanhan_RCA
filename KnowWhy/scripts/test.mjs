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
  await shot("detect");
  await p.getByText("Detection Complete").waitFor({ timeout: 10000 });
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
  await shot("run");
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
  await click("footer button");
  assert.ok(await p.locator(".bad").count());
  await next();
  assert.ok(await p.locator(".summary").isVisible());
  assert.equal(
    await p.getByText(/Replay Attempts|Explore New Fault Locations/).count(),
    0,
  );
  await click(".prepare");
  assert.deepEqual(await p.locator("dialog li").allTextContents(), [
    "Wrong order",
  ]);
  await click("dialog .close");
  await p.emulateMedia({ reducedMotion: "reduce" });
  await p.getByRole("button", { name: /Timeout/ }).click();
  await p.getByText("No Successful Attempts").waitFor();
  await shot("retry");
  assert.equal(await nextButton.count(), 0);
  assert.equal(await badges(), 1);
  await click(".explore");
  await p.getByText(/Suspected Fault Locations/).waitFor();
  await next();
  await p.getByRole("button", { name: "View Recorded Fallback" }).click();
  await p.getByText(/Fallback at Location/).waitFor();
  assert.equal(await p.locator(".bad").count(), 0);
  await p.getByRole("button", { name: /Wrong Order/ }).click();
  assert.ok(await p.locator(".summary").isVisible());
  await p.getByRole("button", { name: /Timeout/ }).click();
  assert.ok(await p.getByText(/Fallback at Location/).isVisible());
  assert.equal(await badges(), 2);
  assert.equal(await p.locator("footer .passed").textContent(), "1 fix passed");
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
  assert.equal(await badges(), 8);
  await p
    .getByRole("button", { name: /Recovery/ })
    .first()
    .click();
  await p.getByText("Recovered During Review", { exact: true }).waitFor();
  assert.equal(await badges(), 8);
  for (const width of [1280, 390]) {
    await p.setViewportSize({ width, height: 800 });
    await click("footer button");
    await shot("size" + width);
    assert.equal(
      await p.evaluate(() => document.documentElement.scrollWidth),
      width,
    );
  }
  assert.deepEqual(errors, []);
  console.log("All scenarios passed");
} finally {
  await browser?.close();
  await server.close();
}
