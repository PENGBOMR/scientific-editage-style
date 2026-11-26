#!/usr/bin/env python3
"""Count words/characters by manuscript section and optionally compare with a profile limits JSON."""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path
from manuscript_io import read_lines, split_sections, canonical_heading

WORD_RE = re.compile(r"\b(?:[A-Za-z]+(?:[-'][A-Za-z]+)*|\d+(?:\.\d+)?)\b")
CJK_RE = re.compile(r"[\u3400-\u9fff]")


def count_text(text: str):
    return {"words": len(WORD_RE.findall(text)), "cjk_chars": len(CJK_RE.findall(text)), "characters": len(text)}


def _load_limits(limits_path: Path | None = None, profile_path: Path | None = None):
    if limits_path:
        return json.loads(limits_path.read_text(encoding="utf-8"))
    if profile_path:
        txt = profile_path.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"## Machine-readable limits\s*```json\s*(\{.*?\})\s*```", txt, re.S | re.I)
        if not m:
            raise ValueError("Project Profile has no '## Machine-readable limits' JSON block")
        return json.loads(m.group(1))
    return None


def audit(path: Path, limits_path: Path | None = None, profile_path: Path | None = None):
    lines = read_lines(path)
    sections = split_sections(lines)
    counts = {}
    for sec, rows in sections.items():
        body = "\n".join(line for _, line in rows if canonical_heading(line) is None)
        counts[sec] = count_text(body)
    all_text = "\n".join(lines)
    main_parts = []
    for sec, rows in sections.items():
        if sec in {"INTRODUCTION", "METHODS", "RESULTS", "DISCUSSION", "CONCLUSION"}:
            main_parts.extend(line for _, line in rows if canonical_heading(line) is None)
    counts["MAIN_TEXT"] = count_text("\n".join(main_parts))
    counts["TOTAL"] = count_text(all_text)
    result = {"file": str(path), "total": counts["TOTAL"], "sections": counts, "limits": [], "status": "PASS"}
    limits = _load_limits(limits_path, profile_path)
    if limits:
        for sec, spec in limits.get("sections", {}).items():
            actual = counts.get(sec.upper(), {"words": 0, "cjk_chars": 0})
            metric = spec.get("metric", "words")
            value = actual.get(metric, 0)
            passed = True
            if spec.get("max") is not None and value > spec["max"]:
                passed = False
            if spec.get("min") is not None and value < spec["min"]:
                passed = False
            result["limits"].append({"section": sec.upper(), "metric": metric, "value": value, "min": spec.get("min"), "max": spec.get("max"), "pass": passed})
        if any(not x["pass"] for x in result["limits"]):
            result["status"] = "FAIL"
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file", type=Path)
    ap.add_argument("--limits", type=Path, help="JSON file with section min/max limits")
    ap.add_argument("--profile", type=Path, help="Project Profile containing a Machine-readable limits JSON block")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    if args.limits and args.profile:
        ap.error("use either --limits or --profile, not both")
    result = audit(args.file, args.limits, args.profile)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Word-count audit: {result['status']} — {args.file}")
        print(f"TOTAL: {result['total']['words']} words; {result['total']['cjk_chars']} CJK chars")
        for sec, c in result["sections"].items():
            print(f"{sec:16s} {c['words']:6d} words {c['cjk_chars']:6d} CJK chars")
        for x in result["limits"]:
            tag = "PASS" if x["pass"] else "FAIL"
            print(f"[{tag}] {x['section']} {x['metric']}={x['value']} (min={x['min']}, max={x['max']})")
    raise SystemExit(0 if result["status"] == "PASS" else 1)

if __name__ == "__main__":
    main()
