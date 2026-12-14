"""Copy a stored evidence bundle under a new id, so a second model can draft and verify from the SAME evidence.

  python scripts/clone_bundle.py bnd_xxxx   -> prints the new bundle id (revision counter starts fresh)
A fair model comparison needs identical evidence; this avoids a second slow graph walk.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from provenant.store import Store  # noqa: E402


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: clone_bundle.py <bundle_id>", file=sys.stderr)
        return 1
    st = Store()
    b = st.get_bundle(sys.argv[1])
    if b is None:
        print("unknown bundle", file=sys.stderr)
        return 1
    print(
        st.put_bundle(
            b.get("question", ""), b.get("mode", "turbo"), {k: v for k, v in b.items() if k not in ("question", "mode")}
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
