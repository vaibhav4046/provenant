// v5 launch reel narration (SCRIPT_V5.md): ONE ElevenLabs request (Eric, same model/settings as v3/v4) with the full text,
// then cut at the beat boundaries and placed at the script times. Writes audio/narration_v5.mp3 + narration_v5_alignment.json.
// The key is read from ../.env and never printed. Re-uses audio/v5/full.* if present (FORCE=1 redoes).
import { readFileSync, writeFileSync, existsSync, mkdirSync } from "node:fs";
import { execFileSync } from "node:child_process";
const VOICE = "cjVigY5qzO86Huf0OWal"; // Eric
const BEATS = [
  [0.2, "Your AI gave you an answer. Can you prove it?"],
  [5.0, "We asked plain AI models sixty analyst questions. When an answer needed a person, they stopped one time in ten. A machine could check none of their citations."],
  [14.0, "Provenant checks first. Seventy-four thousand sanctions records. A name match. Stop. A person decides."],
  [24.0, "With Provenant, a small model stopped eight times in ten. A machine checked sixty of sixty citations."],
  [32.0, "Provenant. Check the evidence, then decide."],
];
const p = (u) => new URL(u, import.meta.url).pathname.replace(/^\/([A-Z]:)/, "$1");
mkdirSync(p("./audio/v5/"), { recursive: true });
const TEXT = BEATS.map((b) => b[1]).join(" ");
const mp3 = p("./audio/v5/full.mp3"), js = p("./audio/v5/full.json");
if (!existsSync(mp3) || !existsSync(js) || process.env.FORCE) {
  const env = readFileSync(p("../.env"), "utf8");
  const KEY = (env.match(/^ELEVENLABS_API_KEY=(.*)$/m)?.[1] || "").trim().replace(/^["']|["']$/g, "");
  if (!KEY) throw new Error("ELEVENLABS_API_KEY missing in .env");
  const r = await fetch(`https://api.elevenlabs.io/v1/text-to-speech/${VOICE}/with-timestamps?output_format=mp3_44100_128`, {
    method: "POST", headers: { "xi-api-key": KEY, "Content-Type": "application/json" },
    body: JSON.stringify({ text: TEXT, model_id: "eleven_multilingual_v2", voice_settings: { stability: 0.5, similarity_boost: 0.8, style: 0.15, use_speaker_boost: true } }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status} ${(await r.text()).slice(0, 300)}`);
  const d = await r.json();
  writeFileSync(mp3, Buffer.from(d.audio_base64, "base64"));
  writeFileSync(js, JSON.stringify(d.alignment));
}
const a = JSON.parse(readFileSync(js, "utf8"));
if (a.characters.join("") !== TEXT) throw new Error("alignment text differs from script");
// Beat k spans characters [c0, c1). Cut in the gap between the last char of beat k-1 and the first of beat k.
let c = 0; const seg = [];
for (const [t0, txt] of BEATS) { seg.push({ t0, c0: c, c1: c + txt.length }); c += txt.length + 1; }
seg.forEach((s, k) => {
  s.a = k ? (a.character_end_times_seconds[s.c0 - 2] + a.character_start_times_seconds[s.c0]) / 2 : 0;
  s.b = k < seg.length - 1 ? (a.character_end_times_seconds[s.c1 - 1] + a.character_start_times_seconds[s.c1 + 1]) / 2 : a.character_end_times_seconds.at(-1) + 0.3;
  s.lead = a.character_start_times_seconds[s.c0] - s.a;
});
const out = { characters: [], character_start_times_seconds: [], character_end_times_seconds: [] };
let prevEnd = 0;
seg.forEach((s, k) => {
  s.at = Math.max(s.t0 - s.lead, prevEnd + 0.15);             // segment start on the film clock
  const off = s.at - s.a;
  for (let i = s.c0; i < s.c1; i++) {
    out.characters.push(a.characters[i]);
    out.character_start_times_seconds.push(+(a.character_start_times_seconds[i] + off).toFixed(3));
    out.character_end_times_seconds.push(+(a.character_end_times_seconds[i] + off).toFixed(3));
  }
  if (k < seg.length - 1) { out.characters.push(" "); out.character_start_times_seconds.push(+(s.b + off).toFixed(3)); out.character_end_times_seconds.push(+(s.b + off).toFixed(3)); }
  prevEnd = s.at + (s.b - s.a);
});
writeFileSync(p("./audio/narration_v5_alignment.json"), JSON.stringify(out));
const f = seg.map((s, k) => `[0:a]atrim=${s.a.toFixed(3)}:${s.b.toFixed(3)},asetpts=PTS-STARTPTS,afade=t=in:d=0.02,afade=t=out:st=${(s.b - s.a - 0.03).toFixed(3)}:d=0.03,adelay=${Math.round(s.at * 1000)}:all=1[a${k}]`).join(";");
execFileSync("ffmpeg", ["-y", "-i", mp3, "-filter_complex", `${f};${seg.map((_, k) => `[a${k}]`).join("")}amix=inputs=${seg.length}:normalize=0[m]`, "-map", "[m]", "-ar", "44100", "-b:a", "192k", p("./audio/narration_v5.mp3")], { stdio: ["ignore", "ignore", "inherit"] });
console.log(JSON.stringify(seg.map((s) => ({ at: +s.at.toFixed(2), end: +(s.at + s.b - s.a).toFixed(2) }))));
