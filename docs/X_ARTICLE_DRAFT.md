# DRAFT: do not publish until a script fills each [VERIFY] from `results/`

Written in ASD-STE100 Simplified Technical English.

## The CEO changed three times in five days. Does your AI know?

OpenAI, November 2023. The corpus that we test on has the dates (`data/corpus.json`):

- 17 November: the board removes Sam Altman. Mira Murati becomes interim CEO (TechCrunch, 17 Nov).
- 19 November: Emmett Shear replaces Murati as interim CEO (TechCrunch timeline).
- 21 November: OpenAI and Altman agree that he will return as CEO (TechCrunch timeline).

Three changes. Five days. Articles from these days name different CEOs. Each article was true on its day.

Now ask an AI assistant "Who is the CEO?". A search-based assistant finds the text that looks most similar to your question. Similar is not the same as current.

### What we saw in a test

We gave 24 analyst tasks to plain Claude Sonnet, with no tools (`results/personas/scorecard.md`):

- It got 17 of 18 gold answers correct.
- It gave an answer to 1 of 6 questions that the evidence could not answer.
- 14 of 24 answers had citations.
- 0 of 24 citations were machine-verified.

The model is good. It knew famous 2023 facts. But a risk analyst cannot send "the model knew" to a reviewer. The reviewer asks "Where does that come from?" and "Is it still true?".

With Provenant, the same tasks gave: `22/24`.

### What Provenant is

Provenant is an MCP server, a CLI and an agent skill. Your AI is the fuel. Provenant is the engine.

Your AI writes the answer. Provenant gets the evidence and checks the draft. Provenant does not call an LLM, so it needs no LLM API key.

Connect it in one line:

```
claude mcp add provenant -- provenant-mcp
```

Codex, VS Code Copilot, a local Ollama model and other hosts have configs in the repo. A host with no MCP can use the CLI.

### What it does for each question

1. **It asks the graph first.** Provenant reads a HydraDB knowledge graph. If the graph cannot connect the question, Provenant abstains at 0 LLM tokens.
2. **It walks a dated path.** When a newer article replaces a fact, the old edge is marked superseded. It stays readable. Thus "who is CEO now" and "who was CEO on 18 November" can both get the correct answer.
3. **It gives numbered evidence.** Your AI must cite each claim as `[n]`.
4. **It checks each citation.** A citation that points to no record fails.
5. **It stops risky answers for a person.** 17 rules cover litigation, M&A, executive turnover, sanctions, unsupported figures, stale evidence and more. Each rule cites its framework, for example OCC Bulletin 2023-17, FATF Recommendation 10 or EU AI Act Art. 14. A hit sends the answer to a Decision Inbox. A person decides. The AI cannot.
6. **It records each step.** Evidence, decisions and human dispositions go into a SHA-256 hash chain. `make verify-audit` checks it.

### The benchmark

MultiHop-RAG has 609 news articles and multi-hop questions. Some questions have no answer in the corpus.

The dataset has no official test split. We use a stratified, seeded sample of 500 questions from our held-out split of 2,356 questions. This split does not share questions with the 200 that we used for calibration. The sample has the same type mix as the held-out split.

All 3 systems use one model: Claude Haiku 5.5. It writes each answer through Provenant's no-key host mode. `make eval-host` rescores the saved answers. `make eval` reruns all of them with any LiteLLM model.

| | Vector RAG | + Rerank | Provenant |
|---|---|---|---|
| Accuracy | 50.6% | 56.8% | 57.6% |
| Temporal questions | 36.3% | 36.3% | 38.0% |
| Abstention F1 | 0.33 | 0.38 | 0.37 |
| Citations that resolve | 100.0% | 97.8% | 100.0% |
| Cost per question | $0.00034 | $0.00034 | $0.00034 |

Accuracy difference, Provenant minus vector RAG, with a 95% confidence interval: +7.0 points (95% CI +2.6 to +11.4).

### What it does not do yet

- **It is slow.** One question took 17 to 39 seconds on our test machine. Caches bring a warm repeat question to about 16 to 20 seconds (`docs/PREMORTEM.md`).
- **The demo sanctions data is non-commercial.** We loaded 74,541 OpenSanctions entities under CC BY-NC 4.0 (`artifacts/sanctions_load_report.json`). For paid use, load the OFAC SDN list or your own licensed list.
- **Rules find patterns.** They do not find all misconduct. A person signs each HIGH and CRITICAL finding.
- **It trains no model.** It records preference pairs that a firm can use later on its own hardware.

### Open source

Provenant runs on open-source HydraDB and SelfGraph. We found two SelfGraph problems and filed them: [#1496](https://github.com/hydra-db/selfgraph/issues/1496) (decimal numbers pass `check_citations`) and [#1497](https://github.com/hydra-db/selfgraph/issues/1497) (a CJK and Thai regression).

### Try it

Repo: [VERIFY: repo URL]

```
uv tool install git+[VERIFY: repo URL]
docker compose up -d
claude mcp add provenant -- provenant-mcp
```

Then ask your AI a risk question. It will show the path, cite each claim and stop when it cannot prove the answer.
