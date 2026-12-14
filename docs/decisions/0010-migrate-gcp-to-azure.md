# 0010. Move from Google Cloud to Azure

- Status: Accepted
- Date: 2026-12-10

## Context

v1 ran on Google Cloud (Cloud Run, Vertex AI). The project moved to Azure (Microsoft Foundry, Container Apps) and the Google Cloud project was shut down,
to keep one cloud, one bill and one budget alert. v2's role-based filtering will use Entra ID identities.

## What changed

| Part | Google Cloud | Azure |
|---|---|---|
| Embeddings | `gemini-embedding-001`, Taiwan | `text-embedding-3-large` (`embed-large`), 768 dimensions |
| Generation | Gemini 3.5 Flash, Tokyo | `chat-terra` |
| API hosting | Cloud Run | Container Apps (planned) |
| Identity | Service account + Workload Identity Federation | Managed identity + OIDC federation |
| Retrieval | In-memory NumPy | Unchanged |

## How quality was checked

The golden set and eval runner are provider-neutral, so the same 60 questions ran before and after.
The embedding model changed, so `data/chunks.jsonl` was rebuilt. Retrieval hit rate stayed above the 0.90 target (0.946 on Google at top-3, 0.920 on Azure at top-5).
Answer accuracy cannot be compared directly because the judge also changed ([0007](0007-judge-calibration.md)).

## Consequences

- One cloud bill and one budget alert (NT$350/month).
- Whether answer quality changed is not known yet: the judge changed together with the model.
- Deployment pipeline must be rebuilt for Azure ([0011](0011-ghcr-instead-of-acr.md)).
