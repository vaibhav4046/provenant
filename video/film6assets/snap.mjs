// Debug helper: node snap.mjs <html> <w> <h> <outprefix> t1 t2 ...   -> PNGs of the timeline at those times
import { chromium } from "file:///D:/provenant/video/node_modules/playwright-core/index.mjs";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";
const [html, W, H, prefix, ...ts] = process.argv.slice(2);
const b = await chromium.launch({ executablePath: "C:/Users/lalwa/.cache/hyperframes/chrome/chrome-headless-shell/win64-158.0.8127.107/chrome-headless-shell-win64/chrome-headless-shell.exe", headless: true });
const p = await (await b.newContext({ viewport: { width: +W, height: +H } })).newPage();
p.on("pageerror", (e) => console.error("PAGEERROR", e.message));
await p.goto(pathToFileURL(resolve(html)).href);
await p.evaluate(() => document.fonts.ready);
await p.waitForFunction(() => !!window.__tl);
for (const t of ts) { await p.evaluate((t) => { window.__tl.time(t, false); }, +t); await p.screenshot({ path: `${prefix}_${t}.png` }); }
await b.close();
