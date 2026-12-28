# Sanctions check: know who you must not deal with

A UK business must not pay or serve a person or company on a financial sanctions list. This tool checks names
against the official **UK Sanctions List** and the **US OFAC list**, on your own computer. It says why it shows a
match, records your decision, and never sends your customer names anywhere.

It is for small firms, charities and analysts who check customers and suppliers. It helps a person decide. It
does not decide, and it is not legal advice.

<img src="docs/media/screening.png" alt="The web page shows a strong match with its reasons and a decision form." width="640">

A [19 second recording](docs/media/screening_demo.mp4) shows the real page against the lists of 28 December 2026.

## Start

With Docker:

```bash
docker compose -f deploy/screening/compose.yml up --build
```

Then open <http://127.0.0.1:8350>. The first start downloads the two official lists.

Without Docker (needs [`uv`](https://docs.astral.sh/uv/)):

```bash
uv sync --extra screen
```

```bash
uv run python -m provenant.sanctions serve
```

## What you can do

| Job | How |
|---|---|
| Check one person or company | The web page, or `python -m provenant.sanctions screen "Name"` |
| Check by passport, company or ship number | Add `--number`. A renamed ship keeps its number. |
| Check a whole customer file | Upload a CSV, or `python -m provenant.sanctions batch in.csv out.csv` |
| See only what is new since last month | Add `--since last-month.csv` |
| Record that a person looked and decided | The web page. The record is added, never changed. |
| Show that the record was not changed or cut | `python -m provenant.sanctions anchor`, later `verify` |
| Let an AI agent ask | `claude mcp add sanctions -- uv run python -m provenant.sanctions mcp` |

`anchor` writes a fingerprint of the record to a public timestamp service that uses Bitcoin
([OpenTimestamps](https://opentimestamps.org)). Only the fingerprint leaves your computer. `verify` then fails
if a timestamped record is changed or missing. Keep a copy of the `anchors` folder somewhere else: a person who
deletes both the log and the folder leaves nothing to check.

## The four answers

| Answer | Meaning |
|---|---|
| **STRONG MATCH** | The names are all but the same, or a document number is the same. Stop and check. |
| **POSSIBLE MATCH** | Close enough that a person must look. |
| **NO MATCH** | No listed name is close enough. This is not clearance. |
| **NOT CHECKED** | The input could not be checked, for example a name with no Latin letters. |

A check also warns you when a list is more than 7 days old, or when a number or type you typed was not used.

## How good is it

<!-- SCREEN:START -->
| Method | Listed names found | Found when spelled differently | False alarms |
|---|---|---|---|
| Exact lookup, as in a spreadsheet | 59.7% | 0.0% | 0.00% |
| Plain fuzzy matching, 1% budget | 74.4% | 36.6% | 0.95% |
| **This tool, STRONG level**, 1% budget | 76.0% | 40.5% | 0.63% |
| Plain fuzzy matching, 2% budget | 74.7% | 37.3% | 1.62% |
| **This tool, every flag (POSSIBLE and up)**, 2% budget | 79.3% | 48.6% | 1.38% |

Measured on 704 test cases where one government's spelling is searched in the other's list, and on 2530 real UK companies for false alarms. A listed person asked by first and family name only is flagged 96.8% of the time. One check takes 3.38 ms at the median. Full report: `results/screening/report.md`.
<!-- SCREEN:END -->

The test uses no invented names. Several hundred people, companies and ships are on both lists, linked by a
passport, registration or ship number. The two governments often spell them differently. A script chooses each
threshold on one half of these cases and measures on the other half.

An independent review found names that the first version missed, such as a person typed without their middle
name. The rules were then changed. So the second half is no longer an untouched test.

**Read this too:**

- Most names that are still missed are ships with a new name. Check ships by number.
- Vector search did not improve the result, so the tool does not use it.
- A match is not proof, and no match is not clearance.

## How it works

```mermaid
flowchart LR
    UK[UK Sanctions List] --> P[one record format, with SHA-256 of each file]
    US[US OFAC list] --> P
    Q[name, year, country, number] --> S[search: words and letter triples]
    P --> S
    S --> R[score word by word, rare words count more]
    R --> V{score}
    Q --> N[exact number lookup]
    P --> N
    N --> V
    V --> H[a person decides] --> L[(hash-chained record)]
    L --> T[public timestamp]
```

## Limits

- The page has no login. It listens on your computer only. Do not put it on the internet without a login.
- Names in other alphabets match only as the list writes them. Nothing is transliterated.
- It screens the two lists above. It does not screen for politically exposed persons or news.
- The lists change often. Fetch them again (`python -m provenant.sanctions fetch`) and check your file again.
- False alarms were measured on company names, not on people's names.
- No person other than the author has reviewed it.

## Data and licence

- UK Sanctions List: contains public sector information licensed under the
  [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
- US OFAC SDN list: public domain.
- Company names for the test: Companies House free company data product, Open Government Licence v3.0.
- Code: Apache-2.0.

## Also in this repository

[`RESEARCH.md`](RESEARCH.md): an evidence checker for AI answers, a LangGraph agent compared with a simple
pipeline, an evaluation gate in CI, a reranker, and a data pipeline, each with its measured results.
