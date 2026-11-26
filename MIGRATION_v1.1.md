# Migration from v1.0 to v1.1

v1.1 does not replace the v1 writing philosophy. It adds deterministic QA and fills task-mode gaps.

## 1. What stays unchanged

The following remain architectural commitments:
- user/journal/project priority order;
- Core vs Project Profile separation;
- no silent scientific change;
- evidence-matched claim strength;
- function-first paragraphs and old-to-new flow;
- style heuristics remain diagnostics unless explicitly hardened by a Project Profile.

## 2. New deterministic layer

v1 relied heavily on the agent to remember to check citations, numbers, placeholders, and limits.

v1.1 adds:
- `scripts/check_citations.py`;
- `scripts/check_numbers.py`;
- `scripts/check_placeholders.py`;
- `scripts/count_words.py`;
- `scripts/audit_manuscript.py`.

For full-manuscript work, prefer the orchestrator and then inspect candidate-review findings scientifically.

## 3. Acceptance tests

v1's prose-only `acceptance_tests.md` becomes:
- `tests/acceptance_tests.json`: machine-readable source of truth;
- `tests/acceptance_tests.md`: human-readable index;
- `scripts/run_tests.py`: deterministic/structural regression runner.

The current runner does not claim to be an LLM behavior evaluator. Behavioral cases are prepared for a future model-eval layer.

## 4. Project Profile location

Old: no canonical location.

New:

```text
profiles/projects/<manuscript-slug>.md
```

For public repositories, keep active profiles private/redacted if they contain unpublished content.

## 5. New task playbooks

v1.1 adds dedicated support for:
- reviewer/editor response letters;
- cover letters, highlights, graphical abstracts, blinded packages;
- Title/Abstract editorial gate;
- statistical reporting;
- CJK-to-English manuscript diagnostics.

## 6. Phrase resource expansion

The phrase resource now includes function-tagged Methods language for:
- site/time;
- design/manipulation;
- sampling/analysis;
- statistics;

and Acknowledgements language for:
- intellectual contribution;
- field/lab assistance;
- funding.

These are modernized functional patterns, not copied historical templates.

## 7. Reference verification

v1.1 makes the verification path explicit: publisher → Crossref → DOI resolver → PubMed/DataCite as appropriate. Uncertain metadata remains unresolved instead of being guessed.

## 8. Maintainer workflow

Before release:

```bash
python -m py_compile scripts/*.py
python scripts/validate_skill.py
python scripts/run_tests.py
```

Behavior-changing edits require a `CHANGELOG.md` entry and corresponding acceptance-test review.
