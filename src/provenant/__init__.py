"""Provenant: corporate & risk intelligence on HydraDB + SelfGraph."""

import os as _os
from pathlib import Path as _Path

# Use litellm's bundled, hash-verified cl100k_base so tokenisation (ours and SelfGraph's) never needs the network.
if "TIKTOKEN_CACHE_DIR" not in _os.environ:
    try:
        import importlib.util as _u

        _spec = _u.find_spec("litellm")
        if _spec and _spec.origin:
            _os.environ["TIKTOKEN_CACHE_DIR"] = str(_Path(_spec.origin).parent / "litellm_core_utils" / "tokenizers")
    except (ImportError, ValueError):  # pragma: no cover
        pass

__version__ = "0.1.0"
