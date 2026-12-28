"""Screening with a verdict, reasons and a record of what was checked. A person decides; this only helps.

The thresholds come from scripts/screen_eval.py on the development half of the data (results/screening/).
"""

from __future__ import annotations

import csv
import hashlib
import io
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .. import audit
from .lists import Entry, identifier, load
from .match import Index

POSSIBLE = 94.0  # at or above this score a person must look
STRONG = 97.0  # at or above this score the names are all but the same
MAX_ROWS = 20_000
VERDICTS = ("STRONG MATCH", "POSSIBLE MATCH", "NO MATCH")
DECISIONS = ("same_entity", "different_entity", "need_more_information")


@dataclass(frozen=True)
class Match:
    score: float
    source: str
    ref: str
    kind: str
    matched_name: str
    name_type: str
    primary_name: str
    programme: str
    listed_on: str
    birth_years: tuple[int, ...]
    countries: tuple[str, ...]
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class Result:
    query: str
    verdict: str
    matches: tuple[Match, ...]
    checked_against: dict[str, str] = field(default_factory=dict)  # list -> first 12 of its SHA-256
    record: str = ""  # hash of the audit record


def evidence(entry: Entry, score: float, name_type: str, kind: str, year: int | None, country: str) -> tuple[str, ...]:
    """What supports or weakens the match. None of this clears a name: only a person does that."""
    reasons = ["same name" if score == 100 else f"name is {score:.0f}% alike"]
    if name_type != "primary":
        reasons.append(f"matched on a listed {name_type}")
    if kind and kind != entry.kind:
        reasons.append(f"listed as a {entry.kind}, you asked about a {kind}")
    if year and entry.birth_years:
        near = any(abs(year - y) <= 1 for y in entry.birth_years)
        reasons.append("year of birth agrees" if near else f"year of birth differs (listed {entry.birth_years[0]})")
    if country and entry.countries:
        same = any(country.casefold() in c.casefold() for c in entry.countries)
        reasons.append("country agrees" if same else "country not in the listed record")
    return tuple(reasons)


class Screener:
    def __init__(self, lists_at: Path, audit_path: Path) -> None:
        entries, versions = load(lists_at)
        self.index = Index(entries)
        self.versions = versions
        self.audit_path = audit_path
        self.stamp = {source: v["sha256"][:12] for source, v in versions.items()}
        self.by_number: dict[str, list[int]] = {}
        for i, e in enumerate(entries):
            for key in e.identifiers:
                self.by_number.setdefault(key, []).append(i)

    def screen(
        self,
        name: str,
        *,
        kind: str = "",
        birth_year: int | None = None,
        country: str = "",
        number: str = "",
        actor: str = "cli",
        record: bool = True,
        limit: int = 5,
    ) -> Result:
        name = " ".join(name.split())
        if not name or len(name) > 300:
            raise ValueError("give a name of 1 to 300 characters")
        matches: list[Match] = []
        # A shared passport, registration or IMO number finds what a name cannot: a renamed ship or company.
        key = identifier(number)
        numbered = self.by_number.get(key, []) if key else []
        for i in numbered[:limit]:
            e = self.index.entries[i]
            reasons = ("same passport, registration or IMO number",)
            matches.append(
                Match(100.0, e.source, e.ref, e.kind, e.primary, "primary", e.primary, e.programme, e.listed_on,
                      e.birth_years, e.countries, reasons)
            )  # fmt: skip
        for j, score in self.index.search(name):
            if score < POSSIBLE or len(matches) >= limit:
                break
            if self.index.names[j].entry in numbered:
                continue
            listed = self.index.names[j]
            e = self.index.entries[listed.entry]
            matches.append(
                Match(score, e.source, e.ref, e.kind, listed.text, listed.label, e.primary, e.programme, e.listed_on,
                      e.birth_years, e.countries, evidence(e, score, listed.label, kind, birth_year, country))
            )  # fmt: skip
        verdict = VERDICTS[2]
        if matches:
            # A different year of birth or kind keeps the match, but it is not called strong.
            doubt = any(r.startswith(("year of birth differs", "listed as a")) for r in matches[0].reasons)
            verdict = VERDICTS[0] if matches[0].score >= STRONG and not doubt else VERDICTS[1]
        result = Result(name, verdict, tuple(matches), self.stamp)
        if not record:
            return result
        row = audit.append(
            "screening.checked",
            actor,
            {
                "query": name,
                "number": key,
                "verdict": verdict,
                "lists": self.stamp,
                "matches": [{"source": m.source, "ref": m.ref, "score": m.score} for m in matches],
            },
            path=self.audit_path,
        )
        return Result(name, verdict, result.matches, self.stamp, row["record_hash"])

    def decide(self, record: str, decision: str, reviewer: str, reason: str) -> str:
        """A person's decision on one check. It is added to the log; nothing is edited or removed."""
        if decision not in DECISIONS:
            raise ValueError(f"decision must be one of {DECISIONS}")
        if not reviewer.strip() or len(reason.strip()) < 10:
            raise ValueError("give your name and a reason of at least 10 characters")
        if not self._has_record(record):
            raise ValueError("no check with that record id")
        row = audit.append(
            "screening.decided",
            reviewer.strip(),
            {"check": record, "decision": decision, "reason": reason.strip()},
            path=self.audit_path,
        )
        return row["record_hash"]

    def _has_record(self, record: str) -> bool:
        if len(record) != 64 or not self.audit_path.exists():
            return False
        needle = f'"record_hash":"{record}"'
        with self.audit_path.open(encoding="utf-8") as f:
            return any(needle in line and '"screening.checked"' in line for line in f)


