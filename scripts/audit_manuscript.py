#!/usr/bin/env python3
"""One-command deterministic manuscript QA orchestrator."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from check_citations import audit as audit_citations
from check_numbers import audit as audit_numbers
from check_placeholders import audit as audit_placeholders
from count_words import audit as audit_words


def audit(path: Path, profile: Path | None = None, skip_citations: bool = False):
    placeholders = audit_placeholders(path)
    numbers = audit_numbers(path)
    words = audit_words(path, profile_path=profile) if profile else audit_words(path)
    citations = None if skip_citations else audit_citations(path)

    hard_fail = bool(placeholders["placeholders"]) or words["status"] == "FAIL"
    review = bool(numbers["candidate_conflicts"]) or bool(placeholders["abbreviations"]["possibly_undefined"])
    if citations:
        if citations["status"] == "FAIL":
            hard_fail = True
        elif citations["status"] == "BLOCKED":
            review = True

    status = "FAIL" if hard_fail else ("REVIEW" if review else "PASS")
    return {
        "file": str(path),
        "status": status,
        "placeholders": placeholders,
        "citations": citations,
        "numbers": numbers,
        "word_counts": words,
        "semantics": {
            "PASS": "No deterministic blocker detected within checker coverage.",
            "REVIEW": "No hard deterministic failure, but at least one candidate issue needs scientific/manual review.",
            "FAIL": "At least one deterministic blocker was detected."
        }[status],
        "coverage_note": "This audit does not prove scientific correctness, citation support, statistical validity, journal compliance, or visual DOCX integrity."
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file", type=Path)
    ap.add_argument("--profile", type=Path, help="Project Profile with Machine-readable limits block")
    ap.add_argument("--skip-citations", action="store_true", help="Use for numeric-reference manuscripts until a suitable parser is configured")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    r = audit(args.file, args.profile, args.skip_citations)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(f"Deterministic manuscript audit: {r['status']} — {args.file}")
        print(f"Placeholders: {len(r['placeholders']['placeholders'])}")
        if r['citations'] is not None:
            print(f"Citations: {r['citations']['status']}")
        print(f"Number candidates: {len(r['numbers']['candidate_conflicts'])}")
        print(f"Word limits: {r['word_counts']['status']}")
        print(r["coverage_note"])
    raise SystemExit(1 if r["status"] == "FAIL" else 0)

if __name__ == "__main__":
    main()
