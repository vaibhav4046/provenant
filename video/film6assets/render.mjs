// Frame-stepped render: opens a composition (window.__tl = paused GSAP timeline), seeks it frame by frame at 30 fps,
// screenshots each frame and pipes it to ffmpeg (H.264, yuv420p). Deterministic; no audio.
// Usage (from film6assets/): node render.mjs <name>.html <out>.mp4 <width> <height> <seconds> [fps]
import { chromium } from "file:///D:/provenant/video/node_modules/playwright-core/index.mjs";
import { spawn } from "node:child_process";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";

const [html, out, W, H, DUR, FPS = "30"] = process.argv.slice(2);
const w = +W, h = +H, dur = +DUR, fps = +FPS, n = Math.round(dur * fps);
const browser = await chromium.launch({ executablePath: "C:/Users/lalwa/.cache/hyperframes/chrome/chrome-headless-shell/win64-158.0.8127.107/chrome-headless-shell-win64/chrome-headless-shell.exe", headless: true, args: ["--mute-audio", "--force-device-scale-factor=1"] });
const page = await (await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 })).newPage();
page.on("pageerror", (e) => { console.error("PAGEERROR", e.message); });
page.on("console", (m) => { if (m.type() === "error") console.error("CONSOLE", m.text()); });
await page.goto(pathToFileURL(resolve(html)).href, { waitUntil: "load" });
await page.evaluate(() => document.fonts.ready);
await page.waitForFunction(() => !!window.__tl);
const ff = spawn("ffmpeg", ["-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", String(fps), "-c:v", "png", "-i", "-",
  "-c:v", "libx264", "-crf", "14", "-preset", "medium", "-pix_fmt", "yuv420p", "-r", String(fps), "-movflags", "+faststart", resolve(out)], { stdio: ["pipe", "inherit", "inherit"] });
for (let i = 0; i < n; i++) {
  await page.evaluate((t) => { window.__tl.time(t, false); }, i / fps);
  const buf = await page.screenshot({ type: "png" });
  if (!ff.stdin.write(buf)) await new Promise((r) => ff.stdin.once("drain", r));
}
ff.stdin.end();
await new Promise((r) => ff.on("close", r));
await browser.close();
console.log("rendered", out, n, "frames");
