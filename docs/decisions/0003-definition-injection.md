# 0003. Inject cross-article definitions into chunks

- Status: Accepted
- Date: 2026-12-07

## Context

Regulations define a term in one article and use it in another. Example: a rule requires reporting cash transactions
"above a certain amount", and the amount (NT$500,000) is set in a different article. Retrieval finds the rule but not the definition,
so the model either refuses or guesses. In the first 30-question baseline the definition category scored 1/6.

## Options

1. Retrieve more chunks and hope the definition article is among them.
2. Add a second retrieval hop that follows term references.
3. At ingestion time, append the referenced definitions to each chunk that uses the term.

## Decision

Option 3. A hand-maintained glossary (`data/glossary.json`: term, regex pattern, defining article, definition) is matched against each chunk.
Matching definitions are appended to `context_text`, which is what gets embedded and shown to the model.
The original `text` is kept for display and citation, and `injected_from` records which articles were injected, so this is visible in every API response.

The glossary is written by hand on purpose: in a real deployment, compliance staff review it, because a wrong definition would be repeated in every answer that uses the term.

## Evidence

30 questions, Gemini 3.5 Flash answering and judging, top-3:

| Run | Definition category | Answer accuracy |
|---|---|---|
| Before, `20261207-123645` | 1/6 | 0.750 |
| Before, `20261207-125425` | 1/6 | 0.786 |
| After, `20261207-132143` | 6/6 | 0.929 |

The definition-category change is clear. The overall accuracy gain is less certain: the two "before" runs already differ by 3.6 points,
and the judge was the same model as the answerer ([0007](0007-judge-calibration.md)).

## Revisit when

The corpus grows beyond what one person can keep a glossary for, or definitions start to conflict across regulations.
