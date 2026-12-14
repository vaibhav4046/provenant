// Screenshots for the landing/About polish pass. MOCK=1 intercepts /api/proof and /evidence.json with TEST-ONLY data to check chart rendering.
import { chromium } from "playwright-core";
const mock = process.env.MOCK === "1";
const tag = mock ? "_mock" : "";
const browser = await chromium.launch({ channel: "msedge", headless: true, args: ["--mute-audio", "--disable-gpu", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
const errors = [];
async function open(w, h, hash) {
  const page = await browser.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
  page.on("console", (m) => m.type() === "error" && errors.push(`${w}${hash} ${m.text()}`));
  page.on("pageerror", (e) => errors.push(`${w}${hash} PAGEERROR ${e.message}`));
  if (mock) {
    await page.route("**/api/proof", (r) => r.fulfill({ json: {
      ready: true, updated: "2026-12-14T12:00:00Z",
      benchmark: { splits: { test_2356: {
        vector_rag: { by_type: { inference_query: { official: 0.6, n: 120 }, temporal_query: { official: 0.5, n: 90 }, null_query: { official: 0.3, n: 40 }, comparison_query: { official: 0.7, n: 130 } } },
        vector_rerank_rag: { by_type: { inference_query: { official: 0.66, n: 120 }, temporal_query: { official: 0.55, n: 90 }, null_query: { official: 0.3, n: 40 }, comparison_query: { official: 0.72, n: 130 } } },
        provenant_hydradb: { by_type: { inference_query: { official: 0.8, n: 120 }, temporal_query: { official: 0.78, n: 90 }, null_query: { official: 0.9, n: 40 }, comparison_query: { official: 0.75, n: 130 } } } } } },
      brutal: { n: 60 },
      models: [
        { system: "provenant", model: "Haiku", fully_correct: 38, wrong: 7, halted: "10/10", verified_citations: 56, tokens_in: 900000, tokens_out: 60000, list_price_in_per_mtok: 0.1, list_price_out_per_mtok: 0.5 },
        { system: "plain", model: "Sonnet", fully_correct: 29, wrong: 10, halted: "4/10", verified_citations: 0, tokens_in: 120000, tokens_out: 60000, list_price_in_per_mtok: 3, list_price_out_per_mtok: 15 },
        { system: "plain", model: "Opus", fully_correct: 33, wrong: 8, halted: "5/10", verified_citations: 0, tokens_in: 120000, tokens_out: 60000, list_price_in_per_mtok: 5, list_price_out_per_mtok: 25 } ] } }));
  }
  await page.goto(`http://localhost:5173/${hash}`, { waitUntil: "networkidle" });
  await page.waitForTimeout(2600);
  return page;
}
async function scrollAll(page) {
  const h = await page.evaluate(() => document.documentElement.scrollHeight);
  for (let y = 0; y < h; y += 500) { await page.evaluate((y) => window.scrollTo(0, y), y); await page.waitForTimeout(160); }
  await page.waitForTimeout(1500);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(400);
}
const only = (process.env.ONLY ?? "all").split(",");
const want = (n) => only.includes("all") || only.includes(n);
const out = (n) => `D:/provenant/video/capture/polish3_${n}${tag}.png`;
let p;
if (want("l1440")) {
p = await open(1440, 900, "#/");
await p.screenshot({ path: out("landing_hero_1440") });
await scrollAll(p);
await p.screenshot({ path: out("landing_1440"), fullPage: true, timeout: 90000 });
const proof = await p.$("#proof"); if (proof) { await proof.scrollIntoViewIfNeeded(); await p.waitForTimeout(1800); await proof.screenshot({ path: out("proof_1440") }); }
await p.evaluate(() => window.scrollTo(0, 0)); await p.waitForTimeout(500);
const wm = await p.$(".wordmark"); const b = await wm.boundingBox();
await p.mouse.move(b.x + b.width * 0.3, b.y + b.height * 0.5, { steps: 8 }); await p.waitForTimeout(900);
await p.screenshot({ path: out("lens_1440"), clip: { x: 0, y: 0, width: 1440, height: 460 } });
console.log("overflow1440", await p.evaluate(() => document.documentElement.scrollWidth - innerWidth));
await p.close(); }
if (want("l390")) {
p = await open(390, 844, "#/");
await scrollAll(p);
await p.screenshot({ path: out("landing_390"), fullPage: true, timeout: 90000 });
console.log("overflow390", await p.evaluate(() => document.documentElement.scrollWidth - innerWidth));
await p.close(); }
if (want("a1440")) {
p = await open(1440, 900, "#/about");
await scrollAll(p);
await p.screenshot({ path: out("about_1440"), fullPage: true, timeout: 90000 });
await p.close(); }
if (want("a390")) {
p = await open(390, 844, "#/about");
await scrollAll(p);
await p.screenshot({ path: out("about_390"), fullPage: true, timeout: 90000 });
console.log("overflow390about", await p.evaluate(() => document.documentElement.scrollWidth - innerWidth));
await p.close(); }
console.log(JSON.stringify({ errors }));
await browser.close();
