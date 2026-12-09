#!/usr/bin/env python3
"""Diagnose potential generic-AI prose markers, word-scale pitfalls, and polish regressions (V4.1).

No AI authorship determination; all findings require contextual language judgment.
No text is modified. En dashes in C–N, N–P, 0–100 cm are NOT flagged as em dashes.
V4.1 upgrades:
- Stops scanning at References / Bibliography heading and skips Word field/citation display text.
- Uses shared domain-generic lexicon (references/v41_word_scale_lexicon.json) with sense guards.
- Removes ecology false positives ('landscape of', 'in conclusion').
- Adds word-scale checks: sense-guarded AI buzzwords, stacked hedges, unverified 'significantly',
  bare 'This/It + verb' openings, phrase bloat, coined compounds, internal code tokens, and
  apology/reviewer-patch leakage.
- Supports --before <orig> delta comparison mode (also used by v3_pipeline.py).
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
from zipfile import ZipFile
from lxml import etree

from _shared import load_style_ownership
from ooxml_projection import URI as W, W as W_BR, NS, own_elements
from word_scale_policy import split_sentences_with_offsets

ROOT = Path(__file__).resolve().parents[1]
LEXICON_PATH = ROOT / "references" / "v41_word_scale_lexicon.json"
LEXICON = json.loads(LEXICON_PATH.read_text(encoding="utf-8")) if LEXICON_PATH.exists() else {}
STYLE_OWNERSHIP = load_style_ownership()
# Stage 2 delta-owned types per _shared/style_ownership.json: pre-existing standalone hits
# are emitted as non-gating INFO residual_upstream; delta introductions block!
DELTA_OWNED_TYPES = {
    "ai_buzzword": "ai.buzzword",
    "sense_guarded_ai_word": "ai.buzzword",
    "em_dash": "ai.em_dash_density",
    "coined_compound": "ai.coined_compound",
}

REF_HEADINGS = {"references", "literature cited", "bibliography", "reference list", "works cited", "参考文献", "参考文献目录"}

UNAMBIGUOUS_BUZZ = set(LEXICON.get("unambiguous_ai_buzzwords", []))
SENSE_GUARDED_BUZZ = set(LEXICON.get("sense_guarded_ai_words", []))
SENSE_GUARDS = {k: re.compile(v, re.I) for k, v in LEXICON.get("sense_guards", {}).items()}
STACKED_HEDGE_RES = [re.compile(p, re.I) for p in LEXICON.get("stacked_hedge_patterns", [])]
OVERCLAIM_ABS_RES = [re.compile(p, re.I) for p in LEXICON.get("overclaim_absolute_patterns", [])]
APOLOGY_PATCH_RES = [re.compile(p, re.I) for p in LEXICON.get("apology_or_patch_patterns", [])]
PHRASE_BLOAT_RES = {k: re.compile(v, re.I) for k, v in LEXICON.get("phrase_bloat_patterns", {}).items()}

COINED_SUFFIXES = LEXICON.get("coined_compound_suffixes", [])
COINED_COMPOUND_RE = (
    re.compile(r"\b[a-z]{3,}-(?:" + "|".join(re.escape(s) for s in COINED_SUFFIXES) + r")\b", re.I)
    if COINED_SUFFIXES
    else None
)
DOMAIN_SAFE_COMPOUNDS = {w.lower() for w in LEXICON.get("domain_safe_compounds", [])}
UNDERSCORE_CODE_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+\b")
BARE_DEMO_RE = re.compile(
    r"^(?:This|It)\s+(?:is|was|are|were|shows?|showed|indicates?|indicated|suggests?|suggested|demonstrates?|demonstrated|prevents?|prevented|reflects?|reflected|implies?|implied|highlights?|highlighted|reveals?|revealed|leads?|led|explains?|explained|causes?|caused|creates?|created|enables?|enabled|allows?|allowed|makes?|made)\b"
)
STAT_SUPPORT_RE = re.compile(
    r"\b(?:p\s*[<=>≤≥]|anova|t-test|f-test|chi-square|statistically|tukey|lsd|kruskal|wilcoxon|mann-whitney|permutation|bootstrap|ci\b|confidence\s+interval|r\s*[²2]\s*=)",
    re.I,
)
WORD_SCAN_RE = re.compile(r"\b[a-z]+(?:-[a-z]+)?\b", re.I)

HIGH_SEVERITY_TYPES = {
    "em_dash",
    "range_syntax_error_P013",
    "ai_buzzword",
    "stacked_hedge",
    "overclaim_absolute",
    "apology_or_reviewer_patch",
    "internal_code_token",
}


def _plain_prose_text(pnode) -> str:
    """Extract paragraph prose excluding deleted text, nested textboxes, and Word fields/citation containers."""
    out = []
    field_depth = 0
    for el in own_elements(pnode):
        if el.tag == W_BR + "fldChar":
            ft = el.get(W_BR + "fldCharType")
            if ft == "begin":
                field_depth += 1
            elif ft == "end":
                field_depth = max(0, field_depth - 1)
            continue
        if el.tag != W_BR + "t":
            continue
        if field_depth > 0:
            continue
        ancestors = list(el.iterancestors())
        if any(a.tag in (W_BR + "del", W_BR + "moveFrom", W_BR + "fldSimple", W_BR + "sdt") for a in ancestors):
            continue
        out.append(el.text or "")
    return "".join(out)


def paragraphs(path):
    p = Path(path)
    if p.suffix.lower() == ".docx":
        with ZipFile(p) as z:
            root = etree.fromstring(z.read("word/document.xml"))
        raw_paras = [_plain_prose_text(pnode) for pnode in root.xpath(".//w:body//w:p", namespaces=NS)]
    else:
        raw_paras = [line.strip() for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]

    # Stop at References / Bibliography heading
    kept = []
    for txt in raw_paras:
        if txt.strip().lower().rstrip(":：").strip() in REF_HEADINGS:
            break
        kept.append(txt)
    return kept


def scan_paragraphs(paras, level="STRICT"):
    findings = []
    transitions = Counter()
    cliches = {
        "generic_significance_claim": r"\b(?:plays? (?:a |an )?(?:crucial|critical|pivotal|vital) role|provides? valuable insights|offers? new insights|is of paramount importance)\b",
        "stock_meta_prose": r"\b(?:it is important to note that|it is worth noting that|it is not difficult to find that|in today.s rapidly evolving|this study sheds light on)\b",
        "generic_research_hype": r"\b(?:groundbreaking|revolutionary|unprecedented|transformative|a wealth of|delve(?:s|d)? into)\b",
        "figurative_flourish": r"\b(?:unlock(?:s|ing|ed)? the potential|paves? the way|a cornerstone of|opens? new avenues|at the heart of)\b",
        "range_syntax_error_P013": r"\b(?:(?:between|from)\s+[-+]?\d[\d.,]*\s*[–\-~]\s*[-+]?\d|between\s+[-+]?\d[\d.,]*\s+to\s+[-+]?\d|from\s+[-+]?\d[\d.,]*\s+and\s+[-+]?\d)",
        "han_word_usage_caution": r"\b(?:during the (?:period|course) of|by means of|different (?:than|with)|correlated to|associated to|small in size|rectangular in shape|reason why)\b",
    }

    for i, p in enumerate(paras):
        if not p.strip():
            continue
        if p.strip().lower().rstrip(":：").strip() in REF_HEADINGS:
            break

        for m in re.finditer("—", p):
            findings.append({
                "paragraph": i,
                "type": "em_dash",
                "excerpt": p[max(0, m.start() - 35) : m.end() + 35],
                "severity": "review",
                "why": "B-class human baseline has 0.12 em dashes/1k words. Replace with comma, parenthesis, or clause boundary unless essential. Do not change scientific en dashes (–).",
            })

        if level == "OFF":
            continue

        for code, pat in cliches.items():
            for m in re.finditer(pat, p, re.I):
                findings.append({
                    "paragraph": i,
                    "type": code,
                    "excerpt": p[max(0, m.start() - 30) : m.end() + 30],
                    "severity": "review",
                    "why": "Check against A/B/C corpus rules; replace at word/short-phrase scale only if demonstrably weak.",
                })

        # Sense-guarded AI buzzwords (unambiguous + unguarded domain-sensitive)
        seen_buzz_in_p = set()
        for m in WORD_SCAN_RE.finditer(p):
            w = m.group(0).lower()
            if w in seen_buzz_in_p:
                continue
            if w in UNAMBIGUOUS_BUZZ:
                seen_buzz_in_p.add(w)
                findings.append({
                    "paragraph": i,
                    "type": "ai_buzzword",
                    "token": w,
                    "excerpt": p[max(0, m.start() - 25) : m.end() + 25],
                    "severity": "review",
                    "why": f"Unambiguous AI-style buzzword '{w}'; consider a plain workhorse scientific verb/adjective.",
                })
            elif w in SENSE_GUARDED_BUZZ:
                guard = SENSE_GUARDS.get(w)
                if not (guard and guard.search(p)):
                    seen_buzz_in_p.add(w)
                    findings.append({
                        "paragraph": i,
                        "type": "sense_guarded_ai_word",
                        "token": w,
                        "excerpt": p[max(0, m.start() - 25) : m.end() + 25],
                        "severity": "low",
                        "why": f"'{w}' can be domain-specific; keep if technical, otherwise simplify to plain wording.",
                    })

        # Stacked hedges, overclaim absolutes, apologetic / reviewer-patch leaks
        for rx in STACKED_HEDGE_RES:
            for m in rx.finditer(p):
                findings.append({
                    "paragraph": i,
                    "type": "stacked_hedge",
                    "excerpt": p[max(0, m.start() - 20) : m.end() + 25],
                    "severity": "review",
                    "why": "Stacked timid hedge (e.g., 'may potentially'); keep a single calibrated modal.",
                })
        for rx in OVERCLAIM_ABS_RES:
            for m in rx.finditer(p):
                findings.append({
                    "paragraph": i,
                    "type": "overclaim_absolute",
                    "excerpt": p[max(0, m.start() - 20) : m.end() + 25],
                    "severity": "review",
                    "why": "Absolute overclaim phrasing; calibrate to evidence strength.",
                })
        for rx in APOLOGY_PATCH_RES:
            for m in rx.finditer(p):
                findings.append({
                    "paragraph": i,
                    "type": "apology_or_reviewer_patch",
                    "excerpt": p[max(0, m.start() - 20) : m.end() + 25],
                    "severity": "review",
                    "why": "Apologetic or reviewer-patch prose should not appear in manuscript body.",
                })

        # Word-scale phrase bloat
        for bname, rx in PHRASE_BLOAT_RES.items():
            for m in rx.finditer(p):
                findings.append({
                    "paragraph": i,
                    "type": "phrase_bloat",
                    "subtype": bname,
                    "excerpt": p[max(0, m.start() - 20) : m.end() + 25],
                    "severity": "low",
                    "why": f"Short-phrase bloat ({bname}); check whether a direct 1-2 word form is cleaner.",
                })

        # Coined hyphenated compounds & internal code tokens
        if COINED_COMPOUND_RE:
            for m in COINED_COMPOUND_RE.finditer(p):
                cand = m.group(0).lower()
                if cand not in DOMAIN_SAFE_COMPOUNDS:
                    findings.append({
                        "paragraph": i,
                        "type": "coined_compound",
                        "token": cand,
                        "excerpt": p[max(0, m.start() - 20) : m.end() + 25],
                        "severity": "low",
                        "why": f"Potentially coined hyphenated compound '{cand}'; unpack into plain modifier + noun unless standard in field.",
                    })
        for m in UNDERSCORE_CODE_RE.finditer(p):
            findings.append({
                "paragraph": i,
                "type": "internal_code_token",
                "token": m.group(0),
                "excerpt": p[max(0, m.start() - 20) : m.end() + 25],
                "severity": "review",
                "why": "Internal underscore identifier in prose; replace with plain scientific name.",
            })

        # Sentence-level diagnostics: unverified 'significantly' & bare 'This/It + verb'
        for _, _, sent in split_sentences_with_offsets(p):
            st = sent.strip()
            if re.search(r"\bsignificantly\b", st, re.I) and not STAT_SUPPORT_RE.search(st):
                findings.append({
                    "paragraph": i,
                    "type": "unverified_significantly",
                    "excerpt": st[:120],
                    "severity": "review",
                    "why": "P001/Nature red line: 'significantly' without statistical test context in sentence; verify test or use 'strongly/markedly/substantially'.",
                })
            if level == "STRICT" and BARE_DEMO_RE.match(st):
                findings.append({
                    "paragraph": i,
                    "type": "bare_demonstrative_opening",
                    "excerpt": st[:100],
                    "severity": "low",
                    "why": "Bare 'This/It + verb' opening; a 1-word summary noun ('This decline...', 'This mismatch...') often removes referent ambiguity.",
                })

        m = re.match(r"^(However|Moreover|Furthermore|Additionally|Importantly|Notably|Overall|Taken together|Crucially|Intriguingly)[,\s]", p, re.I)
        if m:
            transitions[m.group(1).lower()] += 1
            if level == "STRICT":
                findings.append({
                    "paragraph": i,
                    "type": "formulaic_paragraph_opening",
                    "excerpt": p[:100],
                    "severity": "low",
                    "why": "Confirm the transition carries a real contrast or progression; B-class human paragraphs open with direct domain subjects 64%–86% of the time.",
                })

    if level != "OFF":
        for label, n in transitions.items():
            if n >= 3:
                findings.append({
                    "paragraph": None,
                    "type": "repeated_transition",
                    "excerpt": f"{label}: {n} paragraph openings",
                    "severity": "review",
                    "why": "Check whether paragraph openings have become formulaic.",
                })

    # Tag Stage-1-owned style rules per _shared/style_ownership.json so standalone Stage 2
    # surfaces pre-existing upstream hits as non-gating INFO residual_upstream (delta-only gating).
    rules_map = STYLE_OWNERSHIP.get("rules", {})
    for f in findings:
        rule_id = DELTA_OWNED_TYPES.get(f.get("type"))
        if rule_id and rules_map.get(rule_id, {}).get("stage2") == "delta":
            f["ownership_rule"] = rule_id
            f["ownership_mode"] = "delta"
            f["residual_upstream"] = True
            f["severity"] = "INFO"
    return findings


def diff_findings(before_findings: list[dict], after_findings: list[dict]) -> dict:
    """Compare style diagnostics before vs after polishing using multiset keys."""
    def _key(f: dict) -> tuple:
        return (f.get("paragraph"), f.get("type"), f.get("token", f.get("subtype", "")), f.get("excerpt", "")[:40])

    c_before = Counter(_key(f) for f in before_findings)
    c_after = Counter(_key(f) for f in after_findings)

    # Also compute count delta by (paragraph, type) so minor context shifts around an existing finding
    # aren't misclassified as a brand-new regression
    pt_before = Counter((f.get("paragraph"), f.get("type")) for f in before_findings)
    pt_after = Counter((f.get("paragraph"), f.get("type")) for f in after_findings)

    introduced = []
    seen_delta = Counter()
    for f in after_findings:
        pt = (f.get("paragraph"), f.get("type"))
        if pt_after[pt] > pt_before[pt] and seen_delta[pt] < (pt_after[pt] - pt_before[pt]):
            introduced.append(f)
            seen_delta[pt] += 1

    resolved = []
    seen_res = Counter()
    for f in before_findings:
        pt = (f.get("paragraph"), f.get("type"))
        if pt_before[pt] > pt_after[pt] and seen_res[pt] < (pt_before[pt] - pt_after[pt]):
            resolved.append(f)
            seen_res[pt] += 1

    high_sev_introduced = [f for f in introduced if f.get("type") in HIGH_SEVERITY_TYPES]
    return {
        "before_count": len(before_findings),
        "after_count": len(after_findings),
        "introduced_count": len(introduced),
        "resolved_count": len(resolved),
        "high_severity_introduced_count": len(high_sev_introduced),
        "introduced": introduced,
        "resolved": resolved,
        "by_type_before": dict(Counter(f["type"] for f in before_findings)),
        "by_type_after": dict(Counter(f["type"] for f in after_findings)),
    }


def main():
    from manuscript_io import ensure_utf8_stdio
    ensure_utf8_stdio()
    ap = argparse.ArgumentParser()
    ap.add_argument("manuscript")
    ap.add_argument("--before", help="Optional pre-polish manuscript to compute before/after style delta")
    ap.add_argument("--level", choices=["OFF", "STANDARD", "STRICT"], default="STRICT")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    ps = paragraphs(a.manuscript)
    findings = scan_paragraphs(ps, a.level)
    report = {
        "source": str(a.manuscript),
        "paragraphs_scanned": len(ps),
        "level": a.level,
        "disclaimer": "Diagnostics only. Neither AI detection nor automatic replacement.",
        "findings": findings,
    }
    if a.before:
        before_findings = scan_paragraphs(paragraphs(a.before), a.level)
        report["delta"] = diff_findings(before_findings, findings)
    Path(a.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {"paragraphs": len(ps), "findings": len(findings), "by_type": dict(Counter(f["type"] for f in findings))}
    if "delta" in report:
        summary["introduced"] = report["delta"]["introduced_count"]
        summary["resolved"] = report["delta"]["resolved_count"]
        summary["high_severity_introduced"] = report["delta"]["high_severity_introduced_count"]
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
