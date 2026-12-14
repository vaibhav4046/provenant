# Provenant launch film — spec

1920×1080, 30 fps, 52 s (narration 49.3 s + 2.7 s end-card hold). Cuts: 9:16 1080×1920 (same beats, reframed), 15 s teaser (beats 1, 5, 7, 9).
Voice: ElevenLabs "Eric" (`cjVigY5qzO86Huf0OWal`), `video/audio/narration.mp3`, timings in `narration_alignment.json`.
Mix: narration −14 LUFS integrated, bed −30 LUFS under voice, SFX peaks −6 dBTP. Never played aloud while building.

Palette (product's own): ground #05070B, glass rgba(255,255,255,.06) + 1px rgba(255,255,255,.14), text #F5F5F7,
gray #94A3B8, single accent #3B82F6, red #EF4444 only for hard-locks/superseded. Type: Geist 700–900 (−0.04em), JetBrains Mono for numbers/hashes.
Banned: typing-in-a-prompt opener, three feature cards, title over dimmed screenshot, invented dashboard, corner logo, 3D-tilted UI, purple, neon glow.

Every product shot is a real capture of the running app (Playwright, `video/capture/`), real HydraDB answers, real numbers from `results/metrics.json`.

| # | Time (s) | Line | Picture | Motion / SFX |
|---|---|---|---|---|
| 1 | 0.0–3.6 | "Your AI sounds sure. It isn't always right." | A confident AI answer card (generic chat bubble, no brand) with one sentence; a stale date stamp under it flickers. | Bubble scales 0.96→1; at 2.0 s the claim's date glitches red. `sfx_glitch` @2.0 |
| 2 | 3.6–12.4 | merger / lawsuit / new CEO … changed last month | Three real MultiHop-RAG questions type as words (kinetic type, not a prompt box); the CEO one shows an old fact crossed by a newer dated fact. | Word-by-word reveal synced to alignment; strike-through on "changed". `sfx_whoosh` @9.6 |
| 3 | 12.4–16.4 | "Provenant fixes that. With zero API keys." | Wordmark PROVENANT, then a `0` in mono with "API keys" beside it. | Mask wipe L→R; `0` counts down from a key glyph. `sfx_chime` @14.4 |
| 4 | 16.4–24.6 | Connect … Claude. Codex. ChatGPT. Copilot. Antigravity. Local model. | Real landing page connect dock (capture). Each host tab lights in sync with its name; copy button checkmark at "local model". | Camera: page → dock punch-in 1.8×. `sfx_click` on each name |
| 5 | 24.6–35.4 | walks a real graph … path … superseded … says so, zero tokens | Real Workbench: query → HydraDB graph path draws, superseded edge turns red dashed, then a second query abstains: "0 tokens · abstained". | Graph edges draw in order; punch-in on red edge @29; cut to abstain card @31.3. `sfx_whoosh` @24.6, `sfx_lock` @31.3 |
| 6 | 35.4–43.4 | citations … stop for a human … audit chain | Real commit verdict (citations ok), HUMAN_APPROVAL ticket in Decision Inbox, audit badge "chain verified · N records" with a hash in mono. | Ticket card morphs from verdict; hash types in. `sfx_lock` @38.2, `sfx_chime` @41 |
| 7 | 43.4–46.3 | fuel / engine | Split: host logos row (fuel) flows into the Provenant engine line with the real benchmark proof pill. | Particles-free: a single line fills L→R. |
| 8 | 46.3–49.3 | "Provenant. Graph truth for any AI." | Mark + wordmark centred, 22% width. | Fill rises through the mark, wordmark wipes. |
| 9 | 49.3–52.0 | — | CTA: `claude mcp add provenant -- provenant-mcp` in a real copy button, held. | `sfx_click` @49.6 |
