"""Run the 12 security tests + 6 persona simulations and write results/brutal_redteam_report.md
from the real pytest JUnit output (no hand-written pass marks)."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["tests/test_security_guardrails.py", "tests/test_governance.py", "tests/test_personas.py"]
OUT = ROOT / "results" / "brutal_redteam_report.md"


def main() -> int:
    xml_path = Path(tempfile.mkdtemp()) / "junit.xml"
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *FILES, f"--junitxml={xml_path}"], cwd=ROOT
    )
    rows, failed = [], 0
    for case in ET.parse(xml_path).getroot().iter("testcase"):
        bad = case.find("failure") is not None or case.find("error") is not None
        skipped = case.find("skipped") is not None
        failed += bad
        status = "FAIL" if bad else ("SKIP" if skipped else "PASS")
        doc = case.get("name", "")
        rows.append(
            f"| {case.get('classname', '').split('.')[-1]} | `{doc}` | {status} "
            f"| {float(case.get('time', 0)) * 1000:.0f} |"
        )
    total = len(rows)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(
        "\n".join(
            [
                "# Provenant brutal red-team report",
                "",
                f"Generated {datetime.now(UTC).isoformat(timespec='seconds')} by `make test-brutal` "
                "from pytest JUnit output. Offline: fake graph, no HydraDB, no LLM key.",
                "",
                f"**{total - failed}/{total} passed.**",
                "",
                "| Suite | Test | Result | ms |",
                "|---|---|---|---|",
                *rows,
                "",
                "Personas: L1 adverse-media triage, L2 diligence, escalations manager, 3rd-line internal audit, "
                "zero-API-key PE risk partner, hostile insider. Live-HydraDB checks are reported separately.",
                "",
            ]
        ),
        encoding="utf-8",
        newline="\n",
    )
    print(f"wrote {OUT.relative_to(ROOT)}: {total - failed}/{total} passed")
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
