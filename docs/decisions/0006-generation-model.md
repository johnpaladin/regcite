# 0006. Generation model: `chat-terra` on Azure

- Status: Accepted
- Date: 2026-12-08 (Google Cloud comparison), 2026-12-10 (Azure)

## Context

The model must follow strict grounding and citation rules, answer in Chinese or English, and stay within budget and latency.
Comparisons are only valid with the same judge and the same golden set.

## Evidence

**Google Cloud, 60 questions, judge Gemini 3.5 Flash, top-3:**

| Model | Accuracy | Citations | p95 | Notes |
|---|---|---|---|---|
| Gemini 3.5 Flash, minimal thinking | 0.911 | 1.00 | 6.4–8.5 s | chosen at the time |
| Gemini 3.5 Flash, medium thinking | 0.893 | 1.00 | 21.1 s | ~836 reasoning tokens/question, no gain |
| Gemini 3.5 Flash-Lite, minimal | 0.786 | 0.944 | 10.7 s | |
| Gemini 3.1 Flash-Lite, minimal / medium | 0.750–0.804 | 0.926–1.00 | 11.6–15.0 s | |
| gpt-oss-120b (Vertex MaaS) | 0.768 | 0.946 | 3.7 s | served from the US only: ruled out for data residency |

The Gemini judge was grading its own model's answers; see [0007](0007-judge-calibration.md).

**Azure, 60 questions, judge `chat-terra`, top-5:**

| Deployment | Accuracy | Citations | p95 | Reasoning tokens/question |
|---|---|---|---|---|
| `chat-terra` (gpt-6.1-terra), 2026-12-10 | 0.786 | 0.922 | 6.2 s | 39 |
| `chat-terra`, 2026-12-14 (same code) | 0.839 | 0.962 | 6.1 s | 34 |
| `chat-luna` (gpt-6-luna) | 0.768 | 0.922 | 9.4 s | 116 |

## Decision

`chat-terra` with default reasoning effort. It is at least as accurate as `chat-luna`, about 3 seconds faster at p95, and uses a third of the reasoning tokens.

## Consequences

- Answer accuracy (0.79–0.84) is below the 0.85 target, and p95 (6.1 s) is above 5 s. The system does not yet meet its own bar.
- Comparing Azure and Google results directly is not valid: the judges differ.

## Revisit when

The judge is calibrated ([0007](0007-judge-calibration.md)); then compare models again, with several runs each.
