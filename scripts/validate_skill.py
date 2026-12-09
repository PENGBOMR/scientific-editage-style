#!/usr/bin/env python3
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
errors = []
warnings = []

required = [
    "SKILL.md",
    "README.md",
    "references/core_rules.md",
    "references/writing_logic.md",
    "references/section_playbooks.md",
    "references/claims_and_evidence.md",
    "references/style_and_language.md",
    "references/terminology_and_units.md",
    "references/citation_manager_protection_v2_2.md",
    "references/references_and_citations.md",
    "references/word_submission_workflow.md",
    "references/project_profile_template.md",
    "references/automation_checks.md",
    "references/cjk_author_pitfalls.md",
    "references/review_response_playbook.md",
    "references/submission_assets.md",
    "references/title_abstract_editorial.md",
    "references/statistical_reporting.md",
    "profiles/default_personal_style.md",
    "profiles/projects/README.md",
    "tests/acceptance_tests.md",
    "tests/acceptance_tests.json",
    "scripts/manuscript_io.py",
    "scripts/reference_protection.py",
    "scripts/check_citations.py",
    "scripts/check_numbers.py",
    "scripts/check_placeholders.py",
    "scripts/count_words.py",
    "scripts/run_tests.py",
    "scripts/audit_manuscript.py",
    "scripts/dialect_lexicon.py",
    "scripts/check_spelling.py",
    "scripts/check_hyphenation.py",
    "scripts/check_citation_style.py",
    "scripts/check_crossrefs.py",
    "scripts/check_docx_metadata.py",
    "scripts/docx_metadata_scrub.py",
    "scripts/stage1_contract.py",
    "scripts/_shared/__init__.py",
    "scripts/_shared/manuscript_structure.py",
    "scripts/_shared/cadence_metrics.py",
    "scripts/_shared/shared_compounds.json",
    "scripts/_shared/style_ownership.json",
    "scripts/_shared/SHARED_MANIFEST.json",
    "lexicons/dialect_pairs.json",
    "tests/test_v42_mechanical.py",
    ".gitattributes",
    "VERSION",
    "CONTRIBUTING.md",
]

for rel in required:
    if not (ROOT / rel).exists():
        errors.append(f"Missing required file: {rel}")

skill = (ROOT / "SKILL.md").read_text(encoding="utf-8") if (ROOT / "SKILL.md").exists() else ""

if not skill.startswith("---\n"):
    errors.append("SKILL.md must start with YAML frontmatter.")
else:
    end = skill.find("\n---\n", 4)
    if end == -1:
        errors.append("SKILL.md frontmatter is not closed.")
    else:
        fm = skill[4:end]
        if not re.search(r"(?m)^name:\s*\S+", fm):
            errors.append("Frontmatter missing name.")
        if not re.search(r"(?m)^description:\s*.+", fm):
            errors.append("Frontmatter missing description.")

# Validate explicit local Markdown paths mentioned in backticks or links.
path_pat = re.compile(r"(?:`|\()((?:references|profiles|tests|scripts|reports|evidence|prompts)/[A-Za-z0-9_.\-/]+\.(?:md|json|csv|txt)|scripts/[A-Za-z0-9_.\-/]+\.py)(?:`|\))")
for rel in sorted(set(path_pat.findall(skill))):
    if not (ROOT / rel).exists():
        errors.append(f"SKILL.md references missing file: {rel}")

# Validate structured tests JSON.
try:
    import json
    cases = json.loads((ROOT / "tests/acceptance_tests.json").read_text(encoding="utf-8"))
    if not isinstance(cases.get("cases"), list) or not cases["cases"]:
        errors.append("tests/acceptance_tests.json must contain a non-empty cases array.")
    ids = [c.get("id") for c in cases.get("cases", [])]
    if len(ids) != len(set(ids)):
        errors.append("Duplicate acceptance-test ids found.")
    for c in cases.get("cases", []):
        if not c.get("expected") or not c.get("fail_if"):
            errors.append(f"Acceptance test {c.get('id')} must define expected and fail_if.")
except Exception as e:
    errors.append(f"Invalid tests/acceptance_tests.json: {e}")

# Syntax-compile deterministic scripts (including _shared/ and tests/).
import ast
import py_compile
for py in list((ROOT / "scripts").glob("*.py")) + list((ROOT / "scripts" / "_shared").glob("*.py")) + list((ROOT / "tests").glob("*.py")):
    try:
        py_compile.compile(str(py), doraise=True)
    except Exception as e:
        errors.append(f"Python compile failed for {py.relative_to(ROOT)}: {e}")

# Verify vendored scripts/_shared/ SHA-256 parity and stdlib-only AST invariant.
sys.path.insert(0, str(ROOT / "scripts"))
try:
    from _shared import verify_shared_manifest, load_style_ownership, load_shared_compounds
    sh_ok, sh_errs = verify_shared_manifest()
    if not sh_ok:
        for se in sh_errs:
            errors.append(f"_shared manifest parity failed: {se}")
    load_style_ownership()
    load_shared_compounds()
    stdlib_names = set(sys.stdlib_module_names)
    for py in (ROOT / "scripts" / "_shared").glob("*.py"):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if top not in stdlib_names:
                        errors.append(f"_shared stdlib-only violation in {py.name}: import {top}")
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                top = node.module.split(".")[0]
                if top not in stdlib_names:
                    errors.append(f"_shared stdlib-only violation in {py.name}: from {top}")
except Exception as e:
    errors.append(f"_shared validation failed: {e}")

# Public-repo hygiene scan for obvious accidental local/private paths.
for p in ROOT.rglob("*"):
    if not p.is_file() or ".git" in p.parts:
        continue
    if p.suffix.lower() not in {".md", ".py", ".yml", ".yaml"}:
        continue
    txt = p.read_text(encoding="utf-8", errors="replace")
    if re.search(r"[A-Za-z]:\\\\Users\\\\", txt):
        warnings.append(f"Possible private Windows user path in {p.relative_to(ROOT)}")
    if "final_final" in txt and p.name not in {"word_submission_workflow.md", "validate_skill.py"}:
        warnings.append(f"Legacy filename phrase found in {p.relative_to(ROOT)}")

print(f"Skill root: {ROOT}")
print(f"Files checked: {sum(1 for p in ROOT.rglob('*') if p.is_file())}")

if warnings:
    print("\nWarnings:")
    for w in warnings:
        print(f"- {w}")

if errors:
    print("\nErrors:")
    for e in errors:
        print(f"- {e}")
    sys.exit(1)

print("\nValidation: PASS")
