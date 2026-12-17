# Decision records

One page per decision: the context, the options considered, what was chosen, the evidence, and when to revisit it.
Numbers come from `eval/results/` in this repo or, for runs before 2026-12-14, from the archived
[aml-compliance-assistant](https://github.com/johnpaladin/aml-compliance-assistant) repo (run IDs are timestamps, e.g. `20261208-162433`).

| # | Decision | Status |
|---|---|---|
| [0001](0001-eval-first.md) | Define success metrics and a golden set before choosing a model | Accepted |
| [0002](0002-no-vector-database-in-v1.md) | No vector database while the corpus is small | Accepted, revisit for role filtering |
| [0003](0003-definition-injection.md) | Inject cross-article definitions into chunks | Accepted |
| [0004](0004-refusal-language-in-code.md) | Enforce the refusal sentence and its language in code | Accepted |
| [0005](0005-retrieve-five-chunks.md) | Retrieve 5 chunks instead of 3 | Accepted, evidence thin |
| [0006](0006-generation-model.md) | Generation model: `chat-terra` on Azure | Accepted |
| [0007](0007-judge-calibration.md) | Calibrate the LLM judge against human labels | Accepted (first round) |
| [0008](0008-data-residency.md) | Where each model call is processed | Open |
| [0009](0009-keyless-least-privilege.md) | No API keys; least-privilege identities | Accepted |
| [0010](0010-migrate-gcp-to-azure.md) | Move from Google Cloud to Azure | Accepted |
| [0011](0011-ghcr-instead-of-acr.md) | Store images in GHCR instead of ACR | Accepted |
| [0012](0012-authoritative-chinese-text.md) | Answer from the authoritative Chinese text | Proposed, Chinese index measured; retrieval limits accepted for the MVP |
| [0013](0013-entra-sign-in.md) | Entra ID sign-in with Easy Auth, without a client secret | Accepted, verified online; deployment shut down |

Status meanings: **Proposed** (not done yet), **Accepted** (in effect), **Open** (needs a client or owner decision), **Superseded**.
