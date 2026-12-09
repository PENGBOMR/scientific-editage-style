---
name: scientific-writing-v3-2
description: "Pure scientific POLISHING & DOCX redlining skill (separate from drafting). Use for Editage-style word-boundary OOXML tracked changes (COARSE/FINE), citation-manager protection (Zotero/EndNote/NoteExpress), format preservation, manuscript auditing, and submission preparation on existing .docx scientific manuscripts. Do NOT trigger for drafting new sections from scratch or plain-English human-voice writing from Chinese notes/outlines—use human-plain-scientific-writing for writing."
---

# Scientific Writing — V4.2.0 Unified Editage Word-Scale, Mechanical QA & Two-Stage Handoff System

**Default: `COARSE` (粗润色 / L1 MICRO) + `STRICT` anti-AI review.** When the user requests **细润色 / 深度润色 / Editage风格润色**, use **`FINE` (细润色 / L2 IDIOMATIC)**.
**Core Granularity Rule (`单词/短词组尺度`)**: Across 11 real Editage-edited manuscripts (7,277 `<w:del>` and 7,717 `<w:ins>` nodes), **98.0% of deletions and 99.0% of insertions are <= 5 words** (and ~78% are a single word). Therefore, both `COARSE` (`<= 6` words/op, soft sentence density `<= 0.25`) and `FINE` (`<= 10` words/op, soft sentence density `<= 0.45`) MUST apply tracked changes at the **Unicode-lossless word/short-phrase token boundary** via `scripts/micro_redline.py` (`word_level_opcodes` from `scripts/word_scale_policy.py`), **never** slicing mid-word (`c[arri->onduct]ed`) and **never** deleting and replacing whole sentences or paragraphs as a single block. **No change needed** is a valid outcome. `L3 DEEP` (structural reordering) is explicit opt-in only.

**Two-Stage Handoff Contract (`human-plain-scientific-writing` V1.3.0 -> `scientific-editage-style` V4.2.0)**:
- Stage 1 (`human-plain-scientific-writing` V1.3.0) owns **absolute** prose clarity (`ai.buzzword`, `ai.em_dash_density`, `ai.coined_compound`, `prose.choppy_cadence`, `prose.noun_stack`, `prose.long_sentence_split`, `prose.section_parity`), and emits a privacy-clean `stage1_handoff.json` via `--handoff-manifest`.
- Stage 2 (`scientific-editage-style` V4.2.0) runs those prose/AI checks **delta-only** per `scripts/_shared/style_ownership.json` (pre-existing upstream hits emit non-gating `INFO residual_upstream`), and owns **absolute** mechanical QA (`mech.spelling_dialect`, `mech.compound_hyphenation`, `editage.P001_P022`, `journal.abstract_words`, `journal.citation_integrity`, `journal.citation_placement`, `journal.crossrefs`, `journal.metadata_hygiene`, `claim.strength_ladder`).
- Standalone Stage 2 runs remain 100% backward compatible (reporting `stage1_handoff.status = "NOT_REQUESTED"`). For submission gating, pass `--stage1-handoff stage1_handoff.json --submission-gate` (or `--require-stage1`); absent, mismatched, or revision-pending handoffs block unless explicitly waived via `--waive-stage1 "<reason>"`.
- In verified contract mode, Stage 2 enforces **`<= 2%` per-section hyphen-neutral drift** (`S1 -> S2`), **`<= 8%` cumulative parity** (`S0 -> S2`), **zero** newly introduced em dashes / high-severity AI tokens / escalated cadence streaks, and caps Stage 1 restructured locked sentences to `COARSE`.
- **`MECH` proposal class**: verified mechanical spelling or compound-hyphenation edits (`<= 2` tokens, parity-neutral via `_shared.hyphen_neutral_word_count`) bypass semantic edit-density caps and neutralize `SCIENCE_SENSITIVE` ONLY on exact witnessed pairs (e.g., `modelled -> modeled`, `30 min records -> 30-min records`), while keeping raw numeric, operator, qualifier, citation, and format protections strictly intact.

