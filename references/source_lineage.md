# Source Lineage and Design Notes

## User-provided source set used for v1

1. `paper_rules.md`
   - long-term manuscript safety rules;
   - Core Rules vs Project Profile architecture;
   - authority boundaries;
   - terminology guardrails;
   - Word/figure/table/reference safety;
   - revision workflow and final gate.

2. `个人学术写作规则-完整版.md`
   - paragraph-depth preferences;
   - Introduction/Discussion expectations;
   - anti-fragmentation;
   - anti-AI style preferences;
   - numbered scientific-question preference;
   - quantitative heuristics.

3. `去AI味写作规则.md`
   - direct openings;
   - reduced generic transitions;
   - rhythm awareness;
   - active-verb preference;
   - no-em-dash preference.

4. `Codex_Paper_Editing_Rules_APA7_v1.md`
   - Word-safe editing;
   - equations;
   - units and symbols;
   - figures/tables;
   - reference and submission QA.

5. `manuscript_style_rules.md`
   - manuscript-specific stock-based narrative;
   - formatting and section preferences;
   - example of project-specific rules that should not live in global Core.

6. `merge.txt`
   - prior reconciliation decisions;
   - explicit separation of Core vs project-specific rules;
   - version-folder output scheme.

7. `Commonly used English phrases in Scientific Writing` (2007 compilation associated with Han Xingguo)
   - Abstract/Introduction/Methods/Results/Discussion functional guidance;
   - concision and precision;
   - word-usage cautions;
   - a large phrase collection;
   - a summary of reader-expectation principles: function, action, topic, stress, flow, and logical gaps.

## v1 synthesis decisions

### Kept as hard Core
- no fabrication;
- scientific meaning protection;
- reference integrity;
- evidence-matched claim strength;
- method/result/discussion boundaries;
- terminology distinctions;
- file safety.

### Kept as user defaults
- no em dash;
- dislike of AI-like transitions;
- compact but substantial paragraphs;
- direct topic sentences;
- anti-fragmentation.

### Softened into diagnostics
- fixed 4–5 Introduction paragraphs;
- minimum paragraph word counts;
- clause <= 15 words;
- passive voice <= 20%;
- exact Discussion subsection count;
- forced short sentence after every three long sentences.

These may be reinstated as hard constraints in a Project Profile.

### Moved out of global Core
- wetland carbon-nitrogen-specific variables/formulas;
- stock-only narrative for every manuscript;
- exact font sizes and margins;
- APA 7 as universal default;
- fixed page order;
- fixed section word counts.

## Copyright / repository hygiene

The skill is a derivative rule system and does not include the source PDF or reproduce its full phrase collection.

If publishing the repository:
- do not commit copyrighted PDFs unless redistribution rights are clear;
- do not commit unpublished manuscripts or confidential reviewer files;
- keep source attribution notes;
- use your own examples where possible.

## v1.1 engineering additions

v1.1 was prompted by a repository-level review that identified three high-value gaps:
- rules that could be checked deterministically were not yet executable;
- prose acceptance tests were not regression-testable;
- English polishing lacked a dedicated CJK-author diagnostic layer.

The release therefore adds deterministic audit scripts, structured tests, reviewer/submission/statistics modules, a canonical Project Profile path, and engineering contribution rules.

The historical 2007 source is used only as a source of writing principles and modernized function categories. In particular, v1.1 expands Methods and Acknowledgements functions while preserving the rule that historical phrasing does not override modern grammar, current journal policy, or evidence boundaries.
