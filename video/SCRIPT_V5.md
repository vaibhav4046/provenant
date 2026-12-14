# Launch reel v5: script

Written in ASD-STE100 Simplified Technical English. About 38 s. Style reference: `D:\movies\launch-video-reference-2 (1).mp4` (look at its frames only): very large numbers that arrive with motion blur, bright flat colour fields, simple playful shapes, fast cuts, the product screens in the middle, the logo and one line at the end.

This reel does not replace film v4 (the 73 s explanation). It is the short launch cut.

## Rules

- Use the style of the reference, not its content. Do not copy its product name, words, mascots, logo or screens. Do not name Apple, SlopGate or Ditch.
- Each number on screen comes from a result file. Do not round a number into a better one.
- Provenant colours on bright fields: blue `#3B82F6`, deep navy `#070A10`, off-white `#F5F5F0`, amber `#F59E0B` for "stop". Large heavy type. One idea on screen at a time.
- Do not show a fake phone or a fake laptop around the film.

## Numbers and their sources

| On screen | Source |
|---|---|
| 60 analyst questions | `results/brutal/scorecard.json` |
| Plain models stopped for a person 1 of 10 times (Sonnet 1, Opus 1, Fable 2) | `results/brutal/scorecard.json`, `results/models/*.json` |
| 0 of 60 citations checked by a machine (plain models) | same |
| 74,541 sanctions records | `artifacts/sanctions_load_report.json` |
| "Farah Exchange": exact alias hit, score 1.0, US OFAC SDN List | `video/capture/live_cli/task_payee.public.jsonl` |
| Claude Haiku + Provenant stopped 8 of 10 times | `results/brutal/scorecard.json` |
| 60 of 60 citations checked by a machine | same |
| +7.0 points against vector RAG (95% CI +2.6 to +11.4) | `results/metrics.json` |

## Beats

| # | Time (s) | Voice (exact) | On screen |
|---|---|---|---|
| 1 | 0-5 | "Your AI gave you an answer. Can you prove it?" | Field: off-white. "Your AI gave you an answer." Then a full blue field with very large "Can you prove it?" |
| 2 | 5-14 | "We asked plain AI models sixty analyst questions. When an answer needed a person, they stopped one time in ten. A machine could check none of their citations." | Very large "60" with the small line "analyst questions". Then very large "1 of 10" (small line: "times a plain model stopped for a person · Sonnet 1 · Opus 1 · Fable 2"). Then very large "0 of 60" (small line: "citations a machine could check"). |
| 3 | 14-24 | "Provenant checks first. Seventy-four thousand sanctions records. A name match. Stop. A person decides." | The mark and "Provenant". A count-up to "74,541" (small line: "sanctions records"). A card: "Farah Exchange → exact alias hit · US OFAC SDN List". Then a full amber field: "STOP." Then: "A person decides." Use 2 to 3 s of the real three-pane run (film4 beat L) or the real terminal HALT capture here, with the label "Real run". |
| 4 | 24-32 | "With Provenant, a small model stopped eight times in ten. A machine checked sixty of sixty citations." | Very large "8 of 10" next to a small grey "1 of 10". Then very large "60 of 60" next to a small grey "0 of 60". Small line under them: "+7.0 points against vector RAG (95% CI +2.6 to +11.4)". |
| 5 | 32-38 | "Provenant. Check the evidence, then decide." | Full blue field, the mark, "Provenant", the line "Check the evidence, then decide." Then the one line: `claude mcp add provenant -- provenant-mcp`. |

## Sound

- The voice from the same generator and voice as v3 and v4 (one generation for this script).
- One soft click on each large number that arrives. The low hit only on "STOP." A quiet bed under the voice, faded out on the end card.
- Final mix: -14 LUFS, true peak at or below -1 dBTP. Do not play audio. Measure it.
