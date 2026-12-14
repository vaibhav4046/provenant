// v4 narration (SCRIPT_V4.md) = the 8 cached v3 beats (audio/v3/b*.mp3, same words) + ONE new ElevenLabs beat L.
// Same voice (Eric), model and settings as gen-narration-v3.mjs. Writes audio/narration_v4.mp3 + narration_v4_alignment.json.
// The key is read from ../.env and never printed. Re-uses audio/v4/bL.* if present (FORCE=1 redoes beat L only).
import { readFileSync, writeFileSync, existsSync, mkdirSync } from "node:fs";
import { execFileSync } from "node:child_process";

const VOICE = "cjVigY5qzO86Huf0OWal"; // Eric
const V3 = [
  "A new payee asks for a wire. Is the name on a sanctions list?",
  "A plain AI cannot check. It guesses, or it stops without a reason.",
  "Provenant checks seventy-four thousand sanctions records. It finds the name as an alias on a US sanctions list. It does not clear it. A person decides.",
  "Every morning, it checks your vendors again. Only new risk opens a ticket.",
  "When the records have no answer, it says so. It does not make one up.",
  "Every check and every decision goes into a log that shows any change.",
  "Same sixty questions. A small model with Provenant, and larger models alone. The numbers are in the report.",
  "It works in the AI tools you use now. Provenant. Check the evidence, then decide.",
];
const V3T = [0.2, 4.8, 10.0, 21.0, 28.0, 34.5, 40.5, 48.0];
const L = "Here is a real session in Claude Code. Provenant is connected with one line. Three analyst questions start at the same time. The payee check ends first: stop the wire. The other two end with a ticket. A person must sign each one.";
const p = (u) => new URL(u, import.meta.url).pathname.replace(/^\/([A-Z]:)/, "$1");
mkdirSync(p("./audio/v4/"), { recursive: true });

async function beatL() {
  const mp3 = p("./audio/v4/bL.mp3"), js = p("./audio/v4/bL.json");
  if (existsSync(mp3) && existsSync(js) && !process.env.FORCE) return JSON.parse(readFileSync(js, "utf8"));
  const env = readFileSync(p("../.env"), "utf8");
  const KEY = (env.match(/^ELEVENLABS_API_KEY=(.*)$/m)?.[1] || "").trim().replace(/^["']|["']$/g, "");
  if (!KEY) throw new Error("ELEVENLABS_API_KEY missing in .env");
  const body = {
    text: L, model_id: "eleven_multilingual_v2",
    previous_text: V3.slice(0, 3).join(" "), next_text: V3.slice(3).join(" "),
    voice_settings: { stability: 0.5, similarity_boost: 0.8, style: 0.15, use_speaker_boost: true },
  };
  const r = await fetch(`https://api.elevenlabs.io/v1/text-to-speech/${VOICE}/with-timestamps?output_format=mp3_44100_128`, {
    method: "POST", headers: { "xi-api-key": KEY, "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`beat L: HTTP ${r.status} ${(await r.text()).slice(0, 300)}`);
  const d = await r.json();
  writeFileSync(mp3, Buffer.from(d.audio_base64, "base64"));
  writeFileSync(js, JSON.stringify(d.alignment));
  return d.alignment;
}

const aL = await beatL();
const a3 = V3.map((_, i) => JSON.parse(readFileSync(p(`./audio/v3/b${i}.json`), "utf8")));
// Order: v3 beats 1-3, L, v3 beats 4-8. L starts at 21.0; later beats move by D = L length + 0.6 s (visual tail).
const D = +(aL.character_end_times_seconds.at(-1) + 0.6).toFixed(1);
const files = [0, 1, 2].map((i) => p(`./audio/v3/b${i}.mp3`)).concat([p("./audio/v4/bL.mp3")], [3, 4, 5, 6, 7].map((i) => p(`./audio/v3/b${i}.mp3`)));
const al = [a3[0], a3[1], a3[2], aL, a3[3], a3[4], a3[5], a3[6], a3[7]];
const T = [V3T[0], V3T[1], V3T[2], 21.0, ...V3T.slice(3).map((t) => t + D)];
const out = { characters: [], character_start_times_seconds: [], character_end_times_seconds: [] };
const starts = [];
let prevEnd = 0;
al.forEach((a, i) => {
  const lead = a.character_start_times_seconds.find((_, k) => !/\s/.test(a.characters[k])) || 0;
  const t = Math.max(T[i] - lead, prevEnd + 0.25);
  starts.push(+t.toFixed(3));
  if (i) { out.characters.push(" "); out.character_start_times_seconds.push(prevEnd); out.character_end_times_seconds.push(t); }
  a.characters.forEach((c, k) => {
    out.characters.push(c);
    out.character_start_times_seconds.push(+(t + a.character_start_times_seconds[k]).toFixed(3));
    out.character_end_times_seconds.push(+(t + a.character_end_times_seconds[k]).toFixed(3));
  });
  prevEnd = t + a.character_end_times_seconds.at(-1);
});
writeFileSync(p("./audio/narration_v4_alignment.json"), JSON.stringify(out));
const args = ["-y"];
files.forEach((f) => args.push("-i", f));
const f = al.map((_, i) => `[${i}:a]adelay=${Math.round(starts[i] * 1000)}:all=1[a${i}]`).join(";");
args.push("-filter_complex", `${f};${al.map((_, i) => `[a${i}]`).join("")}amix=inputs=${al.length}:normalize=0[m]`, "-map", "[m]", "-ar", "44100", "-b:a", "192k", p("./audio/narration_v4.mp3"));
execFileSync("ffmpeg", args, { stdio: ["ignore", "ignore", "inherit"] });
console.log(JSON.stringify({ D, starts, ends: al.map((a, i) => +(starts[i] + a.character_end_times_seconds.at(-1)).toFixed(2)) }));
