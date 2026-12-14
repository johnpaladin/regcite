# 0002. No vector database while the corpus is small

- Status: Accepted; revisit for role-based filtering (v2)
- Date: 2026-12-01

## Context

The v1 corpus is four AML/CFT regulations, split into 105 chunks. Each chunk has a 768-dimension embedding.

## Options

| Option | Fit for 105 chunks | Idle cost |
|---|---|---|
| Vectors in a file, cosine similarity in NumPy at request time | Search takes milliseconds | None |
| Managed vector index (Azure AI Search, Vertex AI Vector Search) | Built for millions of vectors | Bills while idle |
| Postgres + pgvector | Adds metadata filtering | Bills while idle |

## Decision

Keep vectors in `data/chunks.jsonl`, load them at startup, search in memory.
The file records which embedding deployment built it; startup fails if it does not match the query deployment,
because vectors from different models compare without error and silently return wrong articles.

## Consequences

- Zero infrastructure and zero idle cost for retrieval.
- Changing the corpus means re-running ingestion and redeploying the image.
- No per-user filtering: every user can retrieve every chunk.

## Revisit when

Any of: answers must be filtered by the user's role (planned for v2), the corpus grows to thousands of chunks,
or documents must update without a redeploy. At that point a filterable index is justified by a requirement, not by habit.