Read first (compact V4.2 fast path — 3 core files): `references/citation_manager_protection_v2_2.md`, `references/v41_word_scale_index.md`, and `references/decision_framework_v3.md` (with `prompts/V41_ADDENDUM.md` for proposals JSON schema and word-scale checklist). Drill into `references/rule_book.md` by exact line range from `references/v41_word_scale_index.md`, and consult `reports/questionable_edits.md`, `references/corpus_grounded_style_spec_v2.md`, `references/anti_ai_review_v3.md`, `references/automation_checks.md`, and `references/v3_word_and_delivery.md` as needed. To search the 7,007 cleaned pure-Editage word-scale edits, 449 editor comments, and quarantined anti-rules (`P001–P022`), run `scripts/evidence_lookup.py <phrase> --atomic --comments`.

**Operational sequence**: read context → run `scripts/audit_manuscript.py` (with `--stage1-handoff` / `--si-file` / `--dialect` / `--citation-placement` as applicable) → classify mode (`COARSE` vs `FINE`) → find concrete problems → write word-scale justified `proposals.json` (following `prompts/V41_ADDENDUM.md`) → run `scripts/editorial_gate.py` or `scripts/v3_pipeline.py --mode COARSE|FINE [--stage1-handoff s1.json] [--on-unsafe query]` → inspect `ACCEPT/REJECT/QUERY`, `ai_style_delta.json`, `stage1_regression.json`, and `delivery_gate.json` → native Word word-boundary tracked + accepted clean → protected-science, citation, and format audits → render and visually inspect Word pages → optionally run standalone `scripts/docx_metadata_scrub.py` on the final accepted clean copy (or Word `File -> Info -> Inspect Document`) → deliver with structured `AUTHOR QUERY` items.

**Safety & Bidirectional Calibration (`P001–P022` + V4.2 Mechanical Guards)**: do not escalate claims (`P014`, `associated -> caused`, `suggest -> prove`) OR timidly weaken author claims (`showed -> suggested`, adding hedges in `Results`); do not add `significantly` without a verified test (`P001`); do not introduce `between X–Y`, `from X–Y`, `between X to Y`, or `from X and Y` (`P013`), future tense on completed studies (`P002`), attribution shifts (`P004`), `etc. -> that is` (`P005`), deleted uncertainty definitions (`P006`), metric-class swaps (`P009`), deleted negative boundaries (`P012`), or mutated citation brackets (`P016`). V4.2 adds hard guards **`P017`** (no sentence-boundary splits/merges in contract mode; any merge must pass `<= 28w` & `<= 16w` trailing-clause symmetry), **`P018`** (no noun-stack lengthening in contract mode), **`P019`** (blocks opposite-dialect spelling injection; queries on unresolved ties; neutralizes `SCIENCE_SENSITIVE` on verified dialect witnesses), **`P020`** (blocks hyphenating `open_always` domain terms, `-ly` adverbs, or non-attributive nouns), **`P021`** (blocks touching numeric citations or any single punctuation mark immediately adjacent to a citation; citation placement is **Author Query only**), and **`P022`** (blocks mutating `Fig.`/`Table`/`Supplementary` numbers or panel labels). Never inject AI buzzwords (`references/v41_word_scale_lexicon.json`), em dashes (`—`), stacked timid hedges, coined hyphenated compounds, concept quotes, or internal underscore codes into `after`. Do not replace established ecological en-dashes such as `C–N` or `0–100 cm`.



## 引用与参考文献零改动（V2.2 / V3.2，最高优先级）

**语言润色绝不修改文献管理器字段。** Zotero、EndNote、NoteExpress（`ADDIN NE.Ref`）、Mendeley 和 Word 的所有引文域及其显示文本必须保持完整；文内引用的作者、年份、排序、标点、括号及文末整个参考文献区均默认只读。包括尚未与文献管理器链接的普通文本引用。只允许修改它们前后的**普通正文**，不能触及引用本身。参见 `references/citation_manager_protection_v2_2.md`。

强制在改动前执行保护区域扫描，改动后在**原生修订版和纯净版**分别执行 `scripts/reference_protection.py` 与 `scripts/format_protection.py`。任何一项返回 BLOCK 即停止交付。不得转为纯文本、解除域、刷新/重建文献库、重排参考文献，亦不得为去 AI 味改写引用。文献实际更新和参考文献格式调整必须由作者使用原文献管理器另行操作。

