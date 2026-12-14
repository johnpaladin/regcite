# 0012. Answer from the authoritative Chinese text, not the English translation

- Status: Proposed (experiment prepared, not yet run)
- Date: 2026-12-14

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
3. Only if English questions still show translation slips: add translation rules to the prompt.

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

Step 2 (Chinese index) not run yet.

## Revisit when

Results are in; then record the decision and the numbers here.
