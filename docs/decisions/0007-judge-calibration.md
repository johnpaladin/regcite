# 0007. Calibrate the LLM judge against human labels

- Status: Proposed
- Date: 2026-12-14

## Context

Answer accuracy and citation accuracy are scored by an LLM judge. Two observations show the judge, and single runs, cannot be taken at face value:

**1. The judge changes the score of identical answers.** The same Gemini 3.5 Flash answers (`20261208-162433`), regraded:

| Judge | Accuracy | Citations |
|---|---|---|
| Gemini 3.5 Flash (grading its own model) | 0.911 | 1.000 |
| `chat-terra` (`20261210-142231`) | 0.839 | 0.925 |

**2. One run moves by about 5 points.** Same code, same model, same judge, same 60 questions:

| Run | Accuracy | Citations | Retrieval |
|---|---|---|---|
| `20261210-140558` | 0.786 | 0.922 | 0.920 |
| `20261214-151226` | 0.839 | 0.962 | 0.920 |

Retrieval was identical on 57 of 60 questions (the rest were near-ties that swapped when embeddings varied by about 0.001),
so the difference comes from generation and judging randomness.

## Decision (proposed)

1. A person labels about 20 answers as correct or not, and whether each citation supports its sentence, without seeing the judge's verdict.
2. Measure judge–human agreement. Adjust the judge prompt or model until agreement is high enough to trust, and record the rate here.
3. Report accuracy as the mean of at least 3 runs, with the range, before claiming any change is an improvement.
4. Avoid grading a model with itself.

## Consequences

- Every eval costs about 3 times as much. At current usage this is a few NT$ per full comparison.
- Earlier claims in [0003](0003-definition-injection.md), [0005](0005-retrieve-five-chunks.md) and [0006](0006-generation-model.md) stay labelled as single-run results until re-measured.