OOXML 检查不能替代在安装了对应插件的 Word 中执行引用更新测试；不得声称已验证 Zotero/EndNote/NoteExpress 的插件刷新。

## 原稿格式与结构零改动（保护性润色，必须遵守）

用户仅授权**语言润色**，没有授权重新排版。任何 L1/L2/L3 润色都不得改动 Word 中的字体、字号、粗斜体/上下标、字符间距、颜色、段前/段后间距、行距、缩进、对齐、段落样式、标题层级、页边距、纸张/分节、页眉页脚、页码、表格设置、图像与位置、公式、批注、书签、文献管理器字段、超链接或文件包的其他部分。不得新建/删除/重排段落（仅文字改动），不得丢失标题、作者、单位或引用。只有本轮获得明确授权的普通文本片段可以修改。

**禁止**为“统一投稿格式”“纠正排版不一致”“防止换页”而调用 `Document()` 新建整份文档、整体另存重建、重置 Normal 样式，或改变行距与页边距。也不允许擅自替换用户原有字体。必须基于原始 OOXML 文件逐点修改，并生成 `w:ins/w:del` 原生修订。原稿是唯一排版母版。

完成后强制运行 `scripts/format_protection.py` 或 `audit_pair()`：对所有非文字 ZIP 部件进行逐字节比较，检查 `document.xml` 的非纯文本结构和段落属性、保留下来的字符与新增文字的字体/run 样式、标题/正文段落数量，以及修订接受/拒绝投影。**BLOCK 立即阻止交付**，不得为了通过检查而改写母版。仅 `word/settings.xml` 中的修订开关可变化。纯净版不得含本轮修订。

**边界：**修正词句自然可能改变自动换行、页码分布或末页位置；这不等于改变字号/段距。必须渲染并逐页核对，可视化异常应标记并修复，但不得以牺牲母版格式为代价“修复分页”。如用户另行明确要求重新排版，应建立独立 FORMAT 工作流和另外的输出文件，不属于本 Skill 的润色任务。

## 1. Load policy

Read this file first. Then load only the supporting references needed for the task.

| Task | Required supporting files |
|---|---|
| Any manuscript task | `references/core_rules.md`, `references/decision_framework_v3.md`, `references/corpus_grounded_style_spec_v2.md` |
| Drafting or major restructuring | `references/writing_logic.md`, `references/section_playbooks.md`, `references/claims_and_evidence.md` |
| **COARSE (粗润色 / L1, default)** | `references/citation_manager_protection_v2_2.md`, `references/v41_word_scale_index.md`, `references/decision_framework_v3.md` (load `references/rule_book.md` by line index only as needed) |
| **FINE (细润色 / L2, Editage Premium)** | `references/citation_manager_protection_v2_2.md`, `references/v41_word_scale_index.md`, `references/decision_framework_v3.md`, `prompts/V41_ADDENDUM.md`, `references/anti_ai_review_v3.md` |
| Language polishing / "remove AI tone" | `references/decision_framework_v3.md`, `references/anti_ai_review_v3.md`, `references/corpus_grounded_style_spec_v2.md`, `references/style_and_language.md`, `references/cjk_author_pitfalls.md`, `profiles/default_personal_style.md` |
| Quantitative ecology / biogeochemistry terminology | `references/terminology_and_units.md` |
| Citation, DOI, bibliography, literature audit | `references/citation_manager_protection_v2_2.md`, `references/references_and_citations.md`, `references/automation_checks.md` |
| Word, equations, figures, tables, submission package | `references/v3_word_and_delivery.md`, `references/word_submission_workflow.md`, `references/submission_assets.md` |
| Sentence-function or phrase help | `references/legacy_phrase_functions.md` |
| Title/Abstract optimization | `references/title_abstract_editorial.md`, `references/statistical_reporting.md` |
| Statistical reporting | `references/statistical_reporting.md` |
| Reviewer/editor response | `references/review_response_playbook.md` |
| New manuscript/project | `references/project_profile_template.md` plus `profiles/projects/<manuscript-slug>.md` |
| Final audit | `references/core_rules.md`, `references/claims_and_evidence.md`, `references/automation_checks.md`, `references/word_submission_workflow.md` |

