# 0005. Retrieve 5 chunks instead of 3

- Status: Accepted; evidence thin
- Date: 2026-12-10

## Context

After moving generation to `chat-terra` on Azure, the 20-question CI subset showed false refusals:
questions the regulations do answer, refused because the needed article was not among the top 3 chunks.

## Decision

Default `TOP_K` to 5.

## Evidence

20-question CI subset, `chat-terra` answering and judging:

| Run | top-k | False refusals | Answer accuracy | Input tokens / question | Output + reasoning tokens / question |
|---|---|---|---|---|---|
| `20261210-134613` | 3 | 2/18 | 0.722 | 1,050 | 138 |
| `20261210-135926` | 5 | 0/18 | 0.944 | 1,560 | 165 |

Cost: about +49% input tokens and +20% output tokens per answer.

## Caveats

- 20 questions, one run each. Run-to-run variation on the full set is about 5 points ([0007](0007-judge-calibration.md)).
- No 60-question run exists at top-3 with `chat-terra`, so the gain is not confirmed on the full set.
- On the full set at top-5, false refusals are still 4–5 of 56: more chunks did not remove the problem.

## Revisit when

Running top-3 vs top-5 vs top-8 on the full set, several runs each. Also worth testing: a reranker, or retrieving at article level.
