# regcite: Cited compliance Q&A for a bank, built eval-first

Answers bank staff's AML/KYC questions **only** from Taiwan's regulations, cites every claim,
and refuses when the rules don't say. Each user only gets answers from
the documents their Entra ID role may see. The Azure deployment was tested and then shut down on 2026-12-17 to stop costs; `infra/` can rebuild it.

> Portfolio project. The client (a mid-sized Taiwanese bank's compliance team) is fictional;
> all regulations are public (see [data/SOURCES.md](data/SOURCES.md)).

## The problem

A 12-person compliance team spends 200–300 hours a month answering repeat questions from branches.
A previous chatbot invented article numbers, so the client's rule is: **a wrong answer is worse than no answer.**
Full discovery notes: [docs/requirements.md](docs/requirements.md).

## Results

60-question golden set (EN/ZH), LLM judge. Targets were set with the client before building.

Mean of 3 runs on 2026-12-15, answering from the authoritative Chinese text:

| Metric | Target | Current | |
|---|---|---|---|
| Retrieval hit rate (by article) | ≥ 0.90 | 0.964 | ✅ |
| Answer accuracy | ≥ 0.85 | 0.809 (runs: 0.786–0.821) | ❌ |
| Citation accuracy | ≥ 0.95 | 0.954 (runs: 0.941–0.961) | ✅ |
| Correct refusal rate | ≥ 0.95 | 1.000 (4 questions) | ✅ |
| Unauthorized-document leak rate | 0 | 0 of 3 questions (local check, one fictional document) | ✅ |
| p95 latency | ≤ 5 s | 4.3–5.1 s (1 of 3 runs over) | ❌ |

Answer accuracy by question language, compared with answering from the official English translation (also 3 runs):

| Questions | English translation | Chinese text |
|---|---|---|
| Chinese (23), primary metric | 0.493 | **0.884** |
| English (33) | 0.848 | **0.758** |
| All answerable (56) | 0.702 | **0.809** |

Switching to the Chinese text helped Chinese questions a lot and made English questions worse, through both missed passages and
translation slips. Missed passages are the largest cause of the remaining errors (18 of 32). The hit rate only checks
the article number, so it is optimistic. Both are known limitations accepted for this MVP; details in [decision 0012](docs/decisions/0012-authoritative-chinese-text.md).
"Answer only from the excerpts" is an instruction to the model, not a guarantee: the code does not yet check that cited labels exist or that
numbers in the answer appear in the excerpts.
The Chinese text is opt-in for now (`CHUNKS_FILE=data/chunks_zh.jsonl`) and the default is still the English translation.

Model and judge: `chat-terra`, top-5 retrieval. An earlier version of this page showed 0.839 accuracy. That was a single run on the
English translation, graded before the judge had the [compliance rubric](docs/decisions/0007-judge-calibration.md), so it is not comparable with the numbers above.

How each change moved these numbers: see the evidence in each [decision record](docs/decisions/README.md).

## Architecture

```
Allowed IPs ────> Entra ID sign-in (Easy Auth)
                    ↓
                  Container Apps (FastAPI /ask, managed identity)
                    │ 1. embed question ─────────────> Microsoft Foundry (embeddings)
                    │ 2. retrieve top-k from the index in the image
                    │ 3. answer from excerpts only ──> Microsoft Foundry (chat)
                    └─> answer + citations, or the fixed refusal sentence
```

Ran on Azure Container Apps from 2026-12-15 to 2026-12-17, answering from the Chinese text, and is now shut down. It required Entra ID sign-in
with an assigned account ([decision 0013](docs/decisions/0013-entra-sign-in.md)), and only the IP address the owner was connecting from was allowed.

Role filtering ([src/rag/access.py](src/rag/access.py)) removes documents a role may not see **before** ranking, so they never reach the prompt.
Online, the role comes from the user's Entra ID app role; local runs simulate it with `USER_ROLE`. Tested online on 2026-12-17 with one fictional
compliance-only document: the compliance account got the answer, the staff account was refused, and a forged role header did not help.

No API keys or client secrets in the code or the app: `az login` locally, managed identities in Azure. GitHub Actions builds the image; deploying is a manual command.

## Key decisions

Each has its own record in [docs/decisions/](docs/decisions/README.md): context, options, choice, evidence, when to revisit.

1. Define success metrics and a golden set before choosing a model
2. Inject definitions into chunks (definition questions 1/6 → 6/6)
3. Enforce the refusal language in code, not in the prompt (refusals 3/4 → 4/4)
4. Retrieve 5 chunks, not 3 (false refusals 2/18 → 0/18 on the CI subset, +49% input tokens)
5. No vector database while the corpus is 105 chunks; role filtering also runs in memory at this size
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

# role filtering: offline tests (no model calls), then a live check that asks the same questions as both roles
python -m unittest discover tests
python eval/check_access.py

# deploy to Azure: see infra/README.md
```

## Repo map

| Path | What |
|---|---|
| `src/rag/` | role filtering, retrieval, prompt, generation |
| `src/api.py` | HTTP layer only |
| `eval/` | golden set, runner, results, judge calibration, role-filtering check |
| `tests/` | offline tests for role filtering |
| `data/internal/` | fictional compliance-only document used to test role filtering |
| `infra/` | Azure resources as Bicep, deploy guide |
| `docs/` | requirements, decision records |

History: the lab-notebook version of this project lives in the archived
[aml-compliance-assistant](https://github.com/johnpaladin/aml-compliance-assistant) repo.