Do not load a project example as if it were a universal rule.

## 2. Priority order

When instructions conflict, use this order:

1. The user's explicit instruction for the current task.
2. The target journal's verified official Guide for Authors, template, or editor/reviewer instruction.
3. The current manuscript's Project Profile.
4. This Skill's hard scientific rules.
5. The user's default personal style profile.
6. General scientific-writing conventions.

Never invent journal requirements.

If a journal requirement has not been verified, label it as a working default or unresolved item.

## 3. Classify the task before editing

Classify the requested work into one or more modes:

- **FORMAT**: layout, Word styles, page breaks, captions, equations, tables, figure placement, file packaging.
- **COARSE / L1+STRICT (粗润色, default)**: correct only necessary word-scale mechanical/grammar issues (articles, prepositions, agreement, tense, en-dash/punctuation, US/UK spelling, abbreviation lock, obvious deadwood preambles; atomic span <= 6 words), leave sound phrases untouched, and provide native Word word-boundary tracked changes when DOCX is supplied.
- **FINE / L2 IDIOMATIC (细润色, Editage Premium style)**: all `COARSE` fixes plus word/short-phrase lexical precision (`certify -> identify`, `employed/utilized -> used`, `while -> whereas`, `due to -> because of / owing to`), unpacking heavy nominalizations, comparison alignment (`that of / those in`), local clause-junction splits (`, -> . This`), and B-class human-scholar cohesion (`This + summary noun`). Still strictly word/short-phrase scale (atomic `<w:del>`/`<w:ins>` <= 10 words, never whole-sentence or paragraph replacement).
- **L3 DEEP / RESTRUCTURE** (only by explicit request): reorder sentences/paragraphs/sections, remove repetition, strengthen logic.
- **SCIENTIFIC-REVISE**: change hypotheses, analyses, interpretation, model choices, causal claims, numerical conclusions, or scientific framing.
- **REFERENCE-AUDIT**: check citations, references, DOI metadata, citation-to-reference matching.
- **SUBMISSION**: journal compliance, file package, title page/blinded file separation, declarations, final gate.
- **REVIEW-RESPONSE**: map reviewer comments to manuscript changes and evidence.

Default permissions:

- FORMAT may not alter scientific meaning.
- MICRO_POLISH may not alter values, direction, uncertainty, causality, or conclusion strength; every edit should be minimally scoped and motivated.
- POLISH may not alter values, direction, uncertainty, causality, or conclusion strength.
- RESTRUCTURE may not introduce new evidence, citations, mechanisms, or results.
- SCIENTIFIC-REVISE requires explicit authorization, reviewer instruction, verified sources, or verified analysis outputs.
- REFERENCE-AUDIT must not invent or silently "repair" uncertain metadata.
- SUBMISSION must distinguish verified journal rules from defaults.

If the user's request is ambiguous, take the least scientifically invasive interpretation and report any blocked scientific decision.

## 4. Build the evidence boundary

Before substantive drafting or rewriting, identify what can safely be stated.

For source-backed work, maintain a working evidence ledger with these labels:

- `VERIFIED_RESULT`: directly supported by supplied data/output/manuscript.
- `VERIFIED_SOURCE`: supported by a checked external or supplied source.
- `USER_PROVIDED`: supplied by the user but not independently checked.
- `INFERENCE`: reasoned interpretation consistent with evidence but not directly measured.
- `HYPOTHESIS`: proposed explanation to be tested.
- `UNVERIFIED`: missing or uncertain support.

Rules:

- Numerical claims require a traceable source.
- Statistical significance requires an actual test and threshold/output.
- Mechanistic claims require direct mechanistic evidence or cautious language.
- Causal verbs require experimental/causal support.
- "First", "novel", "unprecedented", "global", "universal", and policy-effect claims require explicit verification.
- Never convert `INFERENCE` or `UNVERIFIED` into factual prose by stylistic polishing.

The evidence ledger may remain internal unless the user requests it, but its boundaries must govern the text.

