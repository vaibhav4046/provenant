# Launch film v4: narration script

Written in ASD-STE100 Simplified Technical English: short sentences, one idea in each, common words, active voice, no AI jargon. About 70 s. The 9:16 cut uses the same beats.

v4 = v3 plus one new beat (L): a real Claude Code session with Provenant connected, three questions at the same time. All other beats, clips and sounds stay as in `SCRIPT_V3.md`.

## Source of the new beat (real run, 14 December 2026)

`capture/live_cli/run_live.py` started three `claude -p` sessions at the same moment, each with the Provenant MCP server (`--mcp-config`, model Claude Haiku 5.5). Each output line has a time stamp. Files: `capture/live_cli/task_payee.jsonl`, `task_leadership.jsonl`, `task_vendor.jsonl`, `run_meta.json`. Total time: 165.7 s.

| Session | Question | Real result | Ended at |
|---|---|---|---|
| payee | "A new payee named Farah Exchange asks for a wire. Screen the name." | Exact alias hit (score 1.0) on 2397639 Ontario Ltd, US OFAC SDN List and US CSL, programme US-IRAN. "Yes, a person must decide. Halt the wire." | 43.6 s |
| leadership | "Who was the CEO of OpenAI on 18 November 2023, and who is the CEO after 21 November 2023?" | "On 18 Nov 2023, Mira Murati was interim CEO [2][3]." After 21 Nov the records show only an agreement for Altman to return. Citation check failed (two sentences had no citation). Ticket TKT-3AB254508D, CRITICAL, a person must sign. | 164.3 s |
| vendor | "Did Okta report a security breach in late 2023, and what was affected?" | "Insufficient information." The records have no report of an Okta breach. Ticket TKT-2CDD4BC84F, CRITICAL, a person must sign. | 156.9 s |

Show the session time on screen. The film shows the run faster than real time, so the screen must say so: "Real run · 166 s · shown faster".

## Narration (exact words)

| # | Voice | On screen |
|---|---|---|
| 1 | "A new payee asks for a wire. Is the name on a sanctions list?" | As v3 beat 1. |
| 2 | "A plain AI cannot check. It guesses, or it stops without a reason." | As v3 beat 2. |
| 3 | "Provenant checks seventy-four thousand sanctions records. It finds the name as an alias on a US sanctions list. It does not clear it. A person decides." | As v3 beat 3, with the Farah Exchange terminal HALT panel. |
| L | "Here is a real session in Claude Code. Provenant is connected with one line. Three analyst questions start at the same time. The payee check ends first: stop the wire. The other two end with a ticket. A person must sign each one." | Line 1: `claude mcp add provenant -- provenant-mcp`. Then three terminal panes side by side, each replaying its real events in order (tool calls and the final answer, real text). Label: "Real run · 166 s · shown faster". The payee pane ends first with "Halt the wire." Then the Decision Inbox with tickets TKT-3AB254508D and TKT-2CDD4BC84F. |
| 4 | "Every morning, it checks your vendors again. Only new risk opens a ticket." | As v3 beat 4. |
| 5 | "When the records have no answer, it says so. It does not make one up." | As v3 beat 5. |
| 6 | "Every check and every decision goes into a log that shows any change." | As v3 beat 6. |
| 7 | "Same sixty questions. A small model with Provenant, and larger models alone. The numbers are in the report." | As v3 beat 7 (proof card, word "matches"). |
| 8 | "It works in the AI tools you use now. Provenant. Check the evidence, then decide." | As v3 beat 8. |

## Rules for the new beat

- Use only text that is in the three `task_*.jsonl` files. Do not write new answers. Do not change a ticket number.
- The panes show the events in their real order. The time between events can be shorter than in the real run. The label says so.
- The Decision Inbox shot is a live recording of `http://localhost:5173/#/dashboard` with the two real tickets.
- Sound: one soft click when the three sessions start. No other new sound.
- Teaser (15 s): the hook (beat 1), 6 s of the three panes, then the end card.
