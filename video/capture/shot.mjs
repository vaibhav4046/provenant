// Quick screenshots of the running UI with the system Edge (no browser download). Muted, never plays audio.
import { chromium } from "playwright-core";
const [, , url = "http://localhost:5173/", out = "shot.png", w = "1440", h = "900"] = process.argv;
const browser = await chromium.launch({ channel: "msedge", headless: true, args: ["--mute-audio", "--disable-gpu", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
const page = await browser.newPage({ viewport: { width: +w, height: +h }, deviceScaleFactor: 1 });
const errors = [];
page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
await page.goto(url, { waitUntil: "networkidle" });
await page.waitForTimeout(1200);
await page.screenshot({ path: out, fullPage: process.env.FULL === "1", timeout: 90000 });
console.log(JSON.stringify({ out, errors }));
await browser.close();
