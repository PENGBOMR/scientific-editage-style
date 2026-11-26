#!/usr/bin/env python3
"""Scan a manuscript for unresolved placeholders and suspicious undefined abbreviations."""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path
from manuscript_io import read_lines, iter_sectioned_lines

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

# Common terms that should not be reported as undefined abbreviations.
ABBR_ALLOW = {
    "DNA","RNA","ATP","ADP","ANOVA","ANCOVA","MANOVA","PCA","SEM","GLM","GLMM","GAM","RF","SVM",
    "RMSE","MAE","R2","AIC","BIC","CI","SD","SE","CV","GPS","GIS","SOC","TN","DOC","DON","DIN",
    "N2O","CO2","CH4","NH3","NO3","NH4","N","C","P","K","USA","US","UK","EU","IPCC","NASA",
}

DEF_PATTERNS = [
    re.compile(r"\b([A-Z][A-Za-z0-9+\- /]{2,80}?)\s*\(([A-Z][A-Z0-9\-]{1,12})\)"),
    re.compile(r"\b([A-Z][A-Z0-9\-]{1,12})\s*\(([A-Z][A-Za-z0-9+\- /]{2,80}?)\)"),
]
ABBR_RE = re.compile(r"\b[A-Z][A-Z0-9\-]{1,11}\b")


def audit(path: Path, check_abbreviations: bool = True):
    lines = read_lines(path)
    issues = []
    for lineno, section, line in iter_sectioned_lines(lines):
        for label, rx in PLACEHOLDER_PATTERNS:
            for m in rx.finditer(line):
                issues.append({"type": label, "line": lineno, "section": section, "match": m.group(0), "context": line.strip()})

    abbrev = {"defined": [], "possibly_undefined": []}
    if check_abbreviations:
        full = "\n".join(lines)
        defined = set()
        for rx in DEF_PATTERNS:
            for m in rx.finditer(full):
                # Definition may be either capture depending on pattern; detect uppercase-like capture.
                for g in m.groups():
                    if ABBR_RE.fullmatch(g.strip()):
                        defined.add(g.strip())
        seen = {}
        for lineno, section, line in iter_sectioned_lines(lines):
            for m in ABBR_RE.finditer(line):
                a = m.group(0)
                if a in ABBR_ALLOW or a in defined or len(a) == 1:
                    continue
                seen.setdefault(a, {"line": lineno, "section": section, "context": line.strip()})
        abbrev["defined"] = sorted(defined)
        abbrev["possibly_undefined"] = [{"abbr": a, **meta} for a, meta in sorted(seen.items())]
    return {"file": str(path), "placeholders": issues, "abbreviations": abbrev, "status": "PASS" if not issues else "FAIL"}


def main():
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
