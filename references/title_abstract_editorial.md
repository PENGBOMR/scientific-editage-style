# Title and Abstract Editorial Gate

Editors and indexers often encounter the title and abstract before the full argument. These elements require a separate consistency gate.

## Title gate

Check four dimensions:
- **object**: what system/variable is studied;
- **scope**: where/when/depth/population if needed;
- **design**: experiment, synthesis, mapping, model, longitudinal study when material;
- **claim**: the principal result, without exceeding evidence strength.

Do not make the title more causal, global, or mechanistic than the manuscript.

## Abstract functional sequence

A strong unstructured abstract usually contains:
1. problem/context;
2. unresolved question or objective;
3. data/design/method that makes the answer credible;
4. principal quantitative findings;
5. interpretation/implication within scope.

The sequence is functional, not a mandatory five-sentence template.

## Numerical discipline

Abstract numbers are high-risk because they are frequently copied across revisions.

For every central number:
- identify its estimand;
- preserve unit and denominator;
- preserve uncertainty/statistical definition;
- cross-check with Results/table/figure;
- run `scripts/check_numbers.py` before final submission.

Do not replace an exact p value with `p < 0.05` merely for style if the journal permits exact reporting.

## Compression rules

When shortening:
- remove procedural detail before removing design identity;
- remove secondary results before central effect sizes;
- compress background before deleting the knowledge gap;
- retain uncertainty when it changes interpretation;
- do not merge two different estimands into one vague number.

## Final sentence

Avoid generic endings:
> These findings provide important insights for management.

Prefer the actual implication:
> The depth distribution indicates that inventories restricted to the upper 40 cm omit nearly half of the estimated N stock in the mapped wetland domain.

Only use such a statement when the exact result is verified.
