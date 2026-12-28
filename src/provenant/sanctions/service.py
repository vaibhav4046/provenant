"""Screening with a verdict, reasons and a record of what was checked. A person decides; this only helps.

The thresholds come from scripts/screen_eval.py on the development half of the data (results/screening/).
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .. import audit
from .lists import Entry, identifier, load
from .match import Index, normalise

POSSIBLE = 95.0  # at or above this score a person must look
STRONG = 96.5  # at or above this score the names are all but the same
MAX_ROWS = 20_000
MAX_AGE_DAYS = 7  # the lists change often: an older copy is said to be old on every check
VERDICTS = ("STRONG MATCH", "POSSIBLE MATCH", "NO MATCH", "NOT CHECKED")
TYPES = {
    "": "", "person": "person", "individual": "person", "organisation": "organisation", "organization": "organisation",
    "company": "organisation", "business": "organisation", "entity": "organisation", "ship": "ship", "vessel": "ship",
    "aircraft": "aircraft", "plane": "aircraft",
}  # fmt: skip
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
    warnings: tuple[str, ...] = ()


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
        counts = {source: sum(e.source == source for e in entries) for source in ("UK", "US")}
        if any(n == 0 or n != versions.get(source, {}).get("entries") for source, n in counts.items()):
            raise ValueError(f"a list has no entries or does not match its record: {counts}. Fetch the lists again.")
        self.index = Index(entries)
        self.versions = versions
        self.audit_path = audit_path
        self.stamp = {source: v["sha256"][:12] for source, v in versions.items()}
        self.by_number: dict[str, list[int]] = {}
        for i, e in enumerate(entries):
            for key in e.identifiers:
                self.by_number.setdefault(key, []).append(i)

    def stale(self) -> list[str]:
        out = []
        for source, v in self.versions.items():
            if fetched := v.get("fetched_at"):
                age = (datetime.now(UTC) - datetime.fromisoformat(fetched)).days
                if age > MAX_AGE_DAYS:
                    out.append(f"the {source} list is {age} days old: run `python -m provenant.sanctions fetch`")
        return out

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
        name.encode("utf-8")  # half a surrogate pair raises here (a ValueError), not inside the audit log
        if not name or len(name) > 300:
            raise ValueError("give a name of 1 to 300 characters")
        warnings = self.stale()
        asked_kind = kind.strip().lower()
        kind = TYPES.get(asked_kind, "")
        if asked_kind not in TYPES:
            warnings.append(f"type {asked_kind!r} is not known and was ignored")
        matches: list[Match] = []
        # A shared passport, registration or IMO number finds what a name cannot: a renamed ship or company.
        key = identifier(number)
        if number.strip() and not key:
            warnings.append(f"number {number.strip()!r} is too short or not understood: it was NOT checked")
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
        if not matches and not re.search("[a-z]", normalise(name)):
            verdict = VERDICTS[3]
            warnings.append("the name has no Latin letters, so it was not checked: type the Latin spelling")
        if matches:
            # A different year of birth or kind keeps the match, but it is not called strong.
            doubt = any(r.startswith(("year of birth differs", "listed as a")) for r in matches[0].reasons)
            verdict = VERDICTS[0] if matches[0].score >= STRONG and not doubt else VERDICTS[1]
        result = Result(name, verdict, tuple(matches), self.stamp, warnings=tuple(warnings))
        if not record:
            return result
        row = audit.append(
            "screening.checked",
            actor,
            {
                "query": name,
                "number": key,
                "verdict": verdict,
                "warnings": warnings,
                "lists": self.stamp,
                "matches": [{"source": m.source, "ref": m.ref, "score": m.score} for m in matches],
            },
            path=self.audit_path,
        )
        return Result(name, verdict, result.matches, self.stamp, row["record_hash"], tuple(warnings))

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
_OUT = (*_COLUMNS, "verdict", "score", "listed_name", "list", "list_ref", "all_refs", "why", "warnings", "record")


def safe_cell(value: Any) -> str:
    """A spreadsheet runs a cell that starts with = + - or @. Such text gets a quote mark in front."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def read_text(path: Path) -> str:
    """A CSV as spreadsheets save it: UTF-8, UTF-16 with a mark, or the Windows Western encoding."""
    data = path.read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252")


