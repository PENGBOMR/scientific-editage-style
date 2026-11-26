# v2 Canary test protocol (awaiting user's draft)

## Inputs

- One authentic manuscript DOCX in the user's working style, preferably with untouched native text and known scientific values.
- Optional verified journal Guide for Authors and user-submitted paragraph priorities.
- Optional prior human professional edited version of the *same* passage, for blinded A/B comparison.

## Evaluation steps

1. Preserve the uploaded DOCX byte-for-byte as source and make an editing copy. Read paragraphs, references, tables, formulas, and accessible revision history. If the original has unaccepted revisions, do not silently flatten them; request or produce an author-approved clean baseline.
2. Detect definite errors, unnatural expressions, and possibly optional style preferences. In MICRO_POLISH, choose only definite and genuinely better edits; return `no change` for already-idiomatic stretches.
3. Perform min-diff OOXML tracked editing. Re-parse `<w:del>` and `<w:ins>` and verify the clean accepted text. Any failed span (e.g., EndNote field or mixed formatting) goes to an *unresolved list* instead of being overwritten.
4. Audit scientific fidelity (all numeric tokens, units, sample sizes, site names, citations, tests, inference language, figure/table pointers). Compare source and clean document; manual author approval required for scientific changes.
5. Render tracked and clean DOCX, inspect pages for layout problems, and verify Word-compatible package integrity. Do not claim success based only on textual equality.
6. Deliver original-preserving `manuscript_v2_tracked.docx`, `manuscript_v2_clean.docx`, concise edit log, unresolved questions and two paragraphs evaluating where the style has/has not improved.

## Scorecard (not editing targets)

- `precision`: number of author-approved changes / total proposed changes; emphasize avoiding unnecessary edits.
- `under-editing`: missed definite grammar and usage issues, observed after independent second review.
- `semantic_fidelity`: count of unapproved changes to facts, values, mechanisms, or claim strength; target zero.
- `micro_granularity`: how many changes are sentence-level or full-paragraph replaces when a smaller span sufficed; seek zero unjustified large replacements.
- `native_revision_integrity`: DOCX revisions actually in OOXML, no simulated red font; field and layout integrity.
- `human_voice`: author evaluates whether text still sounds like their work; purely subjective, not claimed as a measured scientific property.

On test failures, add a counterexample to an evidence-linked skill note, revise a narrow rule, rerun canary. Do not expand the rule set on unobserved anecdotes. Avoid reporting automated high-similarity filters as editorial correctness.
