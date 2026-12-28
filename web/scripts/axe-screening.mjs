// The sanctions page, used as a person uses it, with axe on each state (desktop light, phone dark).
//   BASE_URL=http://127.0.0.1:8350 node scripts/axe-screening.mjs     (CHROME_PATH picks another Chromium)
// Exit 1 on a WCAG A/AA violation, a console error, or a step that does not work.
import { createRequire } from "node:module";
import { chromium } from "playwright-core";

const axePath = createRequire(import.meta.url).resolve("axe-core/axe.min.js");
const base = process.env.BASE_URL ?? "http://127.0.0.1:8350";
const executablePath = process.env.CHROME_PATH;
const browser = await chromium.launch(executablePath ? { executablePath } : { channel: "chrome" });
const views = [
  ["desktop", { width: 1100, height: 900 }, "light"],
  ["phone", { width: 375, height: 812 }, "dark"],
];
let bad = 0;

for (const [size, viewport, colorScheme] of views) {
  const page = await browser.newPage({ viewport, colorScheme, bypassCSP: true }); // to inject axe only
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.goto(`${base}/`, { waitUntil: "networkidle" });

  const scan = async (state) => {
    await page.addScriptTag({ path: axePath });
    const result = await page.evaluate(() =>
      window.axe.run(document, {
        runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] },
      }),
    );
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    console.log(`${size} ${colorScheme} ${state}: ${result.violations.length} violations, overflow ${overflow}px`);
    bad += result.violations.length + (overflow > 0 ? 1 : 0);
    for (const v of result.violations) console.log(`  ${v.id} ${v.nodes[0].target.join(" ")}`);
  };

  await scan("empty");
  await page.fill("#name", "Sberbank");
  await page.click("#one button");
  await page.waitForSelector(".card");
  await scan("match");
  await page.fill("#reviewer", "CI");
  await page.fill("#reason", "Checked by the automated test.");
  await page.click("#result form button");
  await page.waitForFunction(() => document.querySelector("[role=status]").textContent.startsWith("Saved"));
  const csv = Buffer.from("name,type\nSberbank,organisation\nGranville Road Management Company Ltd,\n");
  await page.setInputFiles("#file", { name: "c.csv", mimeType: "text/csv", buffer: csv });
  await page.click("#many button");
  await page.waitForSelector("#batch a");
  await scan("file");
  if (errors.length) {
    console.log("console errors:", errors.slice(0, 3));
    bad += errors.length;
  }
  await page.close();
}
await browser.close();
console.log(bad ? `FAIL: ${bad} problems` : "PASS");
process.exit(bad ? 1 : 0);
