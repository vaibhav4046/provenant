// Film the demo: run the real commands, keep their real output, then record a replay with the waiting time cut.
//   node scripts/record_demo.mjs            # needs pgvector, the local model server, Playwright and ffmpeg
// Writes docs/media/phase5_demo.mp4 and docs/media/phase5_demo.json (each command, its output, its real run time).
// Each command on screen is the one that ran. Nothing in the output is typed by hand.
import { execFileSync, spawnSync } from "node:child_process";
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const { chromium } = createRequire(import.meta.url)("playwright");
const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const media = join(root, "docs", "media");
const video = join(root, ".local", "video");

const steps = [
  ["1. The quality gate passes", "uv run --no-sync python scripts/eval_gate.py | tail -3"],
  ["2. Break the search on purpose: the gate must fail", "bash scripts/gate_negative.sh | tail -7"],
  ["3. The honest scores", "sed -n '/^| Score | Current/,/^- Agent minus pgvector_rag, strict/p' results/SCORECARD.md"],
  [
    "4. Ask your own notes (simulated notes, local model)",
    "printf 'How much is the monthly rent?\\nWhat is the WiFi password?\\n' > .local/q.txt\n" +
      "ARTIFACTS_DIR=.local/demo-cache uv run --no-sync python scripts/brief.py --notes examples/notes_sim/notes " +
      "--questions .local/q.txt " +
      "--out .local/brief.md | tail -1\ncat .local/brief.md",
  ],
  ["5. The data tests", "bash data_pipeline/run.sh --check | tail -2"],
];

mkdirSync(join(root, ".local"), { recursive: true });
// No saved answers and an empty model cache, so the model really answers during the take.
rmSync(join(root, ".local", "brief.md.state.jsonl"), { force: true });
rmSync(join(root, ".local", "demo-cache"), { recursive: true, force: true });
const takes = steps.map(([title, command]) => {
  const start = Date.now();
  const run = spawnSync("bash", ["-c", `set -o pipefail; ${command}`], { cwd: root, encoding: "utf-8" });
  const seconds = Math.round((Date.now() - start) / 100) / 10;
  if (run.status !== 0) throw new Error(`${title}: exit ${run.status}\n${run.stdout}\n${run.stderr}`);
  console.log(`${title}: ${seconds} s`);
  // Colour codes from dbt are not text.
  return { title, command, seconds, output: run.stdout.replace(/\u001b\[[0-9;]*m/g, "").trimEnd() };
});
mkdirSync(media, { recursive: true });
writeFileSync(join(media, "phase5_demo.json"), JSON.stringify(takes, null, 2) + "\n");

const page_html = `<!doctype html><meta charset="utf-8"><style>
  body{margin:0;background:#0d1117;color:#e6edf3;font:17px/1.45 ui-monospace,Menlo,Consolas,monospace}
  header{padding:14px 24px;border-bottom:1px solid #30363d;display:flex;justify-content:space-between;gap:16px}
  header b{font-size:19px} header span{color:#9da7b3}
  pre{margin:0;padding:18px 24px;white-space:pre-wrap;word-break:break-word}
  .cmd{color:#79c0ff}
</style><header><b id="title"></b><span>Replay of real output. Waiting time is cut.</span></header><pre id="term"></pre>`;

rmSync(video, { recursive: true, force: true });
const browser = await chromium.launch();
const size = { width: 1280, height: 720 };
const context = await browser.newContext({ viewport: size, recordVideo: { dir: video, size } });
const page = await context.newPage();
await page.setContent(page_html);
for (const take of takes) {
  await page.evaluate((t) => {
    document.getElementById("title").textContent = t;
    document.getElementById("term").textContent = "";
  }, take.title);
  await page.evaluate(async (command) => {
    const line = Object.assign(document.createElement("span"), { className: "cmd", textContent: "$ " });
    document.getElementById("term").append(line);
    for (const ch of command) {
      line.textContent += ch;
      await new Promise((r) => setTimeout(r, 12));
    }
  }, take.command);
  await page.waitForTimeout(600);
  await page.evaluate(async (lines) => {
    const term = document.getElementById("term");
    term.append("\n");
    for (const text of lines) {
      term.append(text + "\n");
      window.scrollTo(0, document.body.scrollHeight);
      await new Promise((r) => setTimeout(r, 90));
    }
  }, take.output.split("\n"));
  await page.waitForTimeout(5000);
}
await context.close();
const webm = await page.video().path();
await browser.close();
execFileSync("ffmpeg", ["-y", "-i", webm, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
  join(media, "phase5_demo.mp4")], { stdio: "ignore" });
console.log(`docs/media/phase5_demo.mp4 (${readFileSync(join(media, "phase5_demo.mp4")).length} bytes)`);
