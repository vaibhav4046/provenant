# The CEO changed three times in five days. Does your AI know?

OpenAI, November 2023. The news corpus that we test on has the dates:

- 17 November: the board removes Sam Altman. Mira Murati becomes interim CEO.
- 19 November: Emmett Shear replaces Murati.
- 21 November: Altman agrees to return as CEO.

Three changes. Five days. Each article was true on its day.

Ask a search-based AI "Who is the CEO?" and it finds the text that looks most similar to your question. Similar is not the same as current.

A risk analyst cannot send "the model said so" to a reviewer. The reviewer asks two questions: "Where does that come from?" and "Is it still true?"

## We built Provenant for that reviewer

Provenant is an MCP server for risk analysts. Your AI writes the answer. Provenant gets the evidence from a HydraDB knowledge graph that SelfGraph builds, checks each citation, and stops a risky answer until a person signs.

It calls no LLM. It needs no API key. Connect it in one line:

```
claude mcp add provenant -- provenant-mcp
```

## What we measured

**Against vector RAG.** MultiHop-RAG, 500 held-out questions, one model for every system (Claude Haiku 5.5).

- Provenant 57.6%. Vector RAG 50.6%. That is +7.0 points (95% CI +2.6 to +11.4).
- Provenant found the right evidence for 78.7% of questions. Vector RAG: 58.6%. Reranked RAG: 70.3%.
- Against reranked RAG the accuracy is level (57.6% and 56.8%). We say so.

**Against bigger models.** 60 analyst questions, a blind judge, five systems.

- Claude Haiku + Provenant: 29 fully correct. Plain Opus 5.5: 30. Plain Fable 5.2: 30. Level, at a list price of $0.10 per million input tokens against $4 and $8.
- When an answer needed a person, Provenant stopped 8 to 9 times in 10. The plain models stopped 1 to 2 times in 10.
- A machine checked 60 of 60 Provenant citations. For the plain models: 0.

**The cost.** Provenant is slow. One question takes about 39 seconds alone and about 117 seconds under load. The time buys a checked path and an audit record.

## What we learned

We tried four ways to make the score better on 100 calibration questions: a new prompt, a new context order, a second look, and a stronger reader. None of them beat noise. We kept the first numbers and published the tries.

## Open source

Provenant found a bug in SelfGraph: `5.3%` passed a citation check against a record that said `3.5%`. We filed the issue, waited for approval, and sent the fix for both SDKs: hydra-db/selfgraph#1574.

## Try it

- Site: https://provenant-theta.vercel.app
- Code: https://github.com/vaibhav4046/provenant

```
uv tool install git+https://github.com/vaibhav4046/provenant
docker compose up -d
claude mcp add provenant -- provenant-mcp
```

Ask your AI a risk question. It shows the path, cites each claim, and stops when it cannot prove the answer.
