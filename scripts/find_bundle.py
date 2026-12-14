"""Find saved evidence for a question, so a model can draft from it without a new graph walk.

  python scripts/find_bundle.py "<exact question text>" [--show]
Prints {"bundle_id", "records", "created"} for the newest VALID bundle (records present, no graph error), or
{"bundle_id": null}. --show also prints the numbered records the draft must cite. Use scripts/clone_bundle.py on the
id before verifying, so the revision counter starts fresh.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from provenant.store import Store  # noqa: E402


def norm(s: str) -> str:
    return " ".join(s.split()).casefold()


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print("usage: find_bundle.py <question> [--show]", file=sys.stderr)
        return 1
    want = norm(args[0])
    best = None
    for r in Store()._x("SELECT id, created, question, data FROM bundles ORDER BY created DESC"):
        if norm(r["question"]) != want and not norm(r["question"]).startswith(want[:200]):
            continue
        d = json.loads(r["data"])
        verdict = (d.get("answerability") or {}).get("verdict")
        if d.get("items") and verdict in ("answerable", "partial", None):
            best = (r["id"], r["created"], d)
            break
    if best is None:
        print(json.dumps({"bundle_id": None}))
        return 0
    bid, created, d = best
    print(json.dumps({"bundle_id": bid, "records": len(d["items"]), "created": created}))
    if "--show" in sys.argv:
        for it in d["items"]:
            print(
                print(
                    f"[{it.get('n')}] ({it.get('source') or ''} {str(it.get('published_at') or '')[:10]}) "
                    f"{it.get('text', '')[:700]}"
                )
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
