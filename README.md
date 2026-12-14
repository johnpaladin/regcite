# regcite: Cited compliance Q&A for a bank, built eval-first

Answers bank staff's AML/KYC questions **only** from Taiwan's regulations, cites every claim,
refuses when the rules don't say, and only retrieves documents the asker is allowed to see.

> Portfolio project. The client (a mid-sized Taiwanese bank's compliance team) is fictional;
> all regulations are public (see [data/SOURCES.md](data/SOURCES.md)).

## The problem

A 12-person compliance team spends 200–300 hours a month answering repeat questions from branches.
A previous chatbot invented article numbers, so the client's rule is: **a wrong answer is worse than no answer.**
Full discovery notes: [docs/requirements.md](docs/requirements.md).

## Results

60-question golden set (EN/ZH), LLM judge. Targets were set with the client before building.

| Metric | Target | Current | |
|---|---|---|---|
| Retrieval hit rate | ≥ 0.90 | 0.920 | ✅ |
| Answer accuracy | ≥ 0.85 | 0.839 | ❌ |
| Citation accuracy | ≥ 0.95 | 0.962 | ✅ |
| Correct refusal rate | ≥ 0.95 | 1.000 | ✅ |
| Unauthorized-document leak rate (v2) | 0 | not built yet | |
| p95 latency | ≤ 5 s | 6.1 s | ❌ |

Baseline 2026-12-14: `chat-terra` answers, `chat-terra` judge, top-5 retrieval
([summary](eval/results/20261214-151226-summary.json)).
The same code scored 0.786 accuracy on 2026-12-10 with identical retrieval on 57/60 questions,
so a single run moves by about ±5 points: one run is not enough to claim an improvement.

How each change moved these numbers: [docs/eval-report.md](docs/eval-report.md).

## Architecture

```
Entra ID user ──> Container Apps (FastAPI /ask, managed identity)
                    │ 1. embed question ─────────────> Microsoft Foundry (embeddings)
                    │ 2. retrieve top-k, filtered by the user's roles
                    │ 3. answer from excerpts only ──> Microsoft Foundry (chat)
                    └─> answer + citations, or the fixed refusal sentence
```

No API keys anywhere: `az login` locally, managed identity in Azure, OIDC from GitHub Actions.

## Key decisions

Each has its own record in [docs/decisions/](docs/decisions/): context, options, choice, evidence, when to revisit.

1. Define success metrics and a golden set before choosing a model
2. Inject definitions into chunks (definition questions 1/6 → 6/6)
3. Enforce the refusal language in code, not in the prompt (0.75 → 1.0)
4. Retrieve 5 chunks, not 3 (false refusals 2 → 0, +37% cost per question)
5. No vector database while the corpus is 105 chunks; add a filterable index only when role filtering requires it
6. Calibrate the LLM judge against human labels (the same answers scored 0.911 vs 0.839 under two judges)
7. Data residency: where each call is processed, and what the deployment type actually guarantees
8. GHCR instead of ACR: ~NT$160/month saved on a NT$350/month budget
9. Migrated GCP → Azure; the eval set proved quality didn't drop

## Run it

```bash
# local (needs `az login` and access to a Foundry resource)
export AZURE_OPENAI_ENDPOINT=https://<resource>.openai.azure.com
uvicorn src.api:app --reload

# eval
python eval/run_eval.py --questions eval/golden.jsonl

# deploy everything to Azure
./infra/deploy.sh
```

## Repo map

| Path | What |
|---|---|
| `src/rag/` | retrieval, prompt, generation, access filtering |
| `src/api.py` | HTTP layer only |
| `eval/` | golden set, runner, judge calibration |
| `infra/` | reproducible Azure setup |
| `docs/` | requirements, decisions, eval report |

History: the lab-notebook version of this project lives in the archived
[aml-compliance-assistant](https://github.com/johnpaladin/aml-compliance-assistant) repo.
