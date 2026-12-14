"""FastAPI backend for the Analyst Workbench.

  GET  /api/health    HydraDB readiness, graph counts, index/LLM status (never raises)
  GET  /api/metrics   results/metrics.json as produced by run_eval (or {"status": "TBD"})
  GET  /api/presets   4 real MultiHop-RAG questions from results/failure_traces.json (one per type when available)
  POST /api/query     {"query": str} -> Provenant answer with numbered evidence, trust checks, HydraDB path
  POST /api/compare   {"query": str} -> Provenant and vector_rag answers on the same question, side by side

Presets carry the benchmark's reference answer so a human can judge the result; that field is attached
to the preset payload only and is never passed to an answering system.
"""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from ..config import get_settings
from ..dataset import QUESTION_TYPES, Question
from ..factory import build_systems
from ..graph_store import check_health, open_graph
from ..systems import SystemAnswer

STATE: dict[str, Any] = {"systems": {}, "errors": {}, "counts": None}


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    stack = AsyncExitStack()
    s = get_settings()
    graph = None
    try:
        graph = await stack.enter_async_context(open_graph())
        rd = await graph.readiness()
        STATE["counts"] = rd.counts
    except Exception as exc:  # noqa: BLE001 - degrade: the UI shows why
        STATE["errors"]["hydradb"] = f"{type(exc).__name__}: {exc}"
    for name in ("provenant_hydradb", "vector_rag"):
        if name == "provenant_hydradb" and graph is None:
            continue
        try:
            built, _client = build_systems([name], graph=graph, settings=s)
            STATE["systems"].update(built)
        except Exception as exc:  # noqa: BLE001
            STATE["errors"][name] = f"{type(exc).__name__}: {exc}"
    try:
        yield
    finally:
        await stack.aclose()


app = FastAPI(title="Provenant Analyst Workbench", lifespan=lifespan)


class QueryIn(BaseModel):
    query: str = Field(min_length=1, max_length=5000)


def _system(name: str) -> Any:
    sys_ = STATE["systems"].get(name)
    if sys_ is None:
        raise HTTPException(503, detail=STATE["errors"].get(name) or f"{name} unavailable")
    return sys_


async def _ask(name: str, query: str) -> dict[str, Any]:
    q = Question(qid=f"ui-{uuid.uuid4().hex[:8]}", query=query)
    sys_ = _system(name)
    try:
        ans: SystemAnswer = (
            await sys_.answer(q, include_graph=True) if name == "provenant_hydradb" else await sys_.answer(q)
        )
    except Exception as exc:  # noqa: BLE001 - surfaced to the UI verbatim, never a fake answer
        raise HTTPException(502, detail=f"{name}: {type(exc).__name__}: {exc}") from exc
    out = ans.model_dump(mode="json")
    out["latency_ms"] = round(ans.latency_ms, 1)
    return out


@app.get("/api/health")
async def health() -> dict[str, Any]:
    s = get_settings()
    return {
        "hydradb_ready": check_health(s),
        "namespace": s.hydradb_namespace,
        "graph_counts": STATE["counts"],
        "systems": sorted(STATE["systems"]),
        "errors": STATE["errors"],
        "model": s.litellm_model,
        "metrics_available": (s.results_dir / "metrics.json").exists(),
    }


@app.get("/api/metrics")
async def metrics() -> dict[str, Any]:
    path = get_settings().results_dir / "metrics.json"
    if not path.exists():
        return {"status": "TBD", "detail": "no evaluation has been run yet (make eval)"}
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/api/presets")
async def presets() -> list[dict[str, Any]]:
    path = get_settings().results_dir / "failure_traces.json"
    if not path.exists():
        return []
    traces = json.loads(path.read_text(encoding="utf-8"))
    picked: list[dict[str, Any]] = []
    for qt in QUESTION_TYPES:
        t = next((x for x in traces if x["question_type"] == qt), None)
        if t:
            picked.append({"qid": t["qid"], "question_type": qt, "query": t["query"], "reference_answer": t["gold"]})
    return picked


@app.post("/api/query")
async def query(body: QueryIn) -> dict[str, Any]:
    return await _ask("provenant_hydradb", body.query)