## 5. Protect the scientific object

Do not silently alter:

- hypotheses or research questions;
- measured variables or operational definitions;
- sample sizes;
- treatment names;
- species/site/region names;
- units;
- numerical results;
- p values, confidence/credible intervals, uncertainty ranges;
- model metrics;
- effect direction;
- figure/table numbering;
- data-source identity;
- formula meaning;
- citation identity;
- conclusion strength.

If two parts of the manuscript conflict, identify the conflict. Do not choose a value merely because one version reads better.

## 6. Write by function, not by phrase

Every unit of discourse should have a primary job.

### Sentence functions
Common functions include:

- establish context;
- state known evidence;
- define a term or boundary;
- identify a gap;
- state a question or hypothesis;
- describe a method;
- report a result;
- compare evidence;
- propose a mechanism;
- state uncertainty;
- delimit generality;
- state implication;
- bridge to the next unit.

Avoid sentences that perform several unrelated jobs.

### Paragraph functions
A paragraph should normally have one central scientific move.

A strong paragraph often follows:

`topic/context → evidence → interpretation/contrast → boundary or forward bridge`

This is a functional pattern, not a mandatory four-sentence template.

### Information flow
Prefer:

`old / already established information → new information → emphasis`

Put the core action in a verb when possible. Keep the grammatical subject close to its verb. Place the most important new information near a natural stress position, often the end of a sentence or paragraph.

See `references/writing_logic.md`.

## 7. Use section-specific logic

Use `references/section_playbooks.md` rather than applying one generic paragraph template to every section.

The default scientific separation is:

- **Introduction**: why this question matters and what remains unresolved.
- **Methods**: what was done, where, when, how, and how uncertainty/statistics were handled.
- **Results**: what was observed/estimated/tested.
- **Discussion**: what the results mean, how they compare, what may explain them, where they apply, and what remains uncertain.
- **Conclusion**: the central evidence-backed take-home message without new data.

Do not let Methods become a software diary, Results become Discussion, Discussion become a literature list, or Conclusion become a second Abstract.

## 8. Control claim strength

Load `references/claims_and_evidence.md`.

At minimum, distinguish:

- **description**: observed, measured, estimated, predicted;
- **association**: associated with, related to, covaried with;
- **support/consistency**: supports, is consistent with, agrees with;
- **possible mechanism**: may reflect, could arise from, is compatible with;
- **causation/effect**: caused, drove, increased, reduced, mediated;
- **generality**: applies across systems, regions, climates, taxa;
- **decision/policy effect**: improves management, reduces emissions, changes policy outcomes.

Never move upward on this ladder because stronger wording sounds more publishable.

## 9. Distinguish hard constraints from diagnostics

### Hard constraints
Treat these as hard when specified:

- exact numerical values;
- journal limits and mandatory sections;
- user-mandated terminology;
- units and formula definitions;
- citation identities;
- blinded-review requirements;
- explicit user style bans;
- declared Project Profile fields.

### Diagnostics
Use these to detect awkwardness, not as universal laws:

- Introduction usually works in roughly 4–6 substantial paragraphs;
- very short paragraphs may indicate fragmentation;
- extremely long sentences may hide multiple claims;
- clusters of passive nominalizations may weaken action;
- repeated transition adverbs may sound mechanical;
- repeated identical paragraph shapes may sound generated.

Do not lengthen, shorten, or split text solely to satisfy an arbitrary count if the scientific logic becomes worse.

## 10. Apply the personal style profile carefully

By default, also read `profiles/default_personal_style.md`.

Key preferences include:

- compact but full paragraphs;
- low tolerance for generic AI transitions and empty importance claims;
- no em dash by default;
- direct topic sentences;
- strong verbs over padded nominalizations;
- no invented elegance at the cost of precision;
- Results kept interpretively restrained;
- mechanisms in Discussion expressed with evidence-matched caution.

These preferences are defaults, not journal rules.

## 11. Deterministic checks before interpretive review

When a manuscript file is available, use deterministic scripts for checks that do not require scientific judgment. See `references/automation_checks.md`.

Default substantial-manuscript gate (V4.2.0):

