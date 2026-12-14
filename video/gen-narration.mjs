// Generates the v2 narration with ElevenLabs (with timestamps), one request per beat so each beat
// starts at its script time (BRIEF_AND_SCRIPT.md). Writes audio/narration_v2.mp3 + narration_v2_alignment.json.
// The key is read from ../.env and never printed. Run: node gen-narration.mjs  (re-uses cached beats; FORCE=1 redoes)
import { readFileSync, writeFileSync, existsSync, mkdirSync } from "node:fs";
import { execFileSync } from "node:child_process";

const env = readFileSync(new URL("../.env", import.meta.url), "utf8");
const KEY = (env.match(/^ELEVENLABS_API_KEY=(.*)$/m)?.[1] || "").trim().replace(/^["']|["']$/g, "");
if (!KEY) throw new Error("ELEVENLABS_API_KEY missing in .env");

const VOICE = "cjVigY5qzO86Huf0OWal"; // Eric
// [script start time s, text] — Voice column of BRIEF_AND_SCRIPT.md; benchmark line has no digits on purpose.
const BEATS = [
  [0.15, "The CEO changed three times in five days. Does your AI know?"],
  [3.6, "A merger. A lawsuit. A new CEO. The facts change. Your AI does not see the change."],
  [10.0, "Provenant fixes this. You do not need a new AI key."],
  [15.0, "Connect the AI you use now. Claude. Codex. Copilot. A local model."],
  [22.0, "Provenant walks a real graph. It shows the path. It marks the old fact. When the graph has no answer, it says so. Zero tokens."],
  [32.0, "It checks each citation. It stops risky answers for a person. Each step goes into an audit chain."],
  [40.0, "Same model. Same questions. The numbers are in the report."],
  [46.0, "Provenant. Graph truth for any AI."],
];
const dir = new URL("./audio/v2/", import.meta.url);
mkdirSync(dir, { recursive: true });

async function tts(i) {
  const mp3 = new URL(`b${i}.mp3`, dir), js = new URL(`b${i}.json`, dir);
  if (existsSync(mp3) && existsSync(js) && !process.env.FORCE) return JSON.parse(readFileSync(js, "utf8"));
  const body = {
    text: BEATS[i][1],
    model_id: "eleven_multilingual_v2",
    previous_text: BEATS.slice(0, i).map((b) => b[1]).join(" ") || undefined,
    next_text: BEATS.slice(i + 1).map((b) => b[1]).join(" ") || undefined,
    voice_settings: { stability: 0.5, similarity_boost: 0.8, style: 0.15, use_speaker_boost: true },
  };
  const r = await fetch(`https://api.elevenlabs.io/v1/text-to-speech/${VOICE}/with-timestamps?output_format=mp3_44100_128`, {
    method: "POST",
    headers: { "xi-api-key": KEY, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`beat ${i}: HTTP ${r.status} ${(await r.text()).slice(0, 300)}`);
  const d = await r.json();
  writeFileSync(mp3, Buffer.from(d.audio_base64, "base64"));
  writeFileSync(js, JSON.stringify(d.alignment));
  return d.alignment;
}

const al = [];
for (let i = 0; i < BEATS.length; i++) al.push(await tts(i));

// Place beats: each at its script time, but never before the previous beat ends + 0.25 s.
const out = { characters: [], character_start_times_seconds: [], character_end_times_seconds: [] };
const starts = [];
let prevEnd = 0;
al.forEach((a, i) => {
  const lead = a.character_start_times_seconds.find((_, k) => !/\s/.test(a.characters[k])) || 0;
  const t = Math.max(BEATS[i][0] - lead, prevEnd + 0.25);
  starts.push(+t.toFixed(3));
  if (i) {
    out.characters.push(" ");
    out.character_start_times_seconds.push(prevEnd);
    out.character_end_times_seconds.push(t);
  }
  a.characters.forEach((c, k) => {
    out.characters.push(c);
    out.character_start_times_seconds.push(+(t + a.character_start_times_seconds[k]).toFixed(3));
    out.character_end_times_seconds.push(+(t + a.character_end_times_seconds[k]).toFixed(3));
  });
  prevEnd = t + a.character_end_times_seconds.at(-1);
});
writeFileSync(new URL("./audio/narration_v2_alignment.json", import.meta.url), JSON.stringify(out));

// Mix: delay each beat to its start, sum, one file.
const args = ["-y"];
al.forEach((_, i) => args.push("-i", new URL(`b${i}.mp3`, dir).pathname.replace(/^\/([A-Z]:)/, "$1")));
const f = al.map((_, i) => `[${i}:a]adelay=${Math.round(starts[i] * 1000)}:all=1[a${i}]`).join(";");
args.push("-filter_complex", `${f};${al.map((_, i) => `[a${i}]`).join("")}amix=inputs=${al.length}:normalize=0[m]`, "-map", "[m]", "-ar", "44100", "-b:a", "192k");
args.push(new URL("./audio/narration_v2.mp3", import.meta.url).pathname.replace(/^\/([A-Z]:)/, "$1"));
execFileSync("ffmpeg", args, { stdio: ["ignore", "ignore", "inherit"] });
console.log(JSON.stringify({ starts, ends: al.map((a, i) => +(starts[i] + a.character_end_times_seconds.at(-1)).toFixed(2)) }));
