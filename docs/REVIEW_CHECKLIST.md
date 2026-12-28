# Checklist for a human reviewer (about 30 minutes)

Written in ASD-STE100 Simplified Technical English. No person has reviewed this work yet. Please try to break it.

## 1. Run it (10 minutes)

```bash
bash scripts/phase5_demo.sh
```

- [ ] The command ends with exit code 0.
- [ ] You see `GATE PASS`, then `GATE FAIL` for the broken retriever.

## 2. Check three claims (10 minutes)

- [ ] Open `results/SCORECARD.md`, section 1. Do the lenient and strict rows give a different order? Does any
      sentence in `README.md` still call one system the winner?
- [ ] Open `results/agent/cloud-qwen2.5-1.5b/failures.md`. Read the examples. Is each class correct?
- [ ] Pick five rows of `results/agent/cloud-qwen2.5-1.5b/runs/langgraph_agent.jsonl`. Do the cited records
      support the answers?

## 3. Look for weak points (10 minutes)

- [ ] `scripts/eval_gate.py`: find a change that makes retrieval worse and still passes. The gate does not cover
      the graph pipeline, keyword search or the reranker.
- [ ] `scripts/brief.py`: find a setting that sends note text off the machine without `--allow-remote`.
- [ ] `python -m provenant.sanctions screen "..."`: find a listed name that a small change in spelling hides.
- [ ] `infra/azure/main.tf` and `cost.md`: is a billed resource missing?

## Report

Write what you found as an issue or a comment. A finding with a command that shows it is best.
