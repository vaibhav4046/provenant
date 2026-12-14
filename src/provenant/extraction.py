"""Turn an article into typed facts, once, and cache them forever.

Picture a librarian reading each newspaper article exactly one time and filling
in an index card per fact (who, did what, to whom, quoted from where). The cards
(artifacts/extractions.jsonl) are reused on every rebuild, so rebuilding HydraDB
costs $0. `--fresh-extract` throws the cards away and reads again.

Two librarians are available and produce the same card format:
  * LLMExtractor   - any litellm model, strict JSON, temperature 0;
  * SpacyExtractor - $0, fully deterministic NER + dependency relations.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections import Counter
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from .dataset import Article
from .llm import LLMClient
from .schema import EXTRACTABLE_ENTITY_TYPES, EXTRACTABLE_RELATIONS, SCHEMA_VERSION, canonical_type
from .tokens import count_tokens, encoding

EntityType = Literal["Organization", "Person", "Product", "Event", "Location", "Metric"]
assert set(EntityType.__args__) == set(EXTRACTABLE_ENTITY_TYPES)  # type: ignore[attr-defined]
RelationType = Literal[EXTRACTABLE_RELATIONS]  # type: ignore[valid-type]
Scalar = str | int | float | bool


class ExtractedEntity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    type: EntityType
    aliases: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("type", mode="before")
    @classmethod
    def _type(cls, v: Any) -> Any:
        return canonical_type(str(v)) or v

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("empty name")
        return v


class ExtractedRelation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(min_length=1, max_length=200)
    relation: RelationType
    target: str = Field(min_length=1, max_length=200)
    quote: str = Field(min_length=1, max_length=400, description="verbatim sentence fragment from the article")
    properties: dict[str, Scalar] = Field(default_factory=dict)

    @field_validator("relation", mode="before")
    @classmethod
    def _rel(cls, v: Any) -> Any:
        return str(v).strip().upper().replace(" ", "_")


class ArticleExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entities: list[ExtractedEntity] = Field(default_factory=list, max_length=120)
    relations: list[ExtractedRelation] = Field(default_factory=list, max_length=150)

    @model_validator(mode="after")
    def _endpoints_exist(self) -> ArticleExtraction:
        names = {e.name.casefold() for e in self.entities} | {a.casefold() for e in self.entities for a in e.aliases}
        bad = [r for r in self.relations if r.source.casefold() not in names or r.target.casefold() not in names]
        if bad:
            raise ValueError(
                f"{len(bad)} relation endpoint(s) not declared in entities, e.g. "
                f"{bad[0].source!r} -[{bad[0].relation}]-> {bad[0].target!r}"
            )
        return self


class ExtractionRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_id: str
    url: str
    published_at: datetime
    schema_version: str
    extractor: str
    extractor_hash: str
    extraction: ArticleExtraction
    prompt_tokens: int = 0
    completion_tokens: int = 0
    usd: float = 0.0
    created_at: datetime


class Extractor(Protocol):
    name: str

    def fingerprint(self) -> str: ...

    async def extract(self, article: Article) -> tuple[ArticleExtraction, dict[str, Any]]: ...


SYSTEM_PROMPT = """You extract a knowledge graph from one news article for a corporate & risk intelligence analyst.
Return ONLY a JSON object: {"entities": [...], "relations": [...]}.

entities: {"name": str, "type": one of %(types)s, "aliases": [str]}
  - Use the most complete proper name in the article as `name`; put other surface forms in `aliases`.
  - Only specific, named things (no pronouns, no generic nouns like "the company").
relations: {"source": entity name, "relation": one of %(rels)s, "target": entity name,
            "quote": short verbatim fragment of the article that states it, "properties": {}}
  - Both endpoints MUST appear in `entities` (by name or alias).
  - Put dates, roles, amounts or outcomes in `properties` (e.g. {"role": "CFO"}, {"amount": "$2B"}).
  - CEO_OF / PLAYS_FOR / COACHES / HAS_STATUS are current-state facts: emit them only when the article states
    them as true at publication time.
  - Use RELATED_TO only when no other relation fits.
