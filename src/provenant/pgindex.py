"""pgvector retrieval with the same `search(qvec, k)` contract as the FAISS VectorIndex.

Exact search is the default: it matches FAISS IndexFlatIP, and the corpus is small (a few thousand chunks).
`exact=False` uses the HNSW index; scripts/pg_load.py measures its recall against the exact result.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .baselines.index import Chunk

_NAMES = ("chunk_id", "doc_id", "url", "source", "published_at", "title", "text")


def _columns(sql: Any) -> Any:
    return sql.SQL(", ").join(sql.Identifier(n) for n in _NAMES)


def _sql(template: str, table: str, **parts: Any) -> Any:
    """A psycopg query object. The table name goes in as a quoted identifier, never as pasted text."""
    from psycopg import sql

    return sql.SQL(template).format(t=sql.Identifier(table), **parts)


def _literal(vec: np.ndarray) -> str:
    return "[" + ",".join(f"{float(x):.7g}" for x in vec) + "]"


class PgVectorIndex:
    def __init__(self, dsn: str, table: str = "chunks", *, exact: bool = True) -> None:
        import psycopg

        if not table.isidentifier():
            raise ValueError(f"bad table name {table!r}")
        self.conn: Any = psycopg.connect(dsn, autocommit=True)
        self.table, self.exact = table, exact

    def build(self, chunks: list[Chunk], vectors: np.ndarray) -> None:
        if len(chunks) != len(vectors):
            raise ValueError(f"{len(chunks)} chunks but {len(vectors)} vectors")
        from psycopg import sql

        t = self.table
        create = _sql(
            "CREATE TABLE {t} (chunk_id text PRIMARY KEY, doc_id text NOT NULL, url text NOT NULL, "
            "source text NOT NULL, published_at text NOT NULL, title text NOT NULL, text text NOT NULL, "
            "embedding vector({dim}) NOT NULL)",
            t,
            dim=sql.Literal(int(vectors.shape[1])),
        )
        insert = _sql(
            "INSERT INTO {t} ({cols}, embedding) VALUES (%s,%s,%s,%s,%s,%s,%s,%s::vector)", t, cols=_columns(sql)
        )
        with self.conn.transaction(), self.conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
            cur.execute(_sql("DROP TABLE IF EXISTS {t}", t))
            cur.execute(create)
            cur.executemany(
                insert,
                [
                    (c.chunk_id, c.doc_id, c.url, c.source, c.published_at, c.title, c.text, _literal(v))
                    for c, v in zip(chunks, vectors, strict=True)
                ],
            )
            cur.execute(_sql("CREATE INDEX ON {t} USING hnsw (embedding vector_ip_ops)", t))

    def search(self, qvec: np.ndarray, k: int) -> list[tuple[Chunk, float]]:
        from psycopg import sql

        # `<#>` is the negative inner product. "+ 0" stops the planner using HNSW, which makes the scan exact.
        order = sql.SQL(
            "(embedding <#> %(q)s::vector) + 0, chunk_id" if self.exact else "embedding <#> %(q)s::vector"
        )
        query = _sql(
            "SELECT {cols}, -(embedding <#> %(q)s::vector) FROM {t} ORDER BY {order} LIMIT %(k)s",
            self.table,
            cols=_columns(sql),
            order=order,
        )
        rows = self.conn.execute(query, {"q": _literal(np.asarray(qvec).reshape(-1)), "k": k}).fetchall()
        return [(Chunk(*row[:-1]), float(row[-1])) for row in rows]

    def chunks(self) -> list[Chunk]:
        from psycopg import sql

        query = _sql("SELECT {cols} FROM {t} ORDER BY chunk_id", self.table, cols=_columns(sql))
        return [Chunk(*r) for r in self.conn.execute(query)]

    def close(self) -> None:
        self.conn.close()
