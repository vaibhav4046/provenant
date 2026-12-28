# Provenant - HydraDB + SelfGraph on MultiHop-RAG.  `make help` lists targets.
SHELL := /bin/bash
export PYTHONHASHSEED := 42
PY ?= .venv/bin/python
# docker (default) or native (source-built graph-node on PATH, see docs/HYDRADB_FROM_SOURCE.md)
HYDRADB_MODE ?= $(shell docker info >/dev/null 2>&1 && docker image inspect ghcr.io/hydra-db/hydradb:$${HYDRADB_IMAGE_TAG:-0.5.0} >/dev/null 2>&1 && echo docker || (command -v graph-node >/dev/null && echo native || echo docker))
SPLIT ?= dev_200
SYSTEMS ?= vector_rag,vector_rerank_rag,provenant_hydradb

.PHONY: help install up down probe data ingest ingest-mini calibrate eval-smoke eval charts test test-unit lint lint-copy ui api mcp demo verify-audit test-security test-brutal export-dpo health eval-host

help:
	@grep -E '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | awk -F':.*?## ' '{printf "  %-12s %s\n", $$1, $$2}'

install: ## create .venv and install pinned deps (+ spaCy model)
	uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -e ".[dev,rerank]"
	uv pip install --python .venv/bin/python "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"

up: ## start HydraDB (docker compose, or native graph-node) and wait for /readyz
	@echo "HydraDB mode: $(HYDRADB_MODE)"
ifeq ($(HYDRADB_MODE),native)
	scripts/setup_hydradb_dirs.sh native && scripts/hydradb_native.sh start
else
	scripts/setup_hydradb_dirs.sh docker && docker compose up -d
endif
	scripts/wait_ready.sh

down: ## stop HydraDB (data in .hydradb/store is kept)
ifeq ($(HYDRADB_MODE),native)
	scripts/hydradb_native.sh stop
else
	docker compose down
endif

probe: ## live contract probes against the running node
	$(PY) scripts/probe_hydradb.py

data: ## download official MultiHop-RAG, verify SHA256, write splits
	$(PY) scripts/download_dataset.py

ingest-mini: ## 25-article ingest into namespace provenant-mini (cost check before the full run)
	$(PY) scripts/ingest.py --limit 25 --namespace provenant-mini

ingest: ## extract (cached) + load all 609 articles into HydraDB + build FAISS index
	$(PY) scripts/ingest.py

calibrate: ## choose Provenant knobs on dev_200 only, $0 (no LLM calls) -> configs/provenant.json
	$(PY) scripts/calibrate.py

eval-smoke: ## all systems on splits/dev_200.json
	$(PY) scripts/run_eval.py --split dev_200 --systems $(SYSTEMS)

eval: ## frozen evaluation on test_2356 and all_2556 -> results/
	$(PY) scripts/run_eval.py --split test_2356 --systems $(SYSTEMS)
	$(PY) scripts/run_eval.py --split all_2556 --systems $(SYSTEMS) --final

HOST_ENV = LLM_MODEL=host/claude-haiku-5-5 LLM_LANES=host=host/claude-haiku-5-5,free=1 PRICE_INPUT_PER_MTOK=0.10 PRICE_OUTPUT_PER_MTOK=0.50
HOST_ARGS = --split test_2356 --sample 500 --seed 42 --systems $(SYSTEMS)

eval-host: ## no-API-key benchmark: rescore the saved host-AI answers (results/host/), queue any missing prompts
	$(HOST_ENV) $(PY) scripts/run_eval.py $(HOST_ARGS)
	$(PY) scripts/host_batches.py --size 25

charts: ## regenerate SVG/PNG charts directly from results/metrics.json
	$(PY) scripts/plot_benchmark.py

test-unit: ## tests that need neither HydraDB nor the dataset
	$(PY) -m pytest -q -m "not hydradb and not dataset"

test: ## full suite (integration tests skip cleanly if HydraDB/dataset are absent)
	$(PY) -m pytest -v

lint: ## ruff + mypy
	$(PY) -m ruff check src scripts tests
	$(PY) -m mypy src

lint-copy: ## 80% ASD-STE100 check on public docs
	$(PY) src/provenant/ste_linter.py README.md GTM.md docs/X_ARTICLE_DRAFT.md docs/ENGINEERING_NOTES.md

api: ## FastAPI backend on :8000
	$(PY) -m uvicorn provenant.api.server:app --host 127.0.0.1 --port 8000

ui: ## Vite dev server on :5173 (proxies /api to :8000)
	cd web && npm install && npm run dev

mcp: ## zero-API-key MCP server over stdio (host AI = the model)
	$(PY) -m provenant.mcp_server

demo: ## launch FastAPI (:8000) and Vite UI (:5173) together
	@echo "API: http://127.0.0.1:8000  |  UI: http://127.0.0.1:5173  |  MCP: provenant-mcp"
	$(PY) -m uvicorn provenant.api.server:app --host 127.0.0.1 --port 8000 & \
	(cd web && npm install && npm run dev)

verify-audit: ## recompute the SHA-256 hash chain of artifacts/decision_audit.jsonl
	$(PY) -m provenant.audit

test-security: ## 12 adversarial guardrail tests (no HydraDB, no LLM)
	$(PY) -m pytest -q tests/test_security_guardrails.py tests/test_governance.py

test-brutal: ## security suite + 6 persona simulations -> results/brutal_redteam_report.md
	$(PY) scripts/run_persona_redteam.py

export-dpo: ## captured preference pairs -> artifacts/dpo/{train,val}.jsonl (TRL DPO format; no training)
	$(PY) scripts/export_dpo_dataset.py

load-sanctions: ## load OpenSanctions targets.simple.csv into HydraDB namespace `sanctions` (screening index)
	$(PY) scripts/load_sanctions.py

ROWS ?= 1000000
scale-test: ## SYNTHETIC load + latency test in namespace scale_synthetic (ROWS=10000 to start small)
	$(PY) scripts/scale_test.py --rows $(ROWS)

sweep: ## watchlist sweep: new adverse graph + sanctions findings only (exit 2 = new); see docs/SCHEDULING.md
	$(PY) scripts/watchlist_sweep.py --watchlist config/watchlist.example.txt

health: ## early-warning indicators (docs/PREMORTEM.md); exit 2 when one is breached
	$(PY) scripts/health_report.py
