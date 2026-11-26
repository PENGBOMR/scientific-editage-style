# Contributing to the Scientific Writing Skill

This repository is a rule system. A change can alter scientific behavior even when it looks like a wording edit.

## 1. Classify the proposed change

Before editing, label the change:
- `CORE-SAFETY`: scientific invariants, evidence boundary, claim strength;
- `WORKFLOW`: routing, task modes, final gate, automation;
- `SECTION`: Introduction/Methods/Results/Discussion/etc.;
- `STYLE`: language preferences and diagnostics;
- `DOMAIN`: terminology/units for a scientific domain;
- `PROJECT`: manuscript-specific profile only;
- `TOOLING`: scripts/CI/tests;
- `PHRASE`: function-tagged expression resource.

Do not solve a project-specific problem by changing Core rules.

## 2. Files and blast radius

| File area | Typical effect | Review level |
|---|---|---|
| `SKILL.md` | routing and global behavior | highest |
| `references/core_rules.md` | scientific safety | highest |
| `references/claims_and_evidence.md` | claim strength | highest |
| `references/section_playbooks.md` | section behavior | high |
| `references/statistical_reporting.md` | quantitative reporting | high |
| `references/style_and_language.md` | prose style | medium |
| `references/cjk_author_pitfalls.md` | language diagnostics | medium |
| `references/legacy_phrase_functions.md` | phrase options | low/medium |
| `profiles/projects/*` | one manuscript | local |
| `scripts/*` | deterministic QA | high; require tests |
| `tests/*` | behavioral contract | high |

## 3. Safe modification rules

- Never weaken a scientific safety rule merely to make prose smoother.
- If a hard rule becomes a diagnostic, document why in `CHANGELOG.md`.
- If expected behavior changes intentionally, update the corresponding structured test in `tests/acceptance_tests.json`.
- Add a regression test for every new deterministic checker bug that is fixed.
- Keep scripts dependency-light unless a dependency adds clear value and is pinned/documented.
- Do not commit unpublished manuscripts or copyrighted source PDFs to a public repository.

## 4. Required local checks

Before opening a pull request or tagging a release:

```bash
python scripts/validate_skill.py
python scripts/run_tests.py
```

Both must pass.

For script changes, also run:

```bash
python -m py_compile scripts/*.py
```

## 5. Versioning

Use semantic-style Skill releases:
- patch: wording/bug fix without intended behavior change;
- minor: new reference module, checker, task mode, or behavior;
- major: priority/safety architecture or incompatible profile/test schema change.

Manuscript output folders (`v01`, `v02`) are not Skill versions.

## 6. Pull-request note

A useful PR description states:
- change class;
- reason;
- files affected;
- behavior expected to change;
- tests added/updated;
- known limitations.
