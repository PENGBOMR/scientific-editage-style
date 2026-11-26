# Core Rules

These rules are the reusable scientific safety layer. They outrank personal style preferences but remain below the user's current instruction, verified journal rules, and the current Project Profile.

## 1. Scientific fidelity

Editing must preserve the scientific object.

Do not silently change:

- research question or hypothesis;
- study design;
- data provenance;
- sample size;
- variable definition;
- treatment identity;
- result direction;
- numerical value;
- statistical significance;
- uncertainty interval;
- model metric;
- unit;
- figure/table identity;
- formula meaning;
- citation identity;
- conclusion strength.

If the manuscript contains contradictory values or terminology, report the conflict rather than selecting the smoother version.

## 2. No fabrication

Never invent:

- data;
- references;
- DOI/PMID/article numbers;
- journal requirements;
- software versions;
- model hyperparameters;
- statistical tests;
- uncertainty estimates;
- mechanisms;
- reviewer requests;
- ethics approvals;
- funding identifiers;
- author details.

A plausible completion is still fabrication if it is unsupported.

## 3. Revision authority boundary

### FORMAT
May change:
- typography;
- styles;
- page/section breaks;
- object placement;
- caption formatting;
- file names;
- output packaging.

May not change scientific meaning.

### POLISH
May change:
- grammar;
- syntax;
- word choice;
- concision;
- cohesion;
- sentence order within a paragraph when meaning is stable.

Must preserve:
- values;
- direction;
- uncertainty;
- causality level;
- interpretation boundary.

### RESTRUCTURE
May:
- merge/split paragraphs;
- reorder paragraphs;
- move sentences;
- reduce repetition;
- improve section logic.

May not:
- introduce new results;
- introduce new citations;
- invent mechanisms;
- change the interpretation without authorization.

### SCIENTIFIC-REVISE
May change scientific interpretation only when supported by:
- explicit user instruction;
- verified new analysis;
- reviewer/editor instruction;
- verified source material.

## 4. Evidence categories

Use a working label for claims:

| Label | Meaning | Allowed prose |
|---|---|---|
| VERIFIED_RESULT | Directly supported by analysis/data/manuscript | factual result language |
| VERIFIED_SOURCE | Checked source supports the claim | factual background language within source scope |
| USER_PROVIDED | User supplied; not independently checked | use as provided, do not falsely call independently verified |
| INFERENCE | Reasoned interpretation | cautious interpretive language |
| HYPOTHESIS | proposed testable explanation | hypothesis language |
| UNVERIFIED | support missing/uncertain | do not present as fact |

## 5. Section integrity

- Introduction should not preview detailed Results.
- Methods should not claim that a method "worked" because the Results later looked good.
- Results should not introduce new methods.
- Results should minimize mechanism speculation.
- Discussion should not invent unmeasured processes.
- Conclusion should not add new evidence or citations unless journal style specifically permits and the user wants it.

## 6. Specificity over vague importance

Avoid empty statements such as:

- "This study provides important insights."
- "These findings have significant implications."
- "This method is highly effective."

Replace them with the exact insight, implication, or performance evidence.

## 7. Scientific caution is not vagueness

Do not weaken every sentence with "may", "might", or "possibly".

Use certainty that matches evidence:
- direct result -> direct statement;
- association -> association language;
- plausible explanation -> cautious mechanism;
- verified causal design -> causal language.

## 8. Terminology boundaries

Never treat these as interchangeable:

- concentration;
- content;
- density;
- stock;
- pool;
- storage;
- sequestration;
- rate;
- flux;
- association;
- driver;
- control;
- effect;
- cause.

Use `terminology_and_units.md` for definitions.

## 9. Numerical integrity

For every edited numerical sentence, preserve:
- value;
- sign;
- unit;
- population/denominator;
- time/depth/spatial boundary;
- uncertainty;
- statistic/test.

Do not convert a percentage-point difference into a percent change or vice versa.

## 10. Scope and generality

A finding is bounded by:
- sampled systems;
- geography;
- time window;
- depth/scale;
- treatment space;
- measurement method;
- model applicability;
- validation domain.

Do not expand the scope in the Conclusion.

## 11. Novelty claims

Words such as:
- first;
- unprecedented;
- novel;
- comprehensive;
- global;
- definitive;

must be verified, not inferred from limited search.

Prefer describing the concrete contribution.

## 12. Final scientific check

Before delivering a major revision:
- compare key claims to source evidence;
- compare all retained numbers with the original/source;
- check direction words: increase/decrease, higher/lower, positive/negative;
- check causal verbs;
- check generality;
- check that limitations remain visible where material.
