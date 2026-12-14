"""Provenant: answer from a HydraDB graph walk, abstain when the graph structurally cannot answer.

Flow for one question (like a detective with a corkboard):
  1. check_answerable  - are the people/companies in the question even on the board, and connected by real
                         strings (not only via a "hub" pin that touches everything)? No LLM. If not: abstain, $0.
  2. retrieve          - walk the strings in HydraDB (bfs or ppr, hubs not walked through), collect numbered
                         passages + typed, time-stamped facts.
  3. generate          - the shared generator answers from those numbered records only.
  4. check_citations   - every [n] must exist and its record must contain what the sentence claims. No LLM.

All tunables live in ProvenantConfig and are chosen on splits/dev_200.json only (scripts/calibrate.py),
then frozen in configs/provenant.json.
"""

from __future__ import annotations

import json
import os
import time
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from selfgraph import SelfGraph
from selfgraph.errors import StoreError

from .config import get_settings
from .dataset import NULL_ANSWER, Question
from .generator import CONTEXT_TOKEN_BUDGET, Generator, citation_report, fit_budget, is_abstention, parse_answer
from .graph_store import edges_around, source_of_versions, version_of_chunk
from .systems import ContextItem, SystemAnswer, Usage, empty_question_answer


class ProvenantConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    strategy: Literal["bfs", "ppr"] = "ppr"
    depth: int = Field(2, ge=1, le=4)
    k: int = Field(20, ge=1, le=100)
    max_nodes: int = Field(200, ge=10, le=2000)
    answerable_depth: int = Field(3, ge=1, le=4)
    abstain_verdicts: tuple[str, ...] = ("not_answerable",)
    question_terms: Literal["auto", "ner"] = "ner"
    order: Literal["selfgraph", "passages_first", "source_balanced"] = "passages_first"
    candidate_budget_x: float = Field(1.5, ge=1.0, le=6.0)
    calibrated_on: str = "default (not yet calibrated)"


def config_path() -> Path:
    override = os.environ.get("PROVENANT_CONFIG")
    return Path(override) if override else get_settings().configs_dir / "provenant.json"


def load_config(path: Path | None = None) -> ProvenantConfig:
    path = path or config_path()
    if path.exists():
        return ProvenantConfig.model_validate_json(path.read_text(encoding="utf-8"))
    return ProvenantConfig()


@lru_cache(maxsize=1)
def _nlp():  # type: ignore[no-untyped-def]
    import spacy

    return spacy.load("en_core_web_sm", disable=["lemmatizer"])


_TERM_LABELS = {"PERSON", "ORG", "GPE", "LOC", "PRODUCT", "EVENT", "WORK_OF_ART", "FAC", "NORP", "LAW"}


def question_terms(query: str) -> list[str] | None:
    """Named spans in the question (generic NER, no benchmark templates). None -> SelfGraph's own term split."""
    doc = _nlp()(query[:5000])
    terms = []
    for e in doc.ents:
        if e.label_ in _TERM_LABELS:
            t = " ".join(e.text.split()).strip(" '\"“”‘’.,?")
            if t.lower().startswith("the "):
                t = t[4:]
            if len(t) > 1:
                terms.append(t)
    return list(dict.fromkeys(terms)) or None


class Manifest:
    """doc metadata + SelfGraph source-version -> doc map written by ingestion."""

    def __init__(self, path: Path) -> None:
        data = (
            json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"articles": {}, "source_versions": {}}
        )
        self.articles: dict[str, dict[str, str]] = data["articles"]
        self.versions: dict[str, str] = data["source_versions"]


