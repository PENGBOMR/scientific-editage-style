#!/usr/bin/env python3
"""Heuristic author-year citation ↔ reference-list integrity checker.

Deterministic scope:
- extracts common parenthetical and narrative author-year citations;
- extracts first-author/year keys from the References section;
- reports cited-not-listed, listed-not-cited, and surname/year mismatches.

This is not a bibliography parser and must not auto-repair metadata.
"""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path
from manuscript_io import read_lines, split_sections

YEAR = r"(?:19|20)\d{2}[a-z]?"
# Covers Smith (2020), Smith et al. (2020), Smith and Jones (2020), Smith & Jones (2020)
NARRATIVE_RE = re.compile(rf"\b([A-Z][A-Za-z'’\-]+)(?:\s+et\s+al\.|\s+(?:and|&)\s+[A-Z][A-Za-z'’\-]+)?\s*\(({YEAR})\)")
PAREN_BLOCK_RE = re.compile(r"\(([^()]*?(?:19|20)\d{2}[a-z]?[^()]*)\)")
PAREN_ITEM_RE = re.compile(rf"(?:^|[;,]\s*)([A-Z][A-Za-z'’\-]+)(?:\s+et\s+al\.|\s+(?:and|&)\s+[A-Z][A-Za-z'’\-]+)?\s*,?\s*({YEAR})")
# Reference entry first surname + a year somewhere soon after author block.
REF_RE = re.compile(rf"^\s*([A-Z][A-Za-z'’\-]+)\b.{{0,220}}?\b({YEAR})\b")


def norm_author(s: str) -> str:
    return s.lower().replace("’", "'").strip()


def extract_citations(lines):
    found = []
    for lineno, line in enumerate(lines, 1):
        # Skip likely reference-list lines later by caller if desired.
        for m in NARRATIVE_RE.finditer(line):
            found.append({"author": norm_author(m.group(1)), "author_display": m.group(1), "year": m.group(2), "line": lineno, "context": line.strip(), "form": "narrative"})
        for block in PAREN_BLOCK_RE.finditer(line):
            content = block.group(1)
            for m in PAREN_ITEM_RE.finditer(content):
                found.append({"author": norm_author(m.group(1)), "author_display": m.group(1), "year": m.group(2), "line": lineno, "context": line.strip(), "form": "parenthetical"})
    # de-duplicate exact occurrence key
    uniq = {}
    for x in found:
        uniq[(x["author"], x["year"], x["line"], x["form"])] = x
    return list(uniq.values())


def extract_references(reference_rows):
    refs = []
    # Combine wrapped lines until a new line looks like a reference start.
    entries = []
    current = ""
    current_line = None
    for lineno, line in reference_rows:
        s = line.strip()
        if not s:
            continue
        if re.match(r"^#{1,6}\s", s) or s.lower() in {"references", "literature cited", "bibliography", "参考文献"}:
            continue
        starts = bool(re.match(r"^[A-Z][A-Za-z'’\-]+(?:,|\s+[A-Z]\.)", s))
        if starts and current:
            entries.append((current_line, current))
            current, current_line = s, lineno
        else:
            if current:
                current += " " + s
            else:
                current, current_line = s, lineno
    if current:
        entries.append((current_line, current))

    for lineno, entry in entries:
        m = REF_RE.search(entry)
        if m:
            refs.append({"author": norm_author(m.group(1)), "author_display": m.group(1), "year": m.group(2), "line": lineno, "entry": entry})
    return refs


def audit(path: Path):
    lines = read_lines(path)
    sections = split_sections(lines)
    ref_rows = sections.get("REFERENCES", [])
    if not ref_rows:
        return {"file": str(path), "status": "BLOCKED", "reason": "No References section detected", "citations": [], "references": [], "cited_not_listed": [], "listed_not_cited": [], "author_year_mismatches": []}

    # Only scan material before references for citations.
    first_ref_line = ref_rows[0][0]
    citations = extract_citations(lines[: max(first_ref_line - 1, 0)])
    refs = extract_references(ref_rows)

    ckeys = {(x["author"], x["year"]) for x in citations}
    rkeys = {(x["author"], x["year"]) for x in refs}
    cited_not_listed = [x for x in citations if (x["author"], x["year"]) not in rkeys]
    listed_not_cited = [x for x in refs if (x["author"], x["year"]) not in ckeys]

    years_by_c_author = {}
    years_by_r_author = {}
    for a, y in ckeys: years_by_c_author.setdefault(a, set()).add(y)
    for a, y in rkeys: years_by_r_author.setdefault(a, set()).add(y)
    mismatches = []
    for a in sorted(set(years_by_c_author) & set(years_by_r_author)):
        if years_by_c_author[a].isdisjoint(years_by_r_author[a]):
            mismatches.append({"author": a, "cited_years": sorted(years_by_c_author[a]), "reference_years": sorted(years_by_r_author[a])})

    status = "PASS" if not cited_not_listed and not listed_not_cited and not mismatches else "FAIL"
    return {"file": str(path), "status": status, "citations": citations, "references": refs, "cited_not_listed": cited_not_listed, "listed_not_cited": listed_not_cited, "author_year_mismatches": mismatches, "limitations": ["Author-year heuristic; complex corporate authors, numeric citation styles, and unusual reference layouts need manual review."]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file", type=Path)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    result = audit(args.file)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Citation audit: {result['status']} — {args.file}")
        if result["status"] == "BLOCKED":
            print(result["reason"])
        else:
            for x in result["cited_not_listed"]:
                print(f"[CITED NOT LISTED] {x['author_display']} {x['year']} line {x['line']}: {x['context']}")
            for x in result["listed_not_cited"]:
                print(f"[LISTED NOT CITED] {x['author_display']} {x['year']} reference line {x['line']}")
            for x in result["author_year_mismatches"]:
                print(f"[YEAR MISMATCH] {x['author']}: cited={x['cited_years']} refs={x['reference_years']}")
    raise SystemExit(0 if result["status"] == "PASS" else 1)

if __name__ == "__main__":
    main()
