// Live screen recordings of the running Provenant app for the launch film. Real data only, muted.
// Usage (from video/): node capture/record.mjs <landing_lens|dock|workbench_zuck|workbench_superseded|workbench_abstain|inbox|audit> [question]
// Writes film/assets/capture/<name>.mp4 (trimmed key moment), <name>_raw.mp4 for long graph waits, <name>_key.png.
import { chromium } from "playwright-core";
import { execFileSync } from "node:child_process";
import { mkdirSync, rmSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const BASE = "http://localhost:5173/";
const OUT = new URL("../film/assets/capture/", import.meta.url).pathname.replace(/^\/([A-Z]:)/, "$1");
const TMP = new URL("./_rec/", import.meta.url).pathname.replace(/^\/([A-Z]:)/, "$1");
const [, , name, qArg] = process.argv;

// Visible cursor: the only injection. It follows real mouse events; it never touches page content.
const CURSOR = `addEventListener("DOMContentLoaded", () => {
  const c = document.createElement("div");
  c.setAttribute("aria-hidden", "true");
  c.style.cssText = "position:fixed;left:0;top:0;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;background:rgba(245,245,247,.92);border:2px solid rgba(5,7,11,.85);box-shadow:0 2px 10px rgba(0,0,0,.45);pointer-events:none;z-index:2147483647;transform:translate(-100px,-100px);transition:width .12s,height .12s,margin .12s";
  document.documentElement.appendChild(c);
  addEventListener("mousemove", (e) => { c.style.transform = "translate(" + e.clientX + "px," + e.clientY + "px)"; }, true);
  addEventListener("mousedown", () => { c.style.width = c.style.height = "16px"; c.style.margin = "-8px 0 0 -8px"; }, true);
  addEventListener("mouseup", () => { c.style.width = c.style.height = "22px"; c.style.margin = "-11px 0 0 -11px"; }, true);
});`;

rmSync(TMP, { recursive: true, force: true });
mkdirSync(TMP, { recursive: true });
mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({ channel: "msedge", headless: true, args: ["--mute-audio", "--force-device-scale-factor=1.5", "--window-size=1306,813"] });
const ctx = await browser.newContext({
  // Real 1.5x browser scale; window 1306x813 leaves a 1280x720 viewport (headless window chrome is 26x93). Frames native 1920x1080.
  // Emulated deviceScaleFactor is not used: Chromium's screencast then returns 1280x720 frames on some runs.
  viewport: null,
  recordVideo: { dir: TMP, size: { width: 1920, height: 1080 } },
});
await ctx.addInitScript(CURSOR);
const page = await ctx.newPage();
const T0 = Date.now();
const now = () => (Date.now() - T0) / 1000;
const marks = {};
const mark = (k) => (marks[k] = +now().toFixed(2));
const wait = (ms) => page.waitForTimeout(ms);
const center = async (loc) => {
  const b = await loc.boundingBox();
  return [b.x + b.width / 2, b.y + b.height / 2];
};
const glideTo = async (loc, steps = 25) => {
  const [x, y] = await center(loc);
  await page.mouse.move(x, y, { steps });
};
const key = (n) => page.screenshot({ path: join(OUT, `${n}_key.png`) });
const info = {};

async function ask(q) {
  await page.goto(BASE + "#/dashboard/workbench", { waitUntil: "networkidle" });
  await page.mouse.move(1000, 600);
  await wait(800);
  const ta = page.locator("textarea#q");
  await glideTo(ta);
  await ta.click();
  mark("type");
  await page.keyboard.type(q, { delay: 35 });
  const btn = page.locator("button[type=submit].btn-primary");
  await glideTo(btn, 18);
  await wait(250);
  await btn.click();
  mark("ask");
  await page.waitForSelector(".results .state-empty", { state: "detached", timeout: 5000 }).catch(() => {});
  await page.waitForFunction(() => !document.querySelector("button[type=submit].btn-primary")?.textContent?.includes("Gathering"), null, { timeout: 330000 }); // graph limit is 240 s per call under benchmark load
  mark("result");
  info.question = q;
  info.wait_s = +(marks.result - marks.ask).toFixed(1);
}

const clips = {
  async landing_lens() {
    await page.goto(BASE, { waitUntil: "networkidle" });
    await page.waitForSelector("#hero-title.has-lens", { timeout: 20000 });
    await page.mouse.move(200, 600);
    await wait(2500); // entrance animation settles
    const b = await page.locator("#hero-title").boundingBox();
    const y = b.y + b.height * 0.52;
    mark("start");
    await page.mouse.move(b.x + b.width * 0.04, y, { steps: 30 });
    await wait(300);
    await page.mouse.move(b.x + b.width * 0.5, y + 6, { steps: 90 });
    await key("landing_lens");
    await page.mouse.move(b.x + b.width * 0.96, y - 4, { steps: 90 });
    await wait(500);
    mark("end");
    return [marks.start, marks.end];
  },

  async dock() {
    await page.goto(BASE, { waitUntil: "networkidle" });
    await page.waitForSelector("section.dock");
    await wait(2000);
    await page.locator("section.dock").evaluate((el) => el.scrollIntoView({ block: "center" }));
    await page.mouse.move(640, 640);
    await wait(900);
    mark("start");
    for (const id of ["claude-code", "codex", "copilot", "ollama"]) {
      const t = page.locator(`#host-${id}`);
      await glideTo(t);
      await t.click();
      await wait(650);
    }
    const copy = page.locator("section.dock figcaption button").first();
    await glideTo(copy);
    await wait(200);
    await copy.click();
    const [cx, cy] = await center(copy);
    await page.mouse.move(cx - 40, cy + 70, { steps: 12 }); // uncover the "Copied" state
    await wait(250);
    await key("dock");
    await wait(1100);
    mark("end");
    return [marks.start, marks.end];
  },

  async workbench_superseded() {
    await ask(qArg || "Who is the CEO of OpenAI?");
    // .edge only: the legend swatch also carries is-superseded and would count as a false positive.
    const sup = await page.locator(".edge.is-superseded").count();
    info.status = await page.locator(".results").innerText().then((t) => t.slice(0, 400));
    info.superseded_edges = sup;
    if (sup) {
      await page.locator(".graph").first().evaluate((el) => el.scrollIntoView({ block: "center", behavior: "instant" }));
      await wait(600);
      await glideTo(page.locator(".edge.is-superseded .edge-hit").first(), 30); // hover shows the "outdated" label; legend stays in view
    } else {
      await page.locator(".results").evaluate((el) => el.scrollIntoView({ block: "start" }));
    }
    mark("show");
    await wait(3000);
    await key("workbench_superseded");
    mark("end");
    return "raw";
  },

  // One take for three beats: the verdict (needs sign-off + rules), the outdated-facts alert, the path with a superseded edge.
  async workbench_zuck() {
    await ask(qArg || "What is Mark Zuckerberg doing at Meta?");
    info.superseded_edges = await page.locator(".edge.is-superseded").count();
    info.alerts = await page.locator(".results .alerts").count();
    info.text = (await page.locator(".results").innerText()).slice(0, 700);
    const res = page.locator(".results");
    await res.evaluate((el) => el.scrollIntoView({ block: "start", behavior: "instant" }));
    await page.mouse.move(1000, 420, { steps: 20 });
    mark("verdict");
    await wait(2800);
    await key("workbench_zuck_verdict");
    if (info.alerts) {
      await page.locator(".results .alerts").first().evaluate((el) => el.scrollIntoView({ block: "center", behavior: "smooth" }));
      await wait(700);
      mark("alerts");
      await wait(2400);
      await key("workbench_zuck_alerts");
    }
    // Path: centre the question entity (seed node), so the hero is the entity the question asks about
    const seed = page.locator(".results .graph .node.is-seed").first();
    info.seed = (await seed.count()) ? await seed.locator("title").textContent() : null;
    const pathTarget = (await seed.count()) ? seed : page.locator(".results .graph").first();
    await pathTarget.evaluate((el) => el.scrollIntoView({ block: "center", behavior: "smooth" }));
    await wait(800);
    mark("path");
    await wait(2600);
    await key("workbench_zuck_path");
    if (info.superseded_edges) {
      // Superseded edge: centre it, then hover so its "outdated" label shows
      const se = page.locator(".edge.is-superseded").first();
      await se.evaluate((el) => el.scrollIntoView({ block: "center", behavior: "smooth" }));
      await wait(800);
      const bb = await se.locator(".edge-hit").boundingBox();
      await page.mouse.move(bb.x + bb.width / 2, bb.y + bb.height / 2, { steps: 30 });
      mark("superseded");
      await wait(3200);
      await key("workbench_zuck_superseded");
      // The same facts as text: open the link list (UI-only toggle) and show the outdated rows
      await page.locator(".results details.triples summary").first().click();
      const row = page.locator(".results details.triples li.is-superseded").first();
      await row.evaluate((el) => el.scrollIntoView({ block: "center", behavior: "smooth" }));
      await wait(800);
      await glideTo(row, 20);
      mark("rows");
      await wait(2600);
      await key("workbench_zuck_rows");
    }
    mark("end");
    return "raw";
  },

  async workbench_abstain() {
    await ask(qArg || "What was Acme Quantum's 2023 credit rating?");
    info.abstained = await page.locator("section.abstain").count();
    info.text = (await page.locator(".results").innerText()).slice(0, 300);
    if (info.abstained) await glideTo(page.locator("section.abstain"), 30);
    mark("show");
    await wait(3000);
    await key("workbench_abstain");
    mark("end");
    return "raw";
  },

  async inbox() {
    await page.goto(BASE + "#/dashboard/inbox", { waitUntil: "networkidle" });
    await page.waitForSelector("li.ticket");
    await page.mouse.move(1130, 640);
    await wait(1500);
    info.listed = await page.locator("li.ticket").count();
    info.list_text = (await page.locator("li.ticket").allInnerTexts()).map((t) => t.split("\n").slice(0, 2).join(" | ")).slice(0, 25);
    const card = page.locator("li.ticket", { hasText: "Vendor review for Google" }).first();
    const target = (await card.count()) ? card : page.locator("li.ticket").first();
    await target.evaluate((el) => el.scrollIntoView({ block: "center" }));
    await wait(400);
    mark("start");
    await glideTo(target.locator(".ticket-head"), 40);
    await wait(700);
    // Expanding a card is UI-only (no dispose call). Nothing below it is clicked.
    await target.locator(".ticket-head").click();
    await wait(1600);
    await key("inbox");
    await wait(1200);
    mark("end");
    return [marks.start, marks.end];
  },

  async audit() {
    await page.goto(BASE + "#/dashboard/workbench", { waitUntil: "networkidle" });
    const badge = page.locator(".dash-status >> text=Audit log intact");
    await badge.waitFor({ timeout: 15000 });
    await page.mouse.move(670, 470);
    await wait(1200);
    mark("start");
    const [bx, by] = await center(badge);
    await page.mouse.move(bx, by + 48, { steps: 40 }); // settle under the badge so its text stays readable
    await wait(1500);
    info.title = await badge.evaluate((el) => (el.closest("[title]") || el).getAttribute("title"));
    await key("audit");
    await wait(1300);
    mark("end");
    return [marks.start, marks.end];
  },
};

if (!clips[name]) throw new Error("clip? " + Object.keys(clips).join(" | "));
let span;
try {
  span = await clips[name]();
} finally {
  await ctx.close();
  await browser.close();
}
const webm = join(TMP, readdirSync(TMP).find((f) => f.endsWith(".webm")));
const enc = (args, out) => execFileSync("ffmpeg", ["-y", "-loglevel", "error", ...args, "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30", "-an", out]);

if (span === "raw") {
  enc(["-i", webm], join(OUT, `${name}_raw.mp4`));
  // Trimmed: last 2.6 s of typing/click, the result landing, then the hold. Graph wait cut out.
  const typeEnd = marks.ask;
  const a = join(TMP, "a.mp4"), b = join(TMP, "b.mp4");
  enc(["-ss", String(Math.max(0, typeEnd - 2.6)), "-to", String(typeEnd + 0.4), "-i", webm], a);
  enc(["-ss", String(marks.result - 0.2), "-to", String(marks.end), "-i", webm], b);
  writeFileSync(join(TMP, "list.txt"), `file '${a.replace(/\\/g, "/")}'\nfile '${b.replace(/\\/g, "/")}'\n`);
  execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", join(TMP, "list.txt"), "-c", "copy", join(OUT, `${name}.mp4`)]);
  info.trim = `raw ${(typeEnd - 2.6).toFixed(2)}-${(typeEnd + 0.4).toFixed(2)} + ${(marks.result - 0.2).toFixed(2)}-${marks.end}`;
} else {
  enc(["-ss", String(Math.max(0, span[0] - 0.3)), "-to", String(span[1]), "-i", webm], join(OUT, `${name}.mp4`));
  info.trim = `${(span[0] - 0.3).toFixed(2)}-${span[1]}`;
}
console.log(JSON.stringify({ name, marks, ...info }, null, 1));
