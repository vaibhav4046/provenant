"""Withdraw Decision Inbox tickets that a system failure created (timeouts, test runs). Not a human disposition:
each void is written to the audit chain with its reason, and only PENDING tickets can be voided.

  python scripts/void_tickets.py --reason "graph timeouts in sweep run 07:54" TKT-AAA TKT-BBB
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from provenant import audit  # noqa: E402
from provenant.store import Store  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reason", required=True)
    ap.add_argument("ids", nargs="+")
    a = ap.parse_args()
    if len(a.reason.strip()) < 10:
        ap.error("give a real reason (at least 10 characters)")
    st, done = Store(), 0
    for tid in a.ids:
        if st.void_ticket(tid, a.reason.strip()):
            audit.append("ticket.voided", "system", {"ticket_id": tid, "reason": a.reason.strip()})
            done += 1
        else:
            print(f"skipped {tid}: not PENDING or unknown")
    print(f"voided {done} of {len(a.ids)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