_COLUMNS = ("name", "type", "birth_year", "country", "number")
_OUT = (*_COLUMNS, "verdict", "score", "listed_name", "list", "list_ref", "why", "record")


def safe_cell(value: Any) -> str:
    """A spreadsheet runs a cell that starts with = + - or @. Such text gets a quote mark in front."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def screen_csv(screener: Screener, text: str, *, actor: str = "batch") -> tuple[str, dict[str, int]]:
    """A CSV with a `name` column (optionally type, birth_year, country, number) -> the same rows with results."""
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    fields = {(f or "").strip().lower(): f for f in reader.fieldnames or []}
    if "name" not in fields:
        raise ValueError("the first line must have a column called name")
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(_OUT)
    counts = dict.fromkeys(VERDICTS, 0) | {"skipped": 0}
    for i, row in enumerate(reader):
        if i >= MAX_ROWS:
            raise ValueError(f"more than {MAX_ROWS} rows: split the file")
        value = {c: (row.get(fields.get(c, "")) or "").strip() for c in _COLUMNS}
        if not value["name"] or len(value["name"]) > 300:
            counts["skipped"] += 1
            writer.writerow([safe_cell(value[c]) for c in _COLUMNS] + ["NOT CHECKED", "", "", "", "", "no name", ""])
            continue
        year = int(value["birth_year"]) if value["birth_year"].isdigit() else None
        r = screener.screen(
            value["name"], kind=value["type"].lower(), birth_year=year, country=value["country"],
            number=value["number"], actor=actor, limit=1,
        )  # fmt: skip
        counts[r.verdict] += 1
        best = r.matches[0] if r.matches else None
        writer.writerow(
            [safe_cell(value[c]) for c in _COLUMNS]
            + [r.verdict]
            + ([best.score, safe_cell(best.matched_name), best.source, best.ref, safe_cell("; ".join(best.reasons))]
               if best else ["", "", "", "", ""])
            + [r.record]
        )  # fmt: skip
    return out.getvalue(), counts


def new_since(previous_csv: str, current_csv: str) -> list[dict[str, str]]:
    """Rows that need a look now and did not last time, or that match another entry now."""

    def seen(text: str) -> dict[str, tuple[str, str, str]]:
        return {
            r["name"]: (r["verdict"], r["list"], r["list_ref"]) for r in csv.DictReader(io.StringIO(text))
        }

    before = seen(previous_csv)
    return [
        r
        for r in csv.DictReader(io.StringIO(current_csv))
        if r["verdict"] in VERDICTS[:2] and before.get(r["name"]) != (r["verdict"], r["list"], r["list_ref"])
    ]


def anchor(audit_path: Path, out_dir: Path) -> Path:
    """Write the newest audit hash to a file and timestamp it with OpenTimestamps (anchored in Bitcoin).

    Why: a hash chain shows that a middle record changed, but not that the newest records were cut off. A head
    hash with a public timestamp shows that those records existed. Only the hash leaves this machine.
    """
    report = audit.verify(audit_path)
    if not report["ok"] or not report["records"]:
        raise ValueError(f"the audit log is empty or broken, so it is not stamped: {report}")
    ots = shutil.which("ots", path=str(Path(sys.executable).parent)) or shutil.which("ots")
    if not ots:
        raise RuntimeError("the OpenTimestamps client is not installed: uv sync --extra screen")
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"audit-head-{report['records']}-{report['head'][:12]}.txt"
    target.write_text(f"{report['head']}\n", encoding="utf-8", newline="\n")
    if not target.with_suffix(".txt.ots").exists():
        subprocess.run([ots, "stamp", str(target)], check=True, timeout=120)
    return target.with_suffix(".txt.ots")


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def as_dict(result: Result) -> dict[str, Any]:
    return asdict(result)
