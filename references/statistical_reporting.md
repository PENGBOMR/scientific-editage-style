# Statistical Reporting

Use this file when drafting or auditing quantitative Results, Methods, tables, captions, or abstracts.

Journal-specific statistical guidance overrides these defaults.

## 1. Report the estimand before significance

Preferred order:
1. what was compared/estimated;
2. effect magnitude;
3. uncertainty;
4. test statistic / p value when relevant.

Example pattern:
> Biomass was 18% higher under treatment A (95% CI, 6–31%; p = 0.004).

Do not reduce a quantitative result to `significant` / `not significant`.

## 2. Exact p values

Prefer exact p values when available and permitted:
- `p = 0.032` rather than `p < 0.05`.

Use thresholds when:
- the software reports only a bound;
- the value is extremely small and journal style specifies a convention (for example `p < 0.001`);
- multiplicity-adjusted output is reported as a threshold.

Never convert `p = 0.032` to `p < 0.05` merely during polishing.

## 3. Effect size

Report an effect size appropriate to the design:
- mean/median difference;
- ratio or percent difference;
- standardized effect;
- odds/risk/hazard ratio;
- slope/correlation;
- variance explained;
- model contrast.

Define direction and reference group.

## 4. Uncertainty

State what the interval/error term represents:
- 95% confidence interval;
- credible interval;
- standard error;
- standard deviation;
- bootstrap percentile interval;
- prediction interval.

Do not call every interval a CI.

## 5. Sample size

`n` must correspond to the actual independent/analytical unit.

Distinguish when relevant:
- observations;
- plots;
- profiles;
- studies;
- sites;
- years;
- pixels;
- bootstrap replicates.

Do not use raw row count as biological replication if the design is hierarchical.

## 6. Test statistic

When needed for reproducibility or journal policy, report:
- test/statistic name;
- statistic value;
- degrees of freedom;
- p value;
- multiplicity correction.

Keep notation consistent.

## 7. Multiple comparisons

State:
- family of tests;
- correction method;
- whether p values or intervals are adjusted.

Do not describe unadjusted pairwise tests as confirmatory when multiplicity matters.

## 8. Non-significant results

Prefer effect + uncertainty.

Avoid:
> There was no effect.

Unless the design supports an equivalence/non-inferiority conclusion.

## 9. Model performance

For predictive models, specify:
- validation scheme;
- holdout/CV grain;
- metric definition;
- central value and variability if repeated;
- whether metrics are training, validation, spatial CV, temporal CV, or external test.

Do not interpret variable importance as a causal effect.

## 10. Statistical consistency gate

Cross-check:
- Methods test ↔ Results statistic;
- p values ↔ significance words;
- sample size ↔ design;
- effect direction ↔ text/table/figure;
- CI bounds ↔ point estimate;
- adjusted vs raw p values;
- exact values copied into Abstract/Discussion.

Use `scripts/check_numbers.py` to surface candidate cross-section conflicts; review each candidate scientifically.
