# Calibration run, 14 December 2026

Written in ASD-STE100 Simplified Technical English.

We tried to make the answers better without a change to the test set. We used only the calibration split (100 seeded questions from `dev_200`, `--sample 100 --seed 42`). The test numbers in the README did not change.

## What we tried

1. **Answer prompt v2** (`src/provenant/generator.py`, `PROVENANT_GEN_PROMPT=v2`). The same format, with rules to combine records and to read dates and sources from the headers. All three systems use the same prompt.
2. **Source-balanced context for Provenant** (`order: "source_balanced"`, `candidate_budget_x: 3.0`). The same 3,200-token budget. One passage from each news source that the question names comes first.

`scripts/run_eval.py --reuse-retrieval-from v1` asks the new prompt over the saved retrieval, so the graph is read 0 more times.

## Results (official MultiHop-RAG rule, 100 questions; exact match in brackets)

| Setup | Vector RAG | Vector + rerank | Provenant |
|---|---|---|---|
| Prompt v1 (published setup) | 64% (63%) | 70% (65%) | 67% (68%) |
| Prompt v2 | 61% (62%) | 68% (66%) | 70% (69%) |
| Prompt v2 + source-balanced | n/a | n/a | 72% (69%) |

## Two more tries, same 100 questions

3. **Second look** (`PROVENANT_SECOND_LOOK=1`). When the first answer is "Insufficient information", the model reads the same records one more time. The same step for all three systems.
4. **A stronger reader.** Claude Sonnet 5.5 writes the answers for all three systems, over the same saved retrieval (`--reuse-model`).

| Setup | Vector RAG | Vector + rerank | Provenant |
|---|---|---|---|
| Second look, Claude Haiku 5.5 | 65% | 71% | 69% |
| Claude Sonnet 5.5 as the reader | 64% | 71% | 69% |

The second look adds 1 to 2 points for each system and about 40% more cost for each question. The stronger reader changes nothing.

**Why.** We counted how many of the gold evidence articles each context held, for the 75 questions that have an answer (Sonnet run). Provenant held all of them for 21 questions, some for 51 and none for 3. With all the evidence in the context, the answer was correct for 11 of 21 questions. Thus the reader fails on many comparison and time questions also when the evidence is complete. Retrieval is not the only limit on this benchmark.

## Decision

- **Prompt v2 is not adopted.** It helps Provenant by 3 points and hurts both baselines by 2 to 3 points. A shared prompt that helps only one system makes the comparison unfair.
- **Source-balanced context is not adopted.** On exact match it is level with the published setup (69% against 68%). On 100 questions a difference below about 9 points is noise.
- **Second look and the stronger reader are not adopted.** The gain is below the noise of 100 questions.
- The published test numbers stay as they are.

## Notes

- The official rule splits on whitespace and does not remove punctuation (as in the MultiHop-RAG `qa_evaluate.py`). Thus "No." does not match "No". In the published test answers, 5% of short answers end with a full stop, at the same rate for all three systems (12, 15 and 11 answers).
- We found and fixed a bug: a question kept a provider lane from an older setup, and the run stored an error for it. Now the router uses only a configured lane (`scripts/run_eval.py`, `LaneRouter.lane_for`).