@app.post("/api/compare")
async def compare(body: QueryIn) -> dict[str, Any]:
    results: list[Any] = list(
        await asyncio.gather(
            _ask("provenant_hydradb", body.query), _ask("vector_rag", body.query), return_exceptions=True
        )
    )
    pg, vec = results[0], results[1]

    def unwrap(x: Any) -> dict[str, Any]:
        if isinstance(x, HTTPException):
            return {"error": x.detail}
        if isinstance(x, BaseException):
            return {"error": f"{type(x).__name__}: {x}"}
        return x  # type: ignore[no-any-return]

    return {"provenant_hydradb": unwrap(pg), "vector_rag": unwrap(vec)}


# --- zero-API-key harness endpoints (shared with provenant-mcp) -----------------------------------------------
from fastapi import Request  # noqa: E402
from fastapi.responses import JSONResponse, PlainTextResponse  # noqa: E402

from .. import audit as _audit  # noqa: E402
from .. import memory as _memory  # noqa: E402
from .. import vault as _vault  # noqa: E402
from ..governance import BUILTIN_RULES, PolicyError, list_packs, load_custom_rules  # noqa: E402
from ..harness import (  # noqa: E402
    _AI_REVIEWER,
    CUSTOM_POLICY_DIR,
    VOICE_FILE,
    Harness,
    HarnessError,
    redact,
    voice_profiles,
)
from ..store import DISPOSITIONS, Store, clean_tenant, current_tenant, use_tenant  # noqa: E402

ALLOWED_UPLOAD = (".md", ".txt", ".json")
CACHE_TTL_S = 30
MAX_BULK = 500
_TTL: dict[str, tuple[float, Any]] = {}


def _cached(key: str, build: Any) -> Any:
    """In-process 30 s cache: dashboard polling (/api/activity, /api/proof) never repeats the work. A decision
    clears it (_TTL.clear()) so the waiting count never lags behind a click. ponytail: per process, no locking."""
    hit = _TTL.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_TTL_S:
        return hit[1]
    value = build()
    _TTL[key] = (time.monotonic(), value)
    return value


@app.middleware("http")
async def _tenant_header(request: Request, call_next: Any) -> Any:
    """X-Provenant-User picks whose memory and queue a write belongs to. No sign-in: it separates, it does not guard."""
    use_tenant(request.headers.get("x-provenant-user"))
    return await call_next(request)


def _harness() -> Harness:
    h = STATE.get("harness")
    if h is None:
        sys_ = _system("provenant_hydradb")
        h = STATE["harness"] = Harness(sys_, vector=STATE["systems"].get("vector_rag"))
    return h  # type: ignore[no-any-return]


def _store() -> Store:
    """Inbox, policies, memory and usage read local state only: they work even while HydraDB is down."""
    h = STATE.get("harness")
    if h is not None:
        return h.store  # type: ignore[no-any-return]
    st = STATE.get("store")
    if st is None:
        st = STATE["store"] = Store()
    return st  # type: ignore[no-any-return]


def _custom_rules() -> tuple[Any, ...]:
    try:
        return load_custom_rules(CUSTOM_POLICY_DIR)
    except PolicyError:
        return ()


@app.exception_handler(HarnessError)
@app.exception_handler(PolicyError)
@app.exception_handler(_memory.MemoryError_)
async def _bad_input(_req: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=422)


@app.exception_handler(Exception)
async def _redacted(_req: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"detail": f"{type(exc).__name__}: {redact(str(exc))[:300]}"}, status_code=500)


