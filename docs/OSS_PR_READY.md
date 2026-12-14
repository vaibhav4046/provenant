# OSS PR READY: SelfGraph issues 1496 and 1497

Status: LOCAL ONLY. Nothing is forked, pushed, commented, or opened on GitHub.
The owner must approve each step in "Commands for later".

Repository (local clone): `D:\provenant\scratch_oss\selfgraph-pr`
Base: `origin/main` at `955879a4` (merge of PR 1492).
Python environment: `D:\provenant\scratch_oss\selfgraph-venv` (made with uv). The Provenant `.venv` was not touched.
Commit author in the clone: `vaibhav4046` with the GitHub noreply email (clone-local setting).
Commit messages have no attribution trailer (owner rule).

## Gate checks (done on 2026-12-14)

| Check | Issue 1496 | Issue 1497 |
|-------|-----------|-----------|
| Label `approved-for-pr` | Yes | Yes |
| Maintainer `/approved` comment | Yes (`arrry-hydraDB`) | Yes (`arrry-hydraDB`) |
| Issue author | `vaibhav4046` (the owner) | `vaibhav4046` (the owner) |
| Open PR for the issue | None | None |
| Priority and size labels | P2, effort S | P2, effort M |

Notes:
- The search `gh pr list --search 1497` shows only merged PR 953. It is unrelated (budget_tokens). It is not a PR for this issue.
- Issue 1523 is open and related ("uncited sentence ending in closing quotation marks"). It is an issue, not a PR. Do not fix it in these PRs.
- Check again for new PRs just before you push. A maintainer or another person can open one at any time.
- The maintainer scope comments are the contract for both PRs. Both say "both sdks".
- `CONTRIBUTING.md` and `AGENTS.md` require Python and TypeScript to change together. So both branches change both SDKs and the conformance pair (`py_side.py`, `ts_side.ts`).

## Style that was matched

Merged PRs read: 1351 (lowercase words), 1492 (abbreviations). PR 1470 is an issue, not a PR.
- One-line commit message with a `fix(citations):` prefix, as in 1492.
- New tests go in `tests/test_citations.py` and `typescript/test/citations.test.ts`. Answerability tests go in `tests/test_trust.py` and `typescript/test/trust.test.ts`.
- Each fix adds an answer set to the `citations` case in both conformance files.
- Docs change in `docs/retrieval.md` (and `docs/trust.md` for answerability).
- One-line doxygen docstrings, no narration comments, no em dashes.
- PR body follows `.github/pull_request_template.md`.

## Issue 1496: decimal and grouped numbers

- Branch: `fix/citations-decimal-numbers`
- Commit: `2eecd69e fix(citations): keep numbers with a decimal or group separator whole`
- Diff stat vs `origin/main`: 12 files changed, 231 insertions, 22 deletions.

### What changed

- A number with `.` or `,` between digits is now one term. Example: `3.5`, `1,250`, `250,1`.
- New helpers in `src/selfgraph/retrieval.py` (and `typescript/src/retrieval.ts`): `_figure_runs` and `_figures`. A number is not split when a letter or digit of a spaced script touches it (`v3.5` is split as before). A CJK character or Thai character can touch it (`增长3.5%`).
- `check_citations` uses `_figure_runs` for the answer terms and the record words.
- `check_answerable` requires each such number to appear whole. This applies to passage text, entity names and aliases, types, definitions, relation types, and keys. Other words split as before.
- Stored ids, index keys, and the BM25 tokens do not change. No migration.

### Tests added

- `tests/test_citations.py`: `test_check_citations_keeps_a_number_with_a_decimal_or_group_separator_whole`
- `tests/test_trust.py`: `test_check_answerable_keeps_a_number_with_a_decimal_or_group_separator_whole`
- `typescript/test/citations.test.ts` and `typescript/test/trust.test.ts`: same two cases ("keeps a number with a decimal or group separator whole").
- Conformance: `figures` key in the `citations` case of `py_side.py` and `ts_side.ts`.
- Cases: the three issue repros (`5.3%`, `$2.1 billion`, `250,1`), `35%`, correct `3.5%` and `$1.2 billion` and `1,250`, percent, negative number (`-0.4%`), thousands groups (`12,000,000`, wrong `12,000,00`, `1,205`), currency, trailing period (`3.5.`, `3.5.[1]`), a lone `3` against `3.5`, a number next to CJK (`收入增长3.5%`), `v5.3` against `v3.5`, and an entity name (`Windows 3.1` against `Windows 1.3`).

