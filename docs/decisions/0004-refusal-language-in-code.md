# 0004. Enforce the refusal sentence and its language in code

- Status: Accepted
- Date: 2026-12-01 (fixed sentences), 2026-12-08 (language set in code)

## Context

When the regulations do not answer a question, the assistant must say so in one fixed sentence, in the question's language.
A fixed sentence is easy for staff to recognise and for the eval to detect.
With minimal thinking, Gemini 3.5 Flash often refused an English question with the Chinese sentence.

## Decision

The prompt still asks for the right sentence, but the code does not rely on it: if the answer contains either refusal sentence,
`fix_refusal_language()` replaces the whole answer with the sentence for the question's language
(Chinese if the question contains any CJK character, otherwise English).

General rule: when the correct output is fixed and known in advance, guarantee it in code rather than asking the model.

## Evidence

60 questions, Gemini 3.5 Flash minimal thinking:

| Run | Correct refusal rate |
|---|---|
| `20261208-153402`, prompt only | 0.75 (3/4) |
| `20261208-162433`, enforced in code | 1.00 (4/4) |

Only 4 refusal questions exist ([0001](0001-eval-first.md)), so this shows the failure mode, not a rate.

## Revisit when

Refusals need to say more (for example, suggest whom to contact), which would make them no longer a single fixed sentence.