```bash
python scripts/audit_manuscript.py manuscript.docx --profile profiles/projects/<manuscript-slug>.md [--stage1-handoff stage1_handoff.json --submission-gate] [--dialect auto|us|uk_oxford|uk_ise] [--citation-placement auto|before|after] [--si-file si.docx] [--blinded]
```

Individual checks remain available:

```bash
python scripts/check_placeholders.py manuscript.docx
python scripts/check_citations.py manuscript.docx --citation-placement auto
python scripts/check_citation_style.py manuscript.docx --citation-placement auto
python scripts/check_spelling.py manuscript.docx --dialect auto
python scripts/check_hyphenation.py manuscript.docx
python scripts/check_crossrefs.py manuscript.docx --si-file si.docx
python scripts/check_docx_metadata.py manuscript.docx [--blinded]
python scripts/check_numbers.py manuscript.docx
python scripts/count_words.py manuscript.docx
```

Standalone opt-in final metadata cleanup (NEVER run inside `v3_pipeline.py`; preserves `docProps/custom.xml` / `ZOTERO_PREF_*` by default; alternative: Word `File -> Info -> Inspect Document`):

```bash
python scripts/docx_metadata_scrub.py accepted_clean.docx --out submission_clean.docx --log metadata_scrub_log.json [--blinded] [--remove-suspect-stats]
```

Rules:
- run placeholder and citation checks before declaring `READY`;
- run number-consistency checks whenever key values appear in more than one section;
- compare word counts against verified Project Profile limits when limits exist;
- treat `check_numbers.py` findings as candidate conflicts requiring scientific review, not automatic corrections;
- do not replace script output with a model claim that "everything looks consistent";
- if a script cannot parse the manuscript format/citation style, record that coverage gap explicitly.

## 12. References and source integrity

Load `references/references_and_citations.md` for any citation task.

Non-negotiable rules:

- do not invent references;
- do not invent DOI/PMID/article numbers;
- do not cite a paper not actually checked when verification is required;
- do not change authors, year, title, journal, volume, pages, or DOI without evidence;
- match in-text citations to reference-list entries;
- preserve citation scope: a citation must actually support the clause it follows;
- prefer synthesis over author-by-author literature listing.

If metadata is uncertain, mark it for verification.

## 13. Word, figure, table, and equation safety

For document production, load `references/word_submission_workflow.md`.

Do not:

- overwrite the original file;
- rebuild a complex Word manuscript unnecessarily;
- rasterize editable equations;
- stretch figures;
- silently relabel scientific axes;
- change table values;
- simulate page breaks with repeated blank paragraphs;
- claim "submission-ready" without the required checks.

For substantial revisions, prefer versioned output folders:

```text
v01/
  clean.docx
  track.docx
  proof.pdf
  gate.txt
  log.txt
```

Small text-only edits do not require a full version package unless the user requests it.

## 14. Project Profile is mandatory for manuscript-specific hard rules

For a new manuscript, create or load a Project Profile when the task depends on:

- target journal;
- article type;
- reference style;
- word/figure/table limits;
- section order;
- special terminology;
- equations;
- variables and units;
- title-page/blinding rules;
- data/code availability requirements;
- project-specific forbidden claims;
- file-output requirements.

Use `references/project_profile_template.md`. Store active profiles at `profiles/projects/<manuscript-slug>.md` unless a private project repository uses another explicit path.

Never hard-code one manuscript's subject, equation, title, or figure order into the global skill.

## 15. Drafting workflow (out of scope for pure polishing — defer to `human-plain-scientific-writing`)

> Note: This skill focuses on surgical word/short-phrase polishing and DOCX redlining on existing drafts. Use `human-plain-scientific-writing` when drafting new sections from scratch; the legacy checklist below is retained only for backward compatibility when an explicit `L3` rewrite is requested.

For new text:

1. Identify the requested section and audience.
2. Load the Project Profile if available.
3. Extract the evidence ledger.
4. Identify the section's scientific job.
5. Draft a paragraph-level argument map before prose when the section is complex.
6. Draft using old-to-new information flow.
7. Match claim verbs to evidence strength.
8. Insert citations only where support is known.
9. Run a language pass without changing science.
10. Run a section-specific QA pass.
11. Report unresolved evidence gaps.