### Test output (real)

- Python, new and touched files on Kuzu: `75 passed` (`tests/test_citations.py`, `tests/test_trust.py`).
- TypeScript, `test/citations.test.ts` and `test/trust.test.ts`: `Test Files 2 passed, Tests 79 passed`.
- Issue repro now prints exactly the "Expected output" of issue 1496 for all seven lines.
- The two new Python tests and the two new TypeScript tests FAIL on `origin/main` code (checked by restoring `src` and `typescript/src` from `origin/main`).
- `ruff check`, `ruff format`, `tsc --noEmit`: clean. `biome ci` on the changed TypeScript files: clean.
- `python scripts/precheck.py --base origin/main --skip tests`: "all checks passed".
- Python and TypeScript return the same report for nine new cases (checked directly, JSON equal).
- Full Python suite (`pytest tests -n 2`, Kuzu): `42 failed, 2685 passed, 178 skipped`. The 42 failures are in code indexing, git, install, MCP HTTP, snapshot, and store tests. None touches citations or retrieval. Two were re-run on `origin/main` code and fail or flake there as well (`test_closed_stdout_pipe_exits_141`, `test_context_records_and_evidence_carry_their_sources`).
- Full TypeScript suite (`vitest run`, Kuzu): `22 failed files, 79 failed tests, 1563 passed` in the first run, `97 failed, 2229 passed` in a second run with fewer workers. The failures are environment faults on this Windows PC (see Risks).

### Risks

- Stricter result: `3` no longer passes against `3.5`, and `5.3%` no longer passes against `3.5%`. This is the intent of the issue. A reviewer should know it.
- A list written without spaces (`1,2,3`) is one number. A list written `1, 2, 3` is not.
- The minus sign is still not checked (`-3.5%` passes against `3.5%`). This was true before.
- `1,250` and `1250` are different terms. This was true before.
- `check_answerable` for names and keys is now stricter only when the term holds a number with `.` or `,` between digits.

## Issue 1497: CJK and Thai runs, fullwidth sentence marks

- Branch: `fix/citations-cjk-thai`
- Commit: `3f7a7f20 fix(citations): support unspaced CJK and Thai runs and end sentences at fullwidth marks`
- Diff stat vs `origin/main`: 8 files changed, 247 insertions, 24 deletions.

### What changed

- `_SENTENCE_END` also ends a sentence at `。`, `！`, and `？`. No space is needed after them. A closing quote or bracket (`”’」』）`) and the `[n]` markers after the mark stay in the same sentence.
- An unspaced run (Chinese, Japanese, Thai, Lao, Khmer, Burmese) counts as held when it splits into pieces of two or more characters that each occur in a cited text. A dropped or reordered phrase passes. A missing piece fails. The `missing` list still shows the whole run as written.
- A piece is never cut before a combining mark. A run of one character must occur itself.
- The "entity records only" rule keeps its meaning: the cited record with the fewest missing terms supports the sentence (the first one on a tie).
- `UNSPACED` and `MARK` are now exported from `typescript/src/retrieval.ts`. The TypeScript code counts code points, so characters outside the BMP behave as in Python.

### Tests added

- `tests/test_citations.py`: `test_check_citations_supports_an_unspaced_cjk_or_thai_run_that_splits_into_cited_pieces`
- `typescript/test/citations.test.ts`: "supports an unspaced CJK or Thai run that splits into cited pieces".
- Conformance: `unspaced` key in the `citations` case of `py_side.py` and `ts_side.ts`.
- Cases: all six answers of the issue (verbatim, dropped phrase, reordered with a fullwidth comma, Japanese suffix, Thai prefix, uncited second sentence after `。`), the false claim `阿克米公司收购了苹果公司`, a wrong year (`2022`), a lone character, a wrong Japanese city, a wrong Thai verb, a mixed CJK plus digits run (`2021年`, `営業利益は2021年`), fullwidth `！` and `？`, `。[1]` with the marker after the mark, `「…！」[1]` with a closing bracket, two cited records at once, and the entity-record rule.

### Test output (real)

