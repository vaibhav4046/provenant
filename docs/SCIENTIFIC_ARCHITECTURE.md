# Scientific architecture

This page connects each research idea to the code that applies it and the test that proves it. We list a row only if its test passes. Provenant trains no model. It changes the system around the model: the evidence, the prompt, the checks and the loop.

| Idea (paper) | What Provenant does | Code | Test |
|---|---|---|---|
| Attention (Vaswani et al., 2017) | It sends a small, dense packet: the HydraDB path and numbered records inside a token budget, not a large chunk dump. | `harness.render_packet`, `generator.fit_budget` | `tests/test_abstention_and_citations.py` |
| Scaling laws (Kaplan et al., 2020) and Chinchilla (Hoffmann et al., 2022) | It spends model work only where there is risk. Each call gets a compute tier, from T0 (zero tokens) to T3 (human). | `cascade.prep_tier`, `cascade.commit_tier` | `tests/test_cascade.py`, `tests/test_preference_flywheel.py::test_compute_tiers` |
| Few-shot learning (Brown et al., 2020) | Three fixed examples (a multi-hop citation, a superseded fact, an abstention) sit in a byte-identical prefix. | `prompt_contract.STATIC_PREFIX` | `tests/test_preference_flywheel.py::test_static_prefix_is_byte_identical` |
| Chain-of-thought (Wei et al., 2022) | Reasoning steps must cite the graph: each `PathTrace` and `TemporalCheck` line needs a record that exists. | `prompt_contract.check_steps` | `python -m provenant.prompt_contract` (self-check) |
| Retrieval-augmented generation (Lewis et al., 2020) | Retrieval is a walk in a versioned graph. Superseded edges, `as_of` reads and an answerability check run before any generation. | `retriever.ProvenantSystem`, SelfGraph on HydraDB | `tests/test_temporal_versioning.py`, `tests/test_fairness_invariants.py` |
| ReAct (Yao et al., 2022) | The tool loop is fixed and bounded: check sources, prepare evidence, write, verify. At most 3 hops, 1 revision, and a graph timeout (60 s by default, set by PROVENANT_QUERY_TIMEOUT_S) that fails closed. | `cascade.MAX_REVISIONS`, `cascade.QUERY_TIMEOUT_S`, `harness.verify_and_commit` | `tests/test_review_fixes.py`, `tests/test_personas.py` |
| Constitutional AI (Bai et al., 2022) | Written rules (POL-001 to POL-017) are code. The host AI's challenger objections count only if they cite a record or a rule. | `governance.decide`, `cascade.filter_objections` | `tests/test_governance.py`, `tests/test_policy_packs.py`, `tests/test_cascade.py` |
| RLHF (Ouyang et al., 2022) and DPO (Rafailov et al., 2023) | Real events (citation repair, challenger revision, human disposition) become preference pairs in TRL format. Nothing is trained here. | `preference_logger`, `scripts/export_dpo_dataset.py` | `tests/test_preference_flywheel.py` |
| LoRA (Hu et al., 2021) | Each record carries `tenant_id`, so a firm's data stays separate for a later per-firm adapter. This is a design for later, not a result. | `preference_logger.log_pair` | `tests/test_preference_flywheel.py` |
| Recursive harnessing (Harness², 2026) | Task level: Propose (4 candidate answer strategies, general and risk-domain), Probe (Provenant scores each draft against the same evidence, with no LLM judge), Select and Compose (blind pick plus a contrast list). Harness level: a per-domain library moves a strategy first after 3 blind wins, and verified events become lessons in the skill. | `refine.py`, `harness.refine_start`, `harness.refine_select`, `scripts/compose_lessons.py` | `tests/test_refine.py`, `tests/test_lessons.py` |

## What this does not claim

- We do not claim that these ideas make a small model equal to a large one. The benchmark in `results/` measures what the system does. Read the numbers there.
- The preference data is for training that a firm runs on its own hardware later. Provenant does not train a model.
- The rules find patterns. They do not find all misconduct. A person signs every HIGH and CRITICAL finding.
