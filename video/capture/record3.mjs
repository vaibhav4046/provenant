// v3 live takes (SCRIPT_V3.md C1-C7 + landing loops). Real app at :5173, real CLI, real data, muted.
// Usage (from video/): node capture/record3.mjs <take>   -> film3/assets/capture/<take>.mp4 (1920x1080, 30 fps) + <take>.json
import { chromium } from "playwright-core";
import { execFileSync, spawn } from "node:child_process";
import { mkdirSync, rmSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const BASE = "http://localhost:5173/";
const p = (u) => new URL(u, import.meta.url).pathname.replace(/^\/([A-Z]:)/, "$1");
const OUT = p("../film3/assets/capture/");
const TMP = p("./_rec3/");
const take = process.argv[2];
const CURSOR = `addEventListener("DOMContentLoaded", () => {
  const c = document.createElement("div"); c.setAttribute("aria-hidden", "true");
  c.style.cssText = "position:fixed;left:0;top:0;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;background:rgba(245,245,247,.92);border:2px solid rgba(5,7,11,.85);box-shadow:0 2px 10px rgba(0,0,0,.45);pointer-events:none;z-index:2147483647;transform:translate(-100px,-100px)";
  document.documentElement.appendChild(c);
  addEventListener("mousemove", (e) => { c.style.transform = "translate(" + e.clientX + "px," + e.clientY + "px)"; }, true);
});`;
rmSync(TMP, { recursive: true, force: true });
mkdirSync(TMP, { recursive: true });
mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch({ channel: "msedge", headless: true, args: ["--mute-audio", "--force-device-scale-factor=1.5", "--window-size=1306,813"] });
const ctx = await browser.newContext({ viewport: null, recordVideo: { dir: TMP, size: { width: 1920, height: 1080 } } });
await ctx.addInitScript(CURSOR);
const page = await ctx.newPage();
const T0 = Date.now();
const marks = {};
const mark = (k) => (marks[k] = +((Date.now() - T0) / 1000).toFixed(2));
const wait = (ms) => page.waitForTimeout(ms);
const glide = async (loc, steps = 30) => {
  const b = await loc.boundingBox();
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2, { steps });
};
const info = {};
const inbox = async (q) => {
  await page.goto(BASE + "#/dashboard/inbox", { waitUntil: "networkidle" });
  await page.waitForSelector("li.ticket");
  await page.mouse.move(900, 600);
  await wait(900);
  if (!q) return;
  const box = page.locator('input[type="search"]');
  await glide(box);
  await box.click();
  mark("click");
  await page.keyboard.type(q, { delay: 55 });
  await wait(1500);
  info.rows = (await page.locator("li.ticket .ticket-summary").allInnerTexts()).map((s) => s.slice(0, 120));
};
const openFirst = async () => {
  const head = page.locator("li.ticket .ticket-head").first();
  await glide(head);
  await wait(300);
  await head.click();
  mark("open");
  await wait(900);
};