Extract every fact a later question could depend on; do not invent facts that are not in the text."""


def _system_prompt() -> str:
    return SYSTEM_PROMPT % {"types": list(EXTRACTABLE_ENTITY_TYPES), "rels": list(EXTRACTABLE_RELATIONS)}


def _parse(text: str) -> ArticleExtraction:
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in response")
    return ArticleExtraction.model_validate(json.loads(text[start : end + 1]))


def _drop_dangling(raw: str) -> ArticleExtraction:
    """Last-resort structural repair for the retry: keep only relations whose endpoints are declared."""
    data = json.loads(raw[raw.find("{") : raw.rfind("}") + 1])
    ents = [ExtractedEntity.model_validate(e) for e in data.get("entities", [])]
    names = {e.name.casefold() for e in ents} | {a.casefold() for e in ents for a in e.aliases}
    rels = []
    for r in data.get("relations", []):
        try:
            rel = ExtractedRelation.model_validate(r)
        except ValidationError:
            continue
        if rel.source.casefold() in names and rel.target.casefold() in names:
            rels.append(rel)
    return ArticleExtraction(entities=ents, relations=rels)


class LLMExtractor:
    """Strict-JSON extraction. Invalid output -> one retry with the validation error -> else raise for the DLQ."""

    def __init__(self, client: LLMClient, max_article_tokens: int = 6000) -> None:
        self.client = client
        self.name = f"llm:{client.model}"
        self.max_article_tokens = max_article_tokens

    def fingerprint(self) -> str:
        src = json.dumps(
            [
                self.client.model,
                _system_prompt(),
                self.client.settings.extraction_max_tokens,
                self.max_article_tokens,
                SCHEMA_VERSION,
            ]
        )
        return hashlib.sha256(src.encode()).hexdigest()[:16]

    def _parts(self, article: Article) -> list[str]:
        enc = encoding()
        ids = enc.encode(article.text, disallowed_special=())
        step = self.max_article_tokens
        return [enc.decode(ids[i : i + step]) for i in range(0, max(len(ids), 1), step)]

    async def extract(self, article: Article) -> tuple[ArticleExtraction, dict[str, Any]]:
        usage = {"prompt_tokens": 0, "completion_tokens": 0, "usd": 0.0}
        merged = ArticleExtraction()
        for part in self._parts(article):
            messages = [{"role": "system", "content": _system_prompt()}, {"role": "user", "content": part}]
            c = await self.client.complete(
                messages, purpose="extraction", json_mode=True, max_tokens=self.client.settings.extraction_max_tokens
            )
            usage["prompt_tokens"] += c.prompt_tokens
            usage["completion_tokens"] += c.completion_tokens
            usage["usd"] += c.usd
            try:
                got = _parse(c.text)
            except (ValueError, ValidationError) as exc:
                retry = messages + [
                    {"role": "assistant", "content": c.text},
                    {
                        "role": "user",
                        "content": f"Your JSON failed validation:\n{str(exc)[:1500]}\n"
                        "Return the corrected JSON object only.",
                    },
                ]
                c2 = await self.client.complete(
                    retry, purpose="extraction", json_mode=True, max_tokens=self.client.settings.extraction_max_tokens
                )
                usage["prompt_tokens"] += c2.prompt_tokens
                usage["completion_tokens"] += c2.completion_tokens
                usage["usd"] += c2.usd
                try:
                    got = _parse(c2.text)
                except (ValueError, ValidationError):
                    got = _drop_dangling(c2.text)  # raises (-> DLQ) if even entities are malformed
                    usage["repaired"] = True
            merged = ArticleExtraction(
                entities=merged.entities + got.entities, relations=merged.relations + got.relations
            )
        return merged, usage


# ---- spaCy: deterministic, $0 ------------------------------------------------------------------

_NER_TYPES = {
    "PERSON": "Person",
    "ORG": "Organization",
    "GPE": "Location",
    "LOC": "Location",
    "PRODUCT": "Product",
    "EVENT": "Event",
    "WORK_OF_ART": "Product",
    "FAC": "Location",
    "MONEY": "Metric",
    "PERCENT": "Metric",
}
_VERB_RELATIONS = {
    "acquire": "ACQUIRED",
    "buy": "ACQUIRED",
    "purchase": "ACQUIRED",
    "sue": "SUED",
    "accuse": "SUED",
    "charge": "SUED",
    "launch": "LAUNCHED",
    "release": "LAUNCHED",
    "unveil": "LAUNCHED",
    "introduce": "LAUNCHED",
    "invest": "INVESTED_IN",
    "fund": "INVESTED_IN",
    "back": "INVESTED_IN",
    "partner": "PARTNERED_WITH",
    "beat": "DEFEATED",
    "defeat": "DEFEATED",
    "found": "FOUNDED",
    "own": "OWNS",
    "lead": "CEO_OF",
    "run": "CEO_OF",
    "join": "WORKS_FOR",
    "hire": "WORKS_FOR",
    "sign": "PLAYS_FOR",
    "fine": "REGULATES",
    "investigate": "REGULATES",
    "say": "REPORTED",
    "announce": "REPORTED",
    "report": "REPORTED",
    "compete": "COMPETES_WITH",
}


class SpacyExtractor:
    name = "spacy:en_core_web_sm"

    def __init__(self, max_comention_per_sentence: int = 4) -> None:
        import spacy

        self._nlp = spacy.load("en_core_web_sm")
        self._k = max_comention_per_sentence
        self.name = f"spacy:en_core_web_sm-{self._nlp.meta.get('version', '?')}"

    def fingerprint(self) -> str:
        src = json.dumps(
            [
                self.name,
                sorted(_NER_TYPES.items()),
                sorted(_VERB_RELATIONS.items()),
                self._k,
                SCHEMA_VERSION,
                "cap-by-mentions-v1",
            ]
        )
        return hashlib.sha256(src.encode()).hexdigest()[:16]

    async def extract(self, article: Article) -> tuple[ArticleExtraction, dict[str, Any]]:
        return await asyncio.to_thread(self._extract_sync, article), {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "usd": 0.0,
        }

    def _extract_sync(self, article: Article) -> ArticleExtraction:
        doc = self._nlp(article.body[:200_000])
        ents: dict[str, ExtractedEntity] = {}
        mentions: Counter[str] = Counter()
        for e in doc.ents:
            t = _NER_TYPES.get(e.label_)
            name = " ".join(e.text.split()).strip(" '\"“”‘’.,")
            if t and 1 < len(name) <= 200:
                mentions[name.casefold()] += 1
                if name.casefold() not in ents:
                    ents[name.casefold()] = ExtractedEntity(name=name, type=t)  # type: ignore[arg-type]
        # Long list-style articles can name hundreds of entities. Keep the most-mentioned ones (ties: first seen)
        # within the schema's per-article cap instead of dead-lettering the whole article.
        cap_e = ArticleExtraction.model_fields["entities"].metadata[0].max_length
        if len(ents) > cap_e:
            order = {k: i for i, k in enumerate(ents)}
            keep = sorted(ents, key=lambda k: (-mentions[k], order[k]))[:cap_e]
            ents = {k: ents[k] for k in sorted(keep, key=order.__getitem__)}
        rels: list[ExtractedRelation] = []
        seen: set[tuple[str, str, str]] = set()

        def add(a: str, rel: str, b: str, quote: str) -> None:
            if a.casefold() == b.casefold() or a.casefold() not in ents or b.casefold() not in ents:
                return
            key = (a.casefold(), rel, b.casefold())
            if key not in seen:
                seen.add(key)
                rels.append(
                    ExtractedRelation(
                        source=ents[a.casefold()].name, relation=rel, target=ents[b.casefold()].name, quote=quote[:400]
                    )
                )

        for sent in doc.sents:
            sent_ents = [e for e in sent.ents if _NER_TYPES.get(e.label_)]
            names = [" ".join(e.text.split()).strip(" '\"“”‘’.,") for e in sent_ents]
            quote = sent.text.strip()
            for tok in sent:
                rel = _VERB_RELATIONS.get(tok.lemma_.lower()) if tok.pos_ == "VERB" else None
                if not rel:
                    continue
                subj = [e for e in sent_ents if e.root.head == tok and e.root.dep_ in {"nsubj", "nsubjpass"}]
                obj = [
                    e
                    for e in sent_ents
                    if (e.root.head == tok and e.root.dep_ in {"dobj", "attr", "pobj"})
                    or (e.root.head.head == tok and e.root.head.dep_ == "prep")
                ]
                for s_ in subj:
                    for o in obj:
                        add(
                            " ".join(s_.text.split()).strip(" '\"“”‘’.,"),
                            rel,
                            " ".join(o.text.split()).strip(" '\"“”‘’.,"),
                            quote,
                        )
            uniq = list(dict.fromkeys(n for n in names if n.casefold() in ents))[: self._k]
            for i, a in enumerate(uniq):
                for b in uniq[i + 1 :]:
                    x, y = sorted([a, b], key=str.casefold)
                    add(x, "RELATED_TO", y, quote)
        cap_r = ArticleExtraction.model_fields["relations"].metadata[0].max_length
        if len(rels) > cap_r:  # typed relations first, then co-mentions, each in reading order
            rels = sorted(rels, key=lambda r: r.relation == "RELATED_TO")[:cap_r]
        return ArticleExtraction(entities=list(ents.values()), relations=rels)


# ---- cache + DLQ ---------------------------------------------------------------------------------


class ExtractionCache:
    def __init__(self, path: Path, dlq: Path) -> None:
        self.path, self.dlq = path, dlq
        path.parent.mkdir(parents=True, exist_ok=True)
        self._records: dict[tuple[str, str], ExtractionRecord] = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rec = ExtractionRecord.model_validate_json(line)
                    self._records[(rec.doc_id, rec.extractor_hash)] = rec

    def get(self, doc_id: str, extractor_hash: str) -> ExtractionRecord | None:
        rec = self._records.get((doc_id, extractor_hash))
        return rec if rec and rec.schema_version == SCHEMA_VERSION else None

    def put(self, rec: ExtractionRecord) -> None:
        self._records[(rec.doc_id, rec.extractor_hash)] = rec
        with self.path.open("a", encoding="utf-8") as f:
            f.write(rec.model_dump_json() + "\n")

    def dead_letter(self, article: Article, stage: str, error: str) -> None:
        with self.dlq.open("a", encoding="utf-8") as f:
            f.write(
                json.dumps(
                    {
                        "doc_id": article.doc_id,
                        "url": article.url,
                        "stage": stage,
                        "error": error[:4000],
                        "at": datetime.now(UTC).isoformat(),
                    }
                )
                + "\n"
            )


async def extract_all(
    articles: Iterable[Article], extractor: Extractor, cache: ExtractionCache, concurrency: int = 4
) -> tuple[dict[str, ExtractionRecord], dict[str, int]]:
    """Extract every article not already cached. Order of results never depends on completion order."""
    fp = extractor.fingerprint()
    articles = list(articles)
    out: dict[str, ExtractionRecord] = {}
    stats = {"cached": 0, "extracted": 0, "dead_lettered": 0}
    sem = asyncio.Semaphore(concurrency)

    async def one(a: Article) -> None:
        hit = cache.get(a.doc_id, fp)
        if hit is not None:
            out[a.doc_id] = hit
            stats["cached"] += 1
            return
        async with sem:
            try:
                ext, usage = await extractor.extract(a)
            except Exception as exc:  # noqa: BLE001 - BudgetExceeded re-raised below, the rest go to the DLQ
                from .cost_tracker import BudgetExceededError

                if isinstance(exc, BudgetExceededError):
                    raise
                cache.dead_letter(a, "extract", f"{type(exc).__name__}: {exc}")
                stats["dead_lettered"] += 1
                return
        rec = ExtractionRecord(
            doc_id=a.doc_id,
            url=a.url,
            published_at=a.published_at,
            schema_version=SCHEMA_VERSION,
            extractor=extractor.name,
            extractor_hash=fp,
            extraction=ext,
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
            usd=float(usage.get("usd", 0.0)),
            created_at=datetime.now(UTC),
        )
        cache.put(rec)
        out[a.doc_id] = rec
        stats["extracted"] += 1

    await asyncio.gather(*(one(a) for a in articles))
    return out, stats


def estimate_llm_extraction_tokens(articles: Iterable[Article]) -> dict[str, int]:
    """Exact prompt tokens (system + article) and an output allowance, before any money is spent."""
    sys_tokens = count_tokens(_system_prompt()) + 12
    prompt = sum(sys_tokens + count_tokens(a.text) for a in articles)
    return {"prompt_tokens": prompt}
