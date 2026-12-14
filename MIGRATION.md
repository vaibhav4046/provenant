# Moving Provenant to a local machine

This is the handoff from the cloud session to a local one. It covers what to copy, how to set the project up
locally, what is finished, and what to do next, in order.

## 1. What you get

| File | What it holds |
|---|---|
| `provenant.bundle` | The whole git history (every commit). Not pushed anywhere. |
| `provenant-state.tar.gz` | Work that is not in git: caches, calibration checkpoints, partial results, the dataset, project skills. |

Not included, on purpose:

- `.hydradb/` (555 MB: the HydraDB build and graph store). Rebuild locally: the graph reloads from the cached
  extractions in minutes for $0 (step 3).
- `node_modules/` (reinstalled by npm).
- Real API keys. The cloud session's keys were injected by a proxy and never written to disk.

## 2. Restore

```bash
git clone provenant.bundle provenant
cd provenant
tar -xzf ../provenant-state.tar.gz      # puts artifacts/, results/, results_gptoss/, data/, splits/, .claude/ in place
cp .env.example .env                    # then fill in keys (section 4)
```

## 3. Rebuild the environment

```bash
make install           # .venv + pinned deps + spaCy model
uv pip install --python .venv/bin/python -e ".[rerank,mcp]"   # reranker + MCP server extras
make up                # HydraDB from source (see docs/HYDRADB_FROM_SOURCE.md), waits for /readyz
make probe             # live contract checks
make ingest            # $0: spaCy extractions are cached in artifacts/extractions.jsonl; also builds the name index
cd web && npm install && cd ..
cd gateway && npm install && npm test && cd ..     # 10 gateway tests
make test              # last full cloud run: 97 passed, 1 skipped (lane tests added since)
```

Namespace: the cloud graph used `HYDRADB_NAMESPACE=proofgraph`; `.env.example` now says `provenant`. Either is
fine. Ingest writes `artifacts/manifest_<namespace>.json` and `artifacts/ingest_report_<namespace>.json`.

## 4. Keys (`.env`)

Rotate first: the SambaNova and Mistral keys were pasted into chat in the cloud session.

| Variable | Use |
|---|---|
| `GROQ_API_KEY` | gpt-oss-120b, free tier: 200K tokens/day, 8K tokens/min |
| `OPENROUTER_API_KEY` | paid gpt-oss-120b fallback once the account has credit; also free Gemma 4 (50 requests/day) |
| `OPENAI_API_KEY` | any OpenAI-compatible lane, e.g. Google AI Studio Gemma (`base=` in the lane) |

Generator used so far (keep it, so existing answers stay valid):

```env
LLM_PROVIDER=groq
LLM_MODEL=groq/openai/gpt-oss-120b
LLM_REASONING_EFFORT=low
GEN_MAX_TOKENS=512
GEN_TEMPERATURE=0
MAX_USD_BUDGET=8.00
EMBEDDING_MODEL=local:BAAI/bge-base-en-v1.5
RERANKER_MODEL=BAAI/bge-reranker-base
EXTRACTION_MODE=spacy
```

Free-first routing with paid fallback (same model on every lane; the budget breaker counts only real spend):

```env
LLM_LANES=groq_free=groq/openai/gpt-oss-120b,tpm=8000,tpd=200000,free=1; openrouter_paid=openrouter/openai/gpt-oss-120b
```

Local model (air-gapped synthesis, e.g. Ollama):

```env
LLM_MODEL=openai/gemma4:26b
LLM_API_BASE=http://127.0.0.1:11434/v1
OPENAI_API_KEY=ollama
LLM_REASONING_EFFORT=
LLM_SEND_SEED=false
PRICE_INPUT_PER_MTOK=0
PRICE_OUTPUT_PER_MTOK=0
```

Changing `LLM_MODEL` changes the generation contract: re-run every system on the new model; never mix models in
one results table.

## 5. State at handoff

Done and committed:

