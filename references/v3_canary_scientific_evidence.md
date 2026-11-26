# V3 canary: same manuscript, two editing styles (13 October 2026)

## Inputs

- Original: `Canary_Manuscript.docx` (483 pantropical tree-ring chronologies, resistance–stability / prediction paper).
- V2: `Canary_Manuscript_v2_micro_clean.docx`, accepted projection of prior V2 tracked edits.
- Codex: `_codex_accepted_for_comparison.docx`, accepted projection of submitted deep tracked edits.

These inputs are private/user-supplied and **not embedded** in the V3 package. The external compare report is a local canary, not training data. No claim that Codex was an independent native-speaker editor.

## Reproducible observations

- Original source tokens (words and punctuation): 10,678 under `scripts/compare_variants.py` tokenizer. V2 retains 99.09%; Codex retains 81.81%. These are **token alignment metrics**, not sentence naturalness scores, edit error rates, or indicators of AI authorship.
- Original had 206 body paragraphs (including tables and front matter). The accepted Codex projection had 199 and lacked the original title, author line, three institutional lines and corresponding-author line (seven substantive front-matter blocks). V2 preserved these structural front-matter units and key protected OOXML counts.
- Original `scripts/ai_style_audit.py` flagged 3 actual `—` em dashes. The accepted Codex version flagged none. A lower flag count does not prove better scientific prose.
- Across original and accepted comparisons, the key insight was to separate **idiomatic improvement** from **minimum-change discipline** and **scientific document integrity**.

## Source-grounded decision cards

| Observed wording change | V3 disposition | Reason |
|---|---|---|
| `contains` → `comprises` | REJECT if no further context | Unnecessary preference shift |
| `adding resistance to early stability` → `adding resistance to an early-stability model` | Evaluate as potential idiomatic/clarity ACCEPT | More explicit predictive-model role; check original methods context |
| `Conditional uncertainty supported` → `Conditional intervals supported` | Evaluate as potential ACCEPT | May name actual interval quantity more precisely |
| `predictive force` → `applicability` | QUERY | Broadens type of scientific claim |
| Remove title/author/affiliations | BLOCK | Violates manuscript integrity |

The decisions above are not a universal oracle; each requires confirmation of scientific context. The user prefers L1/STRICT and original scientific scope.

## Performance limits

- Some editorial choices are intrinsically subjective: without blind judgments from qualified editors, neither 99% retention nor reduced trope counts demonstrates improved English.
- A/B/C evidence index remains partially machine-extracted. The 2,075 A pairs were **candidate alignments**, not 2,075 independently verified editorial actions. The 51 Word Usage entries and 553 manual-phrase-index candidates are inventories, not unconditional modern rules.
- Next proper validation: blindly compare V3, V2, Codex, and untouched snippets on grammatical accuracy, naturalness, preservation, unnecessary edits, and author preference with item-level acceptance/rejection.