def _rows(text: str) -> list[dict[str, str]]:
    """The rows of a CSV, or a ValueError. A file that is read wrongly must not give quiet NO MATCH rows."""
    text = text.lstrip("\ufeff")
    header = text.split("\n", 1)[0]
    delimiter = next((d for d in (";", "\t") if d in header and "," not in header), ",")
    try:
        table = list(csv.reader(io.StringIO(text), delimiter=delimiter, strict=True))
    except csv.Error as exc:
        raise ValueError(f"the file is not a valid CSV ({exc}): check for a quote mark that is not closed") from exc
    if not table or "name" not in (fields := [f.strip().lower() for f in table[0]]):
        raise ValueError("the first line must have a column called name")
    out = []
    for n, row in enumerate(table[1:], 2):
        if not row:
            continue
        if len(row) > len(fields) and any(cell.strip() for cell in row[len(fields):]):
            raise ValueError(f"line {n} has more fields than the first line: put quotes around a name with a comma")
        if any("\n" in cell for cell in row):
            raise ValueError(f"line {n} has a field over two lines: check the quote marks")
        out.append({f: (row[i].strip() if i < len(row) else "") for i, f in enumerate(fields)})
    if len(out) > MAX_ROWS:
        raise ValueError(f"more than {MAX_ROWS} rows: split the file")
    return out


def screen_csv(screener: Screener, text: str, *, actor: str = "batch") -> tuple[str, dict[str, int]]:
    """A CSV with a `name` column (optionally type, birth_year, country, number) -> the same rows with results."""
    rows = _rows(text)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(_OUT)
    counts = dict.fromkeys(VERDICTS, 0) | {"skipped": 0}
    for row in rows:
        value = {c: row.get(c, "") for c in _COLUMNS}
        cells = [safe_cell(value[c]) for c in _COLUMNS]
        if not value["name"] or len(value["name"]) > 300:
            # A blank row is skipped. A row with data and no usable name was not checked.
            counts["NOT CHECKED" if any(row.values()) else "skipped"] += 1
            why = "no name, or a name over 300 characters"
            writer.writerow(cells + ["NOT CHECKED", "", "", "", "", "", "", why, ""])
            continue
        year = int(value["birth_year"]) if value["birth_year"].isdigit() else None
        r = screener.screen(
            value["name"], kind=value["type"], birth_year=year, country=value["country"], number=value["number"],
            actor=actor,
        )  # fmt: skip
        counts[r.verdict] += 1
        best = r.matches[0] if r.matches else None
        found = [best.score, safe_cell(best.matched_name), best.source, best.ref] if best else ["", "", "", ""]
        writer.writerow(
            cells
            + [r.verdict, *found, "|".join(f"{m.source}:{m.ref}" for m in r.matches)]
            + [safe_cell("; ".join(best.reasons)) if best else "", safe_cell("; ".join(r.warnings)), r.record]
        )
    return out.getvalue(), counts


def new_since(previous_csv: str, current_csv: str) -> list[dict[str, str]]:
    """Rows that need a look now and did not last time, or that now match an entry they did not match then."""

    def key(r: dict[str, str]) -> tuple[str, ...]:
        return tuple(r.get(c, "") for c in _COLUMNS)

    before: dict[tuple[str, ...], set[str]] = {}
    for r in csv.DictReader(io.StringIO(previous_csv)):
        before[key(r)] = set(filter(None, r.get("all_refs", "").split("|")))
    return [
        r
        for r in csv.DictReader(io.StringIO(current_csv))
        if r["verdict"] in VERDICTS[:2] and set(filter(None, r["all_refs"].split("|"))) - before.get(key(r), set())
    ]


def verify_log(audit_path: Path) -> dict[str, Any]:
    """The hash chain, and every record that was timestamped must still be there at its place.

    This catches a cut or deleted log only if the anchors folder survives, so keep a copy somewhere else.
    """
    report = audit.verify(audit_path)
    anchors = sorted((audit_path.parent / "anchors").glob("audit-head-*.txt"))
    if not report["ok"]:
        return report | {"anchors": len(anchors)}
    hashes = []
    if audit_path.exists():
        with audit_path.open(encoding="utf-8") as f:
            hashes = [json.loads(line)["record_hash"] for line in f if line.strip()]
    for proof in anchors:
        count, head = int(proof.name.split("-")[2]), proof.read_text(encoding="utf-8").strip()
        if count > len(hashes) or hashes[count - 1] != head:
            reason = f"record {count} was timestamped and is missing or changed"
            return report | {"ok": False, "reason": reason, "anchors": len(anchors)}
    return report | {"anchors": len(anchors)}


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
