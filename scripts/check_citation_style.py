#!/usr/bin/env python3
"""Deterministic citation punctuation placement & encoding auditor (V4.2.0).

Ironclad boundary: REPORT AND AUTHOR QUERY ONLY.
Never emits auto-fix proposals and never moves citation runs or adjacent punctuation.
Default --citation-placement is 'auto':
- Reports BEFORE_PUNCT / AFTER_PUNCT / BEFORE_PAREN / MID_CLAUSE / UNRESOLVED counts
  and citation_encoding (static_superscript vs live_field vs bracket_numeric vs author_year)
  as INFO.
- Raises REVIEW ONLY when both BEFORE_PUNCT > 0 and AFTER_PUNCT > 0 (intra-manuscript mix)
  or when an explicit --citation-placement before|after target is violated.
- Severity ceiling: REVIEW (never FAIL).
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re

from _shared import Document
from manuscript_io import ensure_utf8_stdio, load_profile_config, load_structured, paragraph_zone

ABBREV_END_RE = re.compile(
    r"(?:\bet\s+al|\be\.g|\bi\.e|\bcf|\bvs|\bFigs?|\bEqs?|\brefs?|\bRefs?|\bSupp|\bNo|\bVol|\bDr|\bProf)\.$",
    re.I,
)
DECIMAL_END_RE = re.compile(r"\d\.$")


def classify_placement(text: str, start: int, end: int) -> str:
    """Classify numeric superscript citation span [start, end) relative to adjacent punctuation.

    Ignores horizontal whitespace immediately on either side.
    Returns: 'BEFORE_PUNCT' | 'AFTER_PUNCT' | 'BEFORE_PAREN' | 'MID_CLAUSE' | 'PLACEMENT_UNRESOLVED'.
    """
    left_raw = text[:start].rstrip(" \t\u00a0\u202f")
    right_raw = text[end:].lstrip(" \t\u00a0\u202f")

    left_ch = left_raw[-1:] if left_raw else ""
    right_ch = right_raw[:1] if right_raw else ""

    # Check if left punctuation is genuine clause/sentence punctuation (not abbreviation or decimal dot)
    left_is_punct = (
        left_ch in ".,;:"
        and not (left_ch == "." and (ABBREV_END_RE.search(left_raw) or DECIMAL_END_RE.search(left_raw)))
    )
    right_is_punct = right_ch in ".,;:"

    if left_is_punct and right_is_punct:
        return "PLACEMENT_UNRESOLVED"
    if left_is_punct:
        return "AFTER_PUNCT"
    if right_is_punct:
        return "BEFORE_PUNCT"
    if right_ch == ")":
        return "BEFORE_PAREN"
    return "MID_CLAUSE"


def evaluate_placement(
    doc: Document,
    citation_events: list[dict],
    *,
    target: str = "auto",
    live_field_count: int = 0,
    static_superscript_count: int = 0,
) -> dict:
    """Score placement across numeric superscript citation events and build grouped Author Query."""
    target_norm = (target or "auto").strip().lower()
    if target_norm in ("unspecified", "none", ""):
        target_norm = "auto"

    counts = Counter({"BEFORE_PUNCT": 0, "AFTER_PUNCT": 0, "BEFORE_PAREN": 0, "MID_CLAUSE": 0, "PLACEMENT_UNRESOLVED": 0})
    by_class: dict[str, list[dict]] = {k: [] for k in counts}

    scored = [ev for ev in citation_events if ev.get("source") in ("superscript", "field_superscript")]
    for ev in scored:
        pl = ev.get("placement") or "MID_CLAUSE"
        counts[pl] += 1
        by_class.setdefault(pl, []).append(ev)

    before_n = counts["BEFORE_PUNCT"]
    after_n = counts["AFTER_PUNCT"]
    mid_n = counts["MID_CLAUSE"] + counts["BEFORE_PAREN"]
    unres_n = counts["PLACEMENT_UNRESOLVED"]

    if before_n > 0 and after_n > 0:
        observed_placement = "MIXED_PLACEMENT"
    elif before_n > 0:
        observed_placement = "superscript_before_punct"
    elif after_n > 0:
        observed_placement = "superscript_after_punct"
    else:
        observed_placement = "undetermined"

    if live_field_count > 0 and static_superscript_count == 0:
        encoding = "live_field"
    elif static_superscript_count > 0 and live_field_count == 0:
        encoding = "static_superscript"
    elif live_field_count > 0 and static_superscript_count > 0:
        encoding = "mixed_field_and_static"
    else:
        encoding = "none"

    findings: list[dict] = []
    author_queries: list[dict] = []

    if scored:
        # Always emit INFO summary of observed placement & encoding
        prov_note = (
            " Citations are static superscripts (0 live Zotero/EndNote/Word fields); verify reference-manager links were not flattened."
            if encoding == "static_superscript"
            else ""
        )
        findings.append({
            "code": "CITATION_PLACEMENT_SUMMARY",
            "severity": "INFO",
            "loc": None,
            "related": [],
            "message": (
                f"Observed superscript citation placement: BEFORE_PUNCT={before_n}, AFTER_PUNCT={after_n}, "
                f"MID_CLAUSE={mid_n}, UNRESOLVED={unres_n}; encoding={encoding}.{prov_note}"
            ),
            "details": {
                "target": target_norm,
                "observed_placement": observed_placement,
                "counts": {
                    "before": before_n,
                    "after": after_n,
                    "mid_clause": mid_n,
                    "unresolved": unres_n,
                },
                "citation_encoding": encoding,
                "live_field_count": live_field_count,
                "static_superscript_count": static_superscript_count,
            },
        })

    if target_norm == "auto":
        if before_n > 0 and after_n > 0:
            minority_cls = "AFTER_PUNCT" if before_n >= after_n else "BEFORE_PUNCT"
            min_evs = by_class[minority_cls]
            findings.append({
                "code": "CITATION_PLACEMENT_MIXED",
                "severity": "REVIEW",
                "loc": min_evs[0]["loc"],
                "related": [e["loc"] for e in min_evs[1:10]],
                "message": f"Mixed superscript citation punctuation placement: {before_n} BEFORE_PUNCT vs {after_n} AFTER_PUNCT. Standardize consistently via Author Query (never auto-edit citation runs).",
                "details": {
                    "before": before_n,
                    "after": after_n,
                    "minority_class": minority_cls,
                    "examples": [{"loc": e["loc"], "raw": e["raw"], "context": e.get("context", "")} for e in min_evs[:10]],
                },
            })
            author_queries.append({
                "id": "CIT-PUNCT-MIX",
                "severity": "REVIEW",
                "action": "AUTHOR_QUERY",
                "auto_fix": False,
                "count": len(min_evs),
                "expected": "consistent",
                "observed": {"BEFORE_PUNCT": before_n, "AFTER_PUNCT": after_n, "MID_CLAUSE": mid_n},
                "remediation": "Align punctuation placement relative to superscript citations consistently in Word or your reference manager; do not edit inside citation fields.",
                "examples": [{"loc": e["loc"], "raw": e["raw"], "context": e.get("context", "")} for e in min_evs[:10]],
            })
    elif target_norm in ("before", "after"):
        expected_cls = "BEFORE_PUNCT" if target_norm == "before" else "AFTER_PUNCT"
        wrong_cls = "AFTER_PUNCT" if target_norm == "before" else "BEFORE_PUNCT"
        wrong_evs = by_class[wrong_cls]
        if wrong_evs:
            findings.append({
                "code": "CITATION_PLACEMENT_MISMATCH",
                "severity": "REVIEW",
                "loc": wrong_evs[0]["loc"],
                "related": [e["loc"] for e in wrong_evs[1:10]],
                "message": (
                    f"{len(wrong_evs)} superscript citation(s) placed {wrong_cls} instead of requested {expected_cls} "
                    f"(grouped Author Query; report-only, never auto-fixed)."
                ),
                "details": {
                    "expected": expected_cls,
                    "wrong_class": wrong_cls,
                    "count": len(wrong_evs),
                    "observed": {"BEFORE_PUNCT": before_n, "AFTER_PUNCT": after_n, "MID_CLAUSE": mid_n},
                    "citation_encoding": encoding,
                    "examples": [{"loc": e["loc"], "raw": e["raw"], "context": e.get("context", "")} for e in wrong_evs[:10]],
                },
            })
            author_queries.append({
                "id": "CIT-PUNCT",
                "severity": "REVIEW",
                "action": "AUTHOR_QUERY",
                "auto_fix": False,
                "count": len(wrong_evs),
                "expected": expected_cls,
                "observed": {"BEFORE_PUNCT": before_n, "AFTER_PUNCT": after_n, "MID_CLAUSE": mid_n},
                "containers": {"live_field": live_field_count, "static_superscript": static_superscript_count},
                "remediation": (
                    "Move the punctuation mark before the citation outside any citation field, or adjust your reference manager style. "
                    if target_norm == "after"
                    else "Move the punctuation mark after the citation outside any citation field, or adjust your reference manager style."
                ),
                "examples": [{"loc": e["loc"], "raw": e["raw"], "context": e.get("context", "")} for e in wrong_evs[:10]],
            })

    status = "REVIEW" if any(f["severity"] == "REVIEW" for f in findings) else ("PASS" if scored else "NOT_APPLICABLE")
    return {
        "schema_version": 1,
        "status": status,
        "findings": findings,
        "author_queries": author_queries,
        "data": {
            "target": target_norm,
            "observed_placement": observed_placement,
            "placements": {
                "before": before_n,
                "after": after_n,
                "mid_clause": mid_n,
                "unresolved": unres_n,
            },
            "citation_encoding": encoding,
            "live_field_count": live_field_count,
            "static_superscript_count": static_superscript_count,
        },
    }


def audit(path: str | Path, *, citation_placement: str = "auto", profile: dict | Path | None = None) -> dict:
    from check_citations import audit as audit_citations
    res = audit_citations(path, citation_placement=citation_placement, profile=profile)
    return res["placement_audit"]


def main():
    ensure_utf8_stdio()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file", type=Path)
    ap.add_argument("--citation-placement", choices=("auto", "before", "after"), default="auto")
    ap.add_argument("--profile", type=Path, default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    res = audit(args.file, citation_placement=args.citation_placement, profile=args.profile)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"Citation placement audit: {res['status']} — {args.file}")
        for f in res["findings"]:
            print(f"[{f['severity']}] {f['code']}: {f['message']}")
    raise SystemExit(0)


if __name__ == "__main__":
    main()