class ProvenantSystem:
    name = "provenant_hydradb"

    def __init__(
        self,
        graph: SelfGraph,
        generator: Generator,
        config: ProvenantConfig | None = None,
        manifest: Manifest | None = None,
    ) -> None:
        self.graph = graph
        self.generator = generator
        self.config = config or load_config()
        s = get_settings()
        self.manifest = manifest or Manifest(s.artifacts_dir / f"manifest_{graph.namespace}.json")

    def generation_contract(self) -> dict[str, Any]:
        return self.generator.contract()

    async def _doc_of_versions(self, versions: list[str]) -> dict[str, str]:
        known = {v: self.manifest.versions[v] for v in versions if v in self.manifest.versions}
        missing = [v for v in versions if v not in known]
        if missing:
            known.update(await source_of_versions(self.graph, missing))
        return known

    async def retrieve_items(self, query: str, depth: int | None = None) -> tuple[list[ContextItem], Any]:
        cfg = self.config
        res = await self.graph.retrieve(
            query,
            strategy=cfg.strategy,
            depth=min(depth, cfg.depth) if depth else cfg.depth,
            k=cfg.k,
            max_nodes=cfg.max_nodes,
            budget_tokens=int(CONTEXT_TOKEN_BUDGET * cfg.candidate_budget_x),
            skip_hubs=True,
            numbered=True,
        )
        evidence = res.evidence or []
        rels = {r.id: r for r in res.subgraph.relations}
        ents = {e.id: e for e in res.subgraph.entities}
        doc_of = await self._doc_of_versions(sorted({version_of_chunk(e.id) for e in evidence if e.kind == "passage"}))
        items: list[ContextItem] = []
        for ev in evidence:
            if ev.kind == "passage":
                doc = doc_of.get(version_of_chunk(ev.id))
                meta = self.manifest.articles.get(doc or "", {})
                items.append(
                    ContextItem(
                        n=ev.n,
                        kind="passage",
                        id=ev.id,
                        text=ev.text,
                        doc_id=doc,
                        url=meta.get("url"),
                        published_at=meta.get("published_at"),
                        source=meta.get("source"),
                    )
                )
            elif ev.kind == "relation":
                r = rels.get(ev.id)
                when = r.event_time.date().isoformat() if r is not None and r.event_time else None
                state = "" if r is None or r.is_current else " [superseded]"
                text = ev.text + (f" (as of {when})" if when else "") + state
                items.append(ContextItem(n=ev.n, kind="relation", id=ev.id, text=text, published_at=None))
            elif ev.kind == "entity":
                e = ents.get(ev.id)
                if e is not None and e.type == "Article":
                    props = e.properties or {}
                    text = (
                        f'Article "{e.name}" published by {props.get("source", "?")} on '
                        f"{str(props.get('published_at', '?'))[:10]}"
                    )
                    items.append(
                        ContextItem(
                            n=ev.n,
                            kind="entity",
                            id=ev.id,
                            text=text,
                            doc_id=ev.id.removeprefix("article:"),
                            url=str(props["url"]) if props.get("url") else None,
                        )
                    )
                else:
                    items.append(ContextItem(n=ev.n, kind="entity", id=ev.id, text=ev.text))
        if self.config.order == "passages_first":
            items.sort(key=lambda it: (it.kind != "passage", it.n))
        elif self.config.order == "source_balanced":
            items = self._source_balanced(query, items)
        return items, res

    def _source_balanced(self, query: str, items: list[ContextItem]) -> list[ContextItem]:
        """Passages first; before them, the best passage of each news source the question names, in question order.

        The same token budget then keeps one record from every named source, so a question that compares three
        publishers sees all three instead of the top passages of one or two of them.
        """
        q = query.casefold()
        sources = {a.get("source") for a in self.manifest.articles.values() if a.get("source")}
        named = sorted((s for s in sources if s.casefold() in q), key=lambda s: q.find(s.casefold()))
        passages = sorted((it for it in items if it.kind == "passage"), key=lambda it: it.n)
        first: list[ContextItem] = []
        for src in named:
            hit = next((it for it in passages if it.source == src and it not in first), None)
            if hit is not None:
                first.append(hit)
        rest = [it for it in passages if it not in first]
        return first + rest + [it for it in items if it.kind != "passage"]

    async def graph_trace(self, res: Any, limit: int = 60) -> dict[str, Any]:
        """Nodes + typed, time-stamped edges for the UI, including retired edges, read from HydraDB."""
        seeds = [s.id for s in res.seeds][:8]
        edges = await edges_around(self.graph, seeds, limit=limit * 4)
        sub_rel_ids = {r.id for r in res.subgraph.relations}
        edges = [e for e in edges if e["rid"] in sub_rel_ids or not e["current"]]
        provenance = {"MENTIONS", "PUBLISHED", "RELATED_TO", "CO_MENTIONED"}
        edges = sorted(edges, key=lambda e: e["rel"] in provenance)[:limit]  # stable: facts before provenance
        names = {e.id: (e.name, e.type) for e in res.subgraph.entities}
        node_ids = sorted({e["src"] for e in edges} | {e["dst"] for e in edges} | set(seeds))
        return {
            "seeds": seeds,
            "hubs": list(res.hubs),
            "nodes": [
                {
                    "id": n,
                    "name": names.get(n, (n.split(":", 1)[-1], ""))[0],
                    "type": names.get(n, ("", n.split(":", 1)[0]))[1],
                }
                for n in node_ids
            ],
            "edges": [
                {
                    "src": e["src"],
                    "rel": e["rel"],
                    "dst": e["dst"],
                    "current": bool(e["current"]),
                    "event_time": e.get("event_time"),
                    "id": e["rid"],
                }
                for e in edges
            ],
        }

    async def answer(self, question: Question, *, include_graph: bool = False) -> SystemAnswer:
        if (blank := empty_question_answer(question, self.name)) is not None:
            return blank
        cfg = self.config
        t0 = time.perf_counter()
        terms = question_terms(question.query) if cfg.question_terms == "ner" else None
        answerability: dict[str, Any]
        try:
            rep = await self.graph.check_answerable(question.query, terms=terms, depth=cfg.answerable_depth)
            answerability = {
                "verdict": rep.verdict,
                "missing": rep.missing,
                "connected": rep.connected,
                "hub_only": [list(h) if isinstance(h, list | tuple) else h for h in rep.hub_only],
                "terms": [t.term for t in rep.terms],
            }
        except StoreError as exc:  # e.g. a HydraDB query timeout: never abstain on an error, answer normally
            answerability = {"verdict": "error", "error": str(exc)[:300], "missing": [], "hub_only": [], "terms": []}
        if answerability["verdict"] in cfg.abstain_verdicts:
            return SystemAnswer(
                qid=question.qid,
                system=self.name,
                answer=NULL_ANSWER,
                response=f"Answer: {NULL_ANSWER}",
                abstained=True,
                abstain_reason=f"check_answerable:{answerability['verdict']}",
                context=[],
                retrieved_doc_ids=[],
                citations={"ok": True, "skipped": "abstained"},
                answerability=answerability,
                graph=None,
                retrieval_ms=(time.perf_counter() - t0) * 1000,
                generation_ms=0.0,
                usage=Usage(),
            )
        graph: dict[str, Any]
        try:
            items, res = await self.retrieve_items(question.query)
            graph = (
                await self.graph_trace(res)
                if include_graph
                else {
                    "seeds": [s.id for s in res.seeds][:8],
                    "hubs": list(res.hubs),
                    "subgraph_entities": len(res.subgraph.entities),
                    "subgraph_relations": len(res.subgraph.relations),
                }
            )
        except StoreError as exc:  # a failed graph read is scored as what it is: no evidence for the generator
            items, graph = [], {"error": str(exc)[:300]}
        items = fit_budget(items)
        retrieval_ms = (time.perf_counter() - t0) * 1000
        comp, gen_ms = await self.generator.generate(question.query, items)
        short, evidence = parse_answer(comp.text)
        abstained = is_abstention(short)
        return SystemAnswer(
            qid=question.qid,
            system=self.name,
            answer=short,
            response=comp.text,
            abstained=abstained,
            abstain_reason="generator" if abstained else None,
            context=items,
            retrieved_doc_ids=list(dict.fromkeys(it.doc_id for it in items if it.doc_id)),
            citations=citation_report(evidence, items, abstained),
            answerability=answerability,
            graph=graph,
            retrieval_ms=retrieval_ms,
            generation_ms=gen_ms,
            usage=Usage(
                prompt_tokens=comp.prompt_tokens,
                completion_tokens=comp.completion_tokens,
                usd=self.generator.client.price.cost(comp.prompt_tokens, comp.completion_tokens),
                cached=comp.cached,
                lane=comp.lane or None,
            ),
        )
