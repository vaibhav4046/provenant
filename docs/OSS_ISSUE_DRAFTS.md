# SelfGraph upstream issue drafts

These are drafts only. Nothing has been posted. Maintainer rule: open the issue first, open a PR only after the issue
is approved, and never take an issue that already has an open PR.

Checked against `hydra-db/selfgraph` main at `02bf095e20319c4a325d65ba4d81d06a5478aeeb` (0.3.1.dev0, 2026-12-14)
and SelfGraph 0.3.0 from PyPI. Repro scripts: `D:\provenant\scratch_oss\repro_a_decimal_numbers.py`,
`D:\provenant\scratch_oss\repro_b_unspaced_citations.py`. Neither needs a server or an LLM.

The format follows recent issues in the repo (#1415, #1470, #1478).

---

## Draft 1

**Title:** Bug: check_citations and check_answerable split numbers at `.` and `,`, so 5.3% passes against 3.5% and $2.1 billion against $1.2 billion

### What happens

`check_citations` is meant to check "every number" in a cited sentence against the cited records. But the sentence
and the records are both split into word runs, and `.` and `,` count as separators. So `3.5` becomes the two terms
`3` and `5`, `$1.2` becomes `1` and `2`, and `1,250` becomes `1` and `250`. Each digit run is then looked up on its
own in the record's bag of words, so any number made of the same digit runs passes, in any order:

- `5.3%` passes against a record that says `3.5%`
- `$2.1 billion` passes against `$1.2 billion`
- `250,1 employees` passes against `1,250 employees`

A whole number that differs is caught (`35%` against `3.5%` is reported missing). Only the decimal and grouped forms
slip through, and those are the ones that matter most in financial answers.

`check_answerable` with `terms=` has the same cause. A `$2.1 billion` term counts as covered by a passage that says
`$1.2 billion`.

Expected: a number with an internal `.` or `,` between digits stays one term on both sides. Then `5.3%` and
`$2.1 billion` are reported missing, and the correct `3.5%` / `$1.2 billion` still pass.

### How to reproduce

No server or LLM needed:

```python
import asyncio, sys, tempfile
import selfgraph
from selfgraph import SelfGraph, check_citations

print(f"python={sys.version.split()[0]} selfgraph={selfgraph.__version__}")
text = "Acme's revenue rose 3.5% to $1.2 billion in 2021, with 1,250 employees."
evidence = [{"n": 1, "kind": "passage", "id": "p1", "text": text}]
for answer in [
    "Acme's revenue rose 3.5% to $1.2 billion in 2021 [1].",  # matches the evidence
    "Acme's revenue rose 5.3% to $2.1 billion in 2021 [1].",  # both numbers wrong
    "Acme had 250,1 employees in 2021 [1].",                  # wrong
    "Acme's revenue rose 35% in 2021 [1].",                   # wrong, and caught
]:
    r = check_citations(answer, evidence)
    print(f"check_citations ok={r.ok} missing={[u.missing for u in r.unsupported]} | {answer}")

def store():
    try:
        from selfgraph import SQLiteStore
        return SQLiteStore(":memory:")
    except ImportError:  # 0.3.0 has no SQLiteStore
        from selfgraph import KuzuStore
        return KuzuStore(tempfile.mkdtemp() + "/g")

async def main():
    async with SelfGraph(store=store()) as g:
        await g.insert.text(text, source_id="d1", facts={"entities": [{"type": "Company", "name": "Acme"}]})
        for terms in (["Acme", "$1.2 billion"], ["Acme", "$2.1 billion"], ["Acme", "$12 billion"]):
            r = await g.check_answerable("How much was Acme's revenue?", terms=terms)
            print(f"check_answerable terms={terms} -> {r.verdict}, missing={r.missing}")

asyncio.run(main())
```

Actual output on main:

```text
python=3.12.13 selfgraph=0.3.1.dev0
check_citations ok=True missing=[] | Acme's revenue rose 3.5% to $1.2 billion in 2021 [1].
check_citations ok=True missing=[] | Acme's revenue rose 5.3% to $2.1 billion in 2021 [1].
check_citations ok=True missing=[] | Acme had 250,1 employees in 2021 [1].
check_citations ok=False missing=[['35']] | Acme's revenue rose 35% in 2021 [1].
check_answerable terms=['Acme', '$1.2 billion'] -> answerable, missing=[]
check_answerable terms=['Acme', '$2.1 billion'] -> answerable, missing=[]
check_answerable terms=['Acme', '$12 billion'] -> partial, missing=['$12 billion']
```

Expected output (the exact `missing` strings depend on the fix):

```text
check_citations ok=True missing=[] | Acme's revenue rose 3.5% to $1.2 billion in 2021 [1].
check_citations ok=False missing=[['5.3', '2.1']] | Acme's revenue rose 5.3% to $2.1 billion in 2021 [1].
check_citations ok=False missing=[['250,1']] | Acme had 250,1 employees in 2021 [1].
check_citations ok=False missing=[['35']] | Acme's revenue rose 35% in 2021 [1].
check_answerable terms=['Acme', '$1.2 billion'] -> answerable, missing=[]
check_answerable terms=['Acme', '$2.1 billion'] -> partial, missing=['$2.1 billion']
check_answerable terms=['Acme', '$12 billion'] -> partial, missing=['$12 billion']
```

The four `check_citations` lines are the same on 0.3.0 from PyPI. The `check_answerable` part only shows on main:
on 0.3.0 (Kuzu) every `$… billion` term comes back missing, the correct one included.

### Which SDK

Python, run. The TypeScript port builds terms the same way (`typescript/src/citations.ts` lines 82-85 and 120). I did
not run it.

### Version or commit

main at `02bf095e`, Python 3.12.13. Also 0.3.0 from PyPI, Python 3.13.3.

### Anything else

- Cause: `_word_runs` (`src/selfgraph/ids.py` line 349) splits on `_ASCII_GAP` (line 267), which treats `.` and `,`
  as gaps. `_terms` (`src/selfgraph/citations.py` lines 82-92) then keeps each digit run as its own term (line 90),
  and the record side is split the same way (line 126 onward). `check_answerable`'s passage coverage tokenizes
  through the same runs (`_plain_runs`, `src/selfgraph/retrieval.py` line 297).
- Suggested fix: before splitting, pull out number tokens with a pattern such as `\d+(?:[.,]\d+)+` on both the
  sentence and the record side, and compare them whole. Keep the per-run split for everything else. Add the three
  cases above as tests.
- Not the same as #1434. That one is about derived entity ids dropping `-`, `%` and `.`. #1290 / #1351 widened which
  words are checked, but numbers are still split.

Dedupe searches run (issues and PRs, all states): `check_citations decimal`, `check_citations number`,
`citations numbers`, `decimal point`, `check_citations`, `citations`, `decimal`, `thousands`. Related but different:
#1290, #1434, #1470.

---

## Draft 2

**Title:** Bug: since #1351, check_citations flags every CJK or Thai answer that is not a verbatim copy of the evidence as unsupported

### What happens

#1351 (merged 2026-12-14) made `check_citations` check uncased words as well as capitalized ones. Chinese, Japanese
and Thai have no case, so they are now checked. But `_terms` still treats a whole unspaced run as one word. A cited
sentence therefore passes only if each of its runs appears as an identical run in the cited record. Dropping a
phrase, reordering a clause, or quoting part of a sentence makes the whole clause "missing":

- `阿克米公司收购了环球公司[1]。` (the record minus "in 2021") is unsupported
- `本社はパリにあります[2]。` (the end of record 2) is unsupported
- `บริษัทแอคมีซื้อบริษัทโกลเบ็กซ์ [3].` (the start of record 3) is unsupported

A second, smaller problem: sentences are split only at ASCII `.`, `!` and `?`. An uncited sentence after a `。` is
never listed in `uncited`. It is folded into the sentence before it and inherits that sentence's citations.

On 0.3.0, the same CJK answers all pass. That includes an uncited, false second sentence ("Globex's head office is in
Tokyo"), because nothing uncased was checked. So 0.3.0 missed false CJK claims, and main rejects true ones.

Search and `check_answerable` already handle these scripts (#1319 / #1381, `_segments` and `_grams` in
`src/selfgraph/retrieval.py`). `check_citations` does not.

Expected: a cited CJK/Thai sentence whose content is in the cited record passes, and a false one still fails.
`。`, `！` and `？` end a sentence the way `.`, `!` and `?` do.

### How to reproduce

No server or LLM needed:

```python
import sys
import selfgraph
from selfgraph import check_citations

print(f"python={sys.version.split()[0]} selfgraph={selfgraph.__version__}")
evidence = [
    {"n": 1, "kind": "passage", "id": "p1", "text": "阿克米公司在2021年收购了环球公司。"},  # Acme acquired Globex in 2021.
    {"n": 2, "kind": "passage", "id": "p2", "text": "環球公司の本社はパリにあります。"},      # Globex's head office is in Paris.
    {"n": 3, "kind": "passage", "id": "p3", "text": "บริษัทแอคมีซื้อบริษัทโกลเบ็กซ์ในปี 2021"},  # Acme bought Globex in 2021
]
for answer in [
    "阿克米公司在2021年收购了环球公司[1]。",        # verbatim copy of [1]
    "阿克米公司收购了环球公司[1]。",                # [1] minus "in 2021": supported
    "2021年，阿克米公司收购了环球公司[1]。",        # reordered: supported
    "本社はパリにあります[2]。",                    # suffix of [2]: supported
    "บริษัทแอคมีซื้อบริษัทโกลเบ็กซ์ [3].",          # prefix of [3]: supported
    "阿克米公司在2021年收购了环球公司[1]。环球公司的总部在东京。",  # 2nd sentence uncited (and false)
]:
    r = check_citations(answer, evidence)
    print(f"ok={r.ok} uncited={r.uncited} missing={[u.missing for u in r.unsupported]} | {answer}")
```

Actual output on main:

```text
python=3.12.13 selfgraph=0.3.1.dev0
ok=True uncited=[] missing=[] | 阿克米公司在2021年收购了环球公司[1]。
ok=False uncited=[] missing=[['阿克米公司收购了环球公司']] | 阿克米公司收购了环球公司[1]。
ok=False uncited=[] missing=[['2021年', '阿克米公司收购了环球公司']] | 2021年，阿克米公司收购了环球公司[1]。
ok=False uncited=[] missing=[['本社はパリにあります']] | 本社はパリにあります[2]。
ok=False uncited=[] missing=[['บริษัทแอคมีซื้อบริษัทโกลเบ็กซ์']] | บริษัทแอคมีซื้อบริษัทโกลเบ็กซ์ [3].
ok=False uncited=[] missing=[['环球公司的总部在东京']] | 阿克米公司在2021年收购了环球公司[1]。环球公司的总部在东京。
```

Output on 0.3.0 from PyPI:

```text
python=3.13.3 selfgraph=0.3.0
ok=True uncited=[] missing=[] | 阿克米公司在2021年收购了环球公司[1]。
ok=True uncited=[] missing=[] | 阿克米公司收购了环球公司[1]。
ok=False uncited=[] missing=[['2021年']] | 2021年，阿克米公司收购了环球公司[1]。
ok=True uncited=[] missing=[] | 本社はパリにあります[2]。
ok=True uncited=[] missing=[] | บริษัทแอคมีซื้อบริษัทโกลเบ็กซ์ [3].
ok=True uncited=[] missing=[] | 阿克米公司在2021年收购了环球公司[1]。环球公司的总部在东京。
```

Expected on main: lines 1-5 `ok=True uncited=[] missing=[]`. Line 6 `ok=False uncited=['环球公司的总部在东京。']`.

### Which SDK

Python, run. TypeScript has the same sentence regex (`typescript/src/citations.ts` line 13) and the same term and
record splitting (lines 82-85 and 120). I did not run it.

### Version or commit

main at `02bf095e`, which includes #1351 (`92e00414`), Python 3.12.13. Also 0.3.0 from PyPI, Python 3.13.3.

### Anything else

- Cause: `_terms` (`src/selfgraph/citations.py` lines 82-92) and the record word sets (line 126 onward) use
  `_word_runs`, which keeps an unspaced CJK/Thai stretch as one run. `_SENTENCE_END` (line 20) only knows ASCII
  `.!?`.
- Suggested fix: run unspaced runs through the existing `_grams` helper (`src/selfgraph/retrieval.py` line 306,
  overlapping character pairs) on both the sentence and the record side, as search already does. Add `。！？` to
  `_SENTENCE_END`. Add the six cases above as tests.
- Related: #1290 / #1351 (the change that exposed this), #1319 / #1381 (segmentation for search and
  `check_answerable`), #1470 / PR #1492 (abbreviation splitting, ASCII only).

Dedupe searches run (issues and PRs, all states): `check_citations CJK`, `citations Chinese`, `citations Japanese`,
`fullwidth`, `segmentation citations`, `unspaced`, `Thai`, `Chinese`, `Japanese`, `check_citations unsupported`,
`citations lowercase`, `sentence split`. None covers check_citations on unspaced scripts.

---

## Candidates dropped

| Candidate (source) | Why dropped |
|---|---|
| `retrieve("")` raises (OSS_CANDIDATES #6, `systems.empty_question_answer`) | On main this raises `ValidationError(code=invalid_argument, "query cannot be empty")` on purpose. That is input validation, not a bug. |
| `entity_id` strips "Holdings" (#7) | Intended: `_ENTITY_SUFFIXES`, `src/selfgraph/ids.py` line 276. Suffix rules were already discussed in #66 and #931. |
| README documents APIs not in 0.3.0 (#4) | Already filed as #1456. |
| Unanchored Profile edge scan on HydraDB (`SeekingHydraDBStore.match_edges`) | Already filed as #1477. |
| HydraDB `n.prop IN $list` label scan for the evidence read (`SeekingHydraDBStore.match_nodes`, `src/selfgraph/retrieval.py` line 1766) | No duplicate found, but not reproduced on main. Main's HydraDBStore write lease failed on the local node (HydraDB 0.5.0 from source, `0deffbc`) with `internal query execution error`. A plain `MATCH (n {id: $id}) DETACH DELETE n` on that node failed the same way, so the node itself looks unhealthy for writes. Nothing was written. |
| `readiness()` reports `reachable=False` for any StoreError (our proofgraph report shows `counts: {}`) | Could not trigger a non-connectivity StoreError on SQLite (WAL lets reads through a held write lock). The proofgraph cause (probably a timeout scanning 21k entities) was not verified. |
| Ingest warnings `endpoint_type_violation`, `relation_superseded`, `contradiction_out_of_order`, `rejected_relations` | `rejected_relations` is Provenant's own filter (`src/provenant/ingestion.py` lines 69-74). The others are documented schema and supersede warnings. Out-of-order handling checked with time-zone-aware times and behaved correctly. |
| `Readiness.counts` shape (#5) | Docs wording, not a bug. Not pursued. |
