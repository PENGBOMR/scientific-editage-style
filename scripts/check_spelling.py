#!/usr/bin/env python3
"""Deterministic UK / US / Oxford-UK spelling consistency checker (V4.2.0).

Models three dialects explicitly:
- us: US spelling (center, modeled, behavior, analyzed, normalize)
- uk_oxford: Oxford UK spelling (centre, modelled, behaviour, analysed, normalize)
- uk_ise: Traditional UK -ise spelling (centre, modelled, behaviour, analysed, normalise)

Uses lexicons/dialect_pairs.json (curated lemma families only, never blind suffix rules).
Excludes plural noun 'analyses', non-ise stems ('exercise', 'comprise', 'advise'),
instrument senses ('flow meter', 'pyrgeometer'), quotations, URLs/DOIs, proper names/
institutions, and non-prose zones (references, data_avail, code_avail, title_page).
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

from _shared import Document
from dialect_lexicon import get_lexicon, preserve_surface_case
from manuscript_io import ensure_utf8_stdio, load_profile_config, load_structured, masked_paragraph_text, paragraph_zone

WORD_RE = re.compile(r"(?<![A-Za-z0-9_'\u2019\-])([A-Za-z]+)(?![A-Za-z0-9_'\u2019\-])")
ELIGIBLE_ZONES = {"abstract", "main", "methods", "legends", "tables", "unknown"}
ELIGIBLE_ROLES = {"PROSE", "LIST_ITEM", "CAPTION", "TABLE_CELL", "HEADING"}

TITLE_CASE_ADJ_RE = re.compile(r"^[A-Z][a-z]+$")
SENT_START_RE = re.compile(r"(?:^|[.!?]\s+['\"(\[]?\s*)$")


def _is_proper_noun_context(text: str, start: int, end: int, surface: str) -> bool:
    """Guard against capitalized proper names & institutions (e.g., European Centre for ...)."""
    if surface.islower():
        return False
    if surface.isupper() and len(surface) >= 2:
        return True
    if not (surface[0].isupper() and surface[1:].islower()):
        # Mixed case (e.g. camelCase identifier)
        return True
    # Single Title Case word: check if at sentence start
    left = text[:start]
    right = text[end:]
    at_sent_start = bool(SENT_START_RE.search(left))
    if not at_sent_start:
        # Mid-sentence capitalized token is a proper noun / organization name
        return True
    # Even at sentence start, if immediately followed by another Title Case word (or 'for/of + Title Case')
    m_next = re.match(r"^\s+(?:(?:for|of|on|in|and|the)\s+)?([A-Z][a-z]+)", right)
    if m_next:
        return True
    return False


def _mask_protected_names(text: str, protected_names: list[str]) -> str:
    if not protected_names:
        return text
    chars = list(text)
    for name in sorted(protected_names, key=len, reverse=True):
        if not name:
            continue
        for m in re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)", text):
            for i in range(m.start(), m.end()):
                chars[i] = " "
    return "".join(chars)


def _resolve_auto_dialect(occurrences: list[dict]) -> tuple[str, str | None, dict[str, int]]:
    """Compute 3-dialect resolution and edit costs (min_edits) across all occurrences.

    Returns (dialect_status, recommended_dialect_or_None, min_edits_dict).
    """
    # Strong non-ize hits decide UK vs US; ize_shared/uk_ise decide Oxford vs -ise
    strong_non_ize = [o for o in occurrences if o["evidence"] in ("strong_uk", "strong_us") and o["axis"] != "ize"]
    uk_ise_hits = [o for o in occurrences if o["variant"] == "uk_ise"]
    ize_shared_hits = [o for o in occurrences if o["variant"] == "ize_shared"]

    # Edit costs for each of the 3 target dialects
    cost_us = sum(1 for o in occurrences if o["variant"] in ("uk", "uk_ise"))
    cost_uk_oxford = sum(1 for o in occurrences if o["variant"] in ("us", "uk_ise"))
    cost_uk_ise = sum(1 for o in occurrences if o["variant"] in ("us", "ize_shared"))
    min_edits = {"us": cost_us, "uk_oxford": cost_uk_oxford, "uk_ise": cost_uk_ise}

    if not strong_non_ize and not uk_ise_hits:
        return "UNDETERMINED", None, min_edits

    # Family-level votes (excluding ize_shared since it is compatible with both US and uk_oxford)
    strong_all = [o for o in occurrences if o["evidence"] in ("strong_uk", "strong_us")]
    by_fam: dict[str, Counter] = {}
    for o in strong_all:
        side = "uk" if o["evidence"] == "strong_uk" else "us"
        by_fam.setdefault(o["family"], Counter())[side] += 1
    fam_uk = sum(1 for c in by_fam.values() if c["uk"] > c["us"])
    fam_us = sum(1 for c in by_fam.values() if c["us"] > c["uk"])
    # Families with both sides present count as mixed evidence
    fam_both = sum(1 for c in by_fam.values() if c["uk"] > 0 and c["us"] > 0)

    tok_uk = sum(1 for o in strong_all if o["evidence"] == "strong_uk")
    tok_us = sum(1 for o in strong_all if o["evidence"] == "strong_us")

    if tok_uk == 0 and tok_us > 0:
        return "CONSISTENT", "us", min_edits
    if tok_us == 0 and tok_uk > 0:
        if uk_ise_hits and not ize_shared_hits:
            return "CONSISTENT", "uk_ise", min_edits
        if ize_shared_hits and not uk_ise_hits:
            return "CONSISTENT", "uk_oxford", min_edits
        if uk_ise_hits and ize_shared_hits:
            return "MIXED", "uk_oxford" if cost_uk_oxford <= cost_uk_ise else "uk_ise", min_edits
        return "CONSISTENT", "uk_oxford", min_edits

    # Both UK and US strong hits are present -> MIXED or UNRESOLVED_MIXED
    if cost_us == cost_uk_oxford and tok_uk == tok_us:
        return "UNRESOLVED_MIXED", None, min_edits

    total_fams = fam_uk + fam_us + fam_both
    share = max(fam_uk, fam_us) / max(1, total_fams)
    if share >= 0.70 and len(strong_all) >= 5 and fam_uk != fam_us:
        rec = "uk_ise" if (fam_uk > fam_us and uk_ise_hits and not ize_shared_hits) else ("uk_oxford" if fam_uk > fam_us else "us")
        return "MIXED", rec, min_edits
    if tok_uk != tok_us and len(strong_all) >= 8:
        rec = "uk_oxford" if tok_uk > tok_us else "us"
        if rec == "uk_oxford" and cost_uk_ise < cost_uk_oxford:
            rec = "uk_ise"
        return "MIXED", rec, min_edits

    # Tie or low-evidence split -> UNRESOLVED_MIXED (never pick randomly)
    if cost_us == cost_uk_oxford:
        return "UNRESOLVED_MIXED", None, min_edits
    rec = "us" if cost_us < cost_uk_oxford else ("uk_ise" if cost_uk_ise < cost_uk_oxford else "uk_oxford")
    return "MIXED", rec, min_edits


def audit_document(
    doc: Document,
    *,
    spelling: str = "auto",
    uk_variant: str | None = None,
    profile: dict | None = None,
    submission_gate: bool = False,
) -> dict:
    lex = get_lexicon()
    cfg = profile or {}
    req_raw = spelling if spelling != "auto" else (cfg.get("dialect") or cfg.get("spelling") or "auto")
    req_ukv = uk_variant or cfg.get("uk_variant")
    target = lex.normalize_target_dialect(req_raw, req_ukv)

    protected_names = list(cfg.get("protected_names", []) or []) + list(cfg.get("proper_noun_allowlist", []) or [])
    spelling_prefs = {str(k).lower(): str(v).lower() for k, v in (cfg.get("spelling_preferences") or {}).items()}

    occurrences: list[dict] = []
    non_iupac_hits: list[dict] = []
    paragraphs_scanned = 0

    for p in doc.paragraphs:
        zone = paragraph_zone(p)
        if zone not in ELIGIBLE_ZONES:
            continue
        if (p.role or "").upper() not in ELIGIBLE_ROLES:
            continue
        if not p.text.strip():
            continue
        paragraphs_scanned += 1
        masked = masked_paragraph_text(p, mask_quotes=True)
        masked = _mask_protected_names(masked, protected_names)

        for m in WORD_RE.finditer(masked):
            surf = m.group(1)
            low = surf.lower()
            start, end = m.start(1), m.end(1)
            if _is_proper_noun_context(masked, start, end, surf):
                continue
            loc = {
                "part": p.part,
                "paragraph_index": p.index,
                "line": p.line,
                "section_id": p.section_id,
                "start": start,
                "end": end,
            }
            if low in lex.non_iupac:
                non_iupac_hits.append({
                    "loc": loc,
                    "surface": surf,
                    "iupac": preserve_surface_case(surf, lex.non_iupac[low]),
                    "excerpt": p.text[max(0, start - 25): min(len(p.text), end + 25)].strip(),
                })
                continue

            entry, eff_ev, repl_us, repl_uk = lex.classify_occurrence(masked, start, end, surf)
            if entry is None or eff_ev is None:
                continue
            eff_var = entry.variant
            if eff_var == "nv_guarded":
                eff_var = "us" if eff_ev == "strong_us" else ("uk" if eff_ev == "strong_uk" else "nv_guarded")
            occurrences.append({
                "loc": loc,
                "zone": zone,
                "family": entry.family,
                "axis": entry.axis,
                "surface": surf,
                "variant": eff_var,
                "evidence": eff_ev,
                "replacement_us": preserve_surface_case(surf, entry.us_form),
                "replacement_uk": preserve_surface_case(surf, entry.uk_ise_form if req_ukv == "ise" else entry.uk_oxford_form),
                "replacement_uk_oxford": preserve_surface_case(surf, entry.uk_oxford_form),
                "replacement_uk_ise": preserve_surface_case(surf, entry.uk_ise_form),
                "excerpt": p.text[max(0, start - 25): min(len(p.text), end + 25)].strip(),
            })

    strong_us_idx = [i for i, o in enumerate(occurrences) if o["evidence"] == "strong_us"]
    strong_uk_idx = [i for i, o in enumerate(occurrences) if o["evidence"] == "strong_uk"]
    shared_idx = [i for i, o in enumerate(occurrences) if o["evidence"] == "shared"]
    unresolved_idx = [i for i, o in enumerate(occurrences) if o["evidence"] == "unresolved"]

    dialect_status, recommended, min_edits = _resolve_auto_dialect(occurrences)
    observed = (
        "UNDETERMINED" if dialect_status == "UNDETERMINED"
        else ("US" if dialect_status == "CONSISTENT" and recommended == "us"
              else ("UK" if dialect_status == "CONSISTENT" else "MIXED"))
    )

    findings: list[dict] = []
    minority: list[int] = []

    # Check within-family drift for shared preference pairs (catalogue/catalog, grey/gray, acknowledgement/acknowledgment)
    pref_by_fam: dict[str, list[int]] = {}
    for i, o in enumerate(occurrences):
        if o["evidence"] == "shared" and o["axis"] != "ize":
            pref_by_fam.setdefault(o["family"], []).append(i)
    for fam, idxs in sorted(pref_by_fam.items()):
        variants_seen = {occurrences[i]["variant"] for i in idxs}
        if len(variants_seen) > 1:
            findings.append({
                "code": "SPELLING_VARIANT_DRIFT",
                "severity": "REVIEW",
                "loc": occurrences[idxs[0]]["loc"],
                "related": [occurrences[i]["loc"] for i in idxs[1:10]],
                "message": f"Within-family variant inconsistency in '{fam}' ({len(idxs)} occurrences).",
                "details": {"family": fam, "occurrence_indices": idxs[:10], "count": len(idxs)},
            })
        elif fam in spelling_prefs:
            pref_form = spelling_prefs[fam]
            bad = [i for i in idxs if occurrences[i]["surface"].lower() != pref_form]
            if bad:
                findings.append({
                    "code": "SPELLING_PROFILE_PREFERENCE",
                    "severity": "FAIL" if (target or submission_gate) else "REVIEW",
                    "loc": occurrences[bad[0]]["loc"],
                    "related": [occurrences[i]["loc"] for i in bad[1:10]],
                    "message": f"Profile prefers '{pref_form}' for family '{fam}' ({len(bad)} mismatch(es)).",
                    "details": {"family": fam, "preferred": pref_form, "occurrence_indices": bad[:10]},
                })

    # Check within-axis -ize / -ise mixing when spelling="uk" without uk_variant
    ize_idx = [i for i, o in enumerate(occurrences) if o["variant"] == "ize_shared"]
    ise_idx = [i for i, o in enumerate(occurrences) if o["variant"] == "uk_ise"]
    if ize_idx and ise_idx and (target == "uk" or target is None):
        findings.append({
            "code": "SPELLING_IZE_ISE_MIXED",
            "severity": "REVIEW",
            "loc": occurrences[ise_idx[0]]["loc"],
            "related": [occurrences[i]["loc"] for i in (ize_idx + ise_idx)[:10]],
            "message": f"Mixed -ize ({len(ize_idx)}) and -ise ({len(ise_idx)}) forms; choose Oxford-UK (-ize) or UK -ise consistently.",
            "details": {"ize_count": len(ize_idx), "ise_count": len(ise_idx)},
        })

    # Evaluate explicit target vs auto mode
    if target and target != "UNRESOLVED_MIXED":
        opp_idxs = []
        for i, o in enumerate(occurrences):
            entry = lex.entries.get(o["surface"].lower())
            if entry and lex.is_opposite_for_target(entry, target, effective_evidence=o["evidence"]):
                opp_idxs.append(i)
        minority = opp_idxs
        if opp_idxs:
            sev = "FAIL"
            by_surface = Counter(occurrences[i]["surface"].lower() for i in opp_idxs)
            findings.append({
                "code": "SPELLING_DIALECT_MISMATCH",
                "severity": sev,
                "loc": occurrences[opp_idxs[0]]["loc"],
                "related": [occurrences[i]["loc"] for i in opp_idxs[1:10]],
                "message": (
                    f"{len(opp_idxs)} spelling occurrence(s) conflict with target dialect '{target}': "
                    + ", ".join(f"{w} (x{c})" for w, c in by_surface.most_common(10))
                ),
                "details": {
                    "target_dialect": target,
                    "count": len(opp_idxs),
                    "by_surface": dict(by_surface),
                    "occurrence_indices": opp_idxs[:10],
                    "min_edits": min_edits,
                },
            })
    else:
        # Auto mode
        if dialect_status in ("MIXED", "UNRESOLVED_MIXED"):
            if recommended == "us":
                minority = [i for i, o in enumerate(occurrences) if o["variant"] in ("uk", "uk_ise")]
            elif recommended == "uk_oxford":
                minority = [i for i, o in enumerate(occurrences) if o["variant"] in ("us", "uk_ise")]
            elif recommended == "uk_ise":
                minority = [i for i, o in enumerate(occurrences) if o["variant"] in ("us", "ize_shared")]
            else:
                # Tie: report both candidate sides
                minority = sorted(strong_us_idx + strong_uk_idx)

            uk_summary = Counter(occurrences[i]["surface"].lower() for i in strong_uk_idx)
            us_summary = Counter(occurrences[i]["surface"].lower() for i in strong_us_idx)
            findings.append({
                "code": "SPELLING_DIALECT_UNRESOLVED_MIXED" if dialect_status == "UNRESOLVED_MIXED" else "SPELLING_DIALECT_MIXED",
                "severity": "REVIEW",
                "loc": occurrences[minority[0]]["loc"] if minority else None,
                "related": [occurrences[i]["loc"] for i in minority[1:10]],
                "message": (
                    f"Mixed UK/US spelling ({dialect_status}): "
                    f"UK={dict(uk_summary)} vs US={dict(us_summary)}; "
                    f"min_edits={min_edits}. Pass --dialect us|uk_oxford|uk_ise to enforce."
                ),
                "details": {
                    "dialect_status": dialect_status,
                    "recommended": recommended,
                    "min_edits": min_edits,
                    "uk_surfaces": dict(uk_summary),
                    "us_surfaces": dict(us_summary),
                    "oxford_ize_count": len(ize_idx),
                    "occurrence_indices": minority[:10],
                },
            })

    if non_iupac_hits:
        findings.append({
            "code": "NON_IUPAC_SPELLING",
            "severity": "REVIEW",
            "loc": non_iupac_hits[0]["loc"],
            "related": [h["loc"] for h in non_iupac_hits[1:10]],
            "message": f"{len(non_iupac_hits)} non-IUPAC spelling(s) detected (prefer sulfur/sulfate/sulfide in all dialects).",
            "details": {"count": len(non_iupac_hits), "examples": non_iupac_hits[:10]},
        })

    if any(f["severity"] == "FAIL" for f in findings):
        status = "FAIL"
    elif any(f["severity"] == "REVIEW" for f in findings):
        status = "REVIEW"
    else:
        status = "PASS"

    return {
        "schema_version": 1,
        "status": status,
        "findings": findings,
        "coverage": [f"paragraphs_scanned={paragraphs_scanned}", "3_dialect_model=us|uk_oxford|uk_ise"],
        "data": {
            "requested": req_raw,
            "uk_variant": req_ukv,
            "observed": observed,
            "dialect_status": dialect_status,
            "recommended": recommended,
            "min_edits": min_edits,
            "counts": {
                "strong_us": len(strong_us_idx),
                "strong_uk": len(strong_uk_idx),
                "shared": len(shared_idx),
                "unresolved": len(unresolved_idx),
            },
            "families": {
                "us": sorted({occurrences[i]["family"] for i in strong_us_idx}),
                "uk": sorted({occurrences[i]["family"] for i in strong_uk_idx}),
            },
            "occurrences": occurrences,
            "minority": minority,
            "non_iupac": non_iupac_hits,
        },
    }


def audit(
    path: str | Path,
    *,
    spelling: str = "auto",
    uk_variant: str | None = None,
    profile: dict | Path | None = None,
    submission_gate: bool = False,
) -> dict:
    doc = load_structured(path)
    cfg = load_profile_config(profile) if isinstance(profile, (str, Path)) else (profile or {})
    res = audit_document(doc, spelling=spelling, uk_variant=uk_variant, profile=cfg, submission_gate=submission_gate)
    res["file"] = str(path)
    return res


def main():
    ensure_utf8_stdio()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file", type=Path)
    ap.add_argument("--dialect", "--spelling", dest="dialect", choices=("auto", "us", "uk", "uk_oxford", "uk_ise"), default="auto")
    ap.add_argument("--uk-variant", choices=("ise", "ize"), default=None)
    ap.add_argument("--profile", type=Path, default=None)
    ap.add_argument("--submission-gate", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    res = audit(args.file, spelling=args.dialect, uk_variant=args.uk_variant, profile=args.profile, submission_gate=args.submission_gate)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        d = res["data"]
        print(f"Spelling consistency audit: {res['status']} — {args.file}")
        print(f"Observed: {d['observed']} ({d['dialect_status']}), recommended={d['recommended']}, min_edits={d['min_edits']}")
        for f in res["findings"]:
            print(f"[{f['severity']}] {f['code']}: {f['message']}")
    raise SystemExit(1 if res["status"] == "FAIL" else 0)


if __name__ == "__main__":
    main()
