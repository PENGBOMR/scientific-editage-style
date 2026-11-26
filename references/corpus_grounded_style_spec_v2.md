# V4.0 Corpus-Grounded Style Specification: A/B/C Three-Pillar Synthesis

**Version: V4.0 Production (Step 1 + Step 2 Cross-Synthesized & Cleaned)**
Derived from the complete corpus in `anonymized offline benchmark statistics + synthetic public exemplar tables`:
- **Pillar A (Editage Tracked Corpus)**: 11 tracked DOCX manuscripts (10 pure Editage manuscripts yielding **7,007 cleaned word-scale atomic edits** in `evidence/A_atomic_word_edits_cleaned.csv`, 1 isolated Editage+Codex manuscript, **1,592 quarantined edits** in `evidence/A_quarantined_questionable_edits.csv`, and **448 anchored editor comments** in `evidence/A_editage_comments_448.csv`).
- **Pillar B (Human-Scholar Benchmark Corpus)**: **9 verified human-written manuscripts** (2 native DOCX manuscripts `Benchmark_DOCX_01` and `Benchmark_DOCX_02` providing exact IMRaD paragraph/sentence distributions in `evidence/B_imrad_paragraph_benchmarks.csv` + 6 full published top-journal PDFs `Benchmark_Paper_01`, `Benchmark_Paper_02`, `Benchmark_Paper_03`, `Benchmark_Paper_04`, `Benchmark_Paper_05`, `Benchmark_Paper_06` + `Benchmark_Abstract_01` abstract in `evidence/B_paper_metrics.csv`).
- **Pillar C (Han Xingguo 2007 Compilation)**: **51/51 Word Usage rules** cross-validated against Pillar A & Pillar B (`evidence/C_word_usage_cross_validated.csv`) and **553 IMRaD functional phrase candidates** (`evidence/C_IMRaD_phrase_index.csv`).

---

## 1. Pillar A: Word-Scale Editage Operations (`COARSE` vs `FINE`)

Across the 10 pure Editage manuscripts, **98.0% of `<w:del>` and 99.0% of `<w:ins>` nodes are <= 5 words** (and ~78% are 1 word). V4 separates these 7,007 verified atomic operations into two operational tiers:

### 1.1 `COARSE` Tier (粗润色 / L1 — 3,052 verified atomic edits)
| Operation Category | Count | Representative Word-Scale Edits (`before` → `after`) | Contextual Boundary & Safeguard |
|---|---:|---|---|
| `PUNCTUATION_DASH_SPACE` | 1,156 | `2000-2023` → `2000–2023`; `C-N` → `C–N`; `41%~62%` → `41–62%`; `=-` → `= −`; `-30cm` → `–30 cm`; series comma `, and` | Never convert minus signs in negative numbers to hyphens; **never** produce `between X–Y` or `from X–Y` (`P013`). |
| `ARTICLE` | 785 | `Ø → the` (356x); `the → Ø` (175x); `Ø → a` (40x); `the → a` (23x); `N is the crucial component → N is a crucial component` | Determine by first-mention countability and definite reference (`R006`), never by global frequency. |
| `PREPOSITION` | 458 | `variations of → variations in` (56x); `compared to → compared with`; `different with/than → different from`; `respond with → respond to`; `in → on` (plateau/scale) | Do not replace `of` with `in` mechanically when `of` marks possession or fixed metrics (`R007`). |
| `AGREEMENT_NUMBER` | 379 | `flux and sink ... was → were`; `progress have → has`; `data is → data are`; `concentration → concentrations`; `analysis → analyses` | Match the syntactic head noun (`R004`, `R005`), never the nearest noun in a prepositional phrase. |
| `TENSE_VOICE` | 148 | `is → was` (61x); `are → were` (17x); `investigates → investigated`; `exhibits → exhibited`; `require → would require` (for unperformed work) | Completed empirical actions/results use past tense; established laws and visual pointers (`Figure 2 shows`) keep present tense. |
| `SPELLING_ABBREV_CASE` | 93 | `mineralisation → mineralization`; `harmonising → harmonizing`; `modelling → modeling`; `Fig. ↔ Figure` consistency; expand single-use abbreviations | Lock US or UK spelling per manuscript (`R003`); treat Abstract and main text as separate abbreviation scopes (`R026`, `R027`). |
| `DEADWOOD_DELETE` | 33 | `The results showed that [clause] → [clause]`; `It is not difficult to find that → Ø`; `in order to → to`; `during the period of 1982–2020 → from 1982 to 2020` | Preserve epistemic verbs when they report an actual estimation procedure (`It was estimated using...`, `R013`). |

