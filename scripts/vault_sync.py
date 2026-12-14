"""Keep the Obsidian vault and Provenant's memory in step. Safe to run often; it changes nothing when nothing changed.

  python scripts/vault_sync.py --once        one pass (the scheduler runs this every 5 minutes)
  python scripts/vault_sync.py --watch 300   loop forever, every 300 seconds
Vault folder: PROVENANT_VAULT, or ../provenant-vault next to the repo.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from filelock import FileLock, Timeout  # noqa: E402

from provenant import memory, vault  # noqa: E402
from provenant.config import get_settings  # noqa: E402
from provenant.store import Store, use_tenant  # noqa: E402


def _import_tenant(v: Path, state: dict, tenant: str) -> tuple[dict, bool]:
    """Read one tenant's Memory folder into its own graph namespace. Returns (result, needs_attention)."""
    ts = state.setdefault("tenants", {}).setdefault(tenant, {})
    fp = vault.memory_fingerprint(v, tenant)
    if fp == ts.get("fingerprint"):
        return {"new_notes": 0, "note": "Memory folder unchanged"}, False
    if time.time() < ts.get("import_retry_after", 0):
        return {"waiting": "the graph rejected the last import; trying again later"}, True
    folder, skip = vault.memory_source(v, tenant)
    use_tenant(tenant)  # the store keeps each tenant's notes apart; asyncio.run copies this into its task
    try:
        ns = vault.memory_ns(get_settings().hydradb_namespace, tenant)
        result = asyncio.run(memory.run_sync(Store(), "obsidian_folder", str(folder), ns, skip_dirs=skip))
        ts["fingerprint"] = fp  # only after the import worked: a failed import is retried
        ts.pop("import_retry_after", None)
        return result, False
    except Exception as exc:  # noqa: BLE001 - the export is already saved; report the import honestly
        ts["import_retry_after"] = time.time() + 1800  # retry every 30 minutes, not every pass
        return {"error": f"{type(exc).__name__}: {str(exc)[:200]}"}, True
    finally:
        use_tenant(None)


def one_pass() -> dict:
    v = vault.ensure()
    state_file = v / ".provenant" / "state.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    out: dict = {"export": vault.export(vault=v)}
    attention = []
    for tenant in vault.tenant_dirs(v):  # "default" first in the output keeps the old memory_in key
        result, bad = _import_tenant(v, state, tenant)
        if tenant == "default":
            out["memory_in"] = result
        else:
            out.setdefault("tenants", {})[tenant] = result
        if bad:
            attention.append(tenant)
    if attention:
        out["needs_attention"] = True
    state["needs_attention"] = bool(attention)
    state["detail"] = f"memory import needs attention for: {', '.join(attention)}" if attention else "all in step"
    state["last_pass"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    tmp = state_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1), encoding="utf-8")
    tmp.replace(state_file)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--once", action="store_true")
    g.add_argument("--watch", type=int, metavar="SECONDS")
    a = ap.parse_args()
    lock = FileLock(str(vault.ensure() / ".provenant" / "sync.lock"))
    while True:
        try:
            with lock.acquire(timeout=1):
                result = one_pass()
                print(json.dumps(result, default=str))
                if result.get("needs_attention") and not a.watch:
                    return 2  # the scheduler shows exit code 2 as "needs attention", not "failed"
        except Timeout:
            print(json.dumps({"skipped": "another vault sync is running"}))
        except Exception as exc:  # noqa: BLE001 - one clear line; the scheduler marks the job failed
            print(json.dumps({"error": f"{type(exc).__name__}: {str(exc)[:300]}"}))
            if not a.watch:
                return 1
        if not a.watch:
            return 0
        time.sleep(max(30, a.watch))


if __name__ == "__main__":
    sys.exit(main())
