#!/usr/bin/env python3
"""Scan a manuscript for unresolved placeholders and suspicious undefined abbreviations (V4.2.0).

V4.2.0 upgrades (backward compatible with V4.1 JSON keys):
- Zone-scoped abbreviation scanning: scans abstract, main, methods, legends, tables;
  excludes references, data_avail, code_avail, acknowledgements, contributions, competing, title_page.
  (Hard placeholders such as [ADD DOI] are still scanned in References.)
- Masks URLs, DOIs, and email addresses BEFORE placeholder & abbreviation tokenization
  (eliminating BAMS-D-11- and WAF-D-21- DOI-fragment false positives).
- Excludes FLUXNET/AmeriFlux site codes (e.g. AU-ASM) and trailing-hyphen fragments (AU-).
- Separate Abstract vs Main definition scopes (Nature/journal standard).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from manuscript_io import ensure_utf8_stdio, iter_sectioned_lines, read_lines

PLACEHOLDER_PATTERNS = [
    ("TODO", re.compile(r"\bTODO\b", re.I)),
    ("FIXME", re.compile(r"\bFIXME\b", re.I)),
    ("TBD", re.compile(r"\bTBD\b", re.I)),
    ("QUESTION_MARKS", re.compile(r"\?{2,}")),
    ("BRACKET_PLACEHOLDER", re.compile(r"\[(?:INSERT|ADD|CHECK|VERIFY|CITATION|REF|REFERENCE|FIGURE|TABLE|VALUE|NUMBER)[^\]]*\]", re.I)),
    ("ANGLE_PLACEHOLDER", re.compile(r"<(?:INSERT|ADD|CHECK|VERIFY|VALUE|TEXT|CITATION)[^>]*>", re.I)),
    # Conservative XX rule: standalone X/XX/XXX tokens, not X-ray or variable subscripts.
    ("XX_TOKEN", re.compile(r"(?<![A-Za-z0-9_])X{2,}(?![A-Za-z0-9_])", re.I)),
    ("EMPTY_CITATION", re.compile(r"\((?:citation|cite|ref(?:erence)?)\s*needed\)", re.I)),
]

URL_RE = re.compile(r"(?i)\b(?:https?://|ftp://|www\.)[^\s<>\"“”]+")
DOI_RE = re.compile(r"(?i)(?<![\w.])(?:doi:\s*)?10\.[0-9]{4,9}/[^\s<>\"“”]+")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
# FLUXNET / AmeriFlux site IDs (e.g. AU-ASM, US-Ha1, DE-Hai)
SITE_CODE_RE = re.compile(r"(?<![\w-])(?:[A-Z]{2})-[A-Za-z0-9]{3}(?![\w-])")
JOURNAL_MS_ID_RE = re.compile(r"^[A-Z]{2,6}-D-\d{2}-?$")

ISO_COUNTRY_PREFIXES = {
    "AR", "AT", "AU", "BE", "BR", "BW", "CA", "CG", "CH", "CL", "CN", "CZ", "DE", "DK",
    "ES", "FI", "FR", "GB", "GF", "GH", "GL", "GR", "HU", "ID", "IE", "IL", "IN", "IS",
    "IT", "JP", "KR", "MX", "MY", "NL", "NO", "NZ", "PA", "PE", "PL", "PT", "RU", "SD",
    "SE", "SG", "SJ", "SK", "SN", "TH", "TW", "UK", "US", "ZA", "ZM",
}

ABBR_ALLOW = {
    "DNA", "RNA", "ATP", "ADP", "ANOVA", "ANCOVA", "MANOVA", "PCA", "SEM", "GLM", "GLMM", "GAM", "RF", "SVM",
    "RMSE", "MAE", "R2", "AIC", "BIC", "CI", "SD", "SE", "CV", "GPS", "GIS", "SOC", "TN", "DOC", "DON", "DIN",
    "N2O", "CO2", "CH4", "NH3", "NO3", "NH4", "N", "C", "P", "K", "USA", "US", "UK", "EU", "IPCC", "NASA",
    "NOAA", "MODIS", "ERA5", "IQR", "OLS", "EIV", "UTC", "GMT", "SI", "URL", "DOI", "PDF", "CSV", "JSON",
    "II", "III", "IV", "VI", "VII", "VIII", "IX", "XI", "XII",
}

DEF_PATTERNS = [
    re.compile(r"\b([A-Za-z][A-Za-z0-9+\- /]{2,80}?)\s*\(([A-Z][A-Z0-9\-]{1,11})\)"),
    re.compile(r"\b([A-Z][A-Z0-9\-]{1,11})\s*\(([A-Za-z][A-Za-z0-9+\- /]{2,80}?)\)"),
]
# Full hyphen-chain uppercase token (prevents partial fragments like "AU-" or "BAMS-D-11-")
ABBR_RE = re.compile(r"(?<![\w-])[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*(?![\w-])")

EXCLUDED_ABBR_ZONES = {
    "TITLE", "AUTHORS", "AFFILIATION", "CORRESPONDENCE", "FRONT_LABEL", "FRONT_MATTER",
    "TITLE_PAGE", "REFERENCES", "REFERENCE", "DATA_AVAIL", "DATA_AVAILABILITY",
    "CODE_AVAIL", "CODE_AVAILABILITY", "ACKNOWLEDGMENTS", "ACKNOWLEDGEMENTS",
    "CONTRIBUTIONS", "AUTHOR_CONTRIBUTIONS", "COMPETING", "COMPETING_INTERESTS",
    "FUNDING", "GRAPHICAL_ABSTRACT", "SUPPLEMENTARY_INFORMATION", "BACK_MATTER",
}
ELIGIBLE_ABBR_ZONES = {
    "ABSTRACT", "INTRODUCTION", "MAIN", "METHODS", "RESULTS", "DISCUSSION", "CONCLUSION",
    "PROSE", "LEGENDS", "CAPTION", "TABLES", "TABLE_CELL", "UNKNOWN",
}


def _trim_url_span(span: str) -> str:
    while span and span[-1] in ".,;:!?'’":
        span = span[:-1]
    while span and span[-1] == ")" and span.count("(") < span.count(")"):
        span = span[:-1]
    while span and span[-1] == "]" and span.count("[") < span.count("]"):
        span = span[:-1]
    return span


def _mask_urls_and_dois(line: str) -> tuple[str, int]:
    masked = line
    count = 0

    def _sub(rx, txt):
        nonlocal count
        def _repl(m):
            nonlocal count
            raw = m.group(0)
            core = _trim_url_span(raw)
            tail = raw[len(core):]
            count += 1
            return " ⟦URL⟧" + tail
        return rx.sub(_repl, txt)

    masked = _sub(URL_RE, masked)
    masked = _sub(DOI_RE, masked)
    masked = _sub(EMAIL_RE, masked)
    return masked, count


def _is_site_code(tok: str, line: str, start: int, end: int, site_ids: set[str]) -> bool:
    if tok in site_ids:
        return True
    if not SITE_CODE_RE.fullmatch(tok):
        return False
    prefix = tok.split("-", 1)[0]
    if prefix not in ISO_COUNTRY_PREFIXES:
        return False
    # Context check OR strict Fluxnet 2-letter ISO + 3-char code pattern
    ctx = line[max(0, start - 40): min(len(line), end + 40)].lower()
    if re.search(r"\b(?:site|sites|tower|towers|station|stations|fluxnet|ameriflux|ozflux|icos)\b", ctx):
        return True
    # Also exclude pure 2-letter ISO country + 3-letter/digit site code like AU-ASM, US-Ha1
    if len(tok) == 6 and tok[2] == "-" and tok[3:].isalnum():
        return True
    return False


def _iter_rows_for_audit(path: Path) -> tuple[list[tuple[int, str, str, str]], set[str]]:
    """Return list of (lineno, zone_upper, raw_text, masked_text) using structured loader."""
    try:
        from manuscript_io import load_structured, masked_paragraph_text, paragraph_zone
        doc = load_structured(path)
        rows = []
        excluded_seen = set()
        for p in doc.paragraphs:
            zone = paragraph_zone(p).upper()
            if zone in EXCLUDED_ABBR_ZONES:
                excluded_seen.add(zone)
            rows.append((p.line or p.index, zone, p.text, masked_paragraph_text(p)))
        if rows:
            return rows, excluded_seen
    except Exception:
        pass

    lines = read_lines(path)
    rows = []
    excluded_seen = set()
    cur_back = None
    for lineno, section, line in iter_sectioned_lines(lines):
        low = re.sub(r"^\s*#+\s*", "", line).strip().lower().rstrip(":")
        if low in {"data availability", "data availability statement"}:
            cur_back = "DATA_AVAIL"
        elif low in {"code availability", "code availability statement"}:
            cur_back = "CODE_AVAIL"
        elif low in {"acknowledgements", "acknowledgments"}:
            cur_back = "ACKNOWLEDGEMENTS"
        elif low in {"author contributions", "competing interests", "additional information"}:
            cur_back = "BACK_MATTER"
        elif low in {"figure legends", "figures", "tables"} or re.match(r"^(?:supplementary\s+)?(?:fig(?:ure)?\.?|table)\s*\d+\s*[|.:]", low):
            cur_back = "LEGENDS"
        elif section in {"ABSTRACT", "INTRODUCTION", "METHODS", "RESULTS", "DISCUSSION", "CONCLUSION"}:
            cur_back = None
        zone = cur_back if cur_back else section
        if zone in EXCLUDED_ABBR_ZONES:
            excluded_seen.add(zone)
        rows.append((lineno, zone, line, line))
    return rows, excluded_seen


def audit(path: Path, check_abbreviations: bool = True, *, profile: dict | None = None):
    p = Path(path)
    rows, excluded_zones = _iter_rows_for_audit(p)
    site_ids = set(profile.get("site_ids", []) if isinstance(profile, dict) else [])
    abbr_ignore = set(profile.get("abbreviation_ignore", []) if isinstance(profile, dict) else [])
    allow = ABBR_ALLOW | abbr_ignore

    issues = []
    masked_count = 0
    masked_rows: list[tuple[int, str, str]] = []

    for lineno, zone, raw_line, pre_masked in rows:
        mline, mc = _mask_urls_and_dois(pre_masked)
        _, mc_raw = _mask_urls_and_dois(raw_line)
        masked_count += max(mc, mc_raw)
        masked_rows.append((lineno, zone, mline))
        # Hard placeholders are scanned across ALL zones including References (e.g. [ADD DOI])
        raw_url_masked, _ = _mask_urls_and_dois(raw_line)
        for label, rx in PLACEHOLDER_PATTERNS:
            for m in rx.finditer(raw_url_masked):
                issues.append({
                    "type": label,
                    "line": lineno,
                    "section": zone,
                    "match": m.group(0),
                    "context": raw_line.strip(),
                })

    abbrev = {"defined": [], "possibly_undefined": []}
    if check_abbreviations:
        # Collect definitions per paragraph (never crossing paragraph boundaries),
        # tracking Abstract scope vs Main scope separately.
        defined_abstract: set[str] = set()
        defined_main: set[str] = set()
        for _, zone, mline in masked_rows:
            if zone in EXCLUDED_ABBR_ZONES:
                continue
            target_set = defined_abstract if zone == "ABSTRACT" else defined_main
            for rx in DEF_PATTERNS:
                for m in rx.finditer(mline):
                    for g in m.groups():
                        cand = g.strip()
                        if 2 <= len(cand) <= 12 and ABBR_RE.fullmatch(cand):
                            target_set.add(cand)

        defined_all = defined_abstract | defined_main
        seen: dict[str, dict] = {}
        for lineno, zone, mline in masked_rows:
            if zone in EXCLUDED_ABBR_ZONES:
                continue
            scope_defined = defined_abstract if zone == "ABSTRACT" else defined_main
            for m in ABBR_RE.finditer(mline):
                a = m.group(0)
                if len(a) < 2 or len(a) > 12:
                    continue
                if a.endswith("-") or JOURNAL_MS_ID_RE.fullmatch(a):
                    continue
                if a in allow or a in scope_defined or (zone in ("LEGENDS", "CAPTION", "TABLES", "TABLE_CELL") and a in defined_all):
                    continue
                if _is_site_code(a, mline, m.start(), m.end(), site_ids):
                    continue
                # Skip pure digits or short Roman numerals/units
                if a.isdigit():
                    continue
                seen.setdefault(a, {"line": lineno, "section": zone, "context": mline.strip()})

        abbrev["defined"] = sorted(defined_all)
        abbrev["possibly_undefined"] = [{"abbr": a, **meta} for a, meta in sorted(seen.items())]

    return {
        "file": str(p),
        "placeholders": issues,
        "abbreviations": abbrev,
        "excluded_zones": sorted(excluded_zones),
        "masked_tokens": masked_count,
        "status": "PASS" if not issues else "FAIL",
    }


def main():
    ensure_utf8_stdio()
    ap = argparse.ArgumentParser()
    ap.add_argument("file", type=Path)
    ap.add_argument("--no-abbreviations", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    result = audit(args.file, not args.no_abbreviations)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Placeholder audit: {result['status']} — {args.file}")
        for x in result["placeholders"]:
            print(f"[{x['type']}] line {x['line']} ({x['section']}): {x['context']}")
        ua = result["abbreviations"]["possibly_undefined"]
        if ua:
            print("\nPossibly undefined abbreviations (review, not hard failures):")
            for x in ua:
                print(f"- {x['abbr']} first seen line {x['line']} ({x['section']}): {x['context']}")
    raise SystemExit(1 if result["placeholders"] else 0)


if __name__ == "__main__":
    main()
