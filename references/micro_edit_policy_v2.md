# v2 — 微量编辑协议 / Minimal-Intervention Editorial Protocol

**Priority**: preserve the scientific author's sentence whenever already idiomatic. This layer is a controlled style preference, not permission to alter scientific facts. It overrides the v1.1 tendency to rewrite for rhythm, but never overrides scientific accuracy, verified journal requirements, or explicit user requests.

## Default mode

- If the user says `润色` / `polish` / `edit` without further qualification, choose `MICRO_POLISH`, not `RESTRUCTURE`.
- Read the full sentence, paragraph, and relevant IMRaD function before changing a word.
- Prefer the smallest edit fixing a demonstrated grammatical, collocational, terminological, punctuation, or clarity problem. If the text is already defensible and natural, do not change it.
- Avoid unnecessary synonym swaps, decorative academic vocabulary, standardized chatbot sentence patterns, and the mechanical elimination of first person, passives, introductory transitions, or long sentences.
- Maintain the author's argument order and voice; distinguish grammar correction from changed scientific meaning. Any meaningful scientific change is a `QUERY`, not a silent replacement.
- Prefer `A` editing conventions when they are appropriate; check `C` usage advice; use `B` for genre/voice tendencies. Do not treat a published passage as reusable stock text. A published author's style is not a proof of native authorship or independent editing provenance.

## Three review passes

1. **Micro language**: articles, singular/plural, agreement, verb tense, precise prepositions, collocations, modifiers, hyphenation, punctuation, symbols, units, and terminology.
2. **Human scholar voice**: sentence subject/action clarity, natural topic progression, calibrated hedging, paragraph connections; prefer leaving well-formed structures unchanged. Restructuring is exceptional in `MICRO_POLISH`.
3. **Scientific and document QA**: zero unapproved shifts in values, sample sizes, units, citations, figure/table identifiers, causality, uncertainty, model claims, and conclusions. Confirm protected objects/fields and actual OOXML revisions.

## Every proposed change should pass

- **Necessary**: there is an identifiable issue, not just an alternate elegant wording.
- **Minimal**: did we modify the fewest possible words or punctuation while resolving it?
- **Semantically safe**: the scientific proposition, numbers, and evidential strength stay the same.
- **Auditable**: can the user accept/reject this precise edit in Word and see why it was done?

Prioritize changes as `MUST_FIX` (grammar/technical error), `IDIOMATIC` (clear gain in naturalness), and `OPTIONAL` (mere stylistic preference). Default: apply MUST_FIX and demonstrably better IDIOMATIC changes; refrain from OPTIONAL changes. Do not target a minimum change count or percentage.

## Original Word tracked edits are mandatory when requested

- Deliver `*_tracked.docx` with native `<w:del>` / `<w:ins>` and an independently useful `*_clean.docx` (only after verifying tracked acceptance), plus a compact `edit_log.csv` and unresolved issues.
- Keep original untouched. Do not simulate tracked changes with colored text, strikeout decoration, or comparison tables.
- Preserve paragraph styles, lists, hyperlinks, notes, citations/EndNote/Zotero fields, tables, pictures, formulae, comments, bookmarks, and numbering. When a span contains unsupported XML or formatted runs, stop that edit and explain rather than flattening content.
- Use character-accurate/minimal diffs, not whole-paragraph replacement when one article or preposition changed.
- Run package XML checks and render/visual QA for actual edited manuscript before delivery.

## Source evidence and uncertainty

- `evidence/A_sentence_pairs.csv` holds **2,075 automatically aligned candidate pairs**, not 2,075 verified independent human edits. The Codex-named file is mixed-provenance, not unambiguous professional editing evidence.
- `evidence/A_micro_edit_shortlist_360_unreviewed.csv` is a narrow, source-traceable lookup, **not 360 gold-standard rules**.
- `evidence/C_word_usage_index.csv` holds the complete 51-entry Word Usage original section. Some older handbook advice is context-sensitive rather than mandatory.
- `evidence/B_paper_metrics.csv` contains PDF-extraction approximations, not normative sentence-length targets. B examples may only be used as paraphrased patterns shorter than 15 words, never as copied recognizable passages.

## Output behavior

For chat snippets: show revised sentence or paragraph plus a *minimal* before/after explanation when requested. For Word: supply true tracked edits. Do not generate 20 alternative phrasings for a single well-formed sentence unless asked. If no change is needed, say `no change needed` and preserve it.