### 1.2 `FINE` Tier (细润色 / L2 — 3,955 verified atomic edits)
| Operation Category | Count | Representative Word-Scale Edits (`before` → `after`) | Contextual Boundary & Safeguard |
|---|---:|---|---|
| `LEXICAL_PRECISION` | 3,477 | `while → whereas` (27x); `certify → identify`; `strong N density → high N density`; `employed/utilized → used`; `with the help of / combining with → using`; `on the contrary → in contrast`; `due to → because of / owing to`; `carried out → conducted`; `not clear → unclear`; `negatively response → negative response` | Verify scientific meaning before every verb/adjective swap (`R009–R012`); never escalate correlation to causation (`P014`). |
| `LOCAL_SYNTAX_REFINEMENT` | 321 | `This loss, coupled with X, → Coupled with X, this loss`; `aboveground biomass and underground biomass → aboveground and underground biomass` | Expose subject–verb core (`R015`) and prune repeated head nouns/articles in series (`R019`, Comment #119/#568). |
| `CLAUSE_JUNCTION_SPLIT` | 136 | `, but → ; however,` (9x); `, so → ; therefore,` (6x); `, preventing X and enabling Y → . This prevents X and enables Y` (7x); `, besides, → . In addition,` | Repair comma splices and overloaded participle tails by editing **only the 2–4 junction words**, leaving the rest of both clauses untouched (`R016`, `R017`). |
| `COMPARISON_ALIGNMENT` | 13 | `compared to wetland, forest soils → compared with those in wetlands, forest soils`; `different from other studies → different from those of other studies` | Align compared quantities explicitly with `that of` / `those of` / `those in` (`R008`, Comment #1190). |
| `NOMINALIZATION_TO_VERB` | 8 | `an urgent need for an accurate assessment of → an urgent need to accurately assess`; `focused on the assessment of → focused on assessing` | Unpack heavy noun stacks when they obscure the scientific action (Comment #274). |

### 1.3 Insights from the 448 Anchored Editage Comments (`evidence/A_editage_comments_448.csv`)
- **Explicit Grammar & Convention Rules (69 comments)**: En-dash for closed ranges and equal-weight pairs (`C–N`, `Beer–Lambert`); Oxford comma in >=3-item lists; no hyphen after `-ly` adverbs; balanced comparisons (`that/those of`); removing dummy subjects (`There are / It is`); eliminating repeated nouns/articles in series; using `using` rather than `by` for non-sentient tools/models.
- **Fine Prose Flow & Clarity Rationales (108 comments)**: Clarifying ambiguous pronouns (`This` / `it` where two antecedents exist, e.g., Comment #243, #441); establishing parallel grammatical structure across list items (Comment #151); merging two adjacent short sentences that repeat the exact same subject (Comment #535).
- **IMRaD Section Diagnoses (24 comments)**: Results must state empirical findings rather than narrating figure captions (`Figure 4 summarizes...` deleted, Comment #1178, #1259, `R035`); Abstracts must contain context/gap, objective, methods, quantitative results, and implication within word limits (`R034`).
- **Mandatory Author Queries (112 comments across scientific/format/citation categories)**: Missing software/R package versions (`MuMIn`, `piecewiseSEM`, Comment #784, #846); instrument model/manufacturer/country (Comment #18); undefined abbreviations or drifting symbol definitions (`ΔC_pot`, `Zone A/B/C`, `RMSE/MAE`, Comment #8, #527, #570); uncited supplementary figures (`Figs. S1 and S2`, Comment #726); unmated in-text citations (Comment #511) — **never guessed or fabricated by the editor**.

---

## 2. Pillar B: Human-Scholar Style Fingerprint (9 Verified Sources)

### 2.1 Sentence Length, First-Person Voice & Punctuation (`evidence/B_paper_metrics.csv`)
| Source ID | Format | Body Words | Sentences | Mean / Median Words (IQR) | Exact Mean Para Words | `we/our/us` per 1k Words | Em Dash (`—`) | En Dash (`–`) |
|---|---|---:|---:|---|---|---:|---:|---:|
| `Benchmark_DOCX_01` | Native DOCX | 5,175 | 192 | 28.3 / 27 (18–38) | **132.0** | 2.0 | 1 | 94 |
| `Benchmark_DOCX_02` | Native DOCX | 5,305 | 197 | 28.7 / 27 (19–35) | **137.8** | 3.1 | 1 | 82 |
| `Benchmark_Paper_01` | Published PDF | 6,358 | 244 | 26.6 / 25 (17–34) | — | 11.3 | 0 | 148 |
| `Benchmark_Paper_02` | Published PDF | 6,649 | 225 | 28.8 / 25 (19–37) | — | 8.0 | 0 | 162 |
| `Benchmark_Paper_03` | Published PDF | 8,346 | 262 | 32.6 / 31 (22–43) | — | 8.1 | 0 | 195 |
| `Benchmark_Paper_04` | Published PDF | 6,453 | 224 | 29.3 / 26 (19–35) | — | 8.8 | 2 | 119 |
| `Benchmark_Paper_05` | Published PDF | 7,550 | 265 | 28.8 / 27 (18–35) | — | 8.3 | 3 | 210 |
| `Benchmark_Paper_06` | Published PDF | 6,287 | 187 | 30.3 / 27 (18–37) | — | 7.2 | 0 | 134 |
| `Benchmark_Abstract_01` | Abstract PDF | 337 | 9 | 21.1 / 23 (14–25) | — | 5.9 | 0 | 6 |

### 2.2 Exact IMRaD Paragraph Depth Benchmarks (`evidence/B_imrad_paragraph_benchmarks.csv`)
From the two native-DOCX B-class manuscripts (free of PDF column-break distortion):
- **Abstract**: 1 paragraph, ~280 words, ~9 sentences.
- **Introduction**: **5 paragraphs**, mean **180–196 words/paragraph** (range 78–408), mean **5.2–5.4 sentences/paragraph**.
- **Methods**: 12–24 paragraphs (grouped by data compilation, lab/field protocol, modeling, uncertainty), mean **99–128 words/paragraph**, mean **4.0–4.7 sentences/paragraph**.
- **Results**: 8–15 paragraphs (compact, each anchored to a specific finding/figure), mean **76–106 words/paragraph**, mean **2.7–4.6 sentences/paragraph**.
- **Discussion**: **7–8 paragraphs** (the deepest analytical units in the paper), mean **210–216 words/paragraph** (range 103–471), mean **6.7–7.0 sentences/paragraph**.
- **Conclusion**: 1–3 paragraphs, mean **70–164 words/paragraph**, mean **4.0–5.0 sentences/paragraph**.

### 2.3 How Human Ecologists Actually Connect Sentences (Discourse & Cohesion)
Across all 9 B-class sources (1,805 measured body sentences):
1. **Direct Domain-Subject Openings (63.6%–86.4%)**: Sentences overwhelmingly open with concrete ecological entities, fluxes, or processes (`Soil N2O emissions...`, `Forest age and canopy closure...`, `The suppression of CH4 uptake by N addition...`), NOT meta-commentary.
2. **Prepositional / Subordinate Scope Openings (8.1%–18.8%)**: Sentences establish spatial, temporal, depth, or conditional scope upfront (`Across forest biomes, ...`, `In the 0–20 cm topsoil, ...`, `Under high N deposition, ...`, `Compared with temperate forests, ...`, `Although total stock increased, ...`).
3. **Demonstrative + Summary-Noun Cohesion (2.2%–7.5%)**: Instead of stacking mechanical sentence-initial adverbs (`Furthermore,`, `Moreover,`, `Importantly,`), human authors chain sentences by turning the previous sentence's finding into a `This/These/Such + [domain noun]` subject (`This suppression...`, `Such contrasting responses...`, `These depth-resolved estimates...`, `This discrepancy...`).
4. **Restrained Conjunctive Adverbs (2.4%–16.2%)**: When sentence-initial connectors are used, `However` (contrast) and `Therefore` / `Thus` (consequence) dominate, whereas generic AI signposts (`Crucially`, `Intriguingly`, `Importantly`, `Delving into`, `It is worth noting that`) are virtually absent.
5. **Near-Zero Em Dashes (`0.12 per 1,000 words`)**: 5 of the 9 human-written papers contain **zero** em dashes (`—`), while en dashes (`–`) are used heavily for numerical ranges and process/element pairs (`C–N`, `N–P`).

---

## 3. Pillar C: Han Xingguo (2007) 51 Word Usage & 553 IMRaD Phrases Cross-Validation

- All **51 Word Usage rules** are preserved in `evidence/C_word_usage_cross_validated.csv` with exact A-class hit counts and V4 enforcement tiers:
  - **Enforced in `COARSE` (`AUTO_GATE_CHECK` / `AUDIT_AND_COARSE_PROPOSE`)**: `#3 All of/both of → all/both`, `#9 At the present time → at present/now`, `#12 By means of → by`, `#14 Commas and punctuation`, `#15 Compare with (differences/similarities) vs compare to (liken)`, `#17 Correlated with (not correlated to)`, `#18 Different from (not different than/with)`, `#20 During the course/period of → during/from`, `#27 Hyphening of unit modifiers`, `#28 In order to → to`, `#30 It should be mentioned/noted that → delete preamble`, `#31 It was found/determined that → direct statement`, `#32 Less (mass) vs fewer (count)`, `#36 Percent (with number) vs percentage`, `#43 Reason why → reason`, `#45 Small in size / rectangular in shape → small / rectangular`, `#47 Unnecessary to be`.
  - **Enforced in `FINE` (`AUDIT_AND_FINE_PROPOSE` / `CONTEXT_DIAGNOSTIC`)**: `#2 Affect vs effect`, `#8 As vs because/since`, `#13 Case (avoid wordy in the case of)`, `#16 Comprise (whole comprises parts)`, `#19 Due to (prefer because of / owing to for adverbial causal clauses)`, `#22 Etc. (avoid or require >=2 items; never replace with exhaustive that is)`, `#23 Experience (avoid attributing sensory experience to inanimate soils/lakes)`, `#24 Following (use after when temporal sequence is meant)`, `#25 High/low vs greater/larger`, `#40 Prior to → before`, `#44 Since (temporal) vs because (causal)`, `#46 That (restrictive) vs which (non-restrictive)`, `#49 Where vs in which`, `#50 Deleting empty which is / that were`, `#51 While (temporal) vs whereas/although (contrast)`.
- All **553 IMRaD phrase candidates** (`evidence/C_IMRaD_phrase_index.csv`) and modernized function patterns (`references/legacy_phrase_functions.md`) serve strictly as a functional vocabulary reference when drafting or repairing a broken sentence function, never as boilerplate templates pasted into well-formed prose.
