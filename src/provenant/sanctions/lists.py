"""The two official lists, downloaded from their publishers and turned into one record type.

UK Sanctions List (FCDO), Open Government Licence v3.0. US OFAC SDN list, public domain.
Each download keeps its URL, time and SHA-256, so a result can say which version of which list it used.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SOURCES = {
    "UK": ("uk-sanctions-list.csv", "https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.csv"),
    "US": ("ofac-sdn.xml", "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/SDN.XML"),
}
_OFAC = {"o": "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/XML"}
_KINDS = {
    "individual": "person",
    "entity": "organisation",
    "ship": "ship",
    "vessel": "ship",
    "aircraft": "aircraft",
}
_YEAR_AT_END = re.compile(r"/((?:19|20)\d\d)$")  # the UK list writes dd/mm/yyyy, with dd or mm unknown
# The id types of the OFAC file that name one person, company, ship or aircraft.
_ID_TYPES = re.compile(
    r"Passport|National ID|Cedula|Registration|Registry|Identification Number|IMO|Tax ID|Company Number|V\.A\.T|"
    r"Tail Number|Trade License|Chamber of Commerce|Legal Entity|Social Credit|Folio Mercantil|NIT|R\.F\.C|C\.U\.R\.P|"
    r"Economic Register|Gazette"
)
MIN_ENTRIES = {"UK": 5_000, "US": 15_000}  # far below the real sizes: a smaller file is a broken download
MAX_SHRINK = 0.9  # a list that loses more than a tenth in one step is not trusted without a look


@dataclass(frozen=True)
class Entry:
    source: str  # "UK" or "US"
    ref: str  # the list's own id
    kind: str  # person | organisation | ship | aircraft
    names: tuple[tuple[str, str], ...]  # (name, "primary" | "alias" | "weak alias"), primary first
    birth_years: tuple[int, ...] = ()
    countries: tuple[str, ...] = ()
    programme: str = ""
    listed_on: str = ""
    identifiers: tuple[str, ...] = ()

    @property
    def primary(self) -> str:
        return self.names[0][0]


def identifier(value: str) -> str:
    """A passport, registration or IMO number in one spelling. Short or mostly-letter values are not ids."""
    plain = re.sub(r"\.0+$", "", value.strip())  # a spreadsheet turns a number into 9826902.0
    key = re.sub(r"[^A-Z0-9]", "", plain.upper())
    # One list writes "IMO 9826902", people also write "IMO No. 9826902" or just the digits.
    key = re.sub(r"^IMO(?:NUMBER|NUM|NO)?(?=\d{7}$)", "", key)
    return key if len(key) >= 6 and sum(c.isdigit() for c in key) >= 5 else ""


def _unique(values: Any) -> tuple[Any, ...]:
    return tuple(dict.fromkeys(v for v in values if v))


def _names(rows: list[tuple[str, str]]) -> tuple[tuple[str, str], ...]:
    """Primary names first, each spelling once."""
    seen: dict[str, str] = {}
    order = {"primary": 0, "alias": 1, "weak alias": 2}
    for name, kind in sorted(rows, key=lambda r: order[r[1]]):
        if name and name.casefold() not in {n.casefold() for n in seen}:
            seen[name] = kind
    return tuple(seen.items())


def parse_uk(text: str) -> list[Entry]:
    """The CSV has one row for each name and repeats rows for each address or date of birth."""
    lines = text.lstrip("\ufeff").split("\n", 1)
    body = lines[1] if lines[0].startswith("Report Date") else text.lstrip("\ufeff")
    grouped: dict[str, list[dict[str, str]]] = {}
    for row in csv.DictReader(io.StringIO(body)):
        grouped.setdefault(row["Unique ID"], []).append(row)
    out = []
    for ref, rows in grouped.items():
        names = []
        for r in rows:
            name = " ".join(r[f"Name {i}"].strip() for i in (1, 2, 3, 4, 5, 6) if r[f"Name {i}"].strip())
            label = r["Name type"].strip().lower()
            weak = r.get("Alias strength", "").startswith("Low")
            kind = "primary" if label == "primary name" else ("weak alias" if weak else "alias")
            names.append((name, kind))
            if script := r.get("Name non-latin script", "").strip():
                names.append((script, "alias"))
        if not (named := _names(names)):
            continue
        first = rows[0]
        ids = (
            identifier(part)
            for r in rows
            for column in ("Passport number", "National Identifier number", "IMO number",
                           "Business registration number (s)")
            for part in re.split(r"[;,|]| and |\(\w+\)", r.get(column) or "")
        )  # fmt: skip
        out.append(
            Entry(
                source="UK",
                ref=ref,
                kind=_KINDS.get(first["Designation Type"].strip().lower(), "organisation"),
                names=named,
                birth_years=_unique(int(m.group(1)) for r in rows if (m := _YEAR_AT_END.search(r["D.O.B"]))),
                countries=_unique(
                    r.get(c, "").strip()
                    for r in rows
                    for c in ("Nationality(/ies)", "Country of birth", "Address Country")
                ),
                programme=first["Regime Name"].strip(),
                listed_on=first["Date Designated"].strip(),
                identifiers=_unique(ids),
            )
        )
    return out


def parse_ofac(text: str) -> list[Entry]:
    out = []
    for e in ET.fromstring(text.lstrip("\ufeff")).findall("o:sdnEntry", _OFAC):

        def get(node: ET.Element, tag: str) -> str:
            return (node.findtext(f"o:{tag}", default="", namespaces=_OFAC) or "").strip()

        def full(node: ET.Element) -> str:
            return " ".join(filter(None, [get(node, "firstName"), get(node, "lastName")]))

        names = [(full(e), "primary")]
        names += [
            (full(a), "weak alias" if get(a, "category") == "weak" else "alias")
            for a in e.findall("o:akaList/o:aka", _OFAC)
        ]
        if not (named := _names(names)):
            continue
        dates = e.findall("o:dateOfBirthList/o:dateOfBirthItem", _OFAC)
        out.append(
            Entry(
                source="US",
                ref=get(e, "uid"),
                kind=_KINDS.get(get(e, "sdnType").lower(), "organisation"),
                names=named,
                birth_years=_unique(
                    int(y) for d in dates for y in re.findall(r"\b((?:19|20)\d\d)\b", get(d, "dateOfBirth"))
                ),
                countries=_unique(
                    get(node, "country")
                    for path in ("o:nationalityList/o:nationality", "o:citizenshipList/o:citizenship",
                                 "o:addressList/o:address")
                    for node in e.findall(path, _OFAC)
                ),
                programme=", ".join((p.text or "").strip() for p in e.findall("o:programList/o:program", _OFAC)),
                identifiers=_unique(
                    identifier(get(i, "idNumber"))
                    for i in e.findall("o:idList/o:id", _OFAC)
                    if _ID_TYPES.search(get(i, "idType"))
                ),
            )
        )  # fmt: skip
    return out


PARSERS = {"UK": parse_uk, "US": parse_ofac}


def check_counts(new: dict[str, int], previous: dict[str, int] | None) -> None:
    """Refuse a list that is too small, or much smaller than the one it would replace."""
    for source, count in new.items():
        if count < MIN_ENTRIES[source]:
            raise ValueError(f"{source}: only {count} entries; the download is not trusted")
        before = (previous or {}).get(source, 0)
        if count < before * MAX_SHRINK:
            raise ValueError(f"{source}: {count} entries against {before} before. Check the publisher, then delete "
                             "the old files to accept it.")  # fmt: skip


def fetch(folder: Path) -> dict[str, Any]:
    """Download both lists. Nothing is replaced until both have downloaded and passed the checks."""
    import httpx

    folder.mkdir(parents=True, exist_ok=True)
    versions_file = folder / "versions.json"
    previous = json.loads(versions_file.read_text(encoding="utf-8")) if versions_file.exists() else {}
    meta: dict[str, Any] = {}
    bodies: dict[str, bytes] = {}
    for source, (_name, url) in SOURCES.items():
        with httpx.Client(follow_redirects=True, timeout=300) as client:
            reply = client.get(url)
            reply.raise_for_status()
        entries = PARSERS[source](reply.content.decode("utf-8-sig", errors="replace"))
        bodies[source] = reply.content
        meta[source] = {
            "url": url,
            "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "sha256": hashlib.sha256(reply.content).hexdigest(),
            "entries": len(entries),
        }
    check_counts({k: v["entries"] for k, v in meta.items()}, {k: v["entries"] for k, v in previous.items()})
    for source, (name, _url) in SOURCES.items():
        (folder / f"{name}.part").write_bytes(bodies[source])
    for name, _url in SOURCES.values():
        (folder / f"{name}.part").replace(folder / name)
    versions_file.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return meta


def load(folder: Path) -> tuple[list[Entry], dict[str, Any]]:
    """(entries, versions) from a folder that `fetch` filled, or from a snapshot file."""
    if folder.is_file():
        return read_snapshot(folder)
    versions_file = folder / "versions.json"
    if not versions_file.exists():
        raise FileNotFoundError(f"no lists in {folder}: run `python -m provenant.sanctions fetch`")
    versions = json.loads(versions_file.read_text(encoding="utf-8"))
    entries: list[Entry] = []
    for source, (name, _url) in SOURCES.items():
        data = (folder / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != versions[source]["sha256"]:
            raise ValueError(f"{name} does not match its recorded SHA-256: fetch it again")
        entries += PARSERS[source](data.decode("utf-8-sig", errors="replace"))
    return entries, versions


def write_snapshot(path: Path, entries: list[Entry], versions: dict[str, Any]) -> None:
    """A compact copy, so that an evaluation can be repeated on the same list version."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps({"versions": versions}, ensure_ascii=False, sort_keys=True)]
    lines += [json.dumps(asdict(e), ensure_ascii=False, sort_keys=True) for e in entries]
    with path.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:  # no time in the bytes
        f.write(("\n".join(lines) + "\n").encode("utf-8"))


def read_snapshot(path: Path) -> tuple[list[Entry], dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        lines = f.read().split("\n")
    versions = json.loads(lines[0])["versions"]
    entries = []
    for line in filter(None, lines[1:]):
        d = json.loads(line)
        d["names"] = tuple((n, k) for n, k in d["names"])
        for key in ("birth_years", "countries", "identifiers"):
            d[key] = tuple(d[key])
        entries.append(Entry(**d))
    return entries, versions
