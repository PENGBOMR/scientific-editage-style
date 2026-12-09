#!/usr/bin/env python3
"""Run deterministic and structural regression tests for the scientific-writing skill."""
from __future__ import annotations
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from check_citations import audit as audit_citations
from check_numbers import audit as audit_numbers
from check_placeholders import audit as audit_placeholders
from count_words import audit as audit_words

CASES = json.loads((ROOT / "tests/acceptance_tests.json").read_text(encoding="utf-8"))["cases"]
TEXT_CACHE = {}
for p in ROOT.rglob("*.md"):
    if ".git" not in p.parts:
        TEXT_CACHE[str(p.relative_to(ROOT))] = p.read_text(encoding="utf-8", errors="replace")
ALL_TEXT = "\n".join(TEXT_CACHE.values())


def behavioral(case):
    anchor = case.get("required_anchor")
    if not anchor:
        return False, "missing required_anchor in test definition"
    if anchor.lower() not in ALL_TEXT.lower():
        return False, f"required rule anchor not found: {anchor!r}"
    return True, f"anchor present: {anchor}"


def script_case(case, td: Path):
    f = td / f"{case['id']}.md"
    f.write_text(case["fixture"], encoding="utf-8")
    name = case["script"]
    if name == "check_citations":
        r = audit_citations(f)
        ok = len(r["cited_not_listed"]) == case.get("cited_not_listed", len(r["cited_not_listed"])) and len(r["listed_not_cited"]) == case.get("listed_not_cited", len(r["listed_not_cited"]))
        return ok, f"cited_not_listed={len(r['cited_not_listed'])}, listed_not_cited={len(r['listed_not_cited'])}"
    if name == "check_numbers":
        r = audit_numbers(f)
        n = len(r["candidate_conflicts"])
        return n >= case.get("min_conflicts", 1), f"candidate_conflicts={n}"
    if name == "check_placeholders":
        r = audit_placeholders(f)
        n = len(r["placeholders"])
        return n >= case.get("min_placeholders", 1), f"placeholders={n}"
    if name == "count_words":
        limits_file = td / f"{case['id']}_limits.json"
        limits_file.write_text(json.dumps(case.get("limits", {})), encoding="utf-8")
        r = audit_words(f, limits_file)
        return r["status"] == case.get("expected_status", "PASS"), f"status={r['status']}"
    return False, f"unknown script: {name}"


def main():
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        td = Path(tmp)
        for case in CASES:
            if case["kind"] == "behavioral":
                ok, detail = behavioral(case)
            elif case["kind"] == "script":
                ok, detail = script_case(case, td)
            else:
                ok, detail = False, f"unknown kind={case['kind']}"
            print(f"[{'PASS' if ok else 'FAIL'}] {case['id']}: {detail}")
            if not ok:
                failures.append((case["id"], detail))
    print(f"\nTests: {len(CASES)}; failures: {len(failures)}")
    if failures:
        for i, d in failures:
            print(f"- {i}: {d}")
        raise SystemExit(1)
    # Also run V4.1 synthetic gate, OOXML projection, and pipeline regression tests
    if (SCRIPTS / "test_v41_gate.py").exists():
        import test_v41_gate
        test_v41_gate.check()
    # Also run V4.2 mechanical QA, _shared parity, and Stage 1->2 handoff regression tests
    if (ROOT / "tests" / "test_v42_mechanical.py").exists():
        sys.path.insert(0, str(ROOT / "tests"))
        import test_v42_mechanical
        test_v42_mechanical.check()
    print("Regression: PASS")

if __name__ == "__main__":
    main()