- Python, `tests/test_citations.py`: `10 passed`. Issue repro: lines 1 to 5 give `ok=True`; line 6 gives `uncited=['环球公司的总部在东京。']`; the false claim gives `missing=[['阿克米公司收购了苹果公司']]`.
- TypeScript, `test/citations.test.ts`: `Tests 10 passed`.
- The new Python test and the new TypeScript test FAIL on `origin/main` code.
- `ruff`, `tsc --noEmit`, `biome ci` on changed files: clean. `precheck.py --skip tests`: "all checks passed".
- Python and TypeScript return equal reports for nine extra cases, including characters outside the BMP (`𠀀𠀁`).
- Full Python suite (`pytest tests -n 2`, Kuzu): `44 failed, 2682 passed, 178 skipped`. The set of failures equals the 1496 run, plus three `test_snapshot.py` tests and minus one `test_local_hydradb.py` test. The snapshot tests also fail on `origin/main` code (5 of 21 fail there).
- Full TypeScript suite: `81 failed, 2240 passed, 87 skipped`. The failed files are the same as for 1496, plus `codeIncremental.test.ts` (git on Windows).

### Risks

- Word-bag limit stays. A reversed claim (`环球公司收购了阿克米公司`) passes, as `Globex acquired Acme` passes in English.
- No list of CJK function words exists. A particle that the record lacks (`阿克米公司于2021年…` with `于`) fails.
- A `。` inside a quote (`彼は「行く。」と言った[1]。`) still ends a sentence, so the part before it is reported as uncited. Issue 1523 covers closing quotes in ASCII text. Handle it there.
- Korean uses spaces, so it keeps the whole-word check.
- A run of many characters costs `O(n * longest match)` substring tests per cited text. Normal sentences are fast.

## Risks for both branches

- The two branches both edit `src/selfgraph/citations.py`, `docs/retrieval.md`, the citations tests, and the conformance pair. `git merge-tree` reports a textual conflict in all seven files. Open the PR for 1496 first. After it merges, rebase the 1497 branch and fix the conflict by hand. Keep `_figure_runs` where the 1497 code reads the record words. Run the citations tests again.
- Do not open both PRs at the same time. This is also easier for the reviewers.
- The conformance case `conformanceGraph.test.ts` could not run here (`git init` fails in the harness on this PC), so the cross-SDK check was done by a direct script on the same inputs. CI on Linux runs the real case. Watch it.
- On this PC the full suites have environment faults, not code faults: Windows CRLF files break the docs tests (`docsDrift`, `docsSnippets`, `errors`, `naming`), `git` and `bolt` tests need tools or a server, Python prints cp1252 unless `PYTHONUTF8=1`, and the C: drive had 0 MB free. Run both suites on Linux or in CI to get a clean number before you rely on "all green".
- `uv.lock` is an untracked file in the clone. It is not in the commits.
- Use the PR template. Fill "AI Assistance" with the model and effort you want to disclose (Claude Sonnet 5.5, effort set by you).

## Commands for later (do not run before the owner says yes)

Step 0: check that no PR exists and that you have fewer than 10 open PRs.

```
gh pr list -R hydra-db/selfgraph --state open --search "1496"
gh pr list -R hydra-db/selfgraph --state open --search "1497"
gh pr list -R hydra-db/selfgraph --state open --author vaibhav4046
```

Step 1: fork and add the remote (once).

```
gh repo fork hydra-db/selfgraph --clone=false
cd D:\provenant\scratch_oss\selfgraph-pr
git remote add fork https://github.com/vaibhav4046/selfgraph.git
```

Step 2: PR for 1496 (first).

```
git push -u fork fix/citations-decimal-numbers
gh pr create -R hydra-db/selfgraph --base main --head vaibhav4046:fix/citations-decimal-numbers --title "fix(citations): keep numbers with a decimal or group separator whole" --body-file D:\provenant\scratch_oss\pr_body_1496.md
```

Step 3: wait for the 1496 PR to merge. Then rebase and open the PR for 1497.

```
git fetch origin
git checkout fix/citations-cjk-thai
git rebase origin/main
# fix the conflicts in citations.py, docs/retrieval.md, the tests, and the conformance pair; keep both changes
git push -u fork fix/citations-cjk-thai
gh pr create -R hydra-db/selfgraph --base main --head vaibhav4046:fix/citations-cjk-thai --title "fix(citations): support unspaced CJK and Thai runs and end sentences at fullwidth marks" --body-file D:\provenant\scratch_oss\pr_body_1497.md
```

