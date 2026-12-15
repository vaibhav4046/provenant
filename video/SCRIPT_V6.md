# Film v6: the full story, 2 min 30 s

Written in ASD-STE100 Simplified Technical English. One idea in each sentence. No AI jargon. The voice is one ElevenLabs generation (voice "Eric", as in v3 to v5), calm and plain, like a person who explains a problem to a colleague.

Style reference: `D:\movies\launch-video-reference-2.mp4` and `launch-video-reference-2 (1).mp4` (look at frames only). Very large numbers with motion blur, flat bright colour fields, one idea on screen, playful simple shapes, fast confident cuts (one change every 1.5 to 2.5 s), then the real product in the middle. Colours are the website colours: blue `#3B82F6`, deep navy `#070A10`, off-white `#F5F5F0`, amber `#F59E0B` for stop. Do not copy the reference product, words, mascots or screens. Do not name Apple, SlopGate or Ditch. Do not play audio during any test.

Every number and quote comes from a source file. The build must stop if a number is not found in its source. Real logos only (`video/logos/`, `video/logos/SOURCES.md`).

## Sources

| Fact on screen | Source |
|---|---|
| Two lawyers fined US$5,000 for fake cases from ChatGPT | `web/public/evidence.json`, section ai_failures (Mata v. Avianca, No. 22-cv-1461) |
| Three leading legal AI tools gave wrong answers 17% to 33% of the time | same section (Stanford RegLab / HAI) |
| Only 48% of compliance leaders could produce a full audit trail very easily | section ai_oversight (LSEG Risk Intelligence) |
| 69% of firms verify results by hand, often or always | `evidence.json` personas (LSEG 2026) |
| US$206 billion a year on financial crime compliance | section cost (LexisNexis Risk Solutions) |
| 74,541 sanctions records | `artifacts/sanctions_load_report.json` |
| 57.6% against 50.6% (+7.0 points, 95% CI +2.6 to +11.4); right evidence found 78.7% against 58.6% | `results/metrics.json` |
| Same 60 questions: stopped for a person 8 or 9 times in 10, against 1 or 2; citations checked by a machine 60 of 60, against 0 | `results/brutal/scorecard.json` |
| The live run and the plain-model run | `video/capture/v6/` (written by the live-capture agent) |

## Beats

| # | Time | Voice (exact words) | On screen |
|---|---|---|---|
| 1 Hook | 0:00-0:14 | "Hey everyone. Your AI just gave you an answer. A reviewer asks one question: where does this come from? Can you prove it?" | Presenter-free. Off-white field: "Your AI gave you an answer." Cut to a full blue field, huge: "Where does it come from?" Then "Can you prove it?" with motion blur. |
| 2 Problem | 0:14-0:44 | "This is a real problem. A court fined two lawyers five thousand dollars for fake cases that ChatGPT made up. Stanford tested three legal AI tools. They gave wrong answers up to a third of the time. And in risk work, only forty-eight percent of compliance leaders could show a full audit trail if a regulator asked. Analysts check results by hand. They lose hours. And a plain AI cannot say where an answer comes from." | Four big-number cards, one at a time, each with its real source line and logo or badge: "US$5,000" (Mata v. Avianca), "17% to 33%" (Stanford RegLab), "48%" (LSEG), "69% check by hand" (LSEG). Quick, bright, rounded shapes. |
| 3 Solution | 0:44-0:50 | "So we built Provenant. It gives your AI checked evidence, and it stops risky answers for a person." | Navy field. The mark and "Provenant". The two lines build in. |
| 4 Landing | 0:50-1:02 | "Here is the site. One line connects it to the AI tools you use now." | 12 s of the real landing page recorded live (scroll: hero, use cases, proof, connect picker with brand colours, about). Real host logos. |
| 5 Architecture | 1:02-1:18 | "Here is how it works. Documents go into SelfGraph. SelfGraph builds a graph in HydraDB. Provenant walks the graph and numbers the evidence. Your AI writes the answer. Provenant checks each citation, applies the rules, and holds a risky answer for a person." | Dots forming: scattered document dots (articles) pull into a graph (nodes and edges form, dated edges), numbered evidence chips fly out to a chat bubble, a citation check ticks, a rule chip turns amber, a person icon signs. Logos: HydraDB, SelfGraph, OpenSanctions. |
| 6 Benchmark | 1:18-1:28 | "We tested it against vector search. Same text, same model. Provenant is seven points ahead. It finds the right evidence more often. Against a reranked search it is level, and we say so." | Big numbers 57.6% against 50.6%, 78.7% against 58.6%. Small honest line: "Level with rerank: 57.6% and 56.8%". |
| 7 Live | 1:28-2:02 | "Now a real session. One line connects Provenant to Claude Code. Then a hard task. An analyst onboards three counterparties at once, and asks three hard questions. The agents run side by side. One payee matches a sanctions list. Provenant says stop. The other answers wait as tickets. In the dashboard, the analyst reviews them, and decides." | Live recording: the connect line, then the real long session (tool calls, evidence, the answer, the citation check, the ticket). Sped up in time, labelled with the real clock. Then the dashboard: "Needs your OK", a ticket opened, the evidence and the rules, the approve button with a reviewer name. |
| 8 Compare | 2:02-2:20 | "Now the same task on Claude Opus alone, with no tools. It writes a confident answer. It names no source that a machine can check. It does not stop for a person. Provenant stopped, and checked every citation." | Split screen: left plain Opus (real screenshot or live capture of the answer), right Provenant. Highlight what is missing on the left. Then the numbers: "8 of 10 stops, plain models 1 of 10", "60 of 60 citations checked, plain models 0". |
| 9 Close | 2:20-2:30 | "Provenant. Check the evidence, then decide. It is open source. Connect it in one line." | Blue field, mark, `claude mcp add provenant -- provenant-mcp`, repo and site URLs. Host logos row. |

## Sound

One soft click on each large number that arrives and on each live action. The low hit only on "STOP" and on the sanction match. A quiet, slow instrumental bed (two or three soft pads, very low in the mix, ducked under the voice, faded at the end), synthesised in ffmpeg, no download, no copyrighted music. Final mix -14 LUFS integrated, true peak -1 dBTP or lower. Measure it; do not play it.