class EvidenceIn(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    mode: str = "turbo"
    max_hops: int = 3
    voice_profile: str = "cro_direct"


class CommitIn(BaseModel):
    bundle_id: str = Field(min_length=4, max_length=64)
    draft_answer: str = Field(max_length=8000)
    requesting_agent: str = "workbench"


class TriageIn(BaseModel):
    subject: str = Field(min_length=1, max_length=300)
    alert_context: str = Field("", max_length=1500)
    mode: str = "turbo"


class DispositionIn(BaseModel):
    disposition: str
    reviewer_id: str = Field(min_length=1, max_length=80)
    rationale: str = Field(max_length=2000)
    human_confirmed: bool = False


class UploadIn(BaseModel):
    filename: str = Field(min_length=1, max_length=200)
    content: str


class SyncIn(BaseModel):
    source_type: str
    target: str = Field(min_length=1, max_length=500)


class VoiceIn(BaseModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]{1,30}$")
    name: str = Field(min_length=1, max_length=60)
    rules: list[str] = Field(min_length=1, max_length=8)


@app.get("/api/sources/status")
async def sources_status() -> dict[str, Any]:
    s = get_settings()
    h = STATE.get("harness") or (_harness() if "provenant_hydradb" in STATE["systems"] else None)
    mem = h.store.memory_docs() if h else []
    return {
        "hydradb_corpus": {"status": "connected" if check_health(s) else "down", "counts": STATE["counts"]},
        "policy_pack": {
            "status": "connected",
            "builtin": [r.rule_id for r in BUILTIN_RULES] + ["POL-006"],
            "custom": [r.rule_id for r in h.rules()] if h else [],
        },
        "obsidian": {
            "status": "connected" if any(d["source"] == "obsidian" for d in mem) else "not_connected",
            "notes": sum(1 for d in mem if d["source"] == "obsidian"),
        },
        "github": {
            "status": "connected" if any(d["source"] == "github" for d in mem) else "not_connected",
            "docs": sum(1 for d in mem if d["source"] == "github"),
        },
        "llm_api_key_required": False,
    }


@app.post("/api/evidence")
async def evidence(body: EvidenceIn) -> dict[str, Any]:
    return await _harness().prepare_evidence(
        body.query, body.mode, body.max_hops, None, body.voice_profile, actor="workbench"
    )


@app.post("/api/commit")
async def commit(body: CommitIn) -> dict[str, Any]:
    return _harness().verify_and_commit(body.bundle_id, body.draft_answer, body.requesting_agent)


@app.post("/api/triage")
async def triage(body: TriageIn) -> dict[str, Any]:
    return await _harness().triage_alert(body.subject, body.alert_context, body.mode)


@app.post("/api/claim")
async def claim(body: QueryIn) -> dict[str, Any]:
    return await _harness().verify_claim(body.query[:2000])


@app.post("/api/compare-tokens")
async def compare_tokens(body: QueryIn) -> dict[str, Any]:
    return await _harness().compare_vs_rag(body.query[:2000])


@app.get("/api/decisions")
async def decisions(
    status: str = "PENDING",
    risk: str | None = None,
    rule: str | None = None,
    q: str | None = None,
    tenant: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """{"items": [ticket + waiting_hours + tenant], "total": n (after filters), "counts": {"by_risk", "by_rule"}}.
    status=ALL for every status; limit 1..500 (default 50); tenant omitted = everyone. Counts ignore risk/rule."""
    return _store().query_tickets(
        None if status == "ALL" else status,
        risk,
        rule,
        q,
        clean_tenant(tenant) if tenant else None,
        max(1, min(limit, MAX_BULK)),
        max(0, offset),
    )


@app.post("/api/decisions/{ticket_id}/disposition")
async def disposition(ticket_id: str, body: DispositionIn) -> dict[str, Any]:
    out = _harness().record_disposition(
        ticket_id, body.disposition, body.reviewer_id, body.rationale, body.human_confirmed
    )
    _TTL.clear()
    return out


class BulkIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=MAX_BULK)
    disposition: str
    reviewer_id: str = Field(min_length=1, max_length=80)
    rationale: str = Field(max_length=2000)
    human_confirmed: bool = False


@app.post("/api/decisions/bulk")
async def decisions_bulk(body: BulkIn) -> dict[str, Any]:
    """One person decides many tickets at once -> {"done": n, "failed": [{"id", "error"}]}. Every ticket is decided
    on its own (one audit record and one preference event each), so one bad id never blocks the rest."""
    if body.human_confirmed is not True:
        raise HarnessError("human_confirmed must be true: a human reviewer must sign off")
    if _AI_REVIEWER.search(body.reviewer_id):
        raise HarnessError("reviewer_id must identify a human reviewer, not an AI agent")
    if body.disposition not in DISPOSITIONS:
        raise HarnessError(f"disposition must be one of {DISPOSITIONS}")
    if len(body.rationale.strip()) < 10:
        raise HarnessError("rationale must be at least 10 characters")
    h, done, failed = _harness(), 0, []
    for tid in dict.fromkeys(body.ids):
        try:
            h.record_disposition(tid, body.disposition, body.reviewer_id, body.rationale, True)
            done += 1
        except Exception as exc:  # noqa: BLE001 - reported per ticket
            failed.append({"id": tid, "error": redact(str(exc))[:200]})
    _TTL.clear()
    return {"done": done, "failed": failed}


@app.get("/api/tenants")
async def tenants() -> dict[str, Any]:
    """{"tenants": [{"id", "notes", "waiting"}]}: everyone the state file or the vault knows."""
    known = _store().tenants()
    vault_dir = _vault.vault_path()
    out = []
    for t in sorted(set(known) | set(_vault.tenant_dirs(vault_dir))):
        info = known.get(t, {})
        out.append({"id": t, "notes": len(_vault.memory_files(vault_dir, t)) or info.get("notes", 0),
                    "waiting": info.get("waiting", 0)})
    return {"tenants": out}


_PLAIN = {
    "provenant_prepare_evidence": "Gathered evidence for a question",
    "provenant_verify_and_commit": "Checked an answer against its evidence",
    "provenant_triage_alert": "Screened an alert",
    "provenant_verify_claim": "Checked a claim",
    "provenant_screen_entity": "Screened a name against sanctions lists",
    "provenant_refine_start": "Started a deeper answer check",
    "provenant_refine_select": "Compared candidate answers",
}
_RESULT = {
    "READY_FOR_HOST_SYNTHESIS": "Evidence ready",
    "ABSTAINED_INSUFFICIENT_EVIDENCE": "No answer in the evidence",
    "AUTO_CLEARED": "Cleared",
    "HUMAN_APPROVAL_REQUIRED": "Sent to a person",
}


@app.get("/api/activity")
async def activity() -> dict[str, Any]:
    return _cached("activity", _activity)  # type: ignore[no-any-return]


def _activity() -> dict[str, Any]:
    from datetime import UTC, datetime

    from .. import audit, scheduler

    st = _store()
    waiting, oldest = st.waiting_signoffs()
    running = [
        {
            "id": j["id"],
            "kind": j["kind"],
            "label": {
                "obsidian_folder": "Reading your notes",
                "github_repo": "Reading a repository",
                "policy_file": "Loading a policy file",
            }.get(j["kind"], j["kind"]),
            "started": datetime.fromtimestamp(j["created"], UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "detail": str(j["target"])[-80:],
        }
        for j in st.jobs(50)
        if j["status"] == "RUNNING"
    ]
    sched = scheduler.overview()
    running += [
        {
            "id": f"sched:{j['id']}",
            "kind": "scheduled",
            "label": j["name"],
            "started": j["last_run"] or "",
            "detail": j["what"],
        }
        for j in sched
        if j["last_status"] == "running"
    ]
    recent = [
        {
            "ts": datetime.fromtimestamp(r["ts"], UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "what": _PLAIN.get(r["tool"], r["tool"].replace("provenant_", "").replace("_", " ").capitalize()),
            "result": _RESULT.get(r["status"], str(r["status"]).replace("_", " ").capitalize()),
            "ms": round(r["ms"] or 0),
        }
        for r in st.recent_usage(25)
    ]
    return {
        "health": {
            "graph_online": check_health(get_settings()),
            "audit_ok": bool(audit.verify().get("ok")),
            "waiting_signoffs": waiting,
            "oldest_wait_hours": oldest,
        },
        "running": running,
        "scheduled": sched,
        "recent": recent,
    }


class EnabledIn(BaseModel):
    enabled: bool


@app.post("/api/schedules/{job_id}/run")
async def run_schedule(job_id: str) -> dict[str, Any]:
    from .. import scheduler

    try:
        scheduler.start_in_background(job_id)
    except KeyError as exc:
        raise HTTPException(404, "unknown job") from exc
    return {"started": True}


@app.post("/api/schedules/{job_id}/enabled")
async def schedule_enabled(job_id: str, body: EnabledIn) -> dict[str, Any]:
    from .. import scheduler

    try:
        return {"enabled": scheduler.set_enabled(job_id, body.enabled)}
    except KeyError as exc:
        raise HTTPException(404, "unknown job") from exc


class ScreenIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)


@app.post("/api/screen")
async def screen_name(body: ScreenIn) -> dict[str, Any]:
    """Screen one name against the sanctions lists. No model call. A strong match needs a person to decide."""
    from .. import screening

    try:
        out = await screening.screen(body.name)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - shown to the user as a plain error, never a fake result
        raise HTTPException(502, f"screening is not available: {type(exc).__name__}") from exc
    out["needs_a_person"] = bool(out["strong_match"])
    return out


@app.get("/api/entity/{name}")
async def entity(name: str, format: str = "card") -> dict[str, Any]:
    """Entity 360 with lineage (format=jsonld for FIBO JSON-LD). Read-only, no model call."""
    from ..ontology import card_for, to_jsonld

    try:
        card = await card_for(_harness(), name)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - graph down: plain error, never a fake card
        raise HTTPException(502, f"graph read failed: {type(exc).__name__}") from exc
    return to_jsonld(card) if format == "jsonld" else card


@app.get("/api/policies")
async def policies() -> dict[str, Any]:
    builtin = [
        {**r, "framework": pk["framework"], "citation": pk["citation"], "pack": pk["id"]}
        for pk in list_packs()
        for r in pk["rules"]
    ]
    return {
        "builtin": builtin,
        "packs": list_packs(),
        "custom": [{"rule_id": r.rule_id, "title": r.title, "severity": r.severity} for r in _custom_rules()],
        "files": sorted(p.name for p in CUSTOM_POLICY_DIR.glob("*.md")) if CUSTOM_POLICY_DIR.exists() else [],
    }


@app.post("/api/policies")
async def upload_policy(body: UploadIn) -> Any:
    if not body.filename.lower().endswith(ALLOWED_UPLOAD):
        return JSONResponse({"detail": "only .md, .txt or .json policy files"}, status_code=415)
    if len(body.content.encode("utf-8")) > 100_000:
        return JSONResponse({"detail": "policy file over 100 KB"}, status_code=413)
    text = body.content
    if body.filename.lower().endswith(".json"):
        text = json.loads(body.content).get("markdown", "")
    return _harness().ingest_policy(text, body.filename.rsplit(".", 1)[0] + ".md", actor="workbench")


@app.post("/api/memory/sync")
async def memory_sync(body: SyncIn) -> dict[str, Any]:
    h = _harness()
    if body.source_type not in ("obsidian_folder", "github_repo", "policy_file"):
        raise HarnessError("source_type must be obsidian_folder, github_repo or policy_file")
    ns = _vault.memory_ns(get_settings().hydradb_namespace, current_tenant())
    jid = _memory.start_sync(h.store, body.source_type, body.target, ns, h)
    return {"job_id": jid, "status": "RUNNING"}


@app.get("/api/memory")
async def memory_state(tenant: str | None = None) -> dict[str, Any]:
    st = _store()
    who = clean_tenant(tenant) if tenant else None  # omitted = everyone
    docs = st.memory_docs(who)
    return {
        "namespaces": {
            "corpus": STATE["counts"],
            "policies": len(_custom_rules()) + 6,
            "memory": {
                "notes": len(docs),
                "by_source": {s: sum(1 for d in docs if d["source"] == s) for s in {d["source"] for d in docs}},
            },
            "tickets": st.query_tickets(None, tenant=who, limit=1)["total"],
        },
        "jobs": st.jobs(20),
        "epochs": {"corpus": st.epoch("corpus"), "policy": st.epoch("policy")},
    }


@app.get("/api/memory/unified")
async def memory_unified() -> dict[str, Any]:
    """One list of everything remembered. Local files and local state only: never touches HydraDB.
    {"notes": [{"title", "source": "vault"|"graph", "tenant", "path", "updated" (iso), "chars", ...}],
     "sync": {"last_pass", "needs_attention", "detail"}}. A vault note also read into the graph shows once, as
    "vault" with "in_graph": true; "graph" rows are notes that came from elsewhere (GitHub, another folder)."""
    from datetime import UTC, datetime

    def iso(ts: float) -> str:
        return datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    v = _vault.vault_path()
    docs = _store().memory_docs()
    in_graph = {str(Path(d["path"]).resolve()) for d in docs}
    notes: list[dict[str, Any]] = []
    seen: set[str] = set()
    for t in _vault.tenant_dirs(v):
        for f in _vault.memory_files(v, t):
            seen.add(str(f.resolve()))
            text = f.read_text(encoding="utf-8", errors="replace")
            notes.append({"title": f.stem, "source": "vault", "tenant": t, "path": str(f.relative_to(v)),
                          "updated": iso(f.stat().st_mtime), "chars": len(text),
                          "in_graph": str(f.resolve()) in in_graph})
    notes += [{"title": d["title"], "source": "graph", "tenant": d["tenant"], "path": d["path"],
               "updated": iso(d["added"]), "chars": len(d["text"])}
              for d in docs if str(Path(d["path"]).resolve()) not in seen]
    state_file = v / ".provenant" / "state.json"
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    sync = {"last_pass": state.get("last_pass"), "needs_attention": bool(state.get("needs_attention")),
            "detail": state.get("detail") or ("no vault sync has run yet" if not state else "all in step")}
    return {"notes": notes, "sync": sync}


def _proof() -> dict[str, Any]:
    from datetime import UTC, datetime

    rd = get_settings().results_dir
    files: list[Path] = []

    def load(path: Path) -> Any:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        files.append(path)
        return data

    benchmark = None
    if isinstance(m := load(rd / "metrics.json"), dict) and m.get("splits"):
        splits = m["splits"]
        best = (  # the headline split if present, else the split with the most answers (later name wins a tie)
            "test_2356_sample500_seed42"
            if "test_2356_sample500_seed42" in splits
            else max(splits, key=lambda k: (max((x.get("n", 0) for x in splits[k].values()), default=0), k))
        )
        benchmark = {"split": best, "systems": splits[best], "comparisons": m.get("comparisons", {}).get(best, {}),
                     "incomplete": m.get("incomplete", {}).get(best, []), "ingestion": m.get("ingestion"),
                     "generated_at": (m.get("meta") or {}).get("generated_at")}
    models = [d for f in sorted((rd / "models").glob("*.json")) if isinstance(d := load(f), dict)
              and {"system", "model"} <= d.keys()]
    models.sort(key=lambda d: (str(d["system"]), str(d["model"])))
    brutal, personas = load(rd / "brutal" / "scorecard.json"), load(rd / "personas" / "scorecard.json")
    return {
        "ready": benchmark is not None,
        "benchmark": benchmark,
        "brutal": brutal,
        "personas": personas,
        "models": models,
        "updated": datetime.fromtimestamp(max(f.stat().st_mtime for f in files), UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        if files else None,
    }


@app.get("/api/proof")
async def proof() -> dict[str, Any]:
    """Numbers for the landing page, straight from results/ (never invented; a missing file gives null).

    {"ready": bool,                      # true when results/metrics.json has a split
     "benchmark": {"split", "systems": {name: aggregate}, "comparisons", "incomplete", "ingestion",
                   "generated_at"} | null,   # split test_2356_sample500_seed42 if present, else most answers
     "brutal": results/brutal/scorecard.json | null,
     "personas": results/personas/scorecard.json | null,
     "models": [ {"system","model","fully_correct","wrong","halted","verified_citations","tokens_in","tokens_out",
                  "list_price_in_per_mtok","list_price_out_per_mtok"} ... ],   # results/models/*.json, [] if none
     "updated": iso time of the newest file read | null}
    Cached 30 s in this process."""
    return _cached("proof", _proof)  # type: ignore[no-any-return]


@app.get("/api/audit/verify")
async def audit_verify() -> dict[str, Any]:
    return _audit.verify()


@app.get("/api/audit/export")
async def audit_export() -> PlainTextResponse:
    p = _audit.AUDIT_PATH
    return PlainTextResponse(p.read_text(encoding="utf-8") if p.exists() else "", media_type="application/x-ndjson")


@app.get("/api/usage")
async def usage() -> dict[str, Any]:
    return _store().usage_summary()


@app.get("/api/voice-profiles")
async def get_voices() -> dict[str, Any]:
    return voice_profiles()


@app.post("/api/voice-profiles")
async def add_voice(body: VoiceIn) -> dict[str, Any]:
    v = voice_profiles()
    v[body.id] = {"name": body.name, "rules": [r[:200] for r in body.rules]}
    VOICE_FILE.parent.mkdir(parents=True, exist_ok=True)
    VOICE_FILE.write_text(json.dumps(v, indent=2), encoding="utf-8")
    return v
