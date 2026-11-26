# Evidence & Synthetic Exemplar Layer (Public Open-Source Release)

This directory provides the public, privacy-clean evidence and exemplar layer for `scientific-editage-style` (V4.1):

- **Aggregate statistical benchmarks (anonymized summary metrics only, zero manuscript text)**:
  - `A_document_inventory.csv`, `A_category_counts_machine.json`
  - `B_paper_metrics.csv`, `B_imrad_paragraph_benchmarks.csv`
- **100% synthetic, privacy-clean exemplars compatible with `scripts/evidence_lookup.py`**:
  - `A_atomic_word_edits_cleaned.csv`: 70 synthetic word/short-phrase edits spanning all 12 `COARSE` and `FINE` operation categories.
  - `A_quarantined_questionable_edits.csv`: 16 synthetic anti-rule demonstrations covering `P001–P016`.
  - `A_editage_comments_448.csv`: 24 synthetic editorial comment and `AUTHOR QUERY` templates.
  - `A_sentence_pairs.csv`, `A_micro_edit_shortlist_360_unreviewed.csv`, `A_micro_pairs_ge090_auto.csv`: 36 synthetic before/after sentence pairs across IMRaD sections.
  - `C_word_usage_index.csv`, `C_word_usage_cross_validated.csv`: 51 original concise scientific English usage rules.
  - `C_IMRaD_phrase_index.csv`: 30 original functional IMRaD sentence patterns.

Private or unpublished manuscript sentences, commercial editing comments, and third-party copyrighted excerpts were intentionally excluded from the public repository. All deterministic rules, gates, OOXML protection, and regression tests remain 100% intact.
