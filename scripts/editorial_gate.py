#!/usr/bin/env python3
"""Conservative, deterministic pre-redline gate for word-scale language edits (V4.1).

Supports two primary Editage-derived modes:
- COARSE (alias L1, 粗润色): word-scale grammar, articles, prepositions, agreement,
  tense, punctuation/en-dash, spelling, abbreviation lock, and obvious deadwood deletion
  (atomic span <= 6 words; soft sentence-density cap <= 0.25).
- FINE (alias L2, 细润色): COARSE + lexical precision, nominalization unpacking,
  comparison alignment (that of / those in), and local clause-junction splits
  (atomic span <= 10 words; soft sentence-density cap <= 0.45; never whole-sentence
  or paragraph replacement).
- L3: explicit structural rewrite mode (atomic span <= 45 words).

V4.1 additive upgrades (backward compatible with all V4.0 CLI/API contracts):
- Single-source thresholds & Unicode-lossless tokenizer from word_scale_policy.py
- Single-source domain-generic lexicon from references/v41_word_scale_lexicon.json
- Directional synonym/style pairs (SIMPLIFY / INFLATE / NEUTRAL)
- Bidirectional claim-strength ladder (blocks BOTH escalation and weakening)
- Counter-based qualifier & negation tracking + word-order permutation detection
- Newly injected AI-buzzword (sense-guarded), em-dash, coined-compound, stacked-hedge,
  overclaim-absolute, apology/reviewer-patch, concept-quote, and code-token guards
- Explicit P001/P002/P004/P005/P006/P007/P008/P009/P012/P013/P014/P015 checks
- Local-window similarity check (prevents long context dilution)
- Optional section-aware checks & mechanical issue-vs-diff consistency validation.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from difflib import SequenceMatcher
import json
from pathlib import Path
import re

from word_scale_policy import (
    ALLOWED_MODES,
    MAX_ATOMIC_WORDS,
    MIN_LOCAL_SIM,
    MIN_SIM,
    count_words_in_span,
    is_invisible_only_diff,
    local_window_similarity,
    normalize_mode,
    same_numbers_and_operators,
    word_level_opcodes,
)

ROOT = Path(__file__).resolve().parents[1]
LEXICON_PATH = ROOT / "references" / "v41_word_scale_lexicon.json"
LEXICON = json.loads(LEXICON_PATH.read_text(encoding="utf-8")) if LEXICON_PATH.exists() else {}

NUM = re.compile(r"(?<![A-Za-z])[-+]?\d+(?:[.,]\d+)*(?:[Ee][-+]?\d+)?")
TOK = re.compile(r"\b[a-z]+(?:['’-][a-z]+)*\b", re.I)

SCIENCE_SENSITIVE = {
    "cause", "causes", "caused", "causal", "drive", "drives", "drove", "driven",
    "prove", "proves", "proved", "proven", "verify", "verifies", "verified", "verifying",
    "validate", "validates", "validated", "validating",
    "demonstrate", "demonstrates", "demonstrated", "establish", "establishes", "established",
    "confirm", "confirms", "confirmed", "determine", "determines", "determined",
    "control", "controls", "controlled", "govern", "governs", "governed",
    "indicate", "indicates", "indicated", "suggest", "suggests", "suggested",
    "predict", "predicts", "prediction", "predictions", "predictive",
    "forecast", "forecasting", "applicability",
    "association", "associations", "correlation", "correlations",
    "effect", "effects", "impact", "impacts",
    "significant", "significantly", "robust", "universal", "novel", "first",
    "all", "none", "only", "never", "always",
    "cannot", "can", "may", "might", "could", "must", "should", "not", "no",
    "likely", "potentially", "possibly", "uncertain", "uncertainty",
    "higher", "lower", "increase", "increases", "increased", "decrease", "decreases", "decreased",
    "positive", "negative", "consistent", "inconsistent", "dependent", "independent",
    "observed", "estimated", "measured", "modeled", "modelled", "simulation", "simulated",
    "record", "records", "chronology", "chronologies", "taxon", "taxa", "event", "events",
    "stability", "resistance", "recovery", "resilience", "drought", "moist", "flooding",
    "primary", "contribute", "contributes", "contributed",
}

# Retained for backward compatibility with V4.0 callers
PREFERENCE_PAIRS = {
    frozenset(x)
    for x in [
        ("contains", "comprises"), ("showed", "revealed"), ("gave", "yielded"),
        ("furthermore", "moreover"), ("however", "nevertheless"),
        ("approximately", "about"), ("important", "crucial"), ("show", "demonstrate"),
        ("utilize", "use"), ("demonstrate", "show"), ("indicates", "shows"),
    ]
}

DIRECTIONAL_SIMPLIFY = {tuple(x) for x in LEXICON.get("directional_pairs", {}).get("simplify", [])}
DIRECTIONAL_INFLATE = {tuple(x) for x in LEXICON.get("directional_pairs", {}).get("inflate", [])}
DIRECTIONAL_NEUTRAL = {frozenset(x) for x in LEXICON.get("directional_pairs", {}).get("neutral", [])}

UNAMBIGUOUS_AI_BUZZ = set(LEXICON.get("unambiguous_ai_buzzwords", []))
SENSE_GUARDED_AI = set(LEXICON.get("sense_guarded_ai_words", []))
SENSE_GUARDS = {
    k: re.compile(v, re.I) for k, v in LEXICON.get("sense_guards", {}).items()
}

PROTECTED_SINGLE_QUALIFIERS = set(LEXICON.get("protected_qualifiers", {}).get("single_words", [
    "no", "not", "never", "cannot", "without", "only", "all", "none",
    "neither", "nor", "except", "unless", "lack", "lacks", "lacked", "absence",
    "within", "under",
]))
PROTECTED_PHRASE_QUALIFIERS = list(LEXICON.get("protected_qualifiers", {}).get("phrases", [
    "rather than", "provided that", "held fixed", "assuming", "conditioned on", "should not be merged",
]))
METRIC_CLASS_TERMS = set(LEXICON.get("metric_class_terms", []))
P007_CORE_NOUNS = set(LEXICON.get("p007_core_nouns", []))
UNCERTAINTY_MARKERS = set(LEXICON.get("uncertainty_markers", ["±", "sd", "se", "ci", "iqr"]))

STACKED_HEDGE_RES = [re.compile(p, re.I) for p in LEXICON.get("stacked_hedge_patterns", [])]
OVERCLAIM_ABS_RES = [re.compile(p, re.I) for p in LEXICON.get("overclaim_absolute_patterns", [])]
APOLOGY_PATCH_RES = [re.compile(p, re.I) for p in LEXICON.get("apology_or_patch_patterns", [])]

COINED_SUFFIXES = LEXICON.get("coined_compound_suffixes", [])
COINED_COMPOUND_RE = re.compile(
    r"\b[a-z]{3,}-(?:" + "|".join(re.escape(s) for s in COINED_SUFFIXES) + r")\b", re.I
) if COINED_SUFFIXES else None
DOMAIN_SAFE_COMPOUNDS = {w.lower() for w in LEXICON.get("domain_safe_compounds", [])}

# Build claim-ladder lookup maps
EPISTEMIC_TIER: dict[str, int] = {}
for tier_s, wlist in LEXICON.get("claim_ladders", {}).get("epistemic", {}).items():
    for w in wlist:
        EPISTEMIC_TIER[w.lower()] = int(tier_s)

CAUSAL_TIER: dict[str, int] = {}
for tier_s, wlist in LEXICON.get("claim_ladders", {}).get("causal", {}).items():
    for w in wlist:
        CAUSAL_TIER[w.lower()] = int(tier_s)

ALLOWED_CATEGORIES = {"must_fix", "idiomatic", "optional"}
ALLOWED_ISSUES = {
    "article", "preposition", "agreement", "tense", "collocation", "idiom", "syntax",
    "comparison", "referent", "parallelism", "punctuation", "hyphenation", "format",
    "clarity", "redundancy", "terminology", "citation_spacing", "ai_cliche", "em_dash",
    "metaphor", "tone", "structure", "nominalization", "clause_junction",
    "spelling", "countability", "abbreviation", "modifier", "hedge", "determiner", "other",
}

# P013: Invalid range syntax ("between X–Y", "from X–Y", "between X to Y", "from X and Y")
BAD_RANGE_RE = re.compile(
    r"\b(?:(?:between|from)\s+[-+]?\d[\d.,]*\s*[–\-~]\s*[-+]?\d"
    r"|between\s+[-+]?\d[\d.,]*\s+to\s+[-+]?\d"
    r"|from\s+[-+]?\d[\d.,]*\s+and\s+[-+]?\d)",
    re.I,
)
# P008 / P015: Known editor typos / broken agreement in corpus
BAD_TYPO_RE = re.compile(r"\b(?:is\s+scare|are\s+scare|storae|stored\s+pool\s+are)\b", re.I)

# Fixed citation / statistical marker matcher (no broken \b after punctuation)
CITE_STAT_RE = re.compile(
    r"(?:\b(?:Fig\.?|Figs\.?|Table|Tables|Supplementary)\b|\bet\s+al\.|\bp\s*(?:[<=>≤≥])\s*0?\.\d|\bR\s*[²2]\b)",
    re.I,
)

# Internal code / underscore token detector (e.g. model_v2, SOC_0_20)
UNDERSCORE_CODE_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+\b")
# Concept quotes around 1-3 ordinary words newly inserted
CONCEPT_QUOTE_RE = re.compile(r'["“]([A-Za-z]+(?:\s+[A-Za-z]+){0,2})["”]')

PREPOSITIONS = {
    "of", "in", "on", "from", "to", "for", "during", "with", "between", "at", "by", "as",
    "into", "onto", "through", "toward", "towards", "among", "across", "within", "under",
    "via", "over", "against", "upon", "about", "around", "throughout", "above", "below",
    "due", "owing", "because", "compared", "prior", "relative",
}
ARTICLES = {"a", "an", "the"}
IRREGULAR_AGREEMENT_PAIRS = {
    frozenset(p)
    for p in [
        ("is", "are"), ("was", "were"), ("has", "have"), ("do", "does"),
        ("this", "these"), ("that", "those"), ("it", "they"), ("its", "their"),
        ("datum", "data"), ("analysis", "analyses"), ("index", "indices"),
        ("taxon", "taxa"), ("criterion", "criteria"), ("phenomenon", "phenomena"),
        ("medium", "media"), ("stimulus", "stimuli"), ("hypothesis", "hypotheses"),
        ("basis", "bases"), ("axis", "axes"), ("matrix", "matrices"),
    ]
}
FIG_POINTER_RE = re.compile(r"\b(?:Fig\.?|Figure|Table)\s+\w+\s+(?:shows?|showed|illustrates?|illustrated|summarizes?|summarized|presents?|presented|displays?|displayed)\b", re.I)
HEDGE_WORDS = {"may", "might", "could", "likely", "potentially", "possibly", "perhaps", "seem", "seems", "seemed", "appear", "appears", "appeared"}


def words(s: str) -> list[str]:
    return [w.lower() for w in TOK.findall(s)]


def diff_features(a: str, b: str):
    """Set-based word diff retained for backward compatibility."""
    x, y = set(words(a)), set(words(b))
    return sorted(x - y), sorted(y - x)


def diff_counters(a: str, b: str):
    """Multiset (Counter) word diff that catches duplicate removals/additions."""
    ca, cb = Counter(words(a)), Counter(words(b))
    removed = ca - cb
    added = cb - ca
    return removed, added


def _edit_distance_le2(a: str, b: str) -> bool:
    if abs(len(a) - len(b)) > 2:
        return False
    if a == b:
        return True
    # Small DP for short words
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[-1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1] <= 2


def _check_issue_consistency(issue: str, before: str, after: str, rem_c: Counter, add_c: Counter, non_equal: list) -> str | None:
    """Verify mechanical issue tag has at least one matching changed token (returns QUERY flag or None)."""
    rem_set = set(rem_c.keys())
    add_set = set(add_c.keys())
    changed_words = rem_set | add_set

    if issue == "article":
        if not (changed_words & ARTICLES):
            return "issue_diff_mismatch:article"
    elif issue == "preposition":
        if not (changed_words & PREPOSITIONS):
            return "issue_diff_mismatch:preposition"
    elif issue == "punctuation":
        has_punct = any(
            re.search(r"[^\w\s]", before[a0:a1] + after[b0:b1])
            for _, a0, a1, b0, b1 in non_equal
        )
        if not has_punct:
            return "issue_diff_mismatch:punctuation"
    elif issue == "agreement":
        matched = False
        for rw in rem_set:
            for aw in add_set:
                if frozenset((rw, aw)) in IRREGULAR_AGREEMENT_PAIRS:
                    matched = True
                    break
                if len(rw) >= 3 and len(aw) >= 3 and rw[:3] == aw[:3] and (
                    aw in (rw + "s", rw + "es")
                    or rw in (aw + "s", aw + "es")
                    or (rw.endswith("y") and aw == rw[:-1] + "ies")
                    or (aw.endswith("y") and rw == aw[:-1] + "ies")
                ):
                    matched = True
                    break
        if not matched:
            return "issue_diff_mismatch:agreement"
    elif issue == "spelling":
        matched = False
        for rw in rem_set:
            for aw in add_set:
                if _edit_distance_le2(rw, aw):
                    matched = True
                    break
        if not matched:
            return "issue_diff_mismatch:spelling"
    return None


def gate_one(edit: dict, mode: str = "L1", anti_ai: str = "STANDARD") -> dict:
    mode_norm = normalize_mode(mode)
    is_coarse = mode_norm in ("COARSE", "L1")
    is_strict = (anti_ai or "STANDARD").upper() == "STRICT"
    before = edit.get("before")
    after = edit.get("after")
    category = str(edit.get("category", "")).lower()
    issue = str(edit.get("issue", "")).lower()
    reason = str(edit.get("reason", "")).strip()
    confidence = str(edit.get("confidence", "medium")).lower()
    section = str(edit.get("section", "")).strip().lower()
    allow_em_dash = bool(edit.get("allow_em_dash", False))

    response = {"status": "QUERY", "flags": [], "reason": "", "edit": edit}
    flags = response["flags"]
    reject_reasons: list[str] = []

    if not isinstance(before, str) or not isinstance(after, str) or not before:
        response.update(status="REJECT", reason="Missing before/after; cannot locate a safe text span")
        return response
    if before == after:
        response.update(status="REJECT", reason="No change is necessary")
        return response
    if is_invisible_only_diff(before, after):
        response.update(status="REJECT", reason="Invisible-only typography diff (NBSP/curly quotes/NFC); no linguistic change")
        return response
    if category not in ALLOWED_CATEGORIES or issue not in ALLOWED_ISSUES:
        response.update(reason="Missing or unknown category/issue; reviewer must classify")
        return response
    if not reason or len(reason) < 12:
        response.update(reason="Specific language problem and evidence for improvement are required")
        return response
    if category == "optional":
        response.update(status="REJECT", reason="Purely optional word choice: preserve author voice")
        return response
    if issue in {"em_dash", "metaphor", "ai_cliche"} and (anti_ai or "").upper() == "OFF":
        response.update(status="REJECT", reason="AI-style review is disabled")
        return response

    # Anti-Rule P013: Reject introducing "between X–Y", "from X–Y", "between X to Y", "from X and Y"
    if BAD_RANGE_RE.search(after) and not BAD_RANGE_RE.search(before):
        response.update(
            status="REJECT",
            reason='Anti-Rule P013 violation: invalid range syntax ("between X–Y", "from X–Y", "between X to Y", or "from X and Y"); use "from X to Y", "between X and Y", or "during X–Y"',
        )
        return response

    # Anti-Rule P008/P015: Reject known editor typos or broken agreement
    if BAD_TYPO_RE.search(after):
        response.update(
            status="REJECT",
            reason="Anti-Rule P008/P015 violation: proposed text contains known typo or agreement error (scare/storae/stored pool are)",
        )
        return response

    # Numbers + mathematical/statistical operators
    ok_num, num_msg = same_numbers_and_operators(before, after)
    if not ok_num:
        flags.append("protected_numerical_content" if "numerical" in num_msg else "protected_operator_symbol")

    # Multiset & sequence word diff
    wb = words(before)
    wa = words(after)
    rem_c, add_c = diff_counters(before, after)
    removed = sorted(rem_c.keys())
    added = sorted(add_c.keys())

    # Word-order permutation check (same multiset of words, changed sequence order)
    if not rem_c and not add_c and wb != wa:
        flags.append("word_order_permutation")

    # Protected single-word and phrase qualifiers (Counter-based: catches duplicate negation drop!)
    qual_changed = sorted((set(rem_c.keys()) | set(add_c.keys())) & PROTECTED_SINGLE_QUALIFIERS)
    if qual_changed:
        flags.append("logical_scope_change:" + ",".join(qual_changed))
    bl, al = before.lower(), after.lower()
    for phrase in PROTECTED_PHRASE_QUALIFIERS:
        if bl.count(phrase) != al.count(phrase):
            flags.append("protected_qualifier_phrase:" + phrase.replace(" ", "_"))

    # Citation / statistical reference count check (fixed regex)
    if len(CITE_STAT_RE.findall(before)) != len(CITE_STAT_RE.findall(after)):
        flags.append("citation_or_statistical_reference_change")

    # Word-level opcode analysis
    opcodes = word_level_opcodes(before, after)
    non_equal = [op for op in opcodes if op[0] != "equal"]
    inserted_text = " ".join(after[b0:b1] for _, _, _, b0, b1 in non_equal)
    inserted_words = set(words(inserted_text))
    before_words_set = set(wb)
    newly_added_words = inserted_words - before_words_set

    # Explicit P001: unverified 'significantly' added
    if "significantly" in add_c and "significantly" not in Counter(wb):
        if not re.search(r"\b(?:p\s*[<=>≤≥]|anova|t-test|statistically|tukey|kruskal|wilcoxon|mann-whitney)\b", al):
            if is_strict:
                reject_reasons.append("Anti-Rule P001: adding 'significantly' without statistical test context (use 'strongly/markedly')")
            else:
                flags.append("P001_unverified_significantly")

    # Explicit P002: newly adding future tense modal 'will'/'shall'
    if ("will" in add_c or "shall" in add_c) and ("will" not in wb and "shall" not in wb):
        flags.append("P002_future_tense_shift")

    # Explicit P004: Study attribution shift ("the present study" -> "who used")
    if "present" in rem_c and "who" in add_c:
        flags.append("P004_study_attribution_shift")

    # Explicit P005: Non-exhaustive "etc." replaced with exhaustive "that is"
    if "etc" in bl and "that is" in al:
        flags.append("P005_exhaustive_list_distortion")

    # Explicit P006: Uncertainty marker removed
    for um in UNCERTAINTY_MARKERS:
        if um == "±":
            if "±" in before and "±" not in after:
                flags.append("P006_uncertainty_marker_removed:±")
        elif um in rem_c and um not in add_c:
            flags.append(f"P006_uncertainty_marker_removed:{um}")

    # Explicit P007: Core scientific noun shifted
    p007_rem = set(rem_c.keys()) & P007_CORE_NOUNS
    p007_add = set(add_c.keys()) & P007_CORE_NOUNS
    if p007_rem and p007_add and p007_rem != p007_add:
        flags.append("P007_core_noun_shift:" + ",".join(sorted(p007_rem)) + "->" + ",".join(sorted(p007_add)))

    # Explicit P009: Metric-class term deleted or substituted
    metric_changed = sorted((set(rem_c.keys()) | set(add_c.keys())) & METRIC_CLASS_TERMS)
    if metric_changed:
        flags.append("P009_metric_class_shift:" + ",".join(metric_changed))

    # Bidirectional Claim-Strength Ladder (epistemic & causal)
    for ladder_name, tier_map in (("epistemic", EPISTEMIC_TIER), ("causal", CAUSAL_TIER)):
        rem_tiers = [tier_map[w] for w in rem_c if w in tier_map]
        add_tiers = [tier_map[w] for w in add_c if w in tier_map]
        if rem_tiers and add_tiers:
            max_r, max_a = max(rem_tiers), max(add_tiers)
            if max_a > max_r:
                # Upward claim escalation
                if is_strict and ((ladder_name == "causal" and max_a >= 3) or (ladder_name == "epistemic" and max_a >= 4)):
                    reject_reasons.append(f"Claim escalation blocked in STRICT ({ladder_name} tier {max_r}->{max_a})")
                else:
                    flags.append(f"claim_escalation:{ladder_name}_{max_r}_to_{max_a}")
            elif max_a < max_r:
                # Downward claim weakening
                flags.append(f"claim_weakening:{ladder_name}_{max_r}_to_{max_a}")
        elif not rem_tiers and add_tiers and ladder_name == "epistemic" and max(add_tiers) == 1:
            # Newly injected hedge modal/verb where none existed before
            flags.append("claim_weakening:new_epistemic_hedge")
        elif not rem_tiers and add_tiers and ((ladder_name == "epistemic" and max(add_tiers) >= 4) or (ladder_name == "causal" and max(add_tiers) >= 3)):
            if is_strict:
                reject_reasons.append(f"Unwarranted high-tier {ladder_name} verb introduced in STRICT")
            else:
                flags.append(f"claim_escalation:new_{ladder_name}_tier_{max(add_tiers)}")

    # Directional synonym/style pairs (single-word swap)
    is_approved_simplify = False
    if len(removed) == 1 and len(added) == 1:
        pair = (removed[0], added[0])
        if pair in DIRECTIONAL_SIMPLIFY:
            if mode_norm in ("FINE", "L2", "L3"):
                is_approved_simplify = True
            else:
                flags.append("simplify_reserved_for_FINE")
        elif pair in DIRECTIONAL_INFLATE:
            if is_strict:
                reject_reasons.append(f"Directional style inflation blocked in STRICT: {pair[0]} -> {pair[1]}")
            else:
                flags.append(f"directional_style_inflation:{pair[0]}->{pair[1]}")
        elif frozenset(pair) in DIRECTIONAL_NEUTRAL or frozenset(pair) in PREFERENCE_PAIRS:
            flags.append("near_synonym_substitution")

    # Generic SCIENCE_SENSITIVE check (exempting approved FINE simplify pairs and affect/effect only if explicit)
    science_changes = sorted((set(removed) | set(added)) & SCIENCE_SENSITIVE)
    if science_changes and not is_approved_simplify:
        flags.append("scientific_semantics:" + ",".join(science_changes))

    # Newly injected AI-obscurity & bloat guards (checked ONLY against inserted tokens absent in before)
    bad_buzz = sorted(newly_added_words & UNAMBIGUOUS_AI_BUZZ)
    if bad_buzz:
        if is_strict:
            reject_reasons.append("AI buzzword injected in STRICT: " + ",".join(bad_buzz))
        else:
            flags.append("ai_buzzword_injected:" + ",".join(bad_buzz))

    for sw in sorted(newly_added_words & SENSE_GUARDED_AI):
        guard = SENSE_GUARDS.get(sw)
        if not (guard and guard.search(after)):
            flags.append("sense_guarded_ai_word_injected:" + sw)

    # Em dash newly injected
    if "—" in after and "—" not in before and not allow_em_dash:
        if is_strict:
            reject_reasons.append("Em dash (—) newly injected in STRICT (B-class human baseline is near zero)")
        else:
            flags.append("em_dash_injected")

    # Stacked hedge / overclaim absolute / apology or reviewer patch newly injected
    for rx in STACKED_HEDGE_RES:
        if rx.search(after) and not rx.search(before):
            if is_strict:
                reject_reasons.append("Stacked timid hedge newly injected in STRICT")
            else:
                flags.append("stacked_hedge_injected")
            break
    for rx in OVERCLAIM_ABS_RES:
        if rx.search(after) and not rx.search(before):
            if is_strict:
                reject_reasons.append("Absolute overclaim newly injected in STRICT")
            else:
                flags.append("overclaim_absolute_injected")
            break
    for rx in APOLOGY_PATCH_RES:
        if rx.search(after) and not rx.search(before):
            if is_strict:
                reject_reasons.append("Apologetic or reviewer-patch wording newly injected in STRICT")
            else:
                flags.append("apology_or_reviewer_patch_injected")
            break

    # Internal code / underscore token newly injected
    new_codes = set(UNDERSCORE_CODE_RE.findall(after)) - set(UNDERSCORE_CODE_RE.findall(before))
    if new_codes:
        if is_strict:
            reject_reasons.append("Internal underscore/code token injected: " + ",".join(sorted(new_codes)))
        else:
            flags.append("internal_code_injected:" + ",".join(sorted(new_codes)))

    # Newly coined hyphenated compound injected
    if COINED_COMPOUND_RE:
        before_comps = {m.group(0).lower() for m in COINED_COMPOUND_RE.finditer(before)}
        after_comps = {m.group(0).lower() for m in COINED_COMPOUND_RE.finditer(after)}
        new_coined = sorted(c for c in (after_comps - before_comps) if c not in DOMAIN_SAFE_COMPOUNDS)
        if new_coined:
            if is_strict:
                reject_reasons.append("Coined hyphenated compound newly injected in STRICT: " + ",".join(new_coined))
            else:
                flags.append("coined_compound_injected:" + ",".join(new_coined))

    # Newly injected concept quotes
    if len(CONCEPT_QUOTE_RE.findall(after)) > len(CONCEPT_QUOTE_RE.findall(before)):
        if is_strict:
            reject_reasons.append("Concept quotes newly injected around ordinary words in STRICT")
        else:
            flags.append("concept_quotes_injected")

    # Section-aware checks (optional 'section' metadata)
    if section == "results":
        if newly_added_words & HEDGE_WORDS:
            flags.append("section_results_hedge_added")
    if section in ("methods", "results") and ("will" in add_c or "shall" in add_c):
        flags.append("section_completed_future_tense")
    if FIG_POINTER_RE.search(before) and FIG_POINTER_RE.search(after):
        if any(w in rem_c for w in ("shows", "show", "illustrates", "summarizes", "presents", "displays")) and any(
            w in add_c for w in ("showed", "illustrated", "summarized", "presented", "displayed")
        ):
            flags.append("figure_pointer_tense_shift")

    # Word-scale & local-window similarity enforcement
    max_del_w = max((count_words_in_span(before[a0:a1]) for _, a0, a1, _, _ in non_equal), default=0)
    max_ins_w = max((count_words_in_span(after[b0:b1]) for _, _, _, b0, b1 in non_equal), default=0)
    max_atomic_w = max(max_del_w, max_ins_w)
    response["max_atomic_words"] = max_atomic_w

    similarity = SequenceMatcher(None, before, after, autojunk=False).ratio()
    local_sim = local_window_similarity(before, after)
    response["similarity"] = round(similarity, 4)
    response["local_similarity"] = round(local_sim, 4)

    atomic_prep = (
        issue == "preposition"
        and len(removed) == 1
        and len(added) == 1
        and removed[0] in PREPOSITIONS
        and added[0] in PREPOSITIONS
        and len(before.split()) >= 3
        and len(after.split()) >= 3
    )
    atomic_word_in_context = (
        len(non_equal) == 1
        and max_atomic_w <= 2
        and len(before.split()) >= 3
        and len(after.split()) >= 3
        and category in ("must_fix", "idiomatic")
    )

    if max_atomic_w > MAX_ATOMIC_WORDS[mode_norm]:
        flags.append(f"span_exceeds_word_scale_for_{mode_norm}({max_atomic_w}>{MAX_ATOMIC_WORDS[mode_norm]}_words)")
    elif (similarity < MIN_SIM[mode_norm] or local_sim < MIN_LOCAL_SIM[mode_norm]) and not (atomic_prep or atomic_word_in_context):
        flags.append("too_much_rewriting_for_" + mode_norm)

    if is_coarse and issue == "structure":
        flags.append("structural_change_in_" + mode_norm)

    if issue == "other" and category != "must_fix":
        flags.append("unsupported_general_style_edit")

    # Mechanical issue-vs-diff consistency cross-check (QUERY only, never downgrades REJECT)
    if issue in ("article", "preposition", "punctuation", "agreement", "spelling"):
        mismatch_flag = _check_issue_consistency(issue, before, after, rem_c, add_c, non_equal)
        if mismatch_flag:
            flags.append(mismatch_flag)

    if confidence == "low":
        flags.append("low_confidence")

    # Highest-severity precedence: REJECT > QUERY > ACCEPT
    if reject_reasons:
        response.update(
            status="REJECT",
            reason="; ".join(reject_reasons),
        )
        return response

    if flags:
        response.update(reason="Manual author/editor review required: " + "; ".join(flags))
        return response

    response.update(
        status="ACCEPT",
        reason=f"Passes {mode_norm} word-scale mechanical safety and editorial rationale checks (max_atomic_words={max_atomic_w})",
    )
    return response


def gate_edits(edits: list, mode: str = "L1", anti_ai: str = "STANDARD") -> list:
    out = []
    seen = set()
    for i, e in enumerate(edits):
        result = gate_one(e, mode, anti_ai)
        result["proposal_id"] = i + 1
        if result["status"] == "ACCEPT":
            key = (e.get("paragraph_index"), e.get("before"))
            if key in seen:
                result.update(status="QUERY", reason="Duplicate target; potential overlapping edits")
            seen.add(key)
        out.append(result)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("proposals")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--mode", choices=sorted(ALLOWED_MODES), default="L1")
    ap.add_argument("--anti-ai", choices=("OFF", "STANDARD", "STRICT"), default="STANDARD")
    args = ap.parse_args()
    payload = json.loads(Path(args.proposals).read_text(encoding="utf-8"))
    edits = payload.get("edits") if isinstance(payload, dict) else payload
    if not isinstance(edits, list):
        raise SystemExit('proposals must be a list or {"edits":[]}')
    out = gate_edits(edits, args.mode, args.anti_ai)
    root = Path(args.out_dir)
    root.mkdir(parents=True, exist_ok=True)
    (root / "gate_decisions.json").write_text(
        json.dumps({"mode": args.mode, "anti_ai": args.anti_ai, "decisions": out}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    accepted = [d["edit"] for d in out if d["status"] == "ACCEPT"]
    (root / "accepted_edits.json").write_text(json.dumps({"edits": accepted}, indent=2, ensure_ascii=False), encoding="utf-8")
    with (root / "gate_decisions.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "proposal_id", "status", "reason", "flags", "similarity", "local_similarity",
                "max_atomic_words", "paragraph_index", "category", "issue", "before", "after",
            ],
        )
        writer.writeheader()
        for d in out:
            e = d["edit"]
            writer.writerow({
                **{k: d.get(k, "") for k in ["proposal_id", "status", "reason", "similarity", "local_similarity", "max_atomic_words"]},
                "flags": "|".join(d["flags"]),
                **{k: e.get(k, "") for k in ["paragraph_index", "category", "issue", "before", "after"]},
            })
    counts = Counter(d["status"] for d in out)
    print(json.dumps({"total": len(out), "counts": dict(counts), "accepted_edits": str(root / "accepted_edits.json")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
