#!/usr/bin/env python3
"""One-command deterministic manuscript QA orchestrator (V4.2.0).

Preserves 100% backward compatibility with V4.1 audit(path, profile=None, skip_citations=False)
and all legacy JSON keys (file, status, placeholders, citations, numbers, word_counts,
semantics, coverage_note) while integrating V4.2.0 mechanical QA checkers:
- check_spelling.py (3-dialect US / Oxford-UK / UK-ise consistency)
- check_hyphenation.py (lexicon/role-gated compound-modifier consistency)
- check_citations.py + check_citation_style.py (OOXML superscript, Word numPr, Silent-PASS fix)
- check_crossrefs.py (Fig./Table/Supplementary completeness & optional --si-file / --si-manifest)
- check_docx_metadata.py (read-only python-docx/sentinel/blinding hygiene)
- stage1_contract.py (Stage 1 -> Stage 2 handoff validation & --submission-gate enforcement)
- Journal abstract word-cap enforcement (e.g. Nature Communications <= 150 words).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from _shared import hyphen_neutral_word_count
from check_citations import audit as audit_citations
from check_crossrefs import audit as audit_crossrefs
from check_docx_metadata import audit as audit_metadata
from check_hyphenation import audit as audit_hyphenation
from check_numbers import audit as audit_numbers
from check_placeholders import audit as audit_placeholders
from check_spelling import audit as audit_spelling
from count_words import audit as audit_words
from manuscript_io import ensure_utf8_stdio, load_profile_config, load_structured, paragraph_zone
from stage1_contract import validate_handoff

TOOL_VERSION = "4.2.0"


def _check_abstract_cap(doc, profile_cfg: dict) -> dict | None:
    max_w = profile_cfg.get("abstract_max_words")
    if max_w is None and str(profile_cfg.get("journal_profile") or "").strip().lower() == "nature-communications":
        max_w = 150
    if max_w is None:
        return None
    abs_paras = [p.text for p in doc.paragraphs if paragraph_zone(p) == "abstract" and p.role == "PROSE"]
    if not abs_paras:
        return {"status": "REVIEW", "abstract_words": 0, "max_words": int(max_w), "note": "No Abstract prose detected"}
    wc = hyphen_neutral_word_count(" ".join(abs_paras))
    ok = wc <= int(max_w)
    return {
        "status": "PASS" if ok else "FAIL",
        "abstract_words": wc,
        "max_words": int(max_w),
        "note": f"Abstract has {wc} words (limit <= {int(max_w)}).",
    }


def audit(
    path: Path,
    profile: Path | None = None,
    skip_citations: bool = False,
    *,
    dialect: str = "auto",
    uk_variant: str | None = None,
    citation_style: str = "auto",
    citation_placement: str = "auto",
    si_file: Path | None = None,
    si_manifest: Path | None = None,
    blinded: bool = False,
    submission_gate: bool = False,
    strict_metadata: bool = False,
    stage1_handoff: Path | None = None,
    stage1_source: Path | None = None,
    waive_stage1: str | None = None,
):
    p = Path(path)
    profile_cfg = load_profile_config(profile) if profile else {}
    doc = load_structured(p)

    # Validate skip_citations in submission gate
    if skip_citations and submission_gate and not profile_cfg.get("allow_no_references"):
        raise ValueError("--skip-citations is not permitted with --submission-gate unless profile sets allow_no_references=true")

    placeholders = audit_placeholders(p, profile=profile_cfg)
    numbers = audit_numbers(p)
    words = audit_words(p, profile_path=profile) if (profile and _profile_has_limits_block(profile)) else audit_words(p)
    abstract_cap = _check_abstract_cap(doc, profile_cfg)

    citations = (
        None
        if skip_citations
        else audit_citations(
            p,
            citation_style=citation_style,
            citation_placement=citation_placement,
            profile=profile_cfg,
            submission_gate=submission_gate,
        )
    )
    spelling = audit_spelling(
        p,
        spelling=dialect,
        uk_variant=uk_variant,
        profile=profile_cfg,
        submission_gate=submission_gate,
    )
    hyphenation = audit_hyphenation(p, profile=profile_cfg)
    crossrefs = audit_crossrefs(
        p,
        si_file=si_file,
        si_manifest=si_manifest,
        profile=profile_cfg,
        submission_gate=submission_gate,
    )
    metadata = audit_metadata(
        p,
        blinded=blinded,
        submission_mode=strict_metadata,
        profile=profile_cfg,
    )

    if stage1_handoff is None and not submission_gate and not waive_stage1:
        handoff = {
            "status": "NOT_REQUESTED",
            "contract_mode": False,
            "reasons": ["Standalone Stage 2 audit (no --stage1-handoff supplied)."],
            "dialect": None,
            "locked_sentences": [],
        }
    else:
        raw_h = validate_handoff(doc, stage1_handoff, stage1_source=stage1_source, waive_reason=waive_stage1)
        handoff = {k: v for k, v in raw_h.items() if k != "manifest"}

    # Aggregate precedence: hard FAIL > REVIEW > PASS
    hard_fail = bool(placeholders["placeholders"]) or words["status"] == "FAIL"
    review = bool(numbers["candidate_conflicts"]) or bool(placeholders["abbreviations"]["possibly_undefined"])

    if abstract_cap:
        if abstract_cap["status"] == "FAIL":
            hard_fail = True
        elif abstract_cap["status"] == "REVIEW":
            review = True

    if citations is not None:
        if citations["status"] == "FAIL":
            hard_fail = True
        elif citations["status"] in ("BLOCKED", "REVIEW"):
            review = True

    for chk in (spelling, hyphenation, crossrefs, metadata):
        if chk["status"] == "FAIL":
            hard_fail = True
        elif chk["status"] in ("REVIEW", "BLOCKED"):
            review = True

    h_st = handoff["status"]
    if submission_gate:
        if h_st not in ("VERIFIED", "RESAVED", "WAIVED"):
            hard_fail = True
    else:
        if h_st in ("MISMATCH", "INVALID", "S1_FAIL", "S1_PARITY_FAIL", "PENDING_REVISIONS"):
            review = True

    status = "FAIL" if hard_fail else ("REVIEW" if review else "PASS")

    coverage = [
        f"paragraphs_loaded={len(doc.paragraphs)}",
        f"text_sha256={doc.text_sha256[:16]}",
        "CITATION_CHECK_SKIPPED" if skip_citations else f"citations={citations['status']}",
        f"spelling={spelling['status']}",
        f"hyphenation={hyphenation['status']}",
        f"crossrefs={crossrefs['status']}",
        f"metadata={metadata['status']}",
        f"stage1_handoff={handoff['status']}",
    ]
    author_queries = list(citations.get("author_queries", [])) if citations else []

    return {
        "schema_version": 1,
        "tool_version": TOOL_VERSION,
        "file": str(p),
        "status": status,
        # Legacy V4.1 top-level keys preserved verbatim
        "placeholders": placeholders,
        "citations": citations,
        "numbers": numbers,
        "word_counts": words,
        # V4.2.0 additive top-level mechanical QA keys
        "abstract_cap": abstract_cap,
        "spelling": spelling,
        "hyphenation": hyphenation,
        "crossrefs": crossrefs,
        "metadata": metadata,
        "stage1_handoff": handoff,
        "author_queries": author_queries,
        "coverage": coverage,
        "semantics": {
            "PASS": "No deterministic blocker detected within checker coverage.",
            "REVIEW": "No hard deterministic failure, but at least one candidate issue needs scientific/manual review.",
            "FAIL": "At least one deterministic blocker was detected.",
        }[status],
        "coverage_note": "This audit does not prove scientific correctness, citation support, statistical validity, journal compliance, or visual DOCX integrity.",
    }


def _profile_has_limits_block(profile_path: Path) -> bool:
    import re
    if not profile_path.exists():
        return False
    txt = profile_path.read_text(encoding="utf-8", errors="replace")
    return bool(re.search(r"## Machine-readable limits\s*```json\s*(\{.*?\})\s*```", txt, re.S | re.I))


def main():
    ensure_utf8_stdio()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file", type=Path)
    ap.add_argument("--profile", type=Path, help="Project Profile with Machine-readable limits / audit config block")
    ap.add_argument("--skip-citations", action="store_true", help="Skip citation check (standalone only; rejected in --submission-gate)")
    ap.add_argument("--dialect", "--spelling", dest="dialect", choices=("auto", "us", "uk", "uk_oxford", "uk_ise"), default="auto")
    ap.add_argument("--uk-variant", choices=("ise", "ize"), default=None)
    ap.add_argument("--citation-style", choices=("auto", "nature_superscript", "superscript_before_punct", "superscript_after_punct", "bracketed_numeric", "author_year"), default="auto")
    ap.add_argument("--citation-placement", choices=("auto", "before", "after"), default="auto")
    ap.add_argument("--si-file", type=Path, default=None, help="Optional Supplementary Information DOCX for cross-ref verification")
    ap.add_argument("--si-manifest", type=Path, default=None, help="Optional closed-schema SI inventory JSON")
    ap.add_argument("--blinded", action="store_true", help="Enforce blinded-submission metadata identity checks")
    ap.add_argument("--submission-gate", "--require-stage1", "--submission-mode", dest="submission_gate", action="store_true", help="Require verified Stage 1 handoff and escalate submission blockers to FAIL")
    ap.add_argument("--strict-metadata", action="store_true", help="Escalate metadata generator/sentinel findings to FAIL")
    ap.add_argument("--stage1-handoff", "--stage1-manifest", dest="stage1_handoff", type=Path, default=None, help="Stage 1 privacy-clean stage1_handoff.json")
    ap.add_argument("--stage1-source", type=Path, default=None, help="Optional Stage 1 pre-smoothing original DOCX for digest verification")
    ap.add_argument("--waive-stage1", type=str, default=None, help="Explicit waiver reason when bypassing Stage 1 handoff under --submission-gate")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    try:
        r = audit(
            args.file,
            args.profile,
            args.skip_citations,
            dialect=args.dialect,
            uk_variant=args.uk_variant,
            citation_style=args.citation_style,
            citation_placement=args.citation_placement,
            si_file=args.si_file,
            si_manifest=args.si_manifest,
            blinded=args.blinded,
            submission_gate=args.submission_gate,
            strict_metadata=args.strict_metadata,
            stage1_handoff=args.stage1_handoff,
            stage1_source=args.stage1_source,
            waive_stage1=args.waive_stage1,
        )
    except ValueError as exc:
        print(f"AUDIT_CONFIG_ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)

    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(f"Deterministic manuscript audit (V{TOOL_VERSION}): {r['status']} — {args.file}")
        print(f"Placeholders: {len(r['placeholders']['placeholders'])} (undefined_abbr={len(r['placeholders']['abbreviations']['possibly_undefined'])})")
        if r["citations"] is not None:
            cd = r["citations"]["data"]
            print(f"Citations: {r['citations']['status']} (style={cd['style_observed']}, cited={cd['cited_count']}, refs={cd['ref_count']}, encoding={cd['citation_encoding']})")
        else:
            print("Citations: SKIPPED")
        print(f"Spelling: {r['spelling']['status']} (observed={r['spelling']['data']['observed']}, dialect_status={r['spelling']['data']['dialect_status']}, min_edits={r['spelling']['data']['min_edits']})")
        print(f"Hyphenation: {r['hyphenation']['status']} (findings={len(r['hyphenation']['findings'])})")
        print(f"Cross-refs: {r['crossrefs']['status']} (findings={len(r['crossrefs']['findings'])})")
        print(f"Metadata: {r['metadata']['status']} (issues={len(r['metadata']['data']['issues'])})")
        print(f"Number candidates: {len(r['numbers']['candidate_conflicts'])}")
        print(f"Word limits: {r['word_counts']['status']}")
        if r["abstract_cap"]:
            print(f"Abstract cap: {r['abstract_cap']['status']} ({r['abstract_cap']['abstract_words']}/{r['abstract_cap']['max_words']} words)")
        print(f"Stage 1 handoff: {r['stage1_handoff']['status']}")
        print(r["coverage_note"])
    raise SystemExit(1 if r["status"] == "FAIL" else 0)


if __name__ == "__main__":
    main()
