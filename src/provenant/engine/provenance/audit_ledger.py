"""Atomic, monotonic, SHA-256 hash-chained audit ledger for AssessmentBundle decisions."""

from __future__ import annotations

import hashlib
import json
import os
import threading
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from .verdict import AssessmentBundle

GENESIS_HASH = "0" * 64


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class LedgerRecord(BaseModel):
    """Single immutable record in the SHA-256 audit chain."""

    seq: int
    bundle_id: str
    target_id: str
    evaluated_at: str
    gate: str
    policy_pack_ref: str
    policy_pack_sha256: str
    bundle_sha256: str
    prev_hash: str
    record_hash: str
    bundle: dict[str, Any]


class AtomicAuditLedger:
    """Append-only hash-chained JSONL audit store with cross-thread locking and tamper detection."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _read_records_unlocked(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        rows: list[dict[str, Any]] = []
        raw = self.path.read_text(encoding="utf-8")
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
        return rows

    @staticmethod
    def _compute_record_hash(
        *,
        seq: int,
        bundle_id: str,
        target_id: str,
        evaluated_at: str,
        gate: str,
        policy_pack_ref: str,
        policy_pack_sha256: str,
        bundle_sha256: str,
        prev_hash: str,
    ) -> str:
        envelope = {
            "seq": seq,
            "bundle_id": bundle_id,
            "target_id": target_id,
            "evaluated_at": evaluated_at,
            "gate": gate,
            "policy_pack_ref": policy_pack_ref,
            "policy_pack_sha256": policy_pack_sha256,
            "bundle_sha256": bundle_sha256,
            "prev_hash": prev_hash,
        }
        return _sha256_text(_canonical_json(envelope))

    def append(self, bundle: AssessmentBundle, *, expected_seq: int | None = None) -> LedgerRecord:
        """Append a bundle atomically with monotonic sequence check and SHA-256 chain link."""
        with self._lock:
            existing = self._read_records_unlocked()
            next_seq = len(existing) + 1
            if expected_seq is not None and expected_seq != next_seq:
                raise RuntimeError(f"Optimistic lock conflict: expected seq {expected_seq}, actual {next_seq}")

            prev_hash = existing[-1]["record_hash"] if existing else GENESIS_HASH
            if existing:
                # Never append onto a corrupted tip.
                chain_status = self.verify_chain()
                if not chain_status["ok"]:
                    raise RuntimeError(f"Cannot append to corrupted audit ledger: {chain_status['errors']}")

            bundle_dict = bundle.model_dump(mode="json")
            bundle_sha256 = _sha256_text(_canonical_json(bundle_dict))
            pack_ref = f"{bundle.policy_pack_id}@{bundle.policy_pack_version}"
            rec_hash = self._compute_record_hash(
                seq=next_seq,
                bundle_id=bundle.bundle_id,
                target_id=bundle.target_id,
                evaluated_at=bundle.evaluated_at,
                gate=bundle.gate,
                policy_pack_ref=pack_ref,
                policy_pack_sha256=bundle.policy_pack_sha256,
                bundle_sha256=bundle_sha256,
                prev_hash=prev_hash,
            )
            record = LedgerRecord(
                seq=next_seq,
                bundle_id=bundle.bundle_id,
                target_id=bundle.target_id,
                evaluated_at=bundle.evaluated_at,
                gate=bundle.gate,
                policy_pack_ref=pack_ref,
                policy_pack_sha256=bundle.policy_pack_sha256,
                bundle_sha256=bundle_sha256,
                prev_hash=prev_hash,
                record_hash=rec_hash,
                bundle=bundle_dict,
            )
            line = record.model_dump_json() + "\n"
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(line)
                fh.flush()
                os.fsync(fh.fileno())
            return record

    def list_bundles(
        self,
        *,
        cursor: int = 0,
        limit: int = 50,
        target_id: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            rows = self._read_records_unlocked()
        if target_id:
            rows = [r for r in rows if r.get("target_id") == target_id]
        # Return newest first with deterministic cursor offset
        rows = list(reversed(rows))
        total = len(rows)
        start = max(0, cursor)
        end = min(total, start + max(1, min(limit, 500)))
        items = rows[start:end]
        next_cursor = end if end < total else None
        return {"items": items, "total": total, "cursor": start, "next_cursor": next_cursor}

    def get_bundle(self, bundle_id: str) -> LedgerRecord | None:
        with self._lock:
            for row in self._read_records_unlocked():
                if row.get("bundle_id") == bundle_id:
                    return LedgerRecord.model_validate(row)
        return None

    def verify_chain(self) -> dict[str, Any]:
        """Verify entire ledger hash chain, bundle digests, and monotonic sequences."""
        with self._lock:
            try:
                rows = self._read_records_unlocked()
            except json.JSONDecodeError as exc:
                return {"ok": False, "records": 0, "tip_hash": GENESIS_HASH, "errors": [f"Malformed JSON: {exc}"]}

        errors: list[str] = []
        expected_prev = GENESIS_HASH
        for idx, row in enumerate(rows, start=1):
            seq = row.get("seq")
            if seq != idx:
                errors.append(f"Row {idx}: expected seq {idx}, got {seq}")
            if row.get("prev_hash") != expected_prev:
                errors.append(f"Seq {seq}: prev_hash mismatch")
            bundle_dict = row.get("bundle")
            if not isinstance(bundle_dict, dict):
                errors.append(f"Seq {seq}: missing bundle object")
                expected_prev = str(row.get("record_hash", ""))
                continue
            actual_bundle_sha = _sha256_text(_canonical_json(bundle_dict))
            if actual_bundle_sha != row.get("bundle_sha256"):
                errors.append(f"Seq {seq}: bundle_sha256 mismatch (tampered payload)")
            expected_rec_hash = self._compute_record_hash(
                seq=int(row.get("seq", 0)),
                bundle_id=str(row.get("bundle_id", "")),
                target_id=str(row.get("target_id", "")),
                evaluated_at=str(row.get("evaluated_at", "")),
                gate=str(row.get("gate", "")),
                policy_pack_ref=str(row.get("policy_pack_ref", "")),
                policy_pack_sha256=str(row.get("policy_pack_sha256", "")),
                bundle_sha256=actual_bundle_sha,
                prev_hash=str(row.get("prev_hash", "")),
            )
            if expected_rec_hash != row.get("record_hash"):
                errors.append(f"Seq {seq}: record_hash mismatch")
            expected_prev = str(row.get("record_hash", ""))

        return {
            "ok": len(errors) == 0,
            "records": len(rows),
            "tip_hash": expected_prev,
            "errors": errors,
        }

    def verify_bundle(self, bundle_id: str) -> dict[str, Any]:
        """Verify a specific bundle's digest and full causal chain integrity up to that entry."""
        chain = self.verify_chain()
        rec = self.get_bundle(bundle_id)
        if rec is None:
            return {"ok": False, "found": False, "bundle_id": bundle_id, "errors": ["Bundle not found"]}
        bundle_ok = _sha256_text(_canonical_json(rec.bundle)) == rec.bundle_sha256
        return {
            "ok": bool(chain["ok"] and bundle_ok),
            "found": True,
            "bundle_id": rec.bundle_id,
            "seq": rec.seq,
            "bundle_sha256": rec.bundle_sha256,
            "record_hash": rec.record_hash,
            "prev_hash": rec.prev_hash,
            "chain_records": chain["records"],
            "errors": chain["errors"],
        }
