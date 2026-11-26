# Deterministic Automation Checks

Use scripts for checks that should not depend on model memory. Scripts complement scientific review; they do not replace it.

## 0. One-command audit

```bash
python scripts/audit_manuscript.py manuscript.docx --profile profiles/projects/<manuscript-slug>.md
```

Use `--skip-citations` for numeric-reference manuscripts until an appropriate citation parser is configured. The orchestrator returns `PASS`, `REVIEW`, or `FAIL`; these are deterministic-check statuses, not the manuscript's scientific submission verdict.

## 1. Citation/reference integrity

```bash
python scripts/check_citations.py manuscript.docx
python scripts/check_citations.py manuscript.md --json
```

Checks common author-year citations against the References section and reports:
- cited but not listed;
- listed but not cited;
- candidate surname/year mismatch.

Limitations:
- heuristic parser;
- numeric citation styles and complex corporate authors need another parser/manual review;
- never auto-repairs metadata.

## 2. Cross-section numerical consistency

```bash
python scripts/check_numbers.py manuscript.docx
python scripts/check_numbers.py manuscript.md --similarity 0.55 --json
```

Extracts number-bearing claims in Abstract/Results/Discussion/Conclusion and flags candidate conflicts when context and units are similar but values differ.

A flagged pair is `REVIEW`, not proof of error. Confirm estimand, population, time, depth, scenario, and uncertainty definition before changing anything.

## 3. Placeholders and abbreviations

```bash
python scripts/check_placeholders.py manuscript.docx
```

Hard-fail placeholder patterns include `TODO`, `FIXME`, `TBD`, `??`, explicit insert/check markers, and standalone `XX` tokens.

Possible undefined abbreviations are review signals, not hard failures.

## 4. Section word counts

```bash
python scripts/count_words.py manuscript.docx
python scripts/count_words.py manuscript.docx --profile profiles/projects/<manuscript-slug>.md
# or: python scripts/count_words.py manuscript.docx --limits limits.json
```

Limit JSON format:

```json
{
  "sections": {
    "ABSTRACT": {"metric": "words", "max": 250},
    "INTRODUCTION": {"metric": "words", "min": 800, "max": 1200}
  }
}
```

Journal limits belong in the Project Profile. Do not invent limits.

## 5. Repository regression tests

```bash
python scripts/run_tests.py
```

This runs deterministic fixtures and structural behavior checks from `tests/acceptance_tests.json`.

## 6. CI semantics

CI should fail on:
- broken skill structure;
- regression-test failure;
- syntax/import failure.

A manuscript numerical `REVIEW` finding should not fail the repository CI by itself because scientific identity of the estimand requires interpretation.
