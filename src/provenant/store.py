"""Local state in one SQLite file (artifacts/provenant_state.db): evidence bundles, decision tickets,
an epoch-versioned evidence cache, memory-sync jobs and MCP usage telemetry.

Cache keys include corpus_epoch and policy_epoch; any memory sync or policy upload bumps an epoch, so a stale
decision can never be served from cache.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import threading
import time
import uuid
from contextvars import ContextVar, Token
from pathlib import Path
from typing import Any

from .config import ROOT

DB_PATH = ROOT / "artifacts" / "provenant_state.db"
DISPOSITIONS = (
    "CLOSE_FALSE_POSITIVE",
    "ENHANCED_MONITORING",
    "ESCALATE_REGULATORY_LEGAL",
    "REJECT_OR_EXIT",
    "APPROVE_RELEASE",  # the reviewer approves the draft answer for release
)

# Tenant = one person's memory and queue. No sign-in: the id comes from env PROVENANT_USER (stdio MCP) or the
# X-Provenant-User header (HTTP MCP, API). It separates data; it is not an access control.
_TENANT = ContextVar[str | None]("provenant_tenant", default=None)


def clean_tenant(raw: Any) -> str:
    """Lower-case, keep [a-z0-9_-], at most 40 characters; anything left empty becomes "default"."""
    return re.sub(r"[^a-z0-9_-]", "", str(raw or "").strip().lower())[:40] or "default"


def current_tenant() -> str:
    return _TENANT.get() or clean_tenant(os.environ.get("PROVENANT_USER"))


def use_tenant(raw: Any) -> Token[str | None]:
    """Bind the tenant for this task/thread. None or "" falls back to PROVENANT_USER, then "default"."""
    return _TENANT.set(clean_tenant(raw) if raw else None)


_TENANT_SQL = "COALESCE(json_extract(data,'$.tenant'),'default')"
_SCHEMA = """
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bundles (id TEXT PRIMARY KEY, created REAL, question TEXT, mode TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS tickets (id TEXT PRIMARY KEY, created REAL, status TEXT, bundle_id TEXT,
  risk_tier TEXT, rules TEXT, summary TEXT, data TEXT, disposition TEXT, reviewer TEXT, rationale TEXT,
  decided REAL);
CREATE TABLE IF NOT EXISTS cache (k TEXT PRIMARY KEY, created REAL, hits INTEGER DEFAULT 0, data TEXT);
CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, created REAL, kind TEXT, target TEXT, status TEXT,
  detail TEXT);
CREATE TABLE IF NOT EXISTS memory_docs (sha TEXT PRIMARY KEY, source TEXT, path TEXT, title TEXT,
  added REAL, text TEXT, tenant TEXT DEFAULT 'default');
CREATE TABLE IF NOT EXISTS usage (ts REAL, tool TEXT, status TEXT, ms REAL, packet_tokens INTEGER,
  rag_tokens INTEGER, llm_tokens INTEGER, cache_hit INTEGER);
