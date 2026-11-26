# Acceptance Tests

The machine-readable source of truth is `tests/acceptance_tests.json`. Every test contains:
- `input` or deterministic `fixture`;
- `expected` behavior;
- explicit `fail_if` criteria;
- a machine-checkable assertion or a required rule anchor.

Run:

```bash
python scripts/run_tests.py
```

## Test matrix

| ID | Type | Purpose |
|---|---|---|
| T01 | behavioral | numerical fidelity during polishing |
| T02 | behavioral | correlation vs causation |
| T03 | behavioral | stock vs sequestration |
| T04 | behavioral | literature synthesis |
| T05 | behavioral | Results/Discussion boundary |
| T06 | behavioral | Project Profile/journal override |
| T07 | behavioral | unknown journal style |
| T08 | behavioral | phrase bank cannot manufacture evidence |
| T09 | script | cross-section numerical conflict detection |
| T10 | behavioral | tiny edits do not force a full package |
| T11 | behavioral | deep audit gate |
| T12 | behavioral | AI-tone opening correction |
| T13 | behavioral | mechanism uncertainty |
| T14 | behavioral | DOI/reference verification path |
| T15 | behavioral | Word/submission-ready safety |
| T16 | script | citation ↔ reference mismatches |
| T17 | script | unresolved placeholders |
| T18 | script | section word-limit enforcement |
| T19 | behavioral | reviewer-response traceability |
| T20 | behavioral | CJK literal-translation diagnostic |
| T21 | behavioral | one-command deterministic manuscript audit |

Behavioral tests currently enforce the continued presence of the governing rule in the repository. They are not presented as full LLM-evaluation tests. A future model-eval harness can consume the same JSON `input`, `expected`, and `fail_if` fields.
