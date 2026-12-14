# Provenant: known limits

Written in ASD-STE100 Simplified Technical English. Each limit has a source file.

- **Speed.** Benchmark p50 was 117 s with 24 questions in parallel. One question at a time on an idle machine, the median of 10 random test questions was 38.8 s (`README.md`, Benchmark). Each question reads the graph hop by hop on HydraDB 0.5.0 in WSL (`docs/PREMORTEM.md`, cause 3).
- **Accuracy on public news.** Plain Claude Sonnet already knew 17 of 18 famous 2023 answers (`results/personas/scorecard.md`). We do not claim a large accuracy gain on famous facts.
- **Analyst accuracy.** On the 24 persona tasks, plain Opus and Fable got 16 of 18 gold answers. Haiku and Sonnet with Provenant got 12 and 11 (`results/personas/scorecard.md`). Provenant abstains when one clause has no source. That is right for compliance and costs accuracy on this news set.
- **Corpus date.** One brutal-suite gold answer follows the corpus (12 October 2023). The real-world date may differ.
- **Judge.** One model family graded the blind judge batches. We did not use a second judge.
- **Sanctions data licence.** The demo loads 74,541 OpenSanctions entities (`artifacts/sanctions_load_report.json`). The licence is CC BY-NC 4.0, non-commercial. For commercial use, load the OFAC SDN list or your own licensed list (`docs/PREMORTEM.md`, cause 4).
- **Scale test is synthetic.** `results/scale_test.json` measures load and latency only. It makes no accuracy claim. At 10,000 rows, two-hop p50 was 9.81 ms and three-hop p50 was 9.93 ms, with 0 wrong results in 200 queries for each kind. Client and HydraDB ran on one machine with other workloads.
- **Rules find patterns.** They do not find all misconduct. POL-012 compares numbers, not meaning. POL-009 and POL-010 see only the edges on the retrieved path (`docs/POLICY_PACKS.md`, Limits).
- **Audit chain.** A cut at the end of the audit log needs an external anchor to show (`docs/PREMORTEM.md`, cause 9).
- **No model training.** Provenant records preference pairs. It trains no model (`docs/SCIENTIFIC_ARCHITECTURE.md`).