const takes = {
  async term_screen() {
    await page.goto(pathToFileURL(p("./term.html")).href);
    await wait(1200);
    mark("type");
    for (const c of 'provenant screen "Farah Exchange"') {
      await page.evaluate((x) => window.typeChar(x), c);
      await wait(60);
    }
    await wait(350);
    mark("enter");
    await page.evaluate(() => window.out("\n"));
    const proc = spawn("D:/provenant/.venv/Scripts/provenant.exe", ["screen", "Farah Exchange"], { cwd: "D:/provenant" });
    let all = "";
    proc.stderr.on("data", (d) => (info.stderr = (info.stderr || "") + d));
    await new Promise((res) => {
      proc.stdout.on("data", async (d) => {
        all += d;
        await page.evaluate((s) => window.out(s), String(d));
      });
      proc.on("close", res);
    });
    mark("done");
    info.stdout = all;
    await wait(400);
    await page.evaluate(() => window.toTop());
    mark("top");
    await wait(4500);
    await page.evaluate(() => window.scrollToText('"execution_directive"'));
    mark("halt");
    await wait(4500);
    mark("end");
  },
  async inbox_halt() {
    await page.goto(BASE + "#/dashboard/inbox", { waitUntil: "networkidle" });
    await page.waitForSelector("li.ticket");
    await page.mouse.move(900, 600);
    await wait(800);
    const risk = page.locator("select").first();
    await glide(risk);
    mark("click");
    await risk.selectOption("CRITICAL");
    await wait(1500);
    await openFirst();
    const disp = page.locator("li.ticket.is-open form.dispose").first();
    if (await disp.count()) {
      await disp.evaluate((el) => el.scrollIntoView({ block: "center", behavior: "smooth" }));
      await wait(900);
      await glide(disp.locator("select, .field-label").first(), 25);
    }
    info.text = (await page.locator("li.ticket.is-open").first().innerText()).slice(0, 600);
    mark("show");
    await wait(4000);
    mark("end");
  },
  async activity_watch() {
    await page.goto(BASE + "#/dashboard/activity", { waitUntil: "networkidle" });
    await page.mouse.move(700, 500);
    await wait(900);
    const job = page.locator("li", { hasText: "Daily watchlist sweep" }).first();
    await job.evaluate((el) => el.scrollIntoView({ block: "center", behavior: "smooth" }));
    await wait(900);
    await glide(job.locator(".job-name"), 25);
    mark("job");
    await wait(2800);
    await inbox("CrowdStrike");
    mark("found");
    await wait(3500);
    mark("end");
  },
  async inbox_abstain() {
    await inbox("last 90 days");
    await openFirst();
    const d = page.locator("li.ticket.is-open blockquote.draft").first();
    await d.evaluate((el) => el.scrollIntoView({ block: "center", behavior: "smooth" }));
    await wait(800);
    await glide(d, 25);
    info.draft = (await d.innerText()).slice(0, 400);
    mark("show");
    await wait(4000);
    mark("end");
  },
  async activity_audit() {
    await page.goto(BASE + "#/dashboard/activity", { waitUntil: "networkidle" });
    await page.mouse.move(700, 500);
    await wait(900);
    const job = page.locator("li", { hasText: "Audit log check" }).first();
    await job.evaluate((el) => el.scrollIntoView({ block: "center", behavior: "smooth" }));
    await wait(1000);
    const run = job.locator("button", { hasText: "Run now" });
    await glide(run);
    await wait(300);
    mark("click");
    await run.click();
    await wait(4500);
    info.text = (await job.innerText()).slice(0, 500);
    await glide(job.locator(".job-output"), 25);
    mark("show");
    await wait(3000);
    mark("end");
  },
  async dock() {
    await page.goto(BASE, { waitUntil: "networkidle" });
    await page.locator("section.dock").evaluate((el) => el.scrollIntoView({ block: "center" }));
    await page.mouse.move(640, 640);
    await wait(1200);
    mark("start");
    for (const id of ["claude-code", "codex", "copilot", "ollama"]) {
      const t = page.locator(`#host-${id}`);
      if (!(await t.count())) continue;
      await glide(t, 22);
      await t.click();
      (marks.clicks ||= []).push(+((Date.now() - T0) / 1000).toFixed(2));
      await wait(800);
    }
    await wait(800);
    mark("end");
  },
  async landing_hero() {
    await page.goto(BASE, { waitUntil: "networkidle" });
    await page.mouse.move(200, 650);
    await wait(2500);
    mark("start");
    const h = await page.locator("#hero-title, .lp-hero h1").first().boundingBox();
    await page.mouse.move(h.x + h.width * 0.2, h.y + h.height * 0.5, { steps: 60 });
    await page.mouse.move(h.x + h.width * 0.8, h.y + h.height * 0.5, { steps: 120 });
    await wait(600);
    mark("end");
  },
  async proof() {
    await page.goto(BASE + "#proof", { waitUntil: "networkidle" });
    await wait(600);
    await page.locator("#proof").evaluate((el) => el.scrollIntoView({ block: "start" }));
    await page.mouse.move(1200, 650);
    mark("start");
    await wait(3000);
    await page.mouse.wheel(0, 900);
    await wait(2500);
    await page.mouse.wheel(0, 900);
    await wait(3000);
    mark("end");
  },
  async inbox_v4() {
    // v4 beat L: the two real tickets from capture/live_cli (TKT-3AB254508D, TKT-2CDD4BC84F). Hover only, no click.
    await page.goto(BASE + "#/dashboard/inbox", { waitUntil: "networkidle" });
    await page.waitForSelector("li.ticket");
    await page.mouse.move(1100, 700);
    await wait(1200);
    mark("start");
    info.rows = (await page.locator("li.ticket").allInnerTexts()).slice(0, 6).map((s) => s.replace(/\s+/g, " ").slice(0, 160));
    for (const id of ["TKT-3AB254508D", "TKT-2CDD4BC84F"]) {
      const row = page.locator("li.ticket", { hasText: id }).first();
      const r = (await row.count()) ? row : page.locator("li.ticket").nth(id === "TKT-3AB254508D" ? 0 : 2);
      await glide(r.locator(".ticket-head").first(), 35);
      mark(id);
      await wait(1600);
    }
    await wait(1500);
    mark("end");
  },
  async inbox_ticket() {
    // Landing loops: one ticket by search term (vendor sweep, Binance red flags, Hipgnosis temporal check)
    await inbox(process.argv[3]);
    await openFirst();
    info.text = (await page.locator("li.ticket.is-open").first().innerText()).slice(0, 400);
    await page.mouse.wheel(0, 350);
    mark("show");
    await wait(3500);
    mark("end");
  },
};

if (!takes[take]) throw new Error("take? " + Object.keys(takes).join(" | "));
try {
  await takes[take]();
} finally {
  await ctx.close();
  await browser.close();
}
const name = take === "inbox_ticket" ? `ticket_${process.argv[3].split(" ")[0].toLowerCase()}` : take;
const webm = join(TMP, readdirSync(TMP).find((f) => f.endsWith(".webm")));
execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-i", webm, "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30", "-an", join(OUT, `${name}.mp4`)]);
writeFileSync(join(OUT, `${name}.json`), JSON.stringify({ name, marks, ...info }, null, 1));
console.log(JSON.stringify({ name, marks, ...info, stdout: info.stdout?.slice(0, 900) }, null, 1).slice(0, 2500));
