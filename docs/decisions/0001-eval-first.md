# 0001. Define success metrics and a golden set before choosing a model

- Status: Accepted
- Date: 2026-11-17 (targets), 2026-12-07 (golden set)

## Context

The client once used a chatbot that invented regulation article numbers. Their rule: a wrong answer is worse than no answer.
Without agreed metrics, "is it good enough?" becomes a matter of opinion, and every model or prompt change is a guess.

## Decision

Agree on five measurable targets before building (provisional until the client confirms them), and build a golden set to measure them:

| Metric | Target |
|---|---|
| Retrieval hit rate | ≥ 0.90 |
| Answer accuracy (LLM judge vs. reference answer and key facts) | ≥ 0.85 |
| Citation accuracy (on non-refusals) | ≥ 0.95 |
| Correct refusal rate | ≥ 0.95 |
| p95 latency | ≤ 5 s |

Golden set: 60 questions (EN 35 / ZH 25) across five categories: fact 27, procedure 13, definition 8, multi-article 8, refusal 4.
Expected articles are recorded at article level, so re-chunking does not invalidate the set.
A 20-question subset with pass/fail gates is ready for CI (`--ci`; gates are looser to allow for the small sample). In this repo it is not wired into GitHub Actions yet, so nothing blocks a deploy automatically.

## Consequences

- Every later decision in this folder cites a run, not an impression.
- Known weaknesses of the set itself:
  - **Only 4 refusal questions.** A correct refusal rate of 1.0 means 4/4; it cannot show a 95% rate with any confidence. Add at least 16 more.
  - **One run is not a measurement.** The same code scored 0.786 and 0.839 on two runs ([0007](0007-judge-calibration.md)).
  - The LLM judge has not been checked against a human ([0007](0007-judge-calibration.md)).

## Revisit when

The client confirms targets, or real past inquiries become available to replace the fictional questions.
