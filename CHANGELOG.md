# V4.1 — Precision Word-Scale Hardening, Shared OOXML Projection & Bidirectional Calibration (2026-11-23)

Incremental, 100% backward-compatible upgrade on top of V4.0 (all V4.0 modes, CLI contracts, citation/format protection, A/B/C evidence, and 21 regression tests preserved untouched):

- **Shared OOXML Paragraph Projection (`scripts/ooxml_projection.py`)**: Unified text-node ownership across `micro_redline.py`, `reference_protection.py`, and `format_protection.py` so nested textbox paragraphs (`w:txbxContent//w:p`) never pollute outer paragraph offsets or field counters, while remaining intact in their own paragraphs.
- **OOXML Redline Hardening (`scripts/micro_redline.py`)**:
  - Fixed `FINE`/`L2` CLI & pipeline bug where `allow_major=True` bypassed word-span caps; only `L3` (or explicit `--allow-major-rewrite`) now unlocks major rewrites.
  - Replaced ASCII-only tokenizer with Unicode-lossless tokenizer (`scripts/word_scale_policy.py`) so Greek letters (`μ`, `µ`), superscripts (`²`), accented characters, and CJK tokens are never silently dropped.
  - Isolated `w:hyperlink`, `w:sdt`, `w:fldSimple`, `m:oMath`, `m:oMathPara`, `w:smartTag`, and complex `w:fldChar` fields as read-only chunks, allowing safe word-scale edits to ordinary prose outside them while blocking zero-length equation/drawing boundary insertions.
  - Prevented superscript/subscript/italic format bleed on pure insertions; blocked invisible-only typography ghost diffs (`NBSP`/curly-quote swaps) while preserving original typography via normalized lookup; enforced mathematical/statistical operator equality (`< > ≤ ≥ = ± % ‰ × ~ ≈`) and original-coordinate interval-overlap detection.
  - Added optional `--on-unsafe query` (default remains `block`) to isolate single unsafe paragraphs into `skipped_unsafe` (returning status `XML_PASS_PARTIAL` and exit code `3`) instead of aborting an entire batch.
- **Word-Scale Gate & Bidirectional Calibration (`scripts/editorial_gate.py`, `references/v41_word_scale_lexicon.json`, `scripts/word_scale_policy.py`)**:
  - Split synonym checks into directional pairs (`SIMPLIFY` allowed in `FINE`, `INFLATE` blocked in `STRICT` / `QUERY` in `STANDARD`, `NEUTRAL` -> `QUERY`).
  - Added bidirectional claim-strength ladder (blocks BOTH causal/proof escalation AND timid claim weakening), Counter-based qualifier/negation tracking (catches duplicate negation drops), word-order permutation detection, fixed `et al.` / `p <` regexes, local ±4-token window similarity (blocks context dilution), expanded `ALLOWED_ISSUES` (`spelling`, `countability`, `abbreviation`, `modifier`, `hedge`, `determiner`), mechanical `issue`-vs-diff cross-checks, and optional section-aware rules.
  - Added newly-injected anti-AI/bloat guards on `after` only (sense-guarded domain lexicon, em dashes, stacked timid hedges, absolute overclaims, apologetic/reviewer-patch leakage, coined hyphenated compounds, concept quotes, internal underscore codes) plus explicit `P001/P002/P006/P007/P009/P013` deterministic rules.
- **Diagnostics, Post-Polish Delta & Empirical Density (`scripts/ai_style_audit.py`, `scripts/v3_pipeline.py`)**:
  - `ai_style_audit.py` now stops at `References`, skips Word field display text, drops ecology false positives (`landscape of`, `in conclusion`), adds word-scale checks (`unverified_significantly`, `stacked_hedge`, `bare_demonstrative_opening`, `phrase_bloat`, `coined_compound`, `internal_code_token`, sense-guarded `ai_buzzword`), and supports `--before` delta audits.
  - `v3_pipeline.py` now infers manuscript sections, demotes ambiguous source spans cleanly to `QUERY`, enforces empirically calibrated soft-QUERY per-sentence token-change density caps (`COARSE <= 0.25`, `FINE <= 0.45`, calibrated on 10 single-vendor pure-Editage manuscripts), writes `ai_style_delta.json` (flagging `XML_PASS_STYLE_REGRESSION` on new high-severity defects), and reports full edit telemetry in `delivery_gate.json`.
