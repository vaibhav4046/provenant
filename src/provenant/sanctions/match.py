"""Find listed names that could be the queried one, and say why.

Two steps. Retrieval picks candidates cheaply: BM25 over words and over letter triples, joined by reciprocal
rank fusion, so a misspelled word can still be found. Scoring then compares the words of the two names one to
one (Jaro-Winkler), weighted by how rare each word is: "Ltd" says little, a rare surname says much.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass

import numpy as np
from rapidfuzz.distance import JaroWinkler

from .lists import Entry

CANDIDATES = 50
RRF_K = 60
WORD_FLOOR = 0.80  # two words below this similarity are different words, not a spelling variant
_SPLIT = re.compile(r"[^\w]+", re.UNICODE)
_BRACKETS = re.compile(r"\(([^()]*)\)")
_IMO = re.compile(r"\bimo\s*\d{7}\b", re.IGNORECASE)
_DOTTED = re.compile(r"\b(?:[^\W\d_]\.){2,}")  # "L.L.C." and "M.V." are one word each
_SHIP_PREFIX = re.compile(r"^(?:mv|m v|mt|m t|ms|ss)\s+(.+)$")
# Words that say what kind of body or person it is, not which one. Lists add or leave them out freely.
_FILLER_WORDS = """
    ltd limited llc co company inc incorporated plc jsc ojsc pjsc cjsc zao oao ooo ao pao sa gmbh ag bv nv fzc fze
    fzco establishment private public joint stock closed open federal state unitary enterprise corporation corp the
    haji hajji sheikh shaikh shaykh mullah maulavi mawlawi dr mr mrs
"""
_FILLER = frozenset(_FILLER_WORDS.split())
# Words that people put before or after a name. They are dropped from the query only, never from a listed name.
_TITLE_WORDS = """
    president prime minister deputy general colonel lieutenant major captain admiral brigadier marshal sir lord dame
    professor prof chairman chief ceo director governor ambassador senator ayatollah imam seyed sayyid
"""
_TITLES = frozenset(_TITLE_WORDS.split())
PARTIAL = 95.0  # a person asked by some of their names, family name included
SHORT = 4  # names shorter than this must be equal: one letter is a different name
_GLUE = frozenset({"al", "el", "abd", "abdul", "abdel"})  # "al zahrani" and "alzahrani" are one name
CORE_WEIGHT = 0.99  # a match on the core alone ranks just below a match on the whole name
CONTAINED = 96.0


def normalise(name: str) -> str:
    """One spelling for comparison: no accents, no case, no punctuation. Non-Latin letters stay."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    plain = _DOTTED.sub(lambda m: m.group().replace(".", ""), plain)
    return " ".join(w for w in _SPLIT.split(plain.casefold().replace("_", " ")) if w)


def core(name: str) -> str:
    """The part that identifies: no filler words, Arabic particles joined to the next word."""
    out: list[str] = []
    prefix = ""
    for word in normalise(name).split():
        if word in _GLUE:
            prefix += word
        elif word not in _FILLER:
            out.append(prefix + word)
            prefix = ""
    return " ".join(out + ([prefix] if prefix else []))


def forms(name: str) -> list[str]:
    """The name as written first, then its core, then the core of each side of a bracket."""
    plain = _IMO.sub(" ", name)
    variants = [core(plain), core(_BRACKETS.sub(" ", plain)), *(core(x) for x in _BRACKETS.findall(plain))]
    return list(dict.fromkeys([normalise(name), *(v for v in variants if len(v) >= 2)]))


def query_forms(name: str) -> list[str]:
    """forms(name), and the query without titles or a ship prefix. Listed names never lose these words."""
    out = forms(name)
    words = [w for w in normalise(name).split() if w not in _TITLES]
    if len(words) >= 2 and len(words) < len(out[0].split()):
        out.append(core(" ".join(words)))
    if ship := _SHIP_PREFIX.match(out[0]):
        out.append(core(ship.group(1)))
    return list(dict.fromkeys(v for v in out if v))


def _part_of_a_persons_name(asked: list[str], listed: list[str]) -> bool:
    """Two or more words of a person's name, the family name (last word) among them. Middle names may be left out."""
    family = listed[-1]
    for query in asked:
        words = query.split()
        if not 2 <= len(words) < len(listed):
            continue
        free = list(listed)
        for word in words:
            best = max(free, key=lambda other: JaroWinkler.similarity(word, other), default="")
            if not best or JaroWinkler.similarity(word, best) < 0.92:
                break
            free.remove(best)
        else:
            if family not in free:
                return True
    return False


def trigrams(text: str) -> list[str]:
    padded = f" {text} "
    return [padded[i : i + 3] for i in range(len(padded) - 2)]


class Bm25:
    def __init__(self, documents: list[list[str]], k1: float = 1.2, b: float = 0.75) -> None:
        lengths = np.array([len(d) for d in documents], dtype="float32")
        self.n = len(documents)
        self.norm = k1 * (1 - b + b * lengths / max(float(lengths.mean()) if self.n else 1.0, 1.0))
        self.k1 = k1
        postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        for i, document in enumerate(documents):
            for term, tf in Counter(document).items():
                postings[term].append((i, tf))
        self.postings = {
            t: (np.array([i for i, _ in p], dtype="int32"), np.array([f for _, f in p], dtype="float32"))
            for t, p in postings.items()
        }

    def idf(self, term: str) -> float:
        df = len(self.postings[term][0]) if term in self.postings else 0
        return math.log(1 + (self.n - df + 0.5) / (df + 0.5))

    def top(self, terms: list[str], k: int) -> list[int]:
        scores = np.zeros(self.n, dtype="float32")
        for term in set(terms):
            if term in self.postings:
                ids, tf = self.postings[term]
                scores[ids] += self.idf(term) * tf * (self.k1 + 1) / (tf + self.norm[ids])
        k = min(k, int((scores > 0).sum()))
        if not k:
            return []
        best = np.argpartition(-scores, k - 1)[:k]
        return [int(i) for i in best[np.lexsort((best, -scores[best]))]]


