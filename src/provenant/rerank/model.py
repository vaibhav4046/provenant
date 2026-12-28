"""Load a cross-encoder and score (query, passage) pairs. torch is imported only when a model loads."""

from __future__ import annotations

import threading
from pathlib import Path

BASE_MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
MAX_LENGTH = 512


class CrossEncoderScorer:
    def __init__(self, model: str | Path = BASE_MODEL, max_length: int = MAX_LENGTH) -> None:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self.torch = torch
        self.name = str(model)
        self.max_length = max_length
        self.tokenizer = AutoTokenizer.from_pretrained(str(model))
        self.model = AutoModelForSequenceClassification.from_pretrained(str(model))
        self.model.eval()
        # A fast tokenizer fails with "Already borrowed" when two request threads use it at once.
        self._lock = threading.Lock()

    def encode(self, queries: list[str], passages: list[str], max_length: int | None = None):  # type: ignore[no-untyped-def]
        return self.tokenizer(
            queries,
            passages,
            padding=True,
            truncation="only_second",
            max_length=max_length or self.max_length,
            return_tensors="pt",
        )

    def score(self, query: str, passages: list[str], batch: int = 32) -> list[float]:
        out: list[float] = []
        with self._lock, self.torch.no_grad():
            for i in range(0, len(passages), batch):
                part = passages[i : i + batch]
                logits = self.model(**self.encode([query] * len(part), part)).logits
                out.extend(float(x) for x in logits.reshape(-1))
        return out
