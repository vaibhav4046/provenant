# Provenant — 4:30 Loom walkthrough script

Speak at a calm pace (about 145 words per minute). Read every number from `results/metrics.json` before you record. Tab 1: `http://localhost:5173/`. Tab 2: `http://localhost:5173/about`. Tab 3: `http://localhost:5173/dashboard`. App 4: OpenCode on `ses_provenant_demo_01`.

## [0:00 – 0:40] Hook and the real problem — Landing Page `/`

"Hi, I am Vaibhav Lalwani, and I created Provenant.

Let me start with the real problem we built this to solve.

When a risk analyst or diligence team asks a normal AI to check a company, vector search grabs passages that look similar on the surface. It does not connect facts across three different articles. It does not tell you when a CEO left or a lawsuit changed last month. And when the answer is not in your documents, the AI guesses from memory anyway.

In financial risk, one missed sanction or one outdated fact is not a small bug. It is a regulatory breach or a bad multi-million-dollar deal.

Provenant fixes that. It plugs a versioned graph database into the AI tools teams already pay for — Claude, Copilot, ChatGPT, or OpenCode — with zero extra API keys."

## [0:40 – 1:25] Hard evidence — `/about`, Evidence section

"I do not want to pitch claims without proof, so let us look at the evidence on our About page.

First, a real, unedited test on five analyst checks: three sanctions screenings and two court questions not in our local records. Claude Opus alone finished in 15 seconds. It missed all three real sanctions matches, named zero checkable sources, and guessed court facts from memory. Claude Haiku with Provenant caught all three sanctions lists, halted them, refused to guess on the missing court records, and opened two approval tickets.

Second, we benchmarked on MultiHop-RAG: 609 real news articles, with the same Claude Haiku across all three systems. On Hit@4 — finding the right articles — plain vector RAG scored 58.6 percent, reranked RAG 70.3 percent, and Provenant 78.8 percent. That is a 20-point jump over vector RAG. On final accuracy: 50.6 percent for vector RAG, 56.8 percent for reranked RAG, and 57.6 percent for Provenant. Every number reruns with `make eval`."

## [1:25 – 1:55] The cost — `/about`, Cost section

"Why do companies pay to fix this? Look at the cost today.

Mid-market diligence teams burn hours on manual triage. Screening queues flood analysts with over 70 percent false positives. Deep checks take two to eight hours per case, stitching timelines across disconnected documents.

Large platforms like AlphaSense or Palantir cost from 45,000 to over 125,000 dollars a year. Those prices shut out teams of five to fifty people, yet a basic chatbot still fails them. Provenant fills that gap."

## [1:55 – 2:45] Plain-English solution — `/about`, Architecture section

"Here is how Provenant solves it, in plain English.

Think of MCP like a USB-C port for AI. Companies already pay for Claude, Copilot, or OpenCode. They plug Provenant into that AI in one click, instead of buying another chatbot.

Behind the plug sits HydraDB, our graph database, and SelfGraph, which turns text into connected facts. We loaded 609 MultiHop-RAG articles into 21,576 connected entities. We turned on fact superseding: when a newer report updates an older fact, HydraDB retires the old edge but keeps the date history. You can ask what is true today and what was true last November.

We also loaded 74,541 real OpenSanctions entities in under 50 seconds, in their own namespace.

Before the AI writes a word, SelfGraph checks whether the graph connects the entities in your question. If there is no path, Provenant stops — zero guessing, zero tokens. After the answer, SelfGraph checks every `[n]` citation against the real source.

We also rewrote list scans into anchored ID seeks, cutting one read from 400 milliseconds to 4 milliseconds."

## [2:45 – 4:05] Live product and OpenCode MCP session

"Let us walk through the live product.

On the home screen, pick your AI, copy one MCP config, and you are live. You can see the green HydraDB badge and the connected sources.

Now I switch into OpenCode, where Provenant MCP is connected. I pre-loaded a realistic diligence session so you can see the tool traces without watching me type.

Turn 1: OpenCode calls `provenant_check_sources` and confirms 21,576 news entities, 74,541 OpenSanctions records, and the active policy rules.

Turn 2: we screen three counterparties. Provenant names the exact sanctions lists and locks approval tickets.

Turn 3: a multi-hop timeline check. Vector RAG misses the cross-document link; Provenant walks the HydraDB edges, shows the dates, and verifies every citation.

Turn 4: a trap question about a court sentence not in our records. Provenant refuses to guess and stops at zero tokens.

Live follow-up: 'Check pending approval tickets and verify the audit chain.'

Now the dashboard: the locked tickets wait in the Decision Inbox with the graph path attached. Low-risk noise auto-clears. Sanctions, lawsuits, and changed facts always lock for human sign-off."

## [4:05 – 4:30] Close

"Everything you saw is reproducible. Clone the repo, run `make up`, `make ingest`, and `make eval`. We also reported two real bugs in SelfGraph, both approved by the maintainer.

Vector RAG guesses. Provenant proves it. Thanks for watching."

## Pre-record checklist

1. HydraDB ready on `/readyz` and MCP server connected in OpenCode.
2. OpenCode session `ses_provenant_demo_01` pre-loaded with all four turns.
3. Tab 1 `/`, Tab 2 `/about`, Tab 3 `/dashboard`; browser zoom at 100 percent.
4. Follow-up prompt on clipboard: "Check pending approval tickets and verify the audit chain."
5. Read the exact frozen numbers from `results/metrics.json` before recording.
