# Deterministic Automation Checks (V4.2.0)

Use scripts for checks that should not depend on model memory. Scripts complement scientific review; they do not replace it.

## 0. One-command audit (`scripts/audit_manuscript.py`)

```bash
python scripts/audit_manuscript.py manuscript.docx \
  [--profile profiles/projects/<manuscript-slug>.md] \
  [--dialect auto|us|uk|uk_oxford|uk_ise] [--uk-variant ise|ize] \
  [--citation-style auto|nature_superscript|superscript_before_punct|superscript_after_punct|bracketed_numeric|author_year] \
  [--citation-placement auto|before|after] \
  [--si-file si.docx | --si-manifest si_manifest.json] \
  [--blinded] \
  [--stage1-handoff stage1_handoff.json --submission-gate] [--waive-stage1 "<reason>"]
```

The orchestrator returns `PASS`, `REVIEW`, or `FAIL` (exit `0` for PASS/REVIEW, `1` for FAIL, `2` for config/CLI error). These are deterministic-check statuses, not the manuscript's scientific submission verdict.

## 1. Citation/reference integrity & placement (`scripts/check_citations.py`, `scripts/check_citation_style.py`)

```bash
python scripts/check_citations.py manuscript.docx --citation-placement auto
python scripts/check_citations.py manuscript.docx --citation-placement after --json
python scripts/check_citation_style.py manuscript.docx --citation-placement auto
```

- Eliminates V4.1 Silent PASS: `N_refs > 0 and citations == 0 -> FAIL (CITATION_PARSE_FAILURE)`; `N_refs == 0 and citations == 0 -> NOT_APPLICABLE`. Always outputs an explicit coverage block.
- Supports OOXML superscript numeric citations (single-run `1–3`, split-run `8,32,33`, style-inherited superscripts), bracketed numeric (`[1–3]`), author-year (parenthetical and narrative), live Zotero/EndNote/NoteExpress/Word fields, and Word automatic list numbering (`word/numbering.xml` with `startOverride`, `lvlOverride`, `pStyle`, `numId=0` suppression, document-order counters).
- Placement checks (`--citation-placement auto|before|after`, default `auto`) are **report and Author Query only** (severity ceiling `REVIEW`, never `FAIL`, never auto-edits citation runs or adjacent punctuation).

## 2. 3-Dialect UK/US/Oxford-UK spelling consistency (`scripts/check_spelling.py`)

```bash
python scripts/check_spelling.py manuscript.docx --dialect auto --json
python scripts/check_spelling.py manuscript.docx --dialect us --submission-gate
```

- Uses curated lemma families in `lexicons/dialect_pairs.json` (never blind suffix rules).
- Models `us`, `uk_oxford` (`-ize` shared with US), and `uk_ise`, reporting `dialect_status` (`CONSISTENT`, `MIXED`, `UNRESOLVED_MIXED`) and 3-way `min_edits`.
- Hard-excludes plural noun `analyses` and non-`-ise` stems (`exercise`, `comprise`, `advise`); guards `metre/meter`, `licence/practise`, institutions, quotations, URLs/DOIs, and non-prose zones.

## 3. Compound-modifier hyphenation consistency (`scripts/check_hyphenation.py`)

```bash
python scripts/check_hyphenation.py manuscript.docx --json
```

- Consumes vendored `scripts/_shared/shared_compounds.json`.
- Zero-NLP `ATTRIBUTIVE` / `NOMINAL` / `PREDICATIVE` / `AMBIGUOUS` role classifier (silently suppresses `AMBIGUOUS`).
- Protects `open_always` domain terms (`sensible heat`, `eddy covariance`, `net radiation`, `potential temperature`), catches same-role intra-document inconsistencies, `signed-rank`, `t-test(s)`, `half-hourly`, attributive unit adjectives (`30-min records`), and `-ly` adverb errors, and routes ambiguous stacks (`direct longwave towers`) to Stage 1 (`route_to: "stage1"`).

## 4. Figure/Table/Supplementary cross-reference completeness (`scripts/check_crossrefs.py`)

