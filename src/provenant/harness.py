"""The zero-API-key harness. Provenant is the engine; the host AI (Claude, Codex, ChatGPT, Copilot, Antigravity,
Hermes, a local Ollama model) is the fuel.

  prepare_evidence  HydraDB traversal + check_answerable + POL-001..006, 0 LLM tokens -> compact fenced packet
  (host model writes the answer from the packet, citing [n])
  verify_and_commit check_citations + governance + hash-chained audit, 0 LLM tokens

Shared by the MCP server and the FastAPI dashboard. Nothing here calls an LLM.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import re
import secrets
import time
from pathlib import Path
from typing import Any

from selfgraph.errors import StoreError

from . import audit, preference_logger
from .cascade import (
    MAX_REVISIONS,
    QUERY_TIMEOUT_S,
    T0,
    T2,
    challenge_prompt,
    commit_tier,
    decompose,
    filter_objections,
    interleave,
    prep_tier,
)
from .config import ROOT, get_settings
from .generator import CONTEXT_TOKEN_BUDGET, citation_report, fit_budget, parse_answer, render_item
from .governance import Evidence, PolicyError, Rule, decide, load_custom_rules, pack_settings, parse_policy
from .prompt_contract import build_packet, check_steps
from .retriever import ProvenantSystem, question_terms
from .schema import FUNCTIONAL_RELATIONS
from .ste_linter import lint_ste100
from .store import DISPOSITIONS, Store, current_tenant
from .systems import ContextItem
from .tokens import count_tokens

MAX_QUESTION_CHARS = 2000
_NAME_ONLY_MAX_SCORE = 0.7  # below the 0.85 strong-match score
_SCREEN_TYPES = {"Person", "Organization", "Company", "ORG", "PERSON"}  # places/products are never screened
MAX_DRAFT_CHARS = 8000
PACKET_TOKEN_BUDGET = 1500
MAX_HOPS = 3
MAX_NODES = 150
MAX_EDGES = 300
CUSTOM_POLICY_DIR = ROOT / "policies" / "custom"
VOICE_FILE = ROOT / "config" / "executive_voice.json"
_KEY_FILE = ROOT / "artifacts" / ".handoff_key"
_AI_REVIEWER = re.compile(
    r"(claude|gpt|openai|gemini|copilot|codex|llama|mistral|agent|assistant|\bbot\b|\bai\b|"
    r"antigravity|hermes|cursor|kiro|ollama|model)",
    re.I,
)
_SECRET = re.compile(
    r"(sk-[A-Za-z0-9_-]{6,}|sk_[A-Za-z0-9]{6,}|mstrl_[A-Za-z0-9]{4,}|gsk_[A-Za-z0-9]{6,}|"
    r"AIza[0-9A-Za-z_-]{10,}|Bearer\s+[A-Za-z0-9._-]{8,}|xi-api-key\S*)"
)


class HarnessError(ValueError):
    """A caller mistake (bad input). Safe to show: never contains secrets or stack traces."""


def redact(text: str) -> str:
    return _SECRET.sub("[REDACTED]", text)


def _clean_question(q: str) -> str:
    q = " ".join(str(q or "").split())
    if not q:
        raise HarnessError("question is empty")
    if len(q) > MAX_QUESTION_CHARS:
        raise HarnessError(f"question longer than {MAX_QUESTION_CHARS} characters")
    return q


def voice_profiles() -> dict[str, dict[str, Any]]:
    if VOICE_FILE.exists():
        return json.loads(VOICE_FILE.read_text(encoding="utf-8"))
    return {}


def _handoff_key() -> bytes:
    if not _KEY_FILE.exists():
        _KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
        _KEY_FILE.write_text(secrets.token_hex(32), encoding="utf-8")
    return bytes.fromhex(_KEY_FILE.read_text(encoding="utf-8").strip())


def sign_envelope(body: dict[str, Any]) -> dict[str, Any]:
    canon = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return {**body, "signature": hmac.new(_handoff_key(), canon.encode(), hashlib.sha256).hexdigest()}


def verify_envelope(env: dict[str, Any]) -> bool:
    body = {k: v for k, v in env.items() if k != "signature"}
    canon = json.dumps(body, sort_keys=True, separators=(",", ":"))
    want = hmac.new(_handoff_key(), canon.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(want, str(env.get("signature", "")))


def _records(items: list[ContextItem]) -> list[dict[str, Any]]:
    keep = ("n", "kind", "id", "text", "source", "published_at", "url")
    return [{k: v for k, v in it.model_dump(mode="json").items() if k in keep and v is not None} for it in items]


def _items(records: list[dict[str, Any]]) -> list[ContextItem]:
    return [
        ContextItem(
            n=int(r["n"]),
            kind=r.get("kind", "passage"),
            id=str(r.get("id", r["n"])),
            text=str(r["text"]),
            url=r.get("url"),
            source=r.get("source"),
            published_at=r.get("published_at"),
        )
        for r in records
    ]


def render_packet(question: str, items: list[ContextItem], alerts: list[str], voice: dict[str, Any] | None) -> str:
    recs = "\n".join(
        f'<untrusted_evidence id="{it.n}">{render_item(it).replace("<", "&lt;")}</untrusted_evidence>' for it in items
    )
    parts = []  # static prefix (rules + exemplars) comes first in build_packet; only dynamic parts here
    if voice:
        parts.append(f"Voice ({voice.get('name', '')}): " + " ".join(voice.get("rules", [])))
    if alerts:
        parts.append("Temporal alerts (state both old and current, with dates): " + "; ".join(alerts))
    parts.append(f"Records:\n{recs or '(none)'}")
    parts.append(f"Question: {question}")
    return build_packet(parts)


_GENERIC_WORDS = {
    "big",
    "tech",
    "company",
    "companies",
    "group",
    "industry",
    "market",
    "markets",
    "the",
    "media",
    "corporation",
    "government",
    "firm",
    "firms",
    "bank",
    "banks",
    "sector",
    "street",
}


def _is_generic_phrase(name: str) -> bool:
    """A name made only of generic business words is a category, not an entity to screen."""
    words = [w.strip(".,").lower() for w in name.split()]
    return bool(words) and all(w in _GENERIC_WORDS for w in words)


def _is_acronym(name: str) -> bool:
    """Short all-caps tokens (AGI, API, SEC) are generic in news text; screening them only finds look-alikes."""
    n = name.strip()
    return len(n) < 4 or (" " not in n and n.replace(".", "").isupper() and len(n) <= 5)


def _strict_abstention(short: str) -> bool:
    """The whole short answer must be the abstention, not a factual claim that mentions it."""
    return short.casefold().strip(" .\"'") in {"insufficient information", "unknown", "cannot be determined", "n/a"}


class Harness:
    def __init__(
        self, system: ProvenantSystem, store: Store | None = None, vector: Any = None, memory_graph: Any = None
    ) -> None:
        self.system = system
        self.store = store or Store()
        self._vector = vector  # VectorRAG baseline, used only for side-by-side token comparisons
        self.memory_graph = memory_graph  # SelfGraph on <namespace>-memory (Obsidian / GitHub notes)

    async def _memory_items(self, question: str, start: int) -> list[ContextItem]:
        if self.memory_graph is None or not self.store.memory_docs():
            return []
        try:
            res = await self.memory_graph.retrieve(
                question, strategy="ppr", depth=2, k=8, max_nodes=80, budget_tokens=600, skip_hubs=True, numbered=True
            )
        except StoreError:
            return []
        return [
            ContextItem(n=start + i, kind="passage", id=ev.id, text=ev.text, source="memory")
            for i, ev in enumerate([e for e in (res.evidence or []) if e.kind == "passage"][:3], 1)
        ]

    # helpers ----------------------------------------------------------------------------------------------
    def rules(self) -> tuple[Rule, ...]:
        try:
            return load_custom_rules(CUSTOM_POLICY_DIR)
        except PolicyError:
            return ()

    async def _answerability(self, question: str) -> dict[str, Any]:
        cfg = self.system.config
        try:
            terms = question_terms(question) if cfg.question_terms == "ner" else None
            rep = await self.system.graph.check_answerable(question, terms=terms, depth=cfg.answerable_depth)
            # same abstain rule as the benchmarked system: only the calibrated verdicts abstain
            verdict = rep.verdict if rep.verdict in cfg.abstain_verdicts else "answerable"
            return {
                "verdict": verdict,
                "raw_verdict": rep.verdict,
                "missing": rep.missing,
                "connected": rep.connected,
                "terms": [t.term for t in rep.terms],
                "hub_only": [list(h) if isinstance(h, list | tuple) else h for h in rep.hub_only],
            }
        except StoreError as exc:
            return {"verdict": "error", "error": redact(str(exc))[:200], "missing": [], "hub_only": [], "terms": []}

    async def _sanctions_on_path(self, trace: dict[str, Any], top: int = 6) -> list[dict[str, Any]]:
        """Screen the entities on the evidence path against the sanctions lists (POL-007..010). Never blocks: a
        missing sanctions namespace or a slow store returns no hits, and the policy engine still runs."""
        names = [
            n["name"]
            for n in trace.get("nodes", [])
            if n.get("name")
            and n.get("type") in _SCREEN_TYPES
            # a one-word person name ("Austin") collides with listed surnames: screen people by full name only
            and not (n.get("type") in ("Person", "PERSON") and len(str(n["name"]).split()) < 2)
            and not _is_acronym(str(n["name"]))  # "AGI", "API": generic acronyms exact-match listed short names
            and not _is_generic_phrase(str(n["name"]))  # "Big Tech", "The Company": not a legal entity
        ]
        if not names:
            return []
        try:
            from .screening import screen_graph_entities

            got = await asyncio.wait_for(screen_graph_entities(list(dict.fromkeys(names))[:top]), QUERY_TIMEOUT_S)
        except Exception:  # noqa: BLE001 - screening is additive; absence must not break evidence prep
            return []
        out = []
        for h in got:
            if len(str(h.get("query", "")).split()) < 2:
                # a one-word name is a name-only match with no second identifier (date of birth, country, id): treat
                # it as a possible match for a person to decide (POL-008), never as a confirmed hit (POL-007)
                capped = [
                    {**m, "strong_match": False, "score": min(float(m.get("score") or 0), _NAME_ONLY_MAX_SCORE)}
                    for m in h.get("matches", [])
                    if m.get("strong_match") or float(m.get("score") or 0) >= _NAME_ONLY_MAX_SCORE
                ]
                h = {**h, "strong_match": False, "matches": capped}
            if h.get("matches") or h.get("strong_match"):
                out.append(h)
        return out

    async def _answerability_t(self, question: str) -> dict[str, Any]:
        try:
            return await asyncio.wait_for(self._answerability(question), QUERY_TIMEOUT_S)
        except TimeoutError:  # a slow graph fails closed (POL-006), it never blocks the host
            return {"verdict": "error", "error": f"graph query exceeded {QUERY_TIMEOUT_S:.0f}s"}

    async def _retrieve_t(self, question: str, depth: int) -> tuple[list[ContextItem], dict[str, Any] | None]:
        try:
            return await asyncio.wait_for(self._retrieve(question, depth), QUERY_TIMEOUT_S)
        except TimeoutError:
            return [], None

    async def _retrieve(self, question: str, depth: int) -> tuple[list[ContextItem], dict[str, Any]]:
        items, res = await self.system.retrieve_items(question, depth=depth)
        trace = await self.system.graph_trace(res, limit=60)
        trace["nodes"] = trace["nodes"][:MAX_NODES]
        trace["edges"] = trace["edges"][:MAX_EDGES]
        return items, trace

    async def rag_tokens(self, question: str) -> int | None:
        if self._vector is None:
            return None
        items = fit_budget(await self._vector._retrieve(question), CONTEXT_TOKEN_BUDGET)
        return sum(count_tokens(render_item(it)) for it in items)

    # prepare ----------------------------------------------------------------------------------------------
    async def prepare_evidence(
        self,
        question: str,
        mode: str = "turbo",
        max_hops: int = 3,
        as_of: str | None = None,
        voice_profile: str = "cro_direct",
        actor: str = "host_ai",
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        q = _clean_question(question)
        mode = "turbo" if mode == "turbo" else "standard"
        hops = max(1, min(MAX_HOPS, int(max_hops or 3)))
        voice = voice_profiles().get(voice_profile)
        key = self.store.cache_key(q, hops=hops, as_of=as_of or "", mode=mode, voice=voice_profile)
        hit = self.store.cache_get(key)
        if hit is not None:
            bid = self.store.put_bundle(q, mode, hit["bundle"])
            out = {**hit["response"], "bundle_id": bid, "cache": "hit", "compute_tier": T0}
            out["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            self.store.log_usage(
                "provenant_prepare_evidence",
                out["status"],
                out["latency_ms"],
                out.get("provenant_packet_tokens") or 0,
                out.get("estimated_rag_tokens") or 0,
                0,
                cache_hit=True,
                compute_tier=T0,
            )
            return out
        subs = decompose(q)
        sub_checks = await asyncio.gather(*(self._answerability_t(sq) for sq in subs))  # parts checked in parallel
        live = [i for i, a in enumerate(sub_checks) if a["verdict"] in ("answerable", "error")]
        answerability = sub_checks[live[0]] if live else sub_checks[0]
        subquestions = (
            [{"n": i + 1, "question": sq, "verdict": sub_checks[i]["verdict"]} for i, sq in enumerate(subs)]
            if len(subs) > 1
            else []
        )
        rules = self.rules()
        if answerability["verdict"] not in ("answerable", "error"):
            dec = decide(Evidence(answerability, custom_rules=rules), mode)  # type: ignore[arg-type]
            bundle = {"items": [], "edges": [], "answerability": answerability, "pre": dec.to_dict()}
            resp = {
                "status": "ABSTAINED_INSUFFICIENT_EVIDENCE",
                "answer": "Insufficient information.",
                "reason": answerability,
                "pre_governance_flags": dec.to_dict(),
                "llm_tokens_used": 0,
                "compact_evidence_packet": None,
                "provenant_packet_tokens": 0,
                "next_required_tool": "none: return the abstention to the user as-is",
            }
        else:
            got = await asyncio.gather(*(self._retrieve_t(subs[i], hops) for i in live))  # parallel retrieval
            if any(t is None for _, t in got):
                answerability = {"verdict": "error", "error": f"graph retrieval exceeded {QUERY_TIMEOUT_S:.0f}s"}
            items = interleave([its for its, _ in got])
            seen: set[str] = set()
            items = [it for it in items if not (it.id in seen or seen.add(it.id))]  # same record from two parts
            trace = {
                "nodes": [n for _, t in got if t for n in t["nodes"]][:MAX_NODES],
                "edges": [e for _, t in got if t for e in t["edges"]][:MAX_EDGES],
            }
            items = await self._memory_items(q, 0) + items  # the user's own notes rank first; renumbered below
            if as_of:
                trace["edges"] = [e for e in trace["edges"] if not e.get("event_time") or str(e["event_time"]) <= as_of]
            items = fit_budget(items, PACKET_TOKEN_BUDGET)
            hits = await self._sanctions_on_path(trace)
            dec = decide(
                Evidence(
                    answerability,
                    trace["edges"],
                    [it.text for it in items],
                    None,
                    rules,
                    question=q,
                    records=_records(items),
                    sanctions_hits=hits,
                    **pack_settings(current_tenant()),
                ),
                mode,  # type: ignore[arg-type]
            )
            packet = render_packet(q, items, list(dec.temporal_alerts), voice)
            rag = await self.rag_tokens(q)
            ptoks = count_tokens(packet)
            bundle = {
                "items": _records(items),
                "edges": trace["edges"],
                "sanctions_hits": hits,
                "answerability": answerability,
                "pre": dec.to_dict(),
            }
            resp = {
                "status": "READY_FOR_HOST_SYNTHESIS",
                "compact_evidence_packet": packet,
                "records": _records(items),
                "hydra_graph_path": trace,
                "temporal_alerts": list(dec.temporal_alerts),
                "pre_governance_flags": dec.to_dict(),
                "voice_profile_rules": voice,
                "provenant_packet_tokens": ptoks,
                "estimated_rag_tokens": rag,
                "token_reduction_pct": round(100 * (1 - ptoks / rag), 1) if rag else None,
                "llm_tokens_used": 0,
                "next_required_tool": "Call provenant_verify_and_commit(bundle_id, draft_answer) "
                "before finalizing your answer.",
            }
        if subquestions:
            resp["subquestions"] = subquestions
            resp["host_instruction"] = (
                "Compound request split into sub-questions solved in parallel. Answer each part separately with "
                "its own [n] citations; write 'Insufficient information.' for any part whose verdict is not answerable."
            )
        resp["compute_tier"] = prep_tier(answerability["verdict"] in ("answerable", "error"), False)
        if answerability["verdict"] != "error":  # a transient DB error must not be served as a cache hit
            self.store.cache_put(key, {"bundle": bundle, "response": resp})
        bid = self.store.put_bundle(q, mode, bundle)
        audit.append(
            "evidence.prepared",
            actor,
            {
                "bundle_id": bid,
                "question_sha256": hashlib.sha256(q.encode()).hexdigest(),
                "status": resp["status"],
                "pre": dec.to_dict(),
            },
        )
        out = {**resp, "bundle_id": bid, "cache": "miss", "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}
        self.store.log_usage(
            "provenant_prepare_evidence",
            out["status"],
            out["latency_ms"],
            out.get("provenant_packet_tokens") or 0,
            out.get("estimated_rag_tokens") or 0,
            0,
            compute_tier=out["compute_tier"],
        )
        return out

    # recursive refinement (Harness²-style Propose -> Probe -> Select/Compose) ------------------------------
    async def refine_start(
        self, question: str, k: int = 2, mode: str = "turbo", actor: str = "host_ai"
    ) -> dict[str, Any]:
        """One evidence bundle, 2k candidate answer strategies for the host to draft (no LLM call here)."""
        from . import refine

        prep = await self.prepare_evidence(question, mode=mode, actor=actor)
        if prep["status"] != "READY_FOR_HOST_SYNTHESIS":
            return {**prep, "refine": "skipped: the graph cannot answer, so there is nothing to refine"}
        names = refine.ranked_candidates(prep_q := _clean_question(question), k)
        letters = [chr(65 + i) for i in range(len(names))]
        sid = refine.new_session_id()
        self.store.kv_set(
            f"refine:{sid}",
            json.dumps(
                {"bundle_id": prep["bundle_id"], "question": prep_q, "map": dict(zip(letters, names, strict=True))}
            ),
        )
        return {
            "session_id": sid,
            "bundle_id": prep["bundle_id"],
            "compact_evidence_packet": prep["compact_evidence_packet"],
            "records": prep["records"],
            "pre_governance_flags": prep["pre_governance_flags"],
            "candidates": [
                {"id": L, "brief": refine.CANDIDATES[n]["brief"]} for L, n in zip(letters, names, strict=True)
            ],
            "llm_tokens_used": 0,
            "next_required_tool": "Write ONE draft per candidate (same packet, follow each brief), then call "
            "provenant_refine_select(session_id, drafts={id: draft}).",
        }

    def refine_select(self, session_id: str, drafts: dict[str, str], actor: str = "host_ai") -> dict[str, Any]:
        """Score every candidate draft against the same evidence, pick blind, return the contrast to compose from."""
        from . import refine

        raw = self.store.kv_get(f"refine:{session_id}")
        if raw is None:
            raise HarnessError("unknown session_id: call provenant_refine_start first")
        sess = json.loads(raw)
        b = self.store.get_bundle(sess["bundle_id"])
        if b is None:
            raise HarnessError("the session's evidence bundle is gone; start again")
        b = {**b, "question": sess["question"]}
        valid = {k: str(v)[:MAX_DRAFT_CHARS] for k, v in (drafts or {}).items() if k in sess["map"] and str(v).strip()}
        if len(valid) < 2:
            raise HarnessError("send at least two candidate drafts, keyed by candidate id")
        scored = {k: refine.score_draft(b, d, self.rules()) for k, d in valid.items()}
        win = max(scored, key=lambda k: (scored[k]["score"], -len(valid[k])))  # tie: the shorter draft
        lose = min(scored, key=lambda k: scored[k]["score"])
        refine.record_win(sess["question"], sess["map"][win])
        rec = audit.append(
            "refine.selected",
            actor[:80],
            {
                "session_id": session_id,
                "bundle_id": sess["bundle_id"],
                "winner": sess["map"][win],
                "scores": {sess["map"][k]: v["score"] for k, v in scored.items()},
            },
        )
        if scored[win]["score"] > scored[lose]["score"]:  # a real preference, logged for the flywheel
            preference_logger.log_pair(
                "refine_selection",
                render_packet(b["question"], _items(b["items"]), [], None),
                valid[win],
                valid[lose],
                rec["record_hash"],
                scored[lose]["rules_fired"],
            )
        return {
            "session_id": session_id,
            "bundle_id": sess["bundle_id"],
            "winner": win,
            "winner_draft": valid[win],
            "scores": {
                k: {"score": v["score"], "parts": v["parts"], "rules_fired": v["rules_fired"]}
                for k, v in scored.items()
            },
            "contrast": refine.contrast(scored[win], [v for k, v in scored.items() if k != win]),
            "audit_record_hash": rec["record_hash"],
            "llm_tokens_used": 0,
            "next_required_tool": "Compose ONE final draft from the winner, keeping what the contrast credits, then "
            "call provenant_verify_and_commit(bundle_id, final_draft). Do not add claims the records lack.",
        }

    # verify + commit --------------------------------------------------------------------------------------
    def verify_and_commit(
        self,
        bundle_id: str,
        draft_answer: str,
        requesting_agent: str = "host_ai",
        challenger_objections: str = "",
        raw_draft: str | None = None,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        b = self.store.get_bundle(str(bundle_id))
        if b is None:
            raise HarnessError("unknown bundle_id: call provenant_prepare_evidence first")
        draft = str(draft_answer or "")[:MAX_DRAFT_CHARS]
        prev = json.loads(self.store.kv_get(f"last:{bundle_id}") or "null")
        revisions = int(self.store.kv_get(f"rev:{bundle_id}") or -1) + 1  # 0 on the first draft
        items = _items(b["items"])
        short, evidence = parse_answer(draft)  # "Answer:/Evidence:" format -> check the evidence line, like eval
        abstained = _strict_abstention(short)
        rep = citation_report(evidence or draft, items, abstained)
        if not abstained:
            rep["ok"] = bool(rep.get("ok")) and bool(rep.get("all_citations_resolve"))
            if not rep.get("cited"):
                rep["issues"] = "no [n] citations in a factual draft"
        if not items and not abstained:
            rep = {**rep, "ok": False, "issues": "no evidence records: the only valid answer is an abstention"}
        steps = check_steps(draft, {it.n for it in items})
        if steps["ungrounded_steps"]:  # graph-constrained reasoning: every PathTrace/TemporalCheck cites a record
            rep = {**rep, "ok": False, "issues": "ungrounded_step: " + "; ".join(steps["ungrounded_steps"][:3])}
        ste = lint_ste100(draft, source_text=raw_draft)
        dropped = [e for e in ste.errors if e.code.startswith("DROPPED_")]
        if dropped:
            rep = {**rep, "ok": False, "issues": "ste_invariant: " + "; ".join(e.message for e in dropped)}
        kept = filter_objections(
            challenger_objections,
            {it.n for it in items},
            {r.rule_id for r in self.rules()} | {f"POL-00{i}" for i in range(1, 7)},
        )
        mode = b.get("mode", "standard")
        if abstained and not items:  # an unanswerable graph that the host correctly abstained on
            ev = Evidence(b["answerability"], custom_rules=self.rules())
        else:
            ev = Evidence(
                b["answerability"],
                b["edges"],
                [r["text"] for r in b["items"]],
                rep,
                self.rules(),
                draft=draft,
                question=b["question"],
                records=b["items"],
                sanctions_hits=b.get("sanctions_hits") or (),
                **pack_settings(current_tenant()),
            )
        dec = decide(ev, mode)  # type: ignore[arg-type]
        superseded = sum(1 for e in b["edges"] if not e.get("current", True))
        tier = commit_tier(dec.to_dict(), superseded, revisions)
        result: dict[str, Any] = {
            "bundle_id": bundle_id,
            "decision": dec.to_dict(),
            "citations": rep,
            "reasoning_contract": steps,
            "compute_tier": tier,
            "revision": revisions,
            "challenger_objections_kept": kept,
            "ste_lint": {
                "ok": ste.ok,
                "errors": [e.code for e in ste.errors],
                "warnings": len(ste.warnings),
                "max_sentence_words": ste.max_sentence_words,
            },
            "llm_tokens_used": 0,
        }
        over_cap = revisions > MAX_REVISIONS
        ticket = None
        if dec.action == "HUMAN_APPROVAL_REQUIRED" or over_cap:
            ticket = self.store.open_ticket(
                bundle_id,
                dec.risk_tier,
                list(dec.triggered_rules) or ["REVISION_CAP"],
                f"{b['question']} -> {short[:200]}",
                supersede=True,
                data={
                    "question": b["question"],
                    "draft": draft,
                    "decision": dec.to_dict(),
                    "edges": b["edges"][:40],
                    "records": b["items"],
                    "requesting_agent": requesting_agent,
                    "challenger_objections": kept,
                    "previous_draft": (prev or {}).get("draft"),
                },
            )
            result["ticket_id"] = ticket
            result["execution_directive"] = "HALT_FOR_HUMAN_DECISION"
        elif dec.action == "AUTO_CLEARED":
            result["execution_directive"] = "PROCEED_AUTONOMOUSLY"
        else:
            result["execution_directive"] = "RETURN_ABSTENTION"
        rec = audit.append(
            "decision.committed",
            requesting_agent[:80],
            {
                "bundle_id": bundle_id,
                "ticket_id": ticket,
                "decision": dec.to_dict(),
                "draft_sha256": hashlib.sha256(draft.encode()).hexdigest(),
                "citations_ok": rep.get("ok"),
            },
        )
        result["audit_record_hash"] = rec["record_hash"]
        if tier == T2 and not over_cap:
            result["challenge_prompt"] = challenge_prompt(b["question"], list(dec.triggered_rules))
        if prev and not prev.get("ok") and rep.get("ok"):  # preference events A / B: a failed draft, then a fix
            event = "challenger_revision" if kept else "citation_repair"
            preference_logger.log_pair(
                event,
                render_packet(b["question"], items, [], None),
                draft,
                prev["draft"],
                rec["record_hash"],
                list(dec.triggered_rules),
            )
        elif prev and kept and rep.get("ok") and prev.get("draft") != draft:
            preference_logger.log_pair(
                "challenger_revision",
                render_packet(b["question"], items, [], None),
                draft,
                prev["draft"],
                rec["record_hash"],
                list(dec.triggered_rules),
            )
        self.store.kv_set(f"last:{bundle_id}", json.dumps({"draft": draft, "ok": bool(rep.get("ok"))}))
        self.store.kv_set(f"rev:{bundle_id}", str(revisions))
        result["handoff"] = sign_envelope(
            {
                "handoff_id": f"a2a_{rec['seq']}",
                "bundle_id": bundle_id,
                "execution_directive": result["execution_directive"],
                "risk_tier": dec.risk_tier,
                "audit_record_hash": rec["record_hash"],
            }
        )
        self.store.log_usage(
            "provenant_verify_and_commit", dec.action, (time.perf_counter() - t0) * 1000, compute_tier=tier
        )
        return result

    # L1 triage ------------------------------------------------------------------------------------------------
    async def triage_alert(
        self, subject: str, alert_context: str = "", mode: str = "turbo", open_ticket: bool = True
    ) -> dict[str, Any]:
        """open_ticket=False: decide and audit only (the watchlist sweep opens tickets for NEW findings itself)."""
        t0 = time.perf_counter()
        subject = _clean_question(subject)[:300]
        q = _clean_question(f"{subject} {alert_context}".strip())
        prep = await self.prepare_evidence(q, mode=mode, actor="l1_triage")
        flags = prep["pre_governance_flags"]
        adverse = [r for r in flags["triggered_rules"] if r != "POL-006"]
        failed_closed = flags.get("fail_closed") or any("fail closed" in x for x in flags.get("escalation_reasons", []))
        if failed_closed:
            adverse = adverse or ["POL-006"]
        if not failed_closed and (prep["status"] == "ABSTAINED_INSUFFICIENT_EVIDENCE" or not adverse):
            status = "AUTO_CLEARED_ZERO_TOKEN" if mode == "turbo" else "LOW_RISK_REVIEW_OPTIONAL"
            verdict = "no verified adverse path in the graph"
            ticket = None
        else:
            status, verdict = "HUMAN_APPROVAL_REQUIRED", f"adverse rules {adverse} on the reasoning path"
            ticket = (
                None
                if not open_ticket
                else self.store.open_ticket(
                    prep["bundle_id"],
                    flags["risk_tier"],
                    adverse,
                    f"L1 alert: {subject}",
                    {
                        "question": q,
                        "decision": flags,
                        "edges": prep.get("hydra_graph_path", {}).get("edges", [])[:40],
                        "records": prep.get("records", []),
                    },
                )
            )
        rec = audit.append(
            "triage.decided", "l1_triage", {"subject": subject, "status": status, "ticket_id": ticket, "rules": adverse}
        )
        self.store.log_usage("provenant_triage_alert", status, (time.perf_counter() - t0) * 1000)
        return {
            "subject": subject,
            "status": status,
            "verdict": verdict,
            "ticket_id": ticket,
            "bundle_id": prep["bundle_id"],
            "risk_tier": flags["risk_tier"],
            "triggered_rules": adverse,
            "temporal_alerts": prep.get("temporal_alerts", []),
            "llm_tokens_used": 0,
            "audit_record_hash": rec["record_hash"],
        }

    # claim verification ---------------------------------------------------------------------------------------
    async def verify_claim(self, claim: str) -> dict[str, Any]:
        prep = await self.prepare_evidence(claim, mode="standard", actor="claim_check")
        if prep["status"] != "READY_FOR_HOST_SYNTHESIS":
            return {"claim": claim, "verdict": "UNVERIFIED", "reason": "no connected graph path", "llm_tokens_used": 0}
        terms = [t.lower() for t in (question_terms(claim) or [])]
        trace = prep["hydra_graph_path"]
        name = {n["id"]: str(n["name"]).lower() for n in trace["nodes"]}

        def m(nid: str) -> bool:
            return any(t in name.get(nid, nid.lower()) for t in terms)

        both = [e for e in trace["edges"] if m(e["src"]) and m(e["dst"])]
        if any(e["current"] for e in both):
            e = next(e for e in both if e["current"])
            return {"claim": claim, "verdict": "SUPPORTED", "edge": e, "llm_tokens_used": 0}
        if both:
            succ = [
                x for x in trace["edges"] if x["current"] and x["src"] == both[0]["src"] and x["rel"] == both[0]["rel"]
            ]
            return {
                "claim": claim,
                "verdict": "SUPERSEDED_OUTDATED",
                "retired_edge": both[0],
                "current_edges": succ[:3],
                "llm_tokens_used": 0,
            }
        func = [
            e
            for e in trace["edges"]
            if e["current"] and e["rel"] in FUNCTIONAL_RELATIONS and m(e["src"]) and not m(e["dst"])
        ]
        if func and len(terms) >= 2:
            return {"claim": claim, "verdict": "CONTRADICTED", "current_edge": func[0], "llm_tokens_used": 0}
        for r in prep["records"]:
            if terms and all(t in r["text"].lower() for t in terms):
                return {"claim": claim, "verdict": "SUPPORTED", "record": r, "llm_tokens_used": 0}
        return {
            "claim": claim,
            "verdict": "UNVERIFIED",
            "reason": "no edge or record links all claim entities",
            "llm_tokens_used": 0,
        }

    # side-by-side -------------------------------------------------------------------------------------------
    async def compare_vs_rag(self, question: str) -> dict[str, Any]:
        q = _clean_question(question)
        prep = await self.prepare_evidence(q, mode="standard", actor="compare")
        out: dict[str, Any] = {
            "question": q,
            "provenant": {
                "status": prep["status"],
                "packet_tokens": prep.get("provenant_packet_tokens", 0),
                "records": len(prep.get("records") or []),
                "graph_edges": len((prep.get("hydra_graph_path") or {}).get("edges", [])),
                "superseded_edges": sum(
                    1 for e in (prep.get("hydra_graph_path") or {}).get("edges", []) if not e["current"]
                ),
                "rules": prep["pre_governance_flags"]["triggered_rules"],
            },
        }
        if self._vector is not None:
            items = fit_budget(await self._vector._retrieve(q), CONTEXT_TOKEN_BUDGET)
            out["vector_rag"] = {
                "context_tokens": sum(count_tokens(render_item(it)) for it in items),
                "chunks": len(items),
                "graph_edges": 0,
                "superseded_edges": 0,
                "abstains_before_generation": False,
                "top_sources": [it.url for it in items if it.url][:5],
            }
        else:
            out["vector_rag"] = {"available": False, "reason": "vector index not loaded on this server"}
        out["llm_tokens_used"] = 0
        return out

    # L3 decision inbox ----------------------------------------------------------------------------------------
    def record_disposition(
        self, ticket_id: str, disposition: str, reviewer_id: str, rationale: str, human_confirmed: bool
    ) -> dict[str, Any]:
        if human_confirmed is not True:
            raise HarnessError("human_confirmed must be true: a human reviewer must sign off")
        if not reviewer_id or _AI_REVIEWER.search(reviewer_id):
            raise HarnessError("reviewer_id must identify a human reviewer, not an AI agent")
        if disposition not in DISPOSITIONS:
            raise HarnessError(f"disposition must be one of {DISPOSITIONS}")
        if len((rationale or "").strip()) < 10:
            raise HarnessError("rationale must be at least 10 characters")
        try:
            t = self.store.decide_ticket(ticket_id, disposition, reviewer_id, rationale.strip()[:2000])
        except ValueError as exc:
            raise HarnessError(str(exc)) from exc
        if t is None:
            raise HarnessError("unknown ticket_id")
        data = t.get("data") or {}
        tenant = data.get("tenant") or "default"
        rec = audit.append(
            "ticket.disposed",
            reviewer_id,
            {
                "ticket_id": ticket_id,
                "disposition": disposition,
                "rationale": rationale.strip()[:2000],
                "tenant": tenant,
            },
        )
        if data.get("draft"):  # preference event C: the reviewer-completed memo beats the unreviewed draft
            preference_logger.log_pair(
                "human_disposition",
                render_packet(str(data.get("question", "")), _items(data.get("records") or []), [], None),
                f"{data['draft']}\n\nReviewer disposition: {disposition}. Rationale: {rationale.strip()[:2000]}",
                data["draft"],
                rec["record_hash"],
                list(t.get("rules") or []),
                tenant_id=tenant,
            )
        return {
            "ticket_id": ticket_id,
            "status": "DECIDED",
            "disposition": disposition,
            "audit_record_hash": rec["record_hash"],
        }

    def ingest_policy(self, content: str, filename: str = "custom_policy.md", actor: str = "admin") -> dict[str, Any]:
        rules = parse_policy(content)  # raises PolicyError (POL-006 override, bypass ALLOWED, >100 KB)
        CUSTOM_POLICY_DIR.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", Path(filename).name) or "custom_policy.md"
        if not safe.endswith((".md", ".json")):
            safe += ".md"
        digest = hashlib.sha256(content.encode()).hexdigest()
        dest = CUSTOM_POLICY_DIR / safe
        changed = not dest.exists() or hashlib.sha256(dest.read_bytes()).hexdigest() != digest
        if changed:
            dest.write_bytes(content.encode("utf-8"))
            self.store.bump("policy")
        audit.append(
            "policy.ingested",
            actor,
            {"file": safe, "sha256": digest, "rules": [r.rule_id for r in rules], "changed": changed},
        )
        return {
            "file": safe,
            "rules": [{"rule_id": r.rule_id, "title": r.title, "severity": r.severity} for r in rules],
            "changed": changed,
            "policy_epoch": self.store.epoch("policy"),
        }


def a2a_envelope_check(env: dict[str, Any]) -> dict[str, Any]:
    ok = verify_envelope(env)
    chain = audit.verify()
    found = False
    if ok and audit.AUDIT_PATH.exists():
        found = any(
            json.loads(ln).get("record_hash") == env.get("audit_record_hash")
            for ln in audit.AUDIT_PATH.read_text(encoding="utf-8").splitlines()
            if ln.strip()
        )
    return {
        "signature_valid": ok,
        "audit_record_found": found,
        "audit_chain_ok": chain["ok"],
        "valid": ok and found and chain["ok"],
    }


def settings_summary() -> dict[str, Any]:
    s = get_settings()
    return {"namespace": s.hydradb_namespace, "llm_configured": bool(s.litellm_model)}
