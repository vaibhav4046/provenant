# Launch film v3: script (Phase 1)

Plain lines in the style of ASD-STE100: short sentences, one idea each, no AI jargon, few numbers. 16:9, about 57 s (voice ends at 53.7 s, then the end card holds). The 9:16 cut uses the same beats, reframed.
The voice is `audio/narration_v3.mp3` (ElevenLabs "Eric", eleven_multilingual_v2, word timestamps in `audio/narration_v3_alignment.json`, generator `gen-narration-v3.mjs`).
Look: `REFERENCE_NOTES.md`. Logos: `logos/` (sources in `logos/SOURCES.md`). Sound: `audio/sfx3_*` (check in `audio/SFX3_CHECK.md`).

## The three real stories (from docs/USE_CASES.md, results/brutal/*, artifacts/sweeps/*)

1. **Sanctions alias on a wire payee (prompt M02, use case 2).** "New payee on a wire: 'Farah Exchange', 6039 Yonge St, North York, Ontario. Any sanctions hit?"
   - Plain Sonnet, no tools (`results/brutal/before_sonnet.json`, M02): "Insufficient information. I cannot run a sanctions screening ... hold the wire until done."
   - With Provenant (docs/USE_CASES.md, `after_haiku_1.json`): "Yes. Strong alias match: 2397639 Ontario Ltd is listed under the alias 'Farah Exchange' on the US OFAC SDN List and US CSL (programme US-IRAN) ... Escalate and do not release; a human must decide." It screens 74,541 sanctions entities.
2. **Daily vendor watchlist (use case 3).** A sweep of 20 names found 3 new HIGH findings, all CrowdStrike: POL-002 (TKT-403FE3906C), POL-004 (TKT-25DE63F89A) and POL-008 (TKT-A272482FEE). They wait for a person. The next run reported 0 new (`artifacts/sweeps/20261214T085750Z.md`, `20261214T090405Z.md`).
3. **No answer in the records (prompt C12, use case 1).** The prompt asks for breaches "in the last 90 days". Plain Sonnet answered from memory (23andMe, Okta: `before_sonnet.json`, C12). With Provenant the answer was "Insufficient information." The data is 609 articles from 2023, so this is correct (`after_haiku_2.json`). Backup take: the Acme Quantum question abstains with "No AI model was called."

The `after_haiku_*.json` files are being re-made by the benchmark right now. On screen, every Provenant result comes from a fresh live recording (Phase 2), not from these files.

## Beats

| # | Time (s) | Voice (exact) | On screen (exact text) | Live clip needed (Phase 2) |
|---|---|---|---|---|
| 1 | 0.0-4.6 | "A new payee asks for a wire. Is the name on a sanctions list?" | Line: "New wire payee: **Farah Exchange**". Small: "North York, Ontario" | C1: the name typed into the live screen box (app :5173, new UI), first frame already showing the box (thumbnail) |
| 2 | 4.6-9.9 | "A plain AI cannot check. It guesses, or it stops without a reason." | Quote card: "Insufficient information. I cannot run a sanctions screening." Source line: "Plain model, no tools · prompt M02" | C2: a live plain-model answer in a terminal or chat window with no tools. Fallback: the stored M02 text as a quote card, labelled as stored output |
| 3 | 9.9-20.6 | "Provenant checks seventy-four thousand sanctions records. It finds the name as an alias on a US sanctions list. It does not clear it. A person decides." | Number: "74,541 sanctions records". Then the live result: "Strong alias match · 2397639 Ontario Ltd · alias Farah Exchange · US OFAC SDN · US CSL". Then "HALT · a person decides" (red chip, from the UI) | C1 (result), C3: the HALT ticket arriving in the Decision Inbox (new gradient risk chip) |
| 4 | 20.6-27.6 | "Every morning, it checks your vendors again. Only new risk opens a ticket." | Label: "Daily watchlist · 20 names". Live: "CrowdStrike · 3 new HIGH findings". Next run: "0 new" | C4: the Activity tab or a terminal `provenant` sweep run, showing the CrowdStrike tickets |
| 5 | 27.6-34.2 | "When the records have no answer, it says so. It does not make one up." | Live answer: "Insufficient information." Label: "No record in the data · nothing invented" | C5: Workbench C12 question answered "Insufficient information" (backup: Acme Quantum abstain) |
| 6 | 34.2-40.2 | "Every check and every decision goes into a log that shows any change." | Live: the audit chain verifying (head hash, entry count). Label: "Audit log · hash-linked" | C6: Activity tab or audit verify view |
| 7 | 40.2-47.8 | "Same sixty questions. A small model with Provenant, and larger models alone. The numbers are in the report." | Proof card from variable `benchProof` (Haiku + Provenant against plain Sonnet, Opus and Fable, 60 analyst questions, from `results/brutal/scorecard.json` and `results/models/*.json`). Until then: "[pending benchmark]" | C8: none (graphic), numbers in Phase 2 only |
| 8 | 47.8-57.0 | "It works in the AI tools you use now. Provenant. Check the evidence, then decide." | Real host logos row (Claude, Codex/OpenAI, Copilot, Gemini, Cursor, Ollama, Kiro, Antigravity, Hermes). Mark + "Provenant". Line: "Check the evidence, then decide." End card: `claude mcp add provenant -- provenant-mcp` | C7: the live connect dock (optional), logos from `logos/` |

Not in the film: the earlier OpenAI CEO hook, "Graph truth for any AI", Apple, SlopGate, Ditch.

## Sound map (one soft click per visible action, no doubles, no whooshes)

- `sfx3_click.wav`: one 25 ms burst, then silence (no tail). One click on each visible click in a live clip: the screen box submit (beat 1, about 3.4 s), Ask in beat 5, a ticket open in beat 3. Placement = the clip's click frame minus 0 ms (the file's peak is at about 2 ms). Never two clicks closer than 250 ms.
- `sfx3_hit.wav`: a low, quiet hit (55 Hz falling to about 60 Hz, 0.46 s decay). Used only 3 times: when "74,541" lands (about 11.5 s), on the HALT chip (about 17.6 s), and on the proof numbers (about 41.2 s).
- `sfx3_bed.wav`: a quiet two-note pad (110 and 165 Hz, low-passed at 900 Hz, slow 0.05 Hz swell), 40 s, mixed at about -30 LUFS under the voice and faded out under the end card.
- No whoosh, no glitch, no riser. Final mix: -14 LUFS integrated, true peak ≤ -1 dBTP (measured with ffmpeg; never played).
- After the mix, run one transient check per event: `silencedetect=noise=-40dB:d=0.02` on a click-only stem must show one burst per placed click.

## Phase 2 list (after the coordinator's go-ahead)

- Live clips C1 to C8 from the new UI at 1280x720 and 1.5x scale (recorder `capture/record.mjs`).
- 8 landing loops, `web/public/clips/clip-<id>.mp4` for ids vendor-risk, kyc-aml-screen, daily-watchlist, stale-fact, mna-red-flags, alert-triage, audit-evidence and cheaper-model (`docs/USE_CASES_CARDS.json`). 4 to 8 s each, H.264, 1280x720, muted, under 1.5 MB.
- Benchmark numbers into `benchProof`, from real files only.
