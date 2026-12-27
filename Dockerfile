# Reranker + pgvector search API (the image that infra/azure deploys). CPU only.
FROM python:3.12-slim
ENV PIP_NO_CACHE_DIR=1 UV_NO_CACHE=1 PYTHONUNBUFFERED=1 HF_HOME=/opt/hf \
    EMBEDDING_MODEL=local:BAAI/bge-small-en-v1.5
WORKDIR /app
RUN pip install uv==0.13.6
# CPU torch first: the default Linux wheel pulls several GB of CUDA libraries.
RUN uv pip install --system torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
COPY pyproject.toml uv.lock README.md ./
RUN uv export --frozen --no-dev --extra agent --extra rerank --no-emit-project --no-hashes \
      | grep -vE '^(torch|nvidia-|cuda-|triton)' > constraints.txt \
    && uv pip install --system -r constraints.txt
COPY src ./src
COPY scripts ./scripts
COPY splits ./splits
RUN uv pip install --system --no-deps -e .
# Bake the two public models into the image so a cold start needs no download.
RUN python -c "from sentence_transformers import SentenceTransformer as S; S('BAAI/bge-small-en-v1.5')" \
    && python -c "from provenant.rerank.model import CrossEncoderScorer as C; C()"
ENV HF_HUB_OFFLINE=1
# Trained weights are not in git. If artifacts/reranker exists at build time, the service uses it.
COPY artifact[s] ./artifacts
# The load job writes data/, splits/, artifacts/ and results/.
RUN useradd --uid 10001 --create-home app && mkdir -p data artifacts results && chown -R app data splits artifacts results
USER app
EXPOSE 8340
CMD ["uvicorn", "provenant.rerank.service:app", "--host", "0.0.0.0", "--port", "8340"]
