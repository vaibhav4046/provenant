// v6 narration (SCRIPT_V6.md): ONE ElevenLabs request (Eric, same model/settings as v3 to v5) with the full text, then the
// beats are cut at their boundaries and laid out in sequence on the film clock. Beat k starts at max(minStart, end of beat k-1 + gap).
// Writes audio/narration_v6.mp3, audio/narration_v6_alignment.json and audio/v6/timeline.json (start and end of each beat).
// The key is read from ../.env and never printed. Re-uses audio/v6/full.* if present (FORCE=1 redoes).
import { readFileSync, writeFileSync, existsSync, mkdirSync } from "node:fs";
import { execFileSync } from "node:child_process";
const VOICE = "cjVigY5qzO86Huf0OWal"; // Eric
const GAP = 0.45;
const BEATS = [
  ["hook", 0.2, "Hey everyone. Your AI just gave you an answer. A reviewer asks one question: where does this come from? Can you prove it?"],
  ["problem", 12.5, "This is a real problem. A court fined two lawyers five thousand dollars for fake cases that ChatGPT made up. Stanford tested three legal AI tools. They gave wrong answers up to a third of the time. And in risk work, only forty-eight percent of compliance leaders could show a full audit trail if a regulator asked. Analysts check results by hand. They lose hours. And a plain AI cannot say where an answer comes from."],
  ["solution", 0, "So we built Provenant. It gives your AI checked evidence, and it stops risky answers for a person."],
  ["landing", 0, "Here is the site. One line connects it to the AI tools you use now."],
  ["architecture", 57.5, "Here is how it works. Documents go into SelfGraph. SelfGraph builds a graph in HydraDB. Provenant walks the graph and numbers the evidence. Your AI writes the answer. Provenant checks each citation, applies the rules, and holds a risky answer for a person."],
  ["benchmark", 75, "We tested it against vector search. Same text, same model. Provenant is seven points ahead. It finds the right evidence more often. Against a reranked search it is level, and we say so."],
  ["live", 89.5, "Now a real session. One line connects Provenant to Claude Code. Then a hard task: five checks at once. On the left, Claude Opus alone, with no tools. On the right, Claude Haiku with Provenant. Provenant screens three names, reads the records, and checks its own draft. Three names match sanctions lists. Stop. Two answers are not in the records, so it opens a ticket for each. In the dashboard, the analyst reviews the evidence and the rules, and decides."],
  ["compare", 121.5, "Opus was honest. It said: from memory only. But it found none of the three sanctions matches. It named no source that a machine can check. And its only stop was a sentence of advice. Provenant named the lists, opened two tickets, and halted the matches."],
  ["close", 141.5, "Provenant. Check the evidence, then decide. It is open source. Connect it in one line."],
];
const p = (u) => new URL(u, import.meta.url).pathname.replace(/^\/([A-Z]:)/, "$1");
mkdirSync(p("./audio/v6/"), { recursive: true });
const TEXT = BEATS.map((b) => b[2]).join(" ");
const mp3 = p("./audio/v6/full.mp3"), js = p("./audio/v6/full.json");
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
let c = 0; const seg = [];
for (const [name, t0, txt] of BEATS) { seg.push({ name, t0, c0: c, c1: c + txt.length }); c += txt.length + 1; }
seg.forEach((s, k) => {
  s.a = k ? (a.character_end_times_seconds[s.c0 - 2] + a.character_start_times_seconds[s.c0]) / 2 : 0;
  s.b = k < seg.length - 1 ? (a.character_end_times_seconds[s.c1 - 1] + a.character_start_times_seconds[s.c1 + 1]) / 2 : a.character_end_times_seconds.at(-1) + 0.3;
  s.lead = a.character_start_times_seconds[s.c0] - s.a;
});
const out = { characters: [], character_start_times_seconds: [], character_end_times_seconds: [] };
let prevEnd = 0; const timeline = [];
seg.forEach((s, k) => {
  s.at = Math.max(s.t0 - s.lead, prevEnd + (k ? GAP : 0));
  const off = s.at - s.a;
  for (let i = s.c0; i < s.c1; i++) {
    out.characters.push(a.characters[i]);
    out.character_start_times_seconds.push(+(a.character_start_times_seconds[i] + off).toFixed(3));
    out.character_end_times_seconds.push(+(a.character_end_times_seconds[i] + off).toFixed(3));
  }
  if (k < seg.length - 1) { out.characters.push(" "); out.character_start_times_seconds.push(+(s.b + off).toFixed(3)); out.character_end_times_seconds.push(+(s.b + off).toFixed(3)); }
  prevEnd = s.at + (s.b - s.a);
  timeline.push({ beat: s.name, voice_start: +(s.at + s.lead).toFixed(2), voice_end: +prevEnd.toFixed(2) });
});
writeFileSync(p("./audio/narration_v6_alignment.json"), JSON.stringify(out));
writeFileSync(p("./audio/v6/timeline.json"), JSON.stringify(timeline, null, 1));
const f = seg.map((s, k) => `[0:a]atrim=${s.a.toFixed(3)}:${s.b.toFixed(3)},asetpts=PTS-STARTPTS,afade=t=in:d=0.02,afade=t=out:st=${(s.b - s.a - 0.03).toFixed(3)}:d=0.03,adelay=${Math.round(s.at * 1000)}|${Math.round(s.at * 1000)}[a${k}]`).join(";");
execFileSync("ffmpeg", ["-y", "-i", mp3, "-filter_complex", `${f};${seg.map((_, k) => `[a${k}]`).join("")}amix=inputs=${seg.length}:normalize=0[m]`, "-map", "[m]", "-ar", "44100", "-b:a", "192k", p("./audio/narration_v6.mp3")], { stdio: "ignore" });
console.log(JSON.stringify(timeline));