Before each push, run again: `python scripts/precheck.py --base origin/main` (use Linux or WSL; the test step needs `npm`), `ruff check .`, `ruff format --check .`, `npm run lint`, `npm run typecheck`, and both full suites.
Then post one thread in `#pr-discussion` on Discord, as `CONTRIBUTING.md` asks.

## PR body for 1496 (save as `D:\provenant\scratch_oss\pr_body_1496.md`)

```
## Summary

`check_citations` and `check_answerable` now keep a number with `.` or `,` between digits as one term, so `5.3%` and `$2.1 billion` no longer pass against `3.5%` and `$1.2 billion`. Both SDKs.

<details>
<summary>Implementation details</summary>

**Door:** `two-way`

**Cleanup:** `none`

**What to delete:**

### Decisions

- The split stays in `_word_runs`, because ids and index keys use it. A new `_figure_runs` keeps a decimal or grouped number whole, and only `check_citations` and the `check_answerable` coverage use it.
- A number is not cut when a letter or digit of a spaced script touches it (`v3.5`). A CJK or Thai character can touch it (`增长3.5%`).
- `check_answerable` needs each such number whole in the passage, name, type, definition, relation type, or key. Other words split as before.

### Validation

- New tests: `test_check_citations_keeps_a_number_with_a_decimal_or_group_separator_whole` and `test_check_answerable_keeps_a_number_with_a_decimal_or_group_separator_whole`, with the same two in TypeScript. They fail on main. No existing test checked a decimal or grouped number.
- The `citations` conformance case in both SDKs has a `figures` set. Python and TypeScript reports are equal.
- ruff, tsc, biome, and `precheck.py` are clean on the changed files.

### Limits

- `3` no longer passes against `3.5`. A minus sign is still not checked.
- `1,2,3` without spaces is one number.

### Linked issue

Closes #1496

### AI Assistance

| Model | Effort |
|-------|--------|
| Claude Sonnet 5.5 | (owner: fill in) |

### Checklist

- [x] Implements an issue a maintainer has `/approved`.
- [x] Small and scoped to that issue.
- [x] New errors have a code and hint, the same on API, CLI, and MCP in both SDKs (see `AGENTS.md`).
- [x] Breaking changes described below, or none.

### Breaking changes

`check_citations` and `check_answerable` are stricter for numbers with `.` or `,` between digits. Wrong numbers that passed before are now reported.

</details>
```

(The Summary is 192 characters. The limit is 400.)

## PR body for 1497 (save as `D:\provenant\scratch_oss\pr_body_1497.md`)

```
## Summary

`check_citations` now counts an unspaced Chinese, Japanese, or Thai run as held when it splits into pieces found in the cited record, and ends a sentence at `。`, `！`, and `？`. A false phrase still fails. Both SDKs.

<details>
<summary>Implementation details</summary>

**Door:** `two-way`

**Cleanup:** `none`

**What to delete:**

### Decisions

- A run is held when pieces of two or more characters, each found in a cited text, cover it. Pairs of characters (`_grams`) fail when the answer drops a phrase, because the join makes a pair the record does not hold.
- A piece is never cut before a combining mark. A lone character must occur itself.
- The entity-record rule now picks the record with the fewest missing terms (the first on a tie). This is the same choice as before.
- `。！？` end a sentence with no space after them. A closing bracket or quote and the markers that follow stay in the sentence.

### Validation

- New tests: `test_check_citations_supports_an_unspaced_cjk_or_thai_run_that_splits_into_cited_pieces` and the TypeScript test of the same name. They run the six answers of the issue and the false claim. They fail on main.
- The `citations` conformance case in both SDKs has an `unspaced` set. Python and TypeScript reports are equal, also for characters outside the BMP.
- ruff, tsc, biome, and `precheck.py` are clean on the changed files.

### Limits

- A reversed claim passes, as in English. A particle that the record lacks fails.
- A `。` inside a quote still ends a sentence.

### Linked issue

Closes #1497

### AI Assistance

| Model | Effort |
|-------|--------|
| Claude Sonnet 5.5 | (owner: fill in) |

### Checklist

- [x] Implements an issue a maintainer has `/approved`.
- [x] Small and scoped to that issue.
- [x] New errors have a code and hint, the same on API, CLI, and MCP in both SDKs (see `AGENTS.md`).
- [x] Breaking changes described below, or none.

### Breaking changes

None.

</details>
```

(The Summary is 214 characters. The limit is 400.)