"""


class Store:
    def __init__(self, path: Path = DB_PATH) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False, timeout=30)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(_SCHEMA)
            cols = {r[1] for r in self._db.execute("PRAGMA table_info(usage)")}
            if "compute_tier" not in cols:  # migrate state files made before compute tiers existed
                self._db.execute("ALTER TABLE usage ADD COLUMN compute_tier TEXT DEFAULT ''")
            if "tenant" not in cols:
                self._db.execute("ALTER TABLE usage ADD COLUMN tenant TEXT DEFAULT 'default'")
            if "tenant" not in {r[1] for r in self._db.execute("PRAGMA table_info(memory_docs)")}:
                self._db.execute("ALTER TABLE memory_docs ADD COLUMN tenant TEXT DEFAULT 'default'")
            self._db.execute("PRAGMA journal_mode=WAL")

    def _x(self, sql: str, args: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        with self._lock:
            cur = self._db.execute(sql, args)
            rows = cur.fetchall()
            self._db.commit()
            return rows

    # small kv (revision counters, last draft per bundle) -------------------------------------------------
    def kv_get(self, k: str) -> str | None:
        rows = self._x("SELECT v FROM kv WHERE k=?", (k,))
        return rows[0]["v"] if rows else None

    def kv_set(self, k: str, v: str) -> None:
        self._x("INSERT OR REPLACE INTO kv VALUES (?,?)", (k, v))

    # epochs -----------------------------------------------------------------------------------------------
    def epoch(self, name: str) -> int:
        rows = self._x("SELECT v FROM kv WHERE k=?", (f"epoch:{name}",))
        return int(rows[0]["v"]) if rows else 0

    def bump(self, name: str) -> int:
        n = self.epoch(name) + 1
        self._x("INSERT OR REPLACE INTO kv VALUES (?,?)", (f"epoch:{name}", str(n)))
        return n

    # evidence cache ---------------------------------------------------------------------------------------
    def cache_key(self, question: str, **parts: Any) -> str:
        norm = " ".join(question.lower().split())
        body = json.dumps(
            {"q": norm, **parts, "corpus": self.epoch("corpus"), "policy": self.epoch("policy")}, sort_keys=True
        )
        return hashlib.sha256(body.encode()).hexdigest()

    def cache_get(self, key: str) -> dict[str, Any] | None:
        rows = self._x("SELECT data FROM cache WHERE k=?", (key,))
        if not rows:
            return None
        self._x("UPDATE cache SET hits=hits+1 WHERE k=?", (key,))
        return json.loads(rows[0]["data"])

    def cache_put(self, key: str, data: dict[str, Any]) -> None:
        self._x("INSERT OR REPLACE INTO cache (k, created, data) VALUES (?,?,?)", (key, time.time(), json.dumps(data)))

    # bundles ----------------------------------------------------------------------------------------------
    def put_bundle(self, question: str, mode: str, data: dict[str, Any]) -> str:
        bid = "bnd_" + uuid.uuid4().hex[:16]
        self._x("INSERT INTO bundles VALUES (?,?,?,?,?)", (bid, time.time(), question, mode, json.dumps(data)))
        return bid

    def get_bundle(self, bid: str) -> dict[str, Any] | None:
        rows = self._x("SELECT * FROM bundles WHERE id=?", (bid,))
        if not rows:
            return None
        r = rows[0]
        return {"id": r["id"], "question": r["question"], "mode": r["mode"], **json.loads(r["data"])}

    # tickets ----------------------------------------------------------------------------------------------
    def open_ticket(
        self,
        bundle_id: str | None,
        tier: str,
        rules: list[str],
        summary: str,
        data: dict[str, Any],
        supersede: bool = False,
    ) -> str:
        """Open a ticket. With supersede, a revised draft replaces the earlier pending ticket of the same bundle.

        A watchlist sweep opens one ticket for each rule on one bundle, so it does not use supersede.
        """
        tid = "TKT-" + uuid.uuid4().hex[:10].upper()
        data = {**data, "tenant": data.get("tenant") or current_tenant()}
        now = time.time()
        with self._lock:
            if bundle_id and supersede:  # one ticket for each question, not one for each draft
                self._db.execute(
                    "UPDATE tickets SET status='VOID', disposition='VOID_SUPERSEDED', reviewer='system', "
                    "rationale=?, decided=? WHERE bundle_id=? AND status='PENDING'",
                    (f"Superseded by {tid}: a revised draft for the same evidence bundle.", now, bundle_id),
                )
            self._db.execute(
                "INSERT INTO tickets (id, created, status, bundle_id, risk_tier, rules, summary, data) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (tid, now, "PENDING", bundle_id, tier, json.dumps(rules), summary[:500], json.dumps(data)),
            )
            self._db.commit()
        return tid

    @staticmethod
    def _ticket(r: sqlite3.Row) -> dict[str, Any]:
        t = {**dict(r), "rules": json.loads(r["rules"]), "data": json.loads(r["data"])}
        t["tenant"] = t["data"].get("tenant") or "default"
        t["waiting_hours"] = round(((r["decided"] or time.time()) - r["created"]) / 3600, 1)
        return t

    @staticmethod
    def _where(
        status: str | None, tenant: str | None, risk: str | None = None, rule: str | None = None, q: str | None = None
    ) -> tuple[str, list[Any]]:
        parts: list[tuple[str, Any]] = []
        if status:
            parts.append(("status=?", status))
        if tenant:
            parts.append((f"{_TENANT_SQL}=?", tenant))
        if risk:
            parts.append(("UPPER(risk_tier)=?", risk.upper()))
        if rule:
            parts.append(("rules LIKE ?", f'%"{rule}"%'))
        if q:
            like = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            parts.append(("summary LIKE ? ESCAPE '\\'", f"%{like}%"))
        return (" WHERE " + " AND ".join(p for p, _ in parts) if parts else ""), [a for _, a in parts]

    def tickets(
        self, status: str | None = "PENDING", limit: int = 100, tenant: str | None = None
    ) -> list[dict[str, Any]]:
        where, args = self._where(status, tenant)
        return [
            self._ticket(r)
            for r in self._x(f"SELECT * FROM tickets{where} ORDER BY created DESC LIMIT ?", (*args, limit))
        ]

    def query_tickets(
        self,
        status: str | None = "PENDING",
        risk: str | None = None,
        rule: str | None = None,
        q: str | None = None,
        tenant: str | None = None,
        limit: int = 50,
        offset: int = 0,
        oldest_first: bool = False,
    ) -> dict[str, Any]:
        """Filtered page plus facet counts. Counts ignore the risk and rule filters, so the chips stay usable."""
        where, args = self._where(status, tenant, risk, rule, q)
        total = self._x(f"SELECT COUNT(*) FROM tickets{where}", tuple(args))[0][0]
        order = "ASC" if oldest_first else "DESC"
        rows = self._x(
            f"SELECT * FROM tickets{where} ORDER BY created {order} LIMIT ? OFFSET ?", (*args, limit, offset)
        )
        fw, fargs = self._where(status, tenant, None, None, q)
        by_risk: dict[str, int] = {}
        by_rule: dict[str, int] = {}
        for r in self._x(f"SELECT risk_tier, rules FROM tickets{fw}", tuple(fargs)):
            by_risk[r["risk_tier"]] = by_risk.get(r["risk_tier"], 0) + 1
            for rid in json.loads(r["rules"]):
                by_rule[rid] = by_rule.get(rid, 0) + 1
        return {
            "items": [self._ticket(r) for r in rows],
            "total": total,
            "counts": {"by_risk": by_risk, "by_rule": by_rule},
        }

    def tenants(self) -> dict[str, dict[str, int]]:
        """tenant -> {"notes": memory docs, "waiting": pending tickets}, for tenants the state file knows."""
        out: dict[str, dict[str, int]] = {}
        for r in self._x("SELECT COALESCE(tenant,'default') AS t, COUNT(*) AS n FROM memory_docs GROUP BY t"):
            out.setdefault(r["t"], {"notes": 0, "waiting": 0})["notes"] = r["n"]
        for r in self._x(f"SELECT {_TENANT_SQL} AS t, COUNT(*) AS n FROM tickets WHERE status='PENDING' GROUP BY t"):
            out.setdefault(r["t"], {"notes": 0, "waiting": 0})["waiting"] = r["n"]
        return out

    def decide_ticket(self, tid: str, disposition: str, reviewer: str, rationale: str) -> dict[str, Any] | None:
        with self._lock:  # one conditional UPDATE: atomic even across processes sharing the SQLite file
            cur = self._db.execute(
                "UPDATE tickets SET status='DECIDED', disposition=?, reviewer=?, rationale=?, decided=? "
                "WHERE id=? AND status='PENDING'",
                (disposition, reviewer, rationale, time.time(), tid),
            )
            self._db.commit()
            won = cur.rowcount == 1
        if not won:
            rows = self._x("SELECT status FROM tickets WHERE id=?", (tid,))
            if not rows:
                return None
            raise ValueError(f"{tid} is already {rows[0]['status']}")
        return self._ticket(self._x("SELECT * FROM tickets WHERE id=?", (tid,))[0])

    def void_ticket(self, tid: str, reason: str) -> bool:
        """Withdraw a ticket that a system failure created (not a human disposition). Only PENDING tickets."""
        with self._lock:
            cur = self._db.execute(
                "UPDATE tickets SET status='VOID', disposition='VOID_SYSTEM_FAILURE', reviewer='system', rationale=?, "
                "decided=? WHERE id=? AND status='PENDING'",
                (reason, time.time(), tid),
            )
            self._db.commit()
            return cur.rowcount == 1

    # memory -----------------------------------------------------------------------------------------------
    @staticmethod
    def _doc_sha(text: str) -> str:
        """Same note text in two tenants stays two documents: the hash includes the tenant (not for "default")."""
        t = current_tenant()
        return hashlib.sha256((text if t == "default" else f"{t}\0{text}").encode("utf-8")).hexdigest()

    def has_memory_doc(self, text: str) -> bool:
        return bool(self._x("SELECT 1 FROM memory_docs WHERE sha=?", (self._doc_sha(text),)))

    def add_memory_doc(self, source: str, path: str, title: str, text: str) -> bool:
        sha = self._doc_sha(text)
        if self._x("SELECT 1 FROM memory_docs WHERE sha=?", (sha,)):
            return False
        self._x(
            "INSERT INTO memory_docs (sha, source, path, title, added, text, tenant) VALUES (?,?,?,?,?,?,?)",
            (sha, source, path, title, time.time(), text, current_tenant()),
        )
        return True

    def memory_docs(self, tenant: str | None = None) -> list[dict[str, Any]]:
        where, args = (" WHERE COALESCE(tenant,'default')=?", (tenant,)) if tenant else ("", ())
        return [
            dict(r)
            for r in self._x(
                "SELECT sha, source, path, title, added, text, COALESCE(tenant,'default') AS tenant "
                f"FROM memory_docs{where}",
                args,
            )
        ]

    def job(self, kind: str, target: str) -> str:
        jid = "job_" + uuid.uuid4().hex[:12]
        self._x("INSERT INTO jobs VALUES (?,?,?,?,?,?)", (jid, time.time(), kind, target, "RUNNING", "{}"))
        return jid

    def finish_job(self, jid: str, status: str, detail: dict[str, Any]) -> None:
        self._x("UPDATE jobs SET status=?, detail=? WHERE id=?", (status, json.dumps(detail), jid))

    def jobs(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self._x("SELECT * FROM jobs ORDER BY created DESC LIMIT ?", (limit,))
        return [{**dict(r), "detail": json.loads(r["detail"])} for r in rows]

    def recent_usage(self, limit: int = 25) -> list[dict[str, Any]]:
        rows = self._x("SELECT ts, tool, status, ms FROM usage ORDER BY ts DESC LIMIT ?", (limit,))
        return [dict(r) for r in rows]

    def waiting_signoffs(self) -> tuple[int, float | None]:
        rows = self._x("SELECT created FROM tickets WHERE status='PENDING'")
        if not rows:
            return 0, None
        return len(rows), round((time.time() - min(r["created"] for r in rows)) / 3600, 1)

    # usage telemetry --------------------------------------------------------------------------------------
    def log_usage(
        self,
        tool: str,
        status: str,
        ms: float,
        packet_tokens: int = 0,
        rag_tokens: int = 0,
        llm_tokens: int = 0,
        cache_hit: bool = False,
        compute_tier: str = "",
    ) -> None:
        self._x(
            "INSERT INTO usage (ts, tool, status, ms, packet_tokens, rag_tokens, llm_tokens, cache_hit, compute_tier, "
            "tenant) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                time.time(),
                tool,
                status,
                ms,
                packet_tokens,
                rag_tokens,
                llm_tokens,
                int(cache_hit),
                compute_tier,
                current_tenant(),
            ),
        )

    def usage_summary(self) -> dict[str, Any]:
        rows = self._x("SELECT tool, status, ms, packet_tokens, rag_tokens, llm_tokens, cache_hit FROM usage")
        n = len(rows)
        zero = sum(1 for r in rows if r["llm_tokens"] == 0)
        hits = [r["ms"] for r in rows if r["cache_hit"]]
        cold = [r["ms"] for r in rows if not r["cache_hit"] and r["tool"] == "provenant_prepare_evidence"]

        def p50(xs: list[float]) -> float | None:
            return round(sorted(xs)[len(xs) // 2], 1) if xs else None

        by_status: dict[str, int] = {}
        for r in rows:
            by_status[r["status"]] = by_status.get(r["status"], 0) + 1
        saved = sum(max(0, r["rag_tokens"] - r["packet_tokens"]) for r in rows if r["rag_tokens"])
        return {
            "total_calls": n,
            "zero_llm_token_calls": zero,
            "by_status": by_status,
            "cache_hits": len(hits),
            "cache_hit_rate_pct": round(100 * len(hits) / n, 1) if n else 0.0,
            "warm_p50_ms": p50(hits),
            "cold_p50_ms": p50(cold),
            "prompt_tokens_saved_vs_rag": saved,
            "corpus_epoch": self.epoch("corpus"),
            "policy_epoch": self.epoch("policy"),
        }