def fuse(rankings: list[list[int]], k: int) -> list[int]:
    score: dict[int, float] = defaultdict(float)
    for ranking in rankings:
        for rank, item in enumerate(ranking, 1):
            score[item] += 1.0 / (RRF_K + rank)
    return sorted(score, key=lambda i: (-score[i], i))[:k]


def _coverage(words: list[str], others: list[str], weights: list[float]) -> float:
    """How much of `words` is found in `others`, each other word used once, rare words counting more."""
    free = list(others)
    got = total = 0.0
    for word, weight in sorted(zip(words, weights, strict=True), key=lambda p: -p[1]):
        total += weight
        best, at = 0.0, -1
        for i, other in enumerate(free):
            similar = JaroWinkler.similarity(word, other)
            # An initial stands for a word that starts with it ("j smith").
            if (len(word) == 1 or len(other) == 1) and word[0] == other[0]:
                similar = max(similar, 0.85)
            if similar > best:
                best, at = similar, i
        if best >= WORD_FLOOR:
            got += weight * best
            free.pop(at)
    return got / total if total else 0.0


@dataclass(frozen=True)
class Name:
    entry: int
    text: str
    label: str  # primary | alias | weak alias
    norm: str
    words: tuple[str, ...]
    forms: tuple[str, ...]


class Index:
    def __init__(self, entries: list[Entry]) -> None:
        self.entries = entries
        self.names = [
            Name(i, text, label, norm, tuple(norm.split()), tuple(forms(text)))
            for i, entry in enumerate(entries)
            for text, label in entry.names
            if (norm := normalise(text))
        ]
        self.words = Bm25([list(n.words) for n in self.names])
        self.grams = Bm25([trigrams(n.norm) for n in self.names])
        self.exact: dict[str, list[int]] = defaultdict(list)
        for j, n in enumerate(self.names):
            self.exact[n.norm].append(j)

    def candidates(self, query: str, k: int = CANDIDATES, method: str = "hybrid") -> list[int]:
        """Indexes into self.names. `method` is "words", "letters" or "hybrid" (the product uses hybrid)."""
        norm = normalise(query)
        words = self.words.top(norm.split(), k) if method != "letters" else []
        letters = self.grams.top(trigrams(norm), k) if method != "words" else []
        found = fuse([words, letters], k) if method == "hybrid" else words or letters
        return list(dict.fromkeys([*self.exact.get(norm, []), *found]))

    def alike(self, a: str, b: str) -> float:
        """0 to 100 for two normalised names: word by word, or letter by letter when only spacing differs."""
        if a == b:
            return 100.0
        words, others = a.split(), b.split()
        forward = _coverage(words, others, [self.words.idf(w) for w in words])
        back = _coverage(others, words, [self.words.idf(w) for w in others])
        aligned = 2 * forward * back / (forward + back) if forward + back else 0.0
        # Spacing differs between lists: "Al Toumi" and "AlToumi".
        joined = max(
            JaroWinkler.similarity("".join(sorted(words)), "".join(sorted(others))),
            JaroWinkler.similarity("".join(words), "".join(others)),
        )
        return 100 * max(aligned, joined if joined >= 0.92 else 0.0)

    def score(self, query: str, j: int, asked: list[str] | None = None) -> float:
        """0 to 100: how alike the queried name and listed name j are. `asked` is forms(query), if known."""
        asked = asked if asked is not None else query_forms(query)
        listed = self.names[j].forms
        if not asked or not asked[0]:
            return 0.0
        best = self.alike(asked[0], listed[0])
        for i, a in enumerate(asked):
            for k, b in enumerate(listed):
                if (i or k) and best < 100 * CORE_WEIGHT:
                    short = min(len(a), len(b)) < SHORT
                    best = max(best, CORE_WEIGHT * (100.0 * (a == b) if short else self.alike(a, b)))
        if best < PARTIAL and self.entries[self.names[j].entry].kind == "person":
            name = listed[-1 if len(listed) < 2 else 1].split()
            if _part_of_a_persons_name(asked, name):
                best = PARTIAL
        # Three or more identifying words, all of them in the longer name: a shorter form of the same name.
        few, many = sorted((set(asked[-1 if len(asked) < 2 else 1].split()),
                            set(listed[-1 if len(listed) < 2 else 1].split())), key=len)  # fmt: skip
        if len(few) >= 3 and few <= many:
            best = max(best, CONTAINED)
        return round(best, 1)

    def search(self, query: str, method: str = "hybrid") -> list[tuple[int, float]]:
        """(name index, score), best name of each entry, best first."""
        best: dict[int, tuple[float, int]] = {}
        asked = query_forms(query)
        for j in self.candidates(query, method=method):
            score = self.score(query, j, asked)
            entry = self.names[j].entry
            if entry not in best or score > best[entry][0]:
                best[entry] = (score, j)
        return [(j, score) for score, j in sorted(best.values(), key=lambda b: (-b[0], b[1]))]
