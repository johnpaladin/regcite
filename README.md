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

How each change moved these numbers: see the evidence in each [decision record](docs/decisions/README.md).

## Architecture

```
Entra ID user ──> Container Apps (FastAPI /ask, managed identity)
                    │ 1. embed question ─────────────> Microsoft Foundry (embeddings)
                    │ 2. retrieve top-k, filtered by the user's roles
                    │ 3. answer from excerpts only ──> Microsoft Foundry (chat)
                    └─> answer + citations, or the fixed refusal sentence
```

No API keys anywhere: `az login` locally; managed identity in Azure and OIDC from GitHub Actions once deployed.

## Key decisions

Each has its own record in [docs/decisions/](docs/decisions/README.md): context, options, choice, evidence, when to revisit.

1. Define success metrics and a golden set before choosing a model
2. Inject definitions into chunks (definition questions 1/6 → 6/6)
3. Enforce the refusal language in code, not in the prompt (refusals 3/4 → 4/4)
4. Retrieve 5 chunks, not 3 (false refusals 2/18 → 0/18 on the CI subset, +49% input tokens)
5. No vector database while the corpus is 105 chunks; add a filterable index only when role filtering requires it
6. Calibrate the LLM judge against human labels (the same answers scored 0.911 vs 0.839 under two judges)
7. Data residency: where each call is processed, and what the deployment type actually guarantees
8. GHCR instead of ACR: ~NT$160/month saved on a NT$350/month budget
9. Migrated GCP → Azure, re-measured on the same golden set

## Run it

```bash
# local (needs `az login` and a role on a Foundry resource with the three deployments)
export AZURE_OPENAI_ENDPOINT=https://<resource>.cognitiveservices.azure.com
uvicorn src.api:app --reload          # then open http://localhost:8000/docs

# eval: all 60 questions, or the 20-question CI subset with pass/fail gates
python eval/run_eval.py
python eval/run_eval.py --ids-file eval/ci_ids.txt --ci

# deploy to Azure: planned (infra/)
```

## Repo map

| Path | What |
|---|---|
| `src/rag/` | retrieval, prompt, generation (role filtering planned for v2) |
| `src/api.py` | HTTP layer only |
| `eval/` | golden set, runner, results (judge calibration planned) |
| `infra/` | reproducible Azure setup (planned) |
| `docs/` | requirements, decision records |

History: the lab-notebook version of this project lives in the archived
[aml-compliance-assistant](https://github.com/johnpaladin/aml-compliance-assistant) repo.
