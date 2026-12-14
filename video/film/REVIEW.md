# Provenant launch film v2: review (14 Dec 2026)

Rebuilt to the approved script in `../BRIEF_AND_SCRIPT.md` with live recordings of the running app.
Outputs: `../out/provenant_16x9_v2.mp4` (52 s), `../out/provenant_9x16_v2.mp4` (52 s, built from `../film-v`),
`../out/provenant_teaser_15s.mp4` (15 s), `../out/contact_v2.png` (1 frame per 2 s).

## How it is wired

- Voice: `../gen-narration.mjs` (ElevenLabs Eric, eleven_multilingual_v2, with-timestamps, one request per script row
  so every row starts at its script time). Writes `audio/narration_v2.mp3` + `narration_v2_alignment.json`.
  `../sync-narration.mjs` turns that into `assets/narration-words.js`; scenes call `__narrAt(word, nth, scene)`.
- Captions: `../gen-captions.py` writes `compositions/captions.html` (one captions host, 23 groups, word indexes into
  the alignment). Lines already on screen as type (hook, problem rows, "Same model...", tagline) have no caption.
- Benchmark: root variable `benchProof`, default `[pending benchmark]`, shown in the s7 proof card. No number anywhere.
- 9:16: `node ../make-vertical.mjs` copies scenes and assets into `../film-v`, flips every scene root to 1080x1920;
  each scene then uses its `.v` layout and a portrait camera (captions sit at y 1480, above the bottom 320 px).
- Teaser: cut from the 16:9 render with ffmpeg: hook 0-3.6 s + abstain moment 27.72-32.2 s + end card 45.8-52 s.
- Loudness: `sh ../master.sh in out` (linear gain to -14 LUFS, limiter at -1.2 dBTP, video copied).
- Never use `#root[data-composition-id=...]` in a scene script: the runtime renames scene roots. Find the host with
  `[data-composition-id=X][data-start]` and the scene root as the parent of a known element.

## Live captures (all real, `assets/capture/`, 1280x720 viewport at 1.5x unless noted)

Re-recorded 14 Dec after the API fix (2 graph asks; the answer came from the server cache in about 10 ms):
- `workbench_zuck.mp4` (21.6 s, raw 23.7 s): "What is Mark Zuckerberg doing at Meta?" -> needs sign-off, CRITICAL,
  POL-001 + POL-005 (superseded edge on reasoning path), "Outdated facts on this path" with the two
  person:mark-zuckerberg -> organization:meta edges dated 2023-11-15 and 2023-12-09, the HydraDB path, and the link list
  where "Mark Zuckerberg RELATED_TO Meta 2023-11-15" is struck through and marked "outdated".
  Used in s5 (question + answer lands; path Instagram -> Meta; the outdated row ringed for "It marks the old fact")
  and s6 (verdict: needs sign-off, POL-005, outdated-facts panel).
- `inbox.mp4` (4.6 s): live Decision Inbox, Pending filter; 23 pending tickets listed, no voided ones
  (TKT-8DF10C1B5E is VOID in the API and not in the list). Opens TKT-05846B5A93 (CRITICAL, POL-001 + POL-015,
  "Vendor review for Google ..."). Nothing disposed.
- `dock.mp4` (7.5 s): same flow; landing copy now reads "17 risk rules in 5 packs". Played at 1.15x in s4.
- `landing_lens.mp4` (4.1 s): lens over the wordmark, real audit-log hashes.
Unchanged: `workbench_abstain.mp4` (1920 viewport, 1x; Acme Quantum abstains, big 0, "No AI model was called"),
`audit.mp4` ("Audit log intact" badge).
Not used any more: `workbench_ceo.mp4` (unrelated "CEO David Baszucki" node, POL-008 false positive),
`workbench_superseded.mp4`; the landing "Outdated facts flagged" still was deleted.
Limit: in the path drawing the superseded edge is too faint to read at this width, and the long path also holds
unrelated article nodes (the first is "CEO David Baszucki..."). The film frames only Instagram -> Meta and shows the
superseded fact through the alert panel and the struck-through "outdated" row instead.

## Creative calls

- Hook: one name card flipping on its hinge through Altman (struck) -> Murati -> Shear -> Altman again, a 4-tick
  date rail, sources line; all from the corpus (`../HOOK_SOURCES.md`).
- Product beats are hard cuts between live takes with slow camera drifts; labels top-left, captions bottom.
- Kept from v1: MultiHop-RAG problem rows, CTO -> CEO strike, key counter, mark/tagline/CTA end card.

## Measured vs looked at

- `check --json`: ok, 0 errors (16:9). Sound measured with ffmpeg ebur128/loudnorm, never heard.
- Looked at: `snapshot --review` (beats, 8 seams), product-beat spot frames, the 9:16 beat frames, `contact_v2.png`.

## Fixed after review

1. P0 captions never showed: group lookup used `#root[...]` -> now found inside the host.
2. P0 9:16 scenes kept the 16:9 layout: portrait class moved from the host to the scene root; s8 group sized to 1080x1920.
3. P1 black frames at every product seam -> hard cuts (s4 out, s5 in, s6 shots).
4. P1 verdict shot showed the giant graph node under the caption -> tight on the sign-off chips and rule list.

Second pass (from the first render's frames):
5. P0 two caption groups overlapped for 2-3 frames at each hand-off ("It checks" over "each citation.") -> a group
   now closes 0.1 s before the next opens; back-to-back groups switch on a cut.
6. P1 s6 shots dissolved for 2 frames at each cut -> hard cuts.
7. P1 audit badge read small -> crop raised to 2.8x on the badge.

## Warnings kept on purpose

- `line_unread` s1 card dates (0.4-0.5 s): a deliberate flip montage; the date rail under the card holds all four dates.
- `line_unread` s2 third excerpt (1.2 s): the CEO fact is restated large in the next shot.
- `line_unread` s9 "Copy" (0.23 s): pre-click state.
- `nested_media_start_basis_ambiguous`: video `data-start` in scenes is scene-local on purpose.

## Weakest shots / open

- Audit badge shot (about 36.6-38 s): the head hash only lives in the badge's native tooltip, which headless Edge
  does not draw; a recorded tooltip or an in-app hash line would be stronger.
- The abstain take is at the old 1x UI size, so it looks softer than the 1.5x takes when zoomed.
- "0 API keys" lands 0.7 s before the cut.
