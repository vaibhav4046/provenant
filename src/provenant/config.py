"""Validated settings, read once from the environment / .env.

Think of this file as the "rules card" every part of Provenant reads from.
All three answering systems receive the SAME generation settings from here,
which is how the fairness contract is enforced in code, not in prose.
"""

from __future__ import annotations

import os
import random
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
SEED = 42


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore", frozen=True)

    llm_provider: str = "openai"
    llm_model: str = "gpt-4o-mini"
    embedding_model: str = "openai/text-embedding-3-small"
    reranker_model: str = "BAAI/bge-reranker-base"
    max_usd_budget: float = Field(8.0, gt=0)

    price_input_per_mtok: float | None = None
    price_output_per_mtok: float | None = None
    price_embed_per_mtok: float | None = None

    gen_temperature: float = 0.0
    gen_max_tokens: int = Field(256, gt=0, le=4096)
    # For reasoning models (e.g. gpt-oss on Groq): "low" | "medium" | "high". Empty = not sent. Same for every system.
    llm_reasoning_effort: str = ""
    # Any OpenAI-compatible endpoint: Google AI Studio, a local Ollama, vLLM. Empty = provider default.
    llm_api_base: str = ""
    llm_send_seed: bool = True  # some endpoints (Google AI Studio) reject the seed field

    extraction_mode: Literal["llm", "spacy"] = "llm"
    extraction_max_tokens: int = 2048
    extraction_concurrency: int = Field(4, ge=1, le=32)

    llm_timeout_s: float = 60.0
    llm_max_retries: int = 4
    # Rate limits (HTTP 429) get their own, larger retry budget; the wait honours the provider's "try again in".
    llm_rate_limit_retries: int = 30
    # Client-side tokens-per-minute pacing (0 = off). Set to your provider tier's TPM, e.g. 8000 on Groq free.
    llm_tpm_limit: int = Field(0, ge=0)
    # Several providers serving the same model, used together; see provenant/lanes.py. Empty = LLM_MODEL only.
    llm_lanes: str = ""

    hydradb_uri: str = "bolt://127.0.0.1:7687"
    hydradb_token_file: Path = Path(".hydradb/auth-token")
    hydradb_namespace: str = "provenant"
    hydradb_health_url: str = "http://127.0.0.1:9090/readyz"
    hydradb_connect_timeout_s: float = 10.0
    hydradb_query_timeout_s: float = 30.0

    data_dir: Path = ROOT / "data"
    artifacts_dir: Path = ROOT / "artifacts"
    results_dir: Path = ROOT / "results"
    splits_dir: Path = ROOT / "splits"
    configs_dir: Path = ROOT / "configs"

    @field_validator("gen_temperature")
    @classmethod
    def _temperature_zero(cls, v: float) -> float:
        if v != 0:
            raise ValueError("GEN_TEMPERATURE must be 0: the fairness contract fixes greedy decoding for every system")
        return v

    @property
    def litellm_model(self) -> str:
        """Model string litellm understands: 'provider/model' unless the model already names its provider."""
        return self.llm_model if "/" in self.llm_model else f"{self.llm_provider}/{self.llm_model}"

    def hydradb_token(self) -> str:
        path = self.hydradb_token_file if self.hydradb_token_file.is_absolute() else ROOT / self.hydradb_token_file
        env = os.environ.get("HYDRADB_TOKEN")
        if env:
            return env.strip()
        return path.read_text(encoding="utf-8").strip()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    # Provider SDKs (litellm) read keys like GROQ_API_KEY from os.environ, not from Settings.
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env", override=False)
    return Settings()


def seed_everything(seed: int = SEED) -> None:
    """Fix every random source we touch. PYTHONHASHSEED is also exported by the Makefile."""
    os.environ.setdefault("PYTHONHASHSEED", str(seed))
    random.seed(seed)
    try:
        import numpy as np

        np.random.seed(seed)
    except ImportError:  # pragma: no cover
        pass
