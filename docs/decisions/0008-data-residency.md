# 0008. Where each model call is processed

- Status: Open (needs the client's Information Security decision)
- Date: 2026-12-01 (Google Cloud), 2026-12-14 (Azure)

## Context

The client's constraint: customer data stays in Taiwan by default, following FSC rules on cloud use and outsourcing,
with Information Security sign-off for exceptions. The corpus is public regulations, but **user questions** may contain customer details.

## History

**Google Cloud (until 2026-12-10).** Embedding, retrieval and the API ran in Taiwan (`asia-east1`).
Generation ran in Tokyo (`asia-northeast1`), because on 2026-12-01 `asia-east1` returned 404 for every Gemini generation model tried.
gpt-oss-120b was ruled out because it was served only from the US.

**Azure (now).** The Foundry resource is in Japan East, but all three deployments (`chat-terra`, `chat-luna`, `embed-large`) are **GlobalStandard**.
That deployment type means a request can be processed in any Azure region. The API response previously said
"APAC data zone"; that was not what the deployment guarantees. On 2026-12-14 the label was changed to "Global (resource: japaneast)".

## Options

| Option | Where questions are processed | Trade-off |
|---|---|---|
| Keep GlobalStandard | Any Azure region | Cheapest and highest quota; conflicts with the constraint if questions contain customer data |
| Data zone deployment | Within one geography | Check which data zones and models are available for this resource |
| Mask personal data before any model call | Masked text only leaves | Needs a reliable masking step, and Information Security must accept masked cross-border processing |
| Model hosted in Taiwan or on premises | Taiwan | Highest cost and operations load |

## Decision

None yet. Until decided: the response label states the truth (Global), and the README says so.

## Revisit when

Before any real user data is used, or when the client's Information Security team responds.