- Phases 0–6 of the original spec. HydraDB 0.5.0 from source. 609 articles, 3,365 chunks, 21,576 entities. Name
  index (52,956 rows). Indexed seeks instead of `IN`-list label scans: 16 s down to 0.4 s per lookup.
- Rename to Provenant (package `src/provenant`, system id `provenant_hydradb`).
- MCP server `provenant-mcp`: `gather_evidence`, `investigate` (MCP sampling to the client's model, falls back
  to the server model), `verify_citations`. `scripts/mcp_smoke.py` runs all three over stdio.
- LLM lanes: one model on several providers, failover on overload or exhausted quota, free-first with paid
  fallback, real per-lane spend, the serving lane recorded on every answer, the cache shared across lanes.
- `LLM_API_BASE` (any OpenAI-compatible endpoint), `LLM_SEND_SEED`, removal of inline `<thought>` blocks.
- Node edge gateway (`gateway/`): single-flight, answer cache, idempotency keys, rate limits, load shedding,
  timeouts, circuit breaker.
- `policies/default_corporate_risk_policy.md` (POL-001..006) and `docs/specs/PROVENANT_SPEC.md` (build contract).

In progress (resume locally):

| Item | State | Resume with |
|---|---|---|
| Calibration on dev_200 ($0) | 816 of 1,000 HydraDB reads checkpointed in `artifacts/calibration_ckpt/` | `make calibrate` restores checkpoints and runs the rest, then writes `configs/provenant.json` |
| vector_rag on dev_200, gpt-oss-120b | 59 answers in `results_gptoss/` | `mv results_gptoss results` before running eval-smoke so they are reused |
| Gemma 4 A/B (vector_rag, same 59 questions) | 28 answers in `results/`; Google's free Gemma returned 503s often | optional; move `results/` aside first if you resume it |

Measured, not yet in the docs:

- Headroom compression on our prompts: 65,425 to 65,425 tokens on 20 dev questions (0%). It compresses JSON and
  logs, not prose; it stays out of the benchmark.
- Gemma 4 26B on Google AI Studio: 0.9 s for a 3,224-token prompt when available; frequent 503s at peak.
- Free tiers checked: OVHcloud keyless gpt-oss-120b is exhausted for shared IPs; SambaNova and Mistral need a
  payment method or plan activation even for free use.

## 6. Next steps, in order (from `docs/specs/PROVENANT_SPEC.md`)

1. **Milestone A.** Finish `make calibrate`. Then `make eval-smoke` (dev_200, 3 systems). Then `make eval`
   (test_2356 + all_2556; about 7,700 answers, estimated $5 on paid gpt-oss-120b, hard cap $8). README and GTM
   numbers come only from `results/metrics.json`.
2. **Milestone B.** `src/provenant/governance.py` (deterministic; never reads risk from LLM text; fail closed),
   policy ingestion endpoints, Decision Inbox, hash-chained `artifacts/decision_audit.jsonl`,
   `tests/test_governance.py`, `make verify-audit`.
3. **Milestone C.** Extend `src/provenant/mcp_server.py` with the L1/L2/L3 tools in the spec, `docs/MCP_CONFIG.json`,
   `tests/test_mcp_server.py`, `tests/test_security_guardrails.py`, `make test-security`.
4. **Milestone D.** Workbench: landing page with MCP connect first, then the Analyst & Proof, Decision Inbox and
   Policies & MCP tabs; light editorial style. Then GTM.md, README.md and the article from real metrics.
5. **Milestone E.** Clean-room run, and the exact Claude Desktop connect steps for the demo video.

Cut for this deadline: voice calling, live AWS/Azure/Slack/Notion OAuth, SSO/RBAC.

Not done, and needs your approval in the new session: `git push`, creating the GitHub repo, the Vercel deploy
(a Vercel token was saved only in the cloud environment).

## 7. Connect Provenant to Claude Code locally

```bash
claude mcp add provenant -- /absolute/path/to/provenant/.venv/bin/provenant-mcp
```

HydraDB must be running (`make up`) and the graph loaded (`make ingest`).
