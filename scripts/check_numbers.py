#!/usr/bin/env python3
"""Detect candidate cross-section numerical inconsistencies.

The checker intentionally does not decide scientific identity of estimands. It extracts
number-bearing claims and flags pairs across sections when their context is similar,
their measurement type/unit matches, but their values differ.
"""
from __future__ import annotations
import argparse
import json
import math
import re
from pathlib import Path
from manuscript_io import read_lines, iter_sectioned_lines, sentence_chunks

TARGET_SECTIONS = {"ABSTRACT", "RESULTS", "DISCUSSION", "CONCLUSION"}
NUM_RE = re.compile(r"(?<![A-Za-z0-9])([−-]?\d+(?:\.\d+)?)\s*(%|‰|Tg|Pg|Mg|kg|g|mg|ha|km²|km2|m²|m2|cm|mm|°C|K|yr|year|years|d|day|days)?\b")
P_RE = re.compile(r"\bp\s*(=|<|>|≤|≥)\s*([0-9]*\.?[0-9]+)", re.I)
N_RE = re.compile(r"\bn\s*=\s*(\d+)\b", re.I)
TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{2,}")
STOP = {"the","and","that","this","with","from","were","was","are","for","into","than","between","across","over","under","our","their","study","results","result","showed","shows","show","found","estimated","estimate","approximately","about","respectively","value","values"}


def context_tokens(text: str):
    t = re.sub(r"[−-]?\d+(?:\.\d+)?\s*(?:%|‰|Tg|Pg|Mg|kg|g|mg|ha|km²|km2|m²|m2|cm|mm|°C|K|yr|year|years|d|day|days)?", " ", text)
    return {x.lower() for x in TOKEN_RE.findall(t) if x.lower() not in STOP}


def jaccard(a, b):
    if not a or not b: return 0.0
    return len(a & b) / len(a | b)


def extract_claims(path: Path):
    lines = read_lines(path)
    claims = []
    for lineno, section, line in iter_sectioned_lines(lines):
        if section not in TARGET_SECTIONS:
            continue
        for sent in sentence_chunks(line) or ([line.strip()] if line.strip() else []):
            toks = context_tokens(sent)
            # p-values get a distinct measurement type
            for m in P_RE.finditer(sent):
                claims.append({"section": section, "line": lineno, "kind": "p", "operator": m.group(1), "value": float(m.group(2)), "unit": "p", "text": sent, "tokens": toks})
            for m in N_RE.finditer(sent):
                claims.append({"section": section, "line": lineno, "kind": "n", "operator": "=", "value": float(m.group(1)), "unit": "n", "text": sent, "tokens": toks})
            masked = P_RE.sub(" ", N_RE.sub(" ", sent))
            for m in NUM_RE.finditer(masked):
                raw, unit = m.group(1), m.group(2) or "unitless"
                try: val = float(raw.replace("−", "-"))
                except ValueError: continue
                # Years are frequently context rather than estimands; omit 1900-2099 unitless integers.
                if unit == "unitless" and val.is_integer() and 1900 <= val <= 2099:
                    continue
                claims.append({"section": section, "line": lineno, "kind": "number", "operator": "=", "value": val, "unit": unit, "text": sent, "tokens": toks})
    return claims


def audit(path: Path, similarity: float = 0.45, relative_tolerance: float = 1e-9):
    claims = extract_claims(path)
    conflicts = []
    seen = set()
    for i, a in enumerate(claims):
        for b in claims[i+1:]:
            if a["section"] == b["section"]: continue
            if a["kind"] != b["kind"] or a["unit"] != b["unit"]: continue
            sim = jaccard(a["tokens"], b["tokens"])
            if sim < similarity: continue
            same = math.isclose(a["value"], b["value"], rel_tol=relative_tolerance, abs_tol=1e-12) and a.get("operator") == b.get("operator")
            if same: continue
            key = (a["section"], a["line"], b["section"], b["line"], a["kind"], a["unit"])
            if key in seen: continue
            seen.add(key)
            conflicts.append({"similarity": round(sim, 3), "kind": a["kind"], "unit": a["unit"], "a": {k:v for k,v in a.items() if k != "tokens"}, "b": {k:v for k,v in b.items() if k != "tokens"}, "review": "Candidate conflict only: confirm that the two claims refer to the same estimand/population/time/depth before editing."})
    return {"file": str(path), "status": "REVIEW" if conflicts else "PASS", "claims_scanned": len(claims), "candidate_conflicts": conflicts, "similarity_threshold": similarity, "limitations": ["Semantic identity is approximated by shared context tokens; the script does not auto-select a correct value."]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file", type=Path)
    ap.add_argument("--similarity", type=float, default=0.45)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    result = audit(args.file, args.similarity)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Numerical consistency audit: {result['status']} — {args.file}")
        print(f"Claims scanned: {result['claims_scanned']}; candidate conflicts: {len(result['candidate_conflicts'])}")
        for x in result["candidate_conflicts"]:
            a, b = x["a"], x["b"]
            print(f"[REVIEW sim={x['similarity']}] {a['section']} line {a['line']}: {a['text']}")
            print(f"                         {b['section']} line {b['line']}: {b['text']}")
    # Candidate conflicts are review signals, not CI failures by default.
    raise SystemExit(0)

if __name__ == "__main__":
    main()
