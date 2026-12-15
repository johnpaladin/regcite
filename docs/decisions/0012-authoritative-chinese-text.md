# 0012. Answer from the authoritative Chinese text, not the English translation

- Status: Proposed (steps 1 and 2 done; step 3, translation rules, rejected; retrieval limits accepted for the MVP)
- Date: 2026-12-14, updated 2026-12-15

## Context

Until now the index held only the official English translations (`data/raw/*_en.md`).
The Chinese text is authoritative, and the English pages say so. Calibration ([0007](0007-judge-calibration.md)) found
that most wrong answers were translation slips, for example:

| Question | Chinese text | English translation | Answer said |
|---|---|---|---|
| q001 | 一定金額**以上** | above a certain amount | "above NT$500,000" (should include NT$500,000) |
| q007 | 未**達**新臺幣一億元 | do not exceed NT$100 million | "not exceeding" (should exclude NT$100 million) |
| q056 | **得**併科罰金 | along with a fine | fine is mandatory (it is optional) |
| q028 | 裁處**告誡** | reprimanded | 糾正 |

The translation also reverses one rule: Money Laundering Control Act Art. 22 para. 2 says 經裁處告誡後**逾**五年再違反 (more than five years later),
while the English says "within five years".

## Preparation (done)

- `src/pdf_to_md.py` converts the official PDFs to `data/raw/*_zh.md`. All four regulations have the same amendment date and the same article numbers in both languages, so the golden set's expected articles still apply.
- `src/ingest.py --lang zh` builds `data/chunks_zh.jsonl` (106 chunks). The chunk size limit is scaled for Chinese (450 characters vs 2,000 for English) so both indexes hold similar amounts of text per chunk (105 vs 106 chunks).
- The glossary has Chinese patterns, excluding 目的事業主管機關 from 主管機關.

## Experiment

One change at a time, 3 runs of 60 questions each, same judge and rubric:

1. Baseline: English index, current prompt.
2. Chinese index, current prompt (only the corpus changes).
3. Only if English questions still show translation slips: add translation rules to the prompt. (Considered and rejected on 2026-12-15, see below.)

Watch especially: retrieval hit rate on the 35 English questions (now cross-lingual), and the translation-slip questions above.

## Results so far

**Step 1, English index (baseline), rubric judge, 3 runs** (`20261214-161923`, `-162652`, `-163441`):

| Metric | Run 1 | Run 2 | Run 3 | Mean |
|---|---|---|---|---|
| Retrieval hit rate | 0.920 | 0.920 | 0.920 | 0.920 |
| Answer accuracy | 0.714 | 0.679 | 0.714 | **0.702** |
| Citation accuracy | 0.942 | 0.942 | 0.904 | 0.929 |
| Correct refusal rate | 1.0 | 1.0 | 1.0 | 1.0 (4 questions) |
| False refusal rate | 0.071 | 0.071 | 0.071 | 0.071 |
| p95 latency | 5.4 s | 7.2 s | 5.4 s | |

Accuracy is lower than the earlier 0.786–0.839 because the judge now applies the compliance rubric, not because the system changed.

**Step 2, Chinese index, same prompt, model, judge and questions, 3 runs** (`20261215-113539`, `-114205`, `-114849`):

| Metric | Run 1 | Run 2 | Run 3 | Mean | vs English index |
|---|---|---|---|---|---|
| Retrieval hit rate | 0.964 | 0.964 | 0.964 | 0.964 | +0.044 |
| Answer accuracy | 0.821 | 0.821 | 0.786 | **0.809** | +0.107 |
| Citation accuracy | 0.961 | 0.961 | 0.941 | 0.954 | +0.025 |
| Correct refusal rate | 1.0 | 1.0 | 1.0 | 1.0 (4 questions) | 0 |
| False refusal rate | 0.089 | 0.089 | 0.089 | 0.089 | +0.018 (worse) |
| p95 latency | 4.3 s | 5.1 s | 4.4 s | | |

The worst Chinese-index run (0.786) beats the best English-index run (0.714). Accuracy is still below the 0.85 target.
Cost: about US$0.88 for the 3 runs (recorded tokens at Azure list price, embeddings not included).

**The gain comes only from Chinese questions; English questions got worse** (answerable questions, mean of 3 runs):

| Question language | English index | Chinese index |
|---|---|---|
| Chinese (23) | 0.493 | **0.884** |
| English (33) | 0.848 | **0.758** |

Causes of the 32 wrong answers with the Chinese index (out of 168 = 56 answerable questions x 3 runs):

| Cause | English questions | Chinese questions |
|---|---|---|
| Needed passage not retrieved | 15 (q011, q025, q037, q039, q053) | 3 (q045) |
| Translation slip in the answer | 9 (q018, q020, q026, q054) | |
| Key fact left out, or 處 written as 可處 | | 5 (q004, q027) |

- Most English errors are therefore retrieval misses, not translation. Translation slips are second, e.g. 專責主管 became "designated supervisor", and 限期令其改善 (mandatory) became "may order".
- The drop on English questions has two causes of similar size. Compared with the English index, 17 correct answers were lost: 9 to missing passages (q011, q039, q053) and 8 to translation slips (q018, q020, q026). 8 were gained (q001, q007, q056). q025 and q037 were already wrong with the English index.
- For q037, q039, q045 and q053 the right article was retrieved but the wrong part of it. The hit rate only checks the article number, so 0.964 is optimistic.

## Decision on scoring (2026-12-15)

Keep the English questions, and report accuracy separately by question language:

- **Chinese questions are the primary metric.** Compliance staff in Taiwan mostly ask in Chinese.
- **English questions are tracked separately**, not deleted: removing the group that got worse would hide a real regression.
- Always report the two together, with the overall number, so results stay comparable with earlier runs.

## Decision: no translation rules in the prompt (2026-12-15)

Step 3 was considered after seeing the step 2 results, and rejected:

- Translation slips are 9 of the 32 wrong answers; missing passages are 18. Even if every slip were fixed, accuracy would reach only about 0.863.
- Rules written after reading the failed questions tend to become patches for those questions. The score would rise on this golden set without showing that the system is better on new questions.

Cost of this choice: translation slips caused about half of the drop on English questions, so fixing retrieval alone may not bring the English score back to 0.848. The known slips on English questions (q018, q020, q026, q054) stay for now, and remain visible in the separate English score.

## Known limitations, accepted for the MVP (2026-12-15)

This project is an MVP that proves the end-to-end flow, so retrieval tuning stops here. What stays open:

- **The hit rate is optimistic.** It only checks the article number, so retrieving the right article but the wrong part of it counts as a hit (q037, q039, q045, q053).
- **Retrieval is the largest remaining cause of errors** (18 of 32): the four questions above, plus English questions against the Chinese index (q011, q025).
- **Accuracy is 0.809, below the 0.85 target**, and English questions score lower than with the English index (0.758 vs 0.848).

## Revisit when

The project moves beyond an MVP, or real users depend on the answers. Then measure hits by passage first, so that a retrieval fix can be seen to work.
Reconsider translation rules only if slips become the main cause of errors, and test them on questions that were not used to write them.
Still open: whether the Chinese index becomes the default (`CHUNKS_FILE` defaults to the English one).
