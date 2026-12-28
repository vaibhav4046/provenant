// Record the real page while it is used, against today's lists. No narration and nothing staged.
//   python -m provenant.sanctions serve &   then   node scripts/record-screening-demo.mjs
import { execFileSync } from "node:child_process";
import { rmSync } from "node:fs";
import { createRequire } from "node:module";

// PLAYWRIGHT names another Playwright package when the installed video tool belongs to that one.
const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT ?? "playwright-core");

const executablePath = process.env.CHROME_PATH;
const browser = await chromium.launch(executablePath ? { executablePath } : { channel: "chrome" });
const size = { width: 960, height: 720 };
const context = await browser.newContext({ viewport: size, recordVideo: { dir: "video-tmp", size } });
const page = await context.newPage();
const wait = (ms) => page.waitForTimeout(ms);
const type = (selector, text) => page.locator(selector).pressSequentially(text, { delay: 60 });
const show = (selector) => page.locator(selector).evaluate((n) => n.scrollIntoView({ behavior: "smooth" }));

await page.goto(process.env.BASE_URL ?? "http://127.0.0.1:8350/", { waitUntil: "networkidle" });
await wait(1500);
await type("#name", "Muhamad Zaidan");
await type("#year", "1948");
await page.click("#one button");
await page.waitForSelector(".card");
await show("#result");
await wait(4000);
await show("#result form");
await page.fill("#reviewer", "Demo reviewer");
await type("#reason", "Same year of birth. Held for a full check.");
await page.click("#result form button");
await page.waitForFunction(() => document.querySelector("[role=status]").textContent.startsWith("Saved"));
await wait(2500);
await show("#one");
await page.fill("#name", "");
await page.fill("#year", "");
await type("#name", "KOROLEV PROSPECT"); // the UK name of a ship that the US list calls GALAXY
await type("#number", "9826902");
await page.click("#one button");
await page.waitForFunction(() => document.querySelector("#result").textContent.includes("GALAXY"));
await show("#result");
await wait(5000);
await context.close();
const webm = await page.video().path();
await browser.close();
execFileSync("ffmpeg", ["-y", "-i", webm, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
  "../docs/media/screening_demo.mp4"], { stdio: "ignore" });
rmSync("video-tmp", { recursive: true, force: true });
console.log("../docs/media/screening_demo.mp4");
