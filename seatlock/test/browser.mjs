/** Run in Chromium with two separate cookie jars and a disposable database. */
import assert from "node:assert/strict";
import { once } from "node:events";
import { mkdir } from "node:fs/promises";
import { chromium } from "playwright";
import { createApp } from "../src/http.ts";
import { seed } from "../src/seed.ts";
import { Store } from "../src/store.ts";

const database = new Store(":memory:");
seed(database);
const server = createApp(database);
server.listen(0, "127.0.0.1");
await once(server, "listening");
const url = "http://127.0.0.1:" + server.address().port;
const errors = [];
let browser;

async function open(width, height) {
  const page = await browser.newPage({ viewport: { width, height } });
  page.on("pageerror", error => errors.push(error.message));
  page.setDefaultTimeout(12_000);
  await page.goto(url);
  await page.waitForSelector("#seat-E6.available");
  assert.equal(await page.locator(".seat").count(), 96);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
  return page;
}

async function capture(page, name) {
  if (!process.env.PREVIEW_DIR) return;
  await mkdir(process.env.PREVIEW_DIR, { recursive: true });
  await page.mouse.move(0, 0);
  await page.screenshot({ path: process.env.PREVIEW_DIR + "/" + name + ".png", fullPage: true });
}

try {
  browser = await chromium.launch({ executablePath: process.env.CHROME_BIN });
  const desktop = await open(1320, 970);
  const mobile = await open(390, 844);
  await desktop.click("#suggest");
  assert.equal(await desktop.innerText("#total"), "₹520");
  await capture(desktop, "desktop");
  await mobile.click("#seat-E6");
  await desktop.click("#submit");
  await desktop.waitForSelector("#timer-box");
  await mobile.waitForSelector("#seat-E6.held");
  assert.equal(await mobile.innerText("#total"), "₹0");
  assert.ok(await mobile.isDisabled("#seat-E6"));
  await desktop.reload();
  await desktop.waitForSelector("#timer-box");
  await desktop.click("#release");
  await mobile.waitForSelector("#seat-E6.available");
  await mobile.click("#suggest");
  await capture(mobile, "mobile");
  await mobile.click("#submit");
  await mobile.waitForSelector("#timer-box");
  await mobile.click("#submit");
  await mobile.getByText("Booking confirmed").waitFor();
  await mobile.click("#dismiss");
  await mobile.reload();
  await mobile.waitForSelector("#seat-E6.booked");
  await mobile.click("#tickets");
  await mobile.getByText("E6, E7").waitFor();
  await mobile.click("#modal-action");
  await desktop.waitForSelector("#seat-E6.booked");
  await desktop.click("#show-late");
  await desktop.waitForSelector('#show-late[aria-pressed="true"]');
  // E6 is already sold at the late show. Its neighbour E7 is free there.
  await desktop.waitForSelector("#seat-E6.booked");
  await desktop.waitForSelector("#seat-E7.available");
  await desktop.click("#plus");
  await desktop.click("#suggest");
  assert.equal(await desktop.locator(".selected.seat").count(), 3);
  await desktop.click("#race");
  await desktop.click("#modal-action");
  await desktop.getByText(/1 booking.*7 conflicts/).waitFor();
  assert.equal(await desktop.locator(".attempt.won").count(), 1);
  assert.equal(await desktop.locator(".attempt").count(), 8);
  await capture(desktop, "lab");
  assert.deepEqual(errors, []);
  console.log("UI_RESULT desktop + mobile, ownership, release, confirmation, tickets, showtimes and race lab passed");
} finally {
  await browser?.close();
  server.close();
  database.close();
}
