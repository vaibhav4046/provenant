"""Okapi BM25 in plain numpy. It is the baseline and the candidate generator for the reranker."""

from __future__ import annotations

import re
from collections import Counter, defaultdict

import numpy as np

_WORD = re.compile(r"[a-z0-9]+")


def words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


class BM25:
    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75) -> None:
        counts = [Counter(words(d)) for d in docs]
        lengths = np.array([sum(c.values()) for c in counts], dtype="float64")
        self.n, self.k1 = len(docs), k1
        self.norm = k1 * (1 - b + b * lengths / max(lengths.mean(), 1.0)) if len(docs) else lengths
        postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        for i, c in enumerate(counts):
            for w, tf in c.items():
                postings[w].append((i, tf))
        self.postings = {w: np.array(p, dtype="int64").T for w, p in postings.items()}

    def top(self, query: str, k: int) -> list[int]:
        scores = np.zeros(self.n)
        for w in set(words(query)):
            if w not in self.postings:
                continue
            ids, tf = self.postings[w]
            idf = np.log(1 + (self.n - len(ids) + 0.5) / (len(ids) + 0.5))
            scores[ids] += idf * tf * (self.k1 + 1) / (tf + self.norm[ids])
        return [int(i) for i in np.argsort(-scores, kind="stable")[:k]]
