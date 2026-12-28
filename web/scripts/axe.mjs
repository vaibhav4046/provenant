// Accessibility check of every web screen with axe-core, in the installed Google Chrome.
//   npm run build && npx vite preview --port 8342     (another terminal)
//   npm run axe                          (BASE_URL, CHROME_PATH, SHOTS=<folder> for screenshots)
// Exit 1 on any WCAG 2.x A/AA violation. Without the API the dashboard shows its offline state.
import { createRequire } from "node:module";
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";

const axePath = createRequire(import.meta.url).resolve("axe-core/axe.min.js");
const base = process.env.BASE_URL ?? "http://127.0.0.1:8342";
const shots = process.env.SHOTS;
const routes = ["", "about", ...["today", "activity", "ask", "inbox", "sources", "rules"].map((s) => `dashboard/${s}`)];
const viewports = { desktop: { width: 1280, height: 900 }, phone: { width: 375, height: 812 } };

// CHROME_PATH picks another Chromium build when Google Chrome is not installed.
const executablePath = process.env.CHROME_PATH;
const browser = await chromium.launch(executablePath ? { executablePath } : { channel: "chrome" });
let bad = 0;
for (const [size, viewport] of Object.entries(viewports)) {
  // Reduced motion: text that fades in on scroll is checked in its final state.
  const page = await browser.newPage({ viewport, reducedMotion: "reduce" });
  for (const route of routes) {
    await page.goto(`${base}/#/${route}`, { waitUntil: "networkidle" });
    await page.waitForTimeout(1500);
    await page.addScriptTag({ path: axePath });
    const result = await page.evaluate(() =>
      window.axe.run(document, {
        runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] },
      }),
    );
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    console.log(`${size.padEnd(7)} #/${route}: ${result.violations.length} violations, overflow ${overflow}px`);
    for (const v of result.violations) {
      bad += 1;
      console.log(`  [${v.impact}] ${v.id}: ${v.help}`);
      for (const n of v.nodes.slice(0, 4)) console.log(`      ${n.target.join(" ")} :: ${n.failureSummary?.split("\n")[1]?.trim()}`);
    }
    if (shots) {
      mkdirSync(shots, { recursive: true });
      await page.screenshot({ path: `${shots}/${size}-${route.replace("/", "-") || "home"}.png` });
    }
  }
  await page.close();
}
await browser.close();
console.log(bad ? `AXE FAIL: ${bad} violations` : "AXE PASS");
process.exit(bad ? 1 : 0);
