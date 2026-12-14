"""Offline, deterministic tokenizer (cl100k_base).

litellm ships a verified copy of the cl100k_base BPE file. Pointing tiktoken's
cache at it means chunk boundaries never depend on network access, so every
machine cuts the corpus into exactly the same 512-token chunks.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path


def _bundled_cache_dir() -> str | None:
    try:
        import litellm.litellm_core_utils.tokenizers as tok_pkg
    except ImportError:  # pragma: no cover
        return None
    return str(Path(tok_pkg.__file__).parent)


@lru_cache(maxsize=1)
def encoding():  # type: ignore[no-untyped-def]
    if "TIKTOKEN_CACHE_DIR" not in os.environ:
        bundled = _bundled_cache_dir()
        if bundled:
            os.environ["TIKTOKEN_CACHE_DIR"] = bundled
    import tiktoken

    return tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    return len(encoding().encode(text, disallowed_special=()))


def chunk_tokens(text: str, size: int = 512, overlap: int = 64) -> list[str]:
    """Split text into windows of `size` tokens that overlap by `overlap` tokens."""
    if size <= 0 or overlap < 0 or overlap >= size:
        raise ValueError("need size > overlap >= 0")
    enc = encoding()
    ids = enc.encode(text, disallowed_special=())
    if not ids:
        return []
    chunks: list[str] = []
    step = size - overlap
    for start in range(0, len(ids), step):
        window = ids[start : start + size]
        chunks.append(enc.decode(window))
        if start + size >= len(ids):
            break
    return chunks