Do not use the phrase bank to generate the argument. Build the argument first; use phrases only to express an already-defined function.

## 16. Revision workflow

For existing text:

1. Preserve the original.
2. Identify the requested revision mode.
3. Detect scientific invariants: values, directions, terms, citations, uncertainty.
4. Diagnose problems at four levels:
   - scientific safety;
   - argument/section logic;
   - paragraph/sentence flow;
   - grammar/style.
5. Fix the highest-level problem first.
6. Re-check every edited sentence against the original scientific meaning.
7. Audit citations and numerical consistency when relevant.
8. Run final style and anti-fragmentation checks.
9. Provide a concise change log for substantial edits.

Do not perform line polishing first when the paragraph's logic is wrong.

## 17. Final gate

A final manuscript or major section audit should classify status as:

- `READY`
- `MINOR FIX`
- `NOT READY`

`READY` requires that no known blocking scientific, reference, formatting, or submission issue remains within the requested scope.

At minimum check:

- unresolved placeholders (run `check_placeholders.py` when a file is available);
- inconsistent numbers/units/terms (run `check_numbers.py` for candidate conflicts);
- overclaiming;
- Results/Discussion leakage;
- undefined abbreviations;
- figure/table order and references;
- reference/citation matching (run `check_citations.py` for supported author-year manuscripts);
- equations and symbols;
- journal limits and section counts (run `count_words.py` when limits are known);
- missing declarations or required files;
- visible formatting issues when a document artifact is in scope.

Never use `READY` merely because the prose sounds fluent.

## 18. REVIEW-RESPONSE workflow

For reviewer/editor responses, load `references/review_response_playbook.md`. Build a comment ledger before drafting replies. Every response must map comment → action/evidence → manuscript location. Do not promise a revision that is absent from the manuscript. Re-run deterministic checks after any reanalysis or number-changing revision.

## 19. SUBMISSION assets

For submission work, load `references/submission_assets.md` and, when title/abstract are being finalized, `references/title_abstract_editorial.md`. Cover letters, highlights, graphical abstracts, title pages, and blinded files are evidence-bearing submission artifacts; do not invent declarations, novelty, journal fit, funding, or author metadata.

## 20. Output discipline

For editing requests, separate:

- the revised artifact/text;
- material scientific issues;
- unresolved verification items.

Do not bury scientific warnings inside style commentary.

When the user asks only for language polishing, do not turn the response into an unsolicited peer review. Flag only issues that make the requested edit scientifically unsafe.

When the user asks for a deep audit, prioritize scientific correctness and logic over politeness or cosmetic edits.

## 21. Phrase resource

`references/legacy_phrase_functions.md` contains modern, function-tagged sentence patterns inspired by older scientific-writing phrase collections.

Use it as a vocabulary resource only.

Never:
- copy a phrase because it sounds "academic";
- preserve obsolete grammar;
- stack several canned phrases;
- use a phrase to hide a missing logical link.

The scientific move must exist before the wording.


## 22. Regression discipline for Skill maintenance

Before releasing a modified Skill:

```bash
python scripts/validate_skill.py
python scripts/run_tests.py
```

Do not merge a rule change that breaks deterministic regression tests without either fixing the regression or explicitly updating the expected behavior and documenting the reason in `CHANGELOG.md`. See `CONTRIBUTING.md`.


## v2 default deliverables and verification

For DOCX manuscript editing, provide native Word revisions as the primary product. Use `scripts/micro_redline.py` for safely-scoped candidate edits. Its `edits.json` schema supports `before`, `after`, optional `paragraph_index` and `reason`; it refuses ambiguous matches, unsupported XML spans, and substantial rewrites by default. If a requested edit cannot be safely tracked in OOXML, do not apply it in an untracked rewrite. Document the blocking reason for manual resolution.

For the user's first trial manuscript, read `references/canary_protocol_v2.md` and score the output without a forced editing quota. Also supply a clean accepted revision (if mechanically verifiable), an edit log, and any unresolved scientific questions. The original document is never overwritten. Test and visually render the final DOCX according to the local DOCX editing workflow.