- **Compact Fast-Load Index & Prompt Addendum (`references/v41_word_scale_index.md`, `prompts/V41_ADDENDUM.md`) + Synthetic Regression Suite (`scripts/test_v41_gate.py`)**: Streamlined `COARSE` pre-reading to 3 files, mapped every `issue` tag to exact `rule_book.md` line numbers, resolved V4.0 prompt ambiguities, and added 40+ 100%-synthetic V4.1 regression tests wired into `scripts/run_tests.py`.

## V4.0 — Unified Editage Word-Scale & Human-Scholar Decision System (2026-11-10)

- **Unified Skill Architecture**: Merged `scientific-editage-style` (35 evidence-linked rules `R001–R035`, `reports/questionable_edits.md`, `scripts/extract_revisions.py`) with `scientific-writing-skill-v3.2` (citation protection, OOXML formatting protection, editorial gate, anti-AI audit) into one definitive package.
- **Word-Boundary Token Diff Engine (`scripts/micro_redline.py`)**: Replaced character-level `SequenceMatcher` (which sliced mid-word into fragments like `c[arri->onduct]ed`) with `word_level_opcodes()`, ensuring every `<w:del>` and `<w:ins>` aligns strictly to word/short-phrase boundaries just like human Editage editors in Microsoft Word.
- **Two-Tier Editage Polishing Modes (`COARSE / 粗润色` vs `FINE / 细润色`)**:
  - `COARSE` (`L1`, default): word-scale grammar, articles, prepositions, agreement, tense, en-dash/punctuation, US/UK spelling lock, first-use abbreviation lock, and obvious deadwood deletion (`<= 6` words per atomic `<w:del>`/`<w:ins>`).
  - `FINE` (`L2`, Editage Premium style): `COARSE` + lexical precision (`while -> whereas`, `certify -> identify`, `employed/utilized -> used`, `with the help of -> using`, `due to -> because of / owing to`), unpacking heavy nominalizations, comparison object alignment (`that of / those in`), local clause-junction splits (`, -> . This`), and B-class human cohesion (`This + summary noun`) (`<= 10` words per atomic `<w:del>`/`<w:ins>`, never whole-sentence or paragraph replacement).
- **Cleaned & Expanded Corpus Evidence (`evidence/`)**:
  - Extracted **7,007 pure Editage word-boundary atomic edits** (`A_atomic_word_edits_cleaned.csv`) across 10 pure Editage manuscripts and quarantined **1,592** Codex-mixed or erroneous edits (`A_quarantined_questionable_edits.csv`).
  - Extracted all **449 anchored Editage editor comments** across 11 DOCX files (`A_editage_comments_448.csv`).
  - Expanded B-class human-scholar benchmarks from 5 to **9 sources** (`B_paper_metrics.csv`, `B_imrad_paragraph_benchmarks.csv`), adding `Benchmark_Paper_01`, `Benchmark_Abstract_01`, and the two native-DOCX human benchmarks (`Benchmark_DOCX_01`, `Benchmark_DOCX_02`) for exact IMRaD paragraph and discourse-cohesion metrics.
  - Cross-validated all **51 Word Usage rules** from Han Xingguo (2007) against A/B corpus evidence (`C_word_usage_cross_validated.csv`).
- **Expanded Anti-Rule Blacklist (`P001–P016`)**: Deterministic blocking in `scripts/editorial_gate.py` for Editage's own known errors, including `P013` (`between X–Y` / `from X–Y` range syntax errors), `P008/P015` (`is scare` / `stored pool are`), `P001` (unverified `significantly`), `P004` (attribution shift), `P005` (`etc. -> that is`), and `P014` (`verifying/validating` causal inflation).
- **ZIP Hygiene**: Replaced all non-ASCII CP437-garbled filenames with clean ASCII filenames so Windows PowerShell `Expand-Archive` and cross-platform tools extract cleanly.

## V3.2 — Citation integrity protection (2026-10-13)

- Protect dynamic Zotero, EndNote, NoteExpress (`ADDIN NE.Ref`) and Word/Mendeley citation fields, **including visible field results** and bibliographies; vendor-agnostic field scanning.
- Block changes to full reference-list text, ordinary author-year citations, numeric citations, and superscript citations during language polishing.
- Permit minimal edits to ordinary prose adjacent to these protected spans.
- Add pre-edit reference gate and independent source-vs-output reference audit integrated into the existing format-protection gate.