```bash
python scripts/check_crossrefs.py manuscript.docx --si-file si.docx --json
python scripts/check_crossrefs.py manuscript.docx --si-manifest si_manifest.json --submission-gate
```

- Parses singular/plural/ranges/subpanels across post-References Nature layouts; excludes References and foreign mentions (`Fig. 3 in ref. 12`).
- Detects sequence gaps (e.g., uncited `Supplementary Table 5` -> `REVIEW`, escalating to `FAIL` when `--si-file` or `--si-manifest` confirms the item exists), uncited captions (`FAIL`), undefined targets (`FAIL`), first-mention order (`REVIEW`, `FAIL` for main items at `--submission-gate`), stale Word `REF` bookmark caches, and `Extended Data` under `nature-communications` profile.

## 5. DOCX metadata hygiene & standalone opt-in scrub (`scripts/check_docx_metadata.py`, `scripts/docx_metadata_scrub.py`)

```bash
python scripts/check_docx_metadata.py manuscript.docx [--blinded] [--submission-mode] --json
python scripts/docx_metadata_scrub.py accepted_clean.docx --out submission_clean.docx --log scrub.json [--blinded] [--remove-suspect-stats]
```

- `check_docx_metadata.py` is strictly read-only (`python-docx`/`LibreOffice`/`pandoc` fingerprints, `2013-12-23T23:15:00Z` sentinel dates, template leaks, zero/suspect stats, plus `--blinded` redacted identity checks across `core.xml`, `app.xml`, `custom.xml`, `comments.xml`, `people.xml`, and revision authors).
- `docx_metadata_scrub.py` runs strictly **outside** `v3_pipeline.py` so `format_protection.py`'s byte-identical ZIP invariant is never weakened during redlining. It writes a new file, preserves `docProps/custom.xml` (`ZOTERO_PREF_*`) by default, and self-verifies ZIP & `text_sha256` invariance. Alternative: Word `File -> Info -> Inspect Document`.

## 6. Placeholders and abbreviations (`scripts/check_placeholders.py`)

```bash
python scripts/check_placeholders.py manuscript.docx --json
```

- Hard-fail placeholders (`TODO`, `FIXME`, `TBD`, `??`, `[ADD DOI]`, etc.) are scanned across ALL zones including References.
- Abbreviation checks are zone-scoped to `{abstract, main, methods, legends, tables}`, mask URLs/DOIs/emails and superscript citations before tokenizing, and exclude FLUXNET site codes (`AU-ASM`) and trailing-hyphen fragments.

## 7. Cross-section numerical consistency (`scripts/check_numbers.py`) & section word counts (`scripts/count_words.py`)

```bash
python scripts/check_numbers.py manuscript.docx --similarity 0.55 --json
python scripts/count_words.py manuscript.docx --profile profiles/projects/<manuscript-slug>.md
```

- Flagged number pairs are `REVIEW` candidates requiring scientific verification, not automatic edits.
- Journal limits (including `abstract_max_words: 150` for `nature-communications`) belong in the Project Profile.

## 8. Stage 1 -> Stage 2 handoff contract (`scripts/stage1_contract.py`)

- Validates privacy-clean `stage1_handoff.json` emitted by `human-plain-scientific-writing` V1.3.0 (`plain_human_audit.py --handoff-manifest`), rejects duplicate JSON keys and pending tracked changes, verifies `SHARED_MANIFEST.json` SHA-256 parity, and enforces post-Stage-2 `<= 2%` S1->S2 per-section drift, `<= 8%` cumulative S0->S2 parity, and zero em-dash/cadence/AI regression.

## 9. Repository validation & regression tests

```bash
python scripts/validate_skill.py
python scripts/run_tests.py
```

`validate_skill.py` checks repository layout, `SKILL.md` links, Python compilation, vendored `scripts/_shared/SHARED_MANIFEST.json` SHA-256 parity, and `_shared/` AST stdlib-only compliance. `run_tests.py` runs all 21 acceptance tests, 59 V4.1 gate/OOXML tests, and 85 V4.2 mechanical/handoff tests (165 checks total).
