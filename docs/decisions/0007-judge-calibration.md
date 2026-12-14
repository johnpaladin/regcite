# 0007. Calibrate the LLM judge against human labels

- Status: Accepted (first round); human review of the labels pending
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

## Decision

1. Write down what "wrong" means for compliance, and give it to the judge (agreed 2026-12-14):
   - Inclusive vs exclusive thresholds matter: "NT$500,000 or more" (以上) is not "above NT$500,000" (超過).
   - Changing whether a penalty is mandatory or optional (併科 vs 得併科) is wrong.
   - Naming a legal measure with a different legal term (糾正 instead of 告誡) is wrong.
   - Paraphrase that changes the type or scope of a transaction or obligation is wrong.
   - A citation is supported when the excerpt holds what the sentence relies on; word-for-word is not required.
2. Label a fixed set of answers and measure judge agreement with `eval/calibrate.py` before trusting a judge.
3. Report accuracy as the mean of at least 3 runs, with the range, before claiming any change is an improvement.
4. Do not grade a model with itself.

## First calibration round (2026-12-14)

20 Gemini 3.5 Flash answers from `20261208-162433` (all 5 questions where the two judges disagreed, plus 15 random others),
labelled in `eval/calibration/labels-20261214.jsonl`.

**How the labels were made.** Claude labelled the 20 answers blind (before seeing either judge's verdict),
then applied the rubric above. The rubric was decided by the project owner; the labels themselves have not yet been reviewed by a person.
They are a strong second opinion, not human ground truth.

| Judge | Agrees on correct/incorrect | Agrees on citations | Accuracy it reports (labels: 0.65) |
|---|---|---|---|
| Gemini 3.5 Flash, grading its own model | 14/20 | 19/20 | 0.95 |
| `chat-terra`, old prompt | 16/20 | 17/20 | 0.75 |
| `chat-terra`, with rubric (`20261214-161641`) | **18/20** | 17/20 | **0.65** |

What the round showed:

- The Gemini self-judge was lenient: it passed every translation slip (q001 "above", q007 "not exceeding", q028 糾正, q031, q045, q056 optional fine).
- Claude's blind first pass was lenient in the same way, agreeing with Gemini 19/20. Two AI graders can share a blind spot.
- With the rubric, `chat-terra` caught a slip the labels had missed (q007: "not exceeding NT$100 million" vs 未達), so the label was corrected.
- Remaining disagreements are judgment calls: q006 (judge stricter on the beneficial-owner fallback) and q045 (投遞 vs 支付管道).

Most of the errors trace back to answering from the English translation while the Chinese text is authoritative; see [0012](0012-authoritative-chinese-text.md).

## Caveats and next steps

- The same 20 answers were used to write the rubric and to measure it, so 18/20 is optimistic. Label a fresh 20 to check.
- A person should review the labels, at least the 8 where Claude, the judge or the rubric changed a verdict.
- Every eval now costs about 3 times as much (3 runs). At current usage this is a few NT$ per full comparison.
