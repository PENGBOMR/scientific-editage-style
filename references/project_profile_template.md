# Project Profile Template

Create one Project Profile per manuscript when project-specific constraints matter.

Canonical repository location:

```text
profiles/projects/<manuscript-slug>.md
```

Do not place manuscript-specific rules into the global Skill. Do not reuse one active Project Profile for multiple manuscripts.

```markdown
# Project Profile

## Identity
Project name:
Profile path:
Short code:
Article type:
Target journal:
Journal guide URL/source:
Journal guide verified on:
Language:
Current manuscript version:

## Scientific scope
Central research question:
Primary hypothesis/hypotheses:
Study system:
Spatial scope:
Temporal scope:
Depth/scale scope:
Study design:
Primary response variables:
Primary predictors/treatments:
Core analyses:
Validation design:
Uncertainty framework:

## Evidence boundary
Results that must not change:
Claims that require cautious wording:
Causal claims allowed:
Causal claims forbidden:
Novelty claims verified:
Main limitations:
Applicability/domain boundary:

## Terminology
Preferred terms:
Forbidden/ambiguous terms:
Abbreviations:
Units:
Special symbols:
Special equations:

## Manuscript structure
Required sections:
Section order:
Abstract limit:
Main-text limit:
Introduction target:
Methods target:
Results target:
Discussion target:
Conclusion target:
Figure limit:
Table limit:
Supplement limit:

## Machine-readable limits

Keep this JSON block synchronized with verified journal limits when deterministic word-count enforcement is desired. Omit unknown limits rather than guessing.

```json
{
  "sections": {
    "ABSTRACT": {"metric": "words", "max": null},
    "INTRODUCTION": {"metric": "words", "min": null, "max": null},
    "MAIN_TEXT": {"metric": "words", "max": null}
  }
}
```

## Writing style
Tone:
Paragraph preference:
First-person preference:
Em dash:
Preferred transitions:
Forbidden phrases:
Journal-specific wording:

## References
Reference style:
Citation system: author-year / numeric / other
Citation style:
DOI format:
Dataset/software citation rules:
Unverified references:

## Figures and tables
Figure style:
Caption style:
Table style:
Color requirements:
Statistical annotation:
File formats/resolution:

## Submission
Title page rules:
Blinding rules:
Highlights:
Graphical abstract:
Declarations:
Data availability:
Code availability:
Ethics:
Funding:
Author contributions:
Conflict of interest:
Repository/anonymized-link rules:

## Outputs
Output root:
Version folder:
Clean file:
Tracked file:
Proof file:
Gate report:
Change log:

## Automation
Citation check: HARD / PREFERRED / OFF
Number consistency check: HARD / PREFERRED / OFF
Placeholder check: HARD / PREFERRED / OFF
Word-count limits file:

## Open decisions
- 
```

## Rule classes

Each profile rule may be tagged:

- `HARD`: must be followed.
- `PREFERRED`: default preference.
- `DIAGNOSTIC`: use as a check, not a forced count.
- `UNRESOLVED`: needs verification/decision.

Example:

```markdown
Em dash: HARD = forbidden
Introduction target: DIAGNOSTIC = 4–6 substantial paragraphs
Abstract limit: HARD = 250 words
Reference style: UNRESOLVED = verify journal
```

This prevents style heuristics from being mistaken for scientific requirements.
