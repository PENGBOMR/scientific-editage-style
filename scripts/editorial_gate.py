#!/usr/bin/env python3
"""Conservative, deterministic pre-redline gate for word-scale language edits (V4.2.0).

Supports two primary Editage-derived modes:
- COARSE (alias L1, 粗润色): word-scale grammar, articles, prepositions, agreement,
  tense, punctuation/en-dash, spelling, abbreviation lock, and obvious deadwood deletion
  (atomic span <= 6 words; soft sentence-density cap <= 0.25).
- FINE (alias L2, 细润色): COARSE + lexical precision, nominalization unpacking,
  comparison alignment (that of / those in), and local clause-junction splits
  (atomic span <= 10 words; soft sentence-density cap <= 0.45; never whole-sentence
  or paragraph replacement).
- L3: explicit structural rewrite mode (atomic span <= 45 words).

V4.2.0 additive upgrades (100% backward compatible with all V4.0/V4.1 CLI/API contracts):
- MECH proposal class (<=2 tokens, verified dialect or hyphenation swap, parity-neutral).
- P017: sentence-boundary contract guard + merge symmetry check (<=28w & <=16w trailing clause).
- P018: noun-stack lengthening guard in contract mode.
- P019: UK/US/Oxford-UK dialect injection guard + mechanical spelling witness neutralizing
  SCIENCE_SENSITIVE on curated exact dialect pairs (e.g. modelled -> modeled).
- P020: compound-modifier hyphenation regression guard + contextual mechanical witness
  (blocks open_always & -ly adverb hyphenation; validates attributive head context).
- P021: citation-adjacency guard (blocks touching citation spans or single adjacent punctuation).
- P022: cross-reference anchor guard (blocks mutating Fig./Table/Supplementary numbers/panels).
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from difflib import SequenceMatcher
import json
from pathlib import Path
import re

from _shared import split_sentences_local
from dialect_lexicon import get_lexicon
from word_scale_policy import (
    ALLOWED_MODES,
    MAX_ATOMIC_WORDS,
    MIN_LOCAL_SIM,
    MIN_SIM,
    WORD_TOKEN_RE,
    count_words_in_span,
    is_invisible_only_diff,
    local_window_similarity,
    normalize_mode,
    same_numbers_and_operators,
    split_sentences_with_offsets,
    word_level_opcodes,
)

ROOT = Path(__file__).resolve().parents[1]
LEXICON_PATH = ROOT / "references" / "v41_word_scale_lexicon.json"
LEXICON = json.loads(LEXICON_PATH.read_text(encoding="utf-8")) if LEXICON_PATH.exists() else {}
SHARED_COMPOUNDS_PATH = ROOT / "scripts" / "_shared" / "shared_compounds.json"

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

EPISTEMIC_TIER: dict[str, int] = {}
for tier_s, wlist in LEXICON.get("claim_ladders", {}).get("epistemic", {}).items():
    for w in wlist:
        EPISTEMIC_TIER[w.lower()] = int(tier_s)

CAUSAL_TIER: dict[str, int] = {}
for tier_s, wlist in LEXICON.get("claim_ladders", {}).get("causal", {}).items():
    for w in wlist:
        CAUSAL_TIER[w.lower()] = int(tier_s)

ALLOWED_CATEGORIES = {"must_fix", "idiomatic", "optional", "mech"}
ALLOWED_ISSUES = {
    "article", "preposition", "agreement", "tense", "collocation", "idiom", "syntax",
    "comparison", "referent", "parallelism", "punctuation", "hyphenation", "format",
    "clarity", "redundancy", "terminology", "citation_spacing", "ai_cliche", "em_dash",
    "metaphor", "tone", "structure", "nominalization", "clause_junction",
    "spelling", "countability", "abbreviation", "modifier", "hedge", "determiner", "other",
}

BAD_RANGE_RE = re.compile(
    r"\b(?:(?:between|from)\s+[-+]?\d[\d.,]*\s*[–\-~]\s*[-+]?\d"
    r"|between\s+[-+]?\d[\d.,]*\s+to\s+[-+]?\d"
    r"|from\s+[-+]?\d[\d.,]*\s+and\s+[-+]?\d)",
    re.I,
)
BAD_TYPO_RE = re.compile(r"\b(?:is\s+scare|are\s+scare|storae|stored\s+pool\s+are)\b", re.I)

CITE_STAT_RE = re.compile(
    r"(?:\b(?:Fig\.?|Figs\.?|Table|Tables|Supplementary)\b|\bet\s+al\.|\bp\s*(?:[<=>≤≥])\s*0?\.\d|\bR\s*[²2]\b)",
    re.I,
)
UNDERSCORE_CODE_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+\b")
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

# V4.2 P017 trailing-clause & P021/P022 patterns
TRAILING_CLAUSE_RE = re.compile(r",\s*(?:which|whereas|while)\b(.*)$", re.I)
STANDALONE_CITE_ADJ_RE = re.compile(
    r"(?:\[\s*\d+(?:\s*[-–,;]\s*\d+)*\s*\]"
    r"|[¹²³⁴⁵⁶⁷⁸⁹⁰]+(?:[⁻–,][¹²³⁴⁵⁶⁷⁸⁹⁰]+)*"
    r"|\([A-Z][A-Za-z'’\-]+(?:\s+et\s+al\.)?,?\s*(?:19|20)\d{2}[a-z]?\))"
)
CROSSREF_ANCHOR_RE = re.compile(
    r"\b(?P<dom>Supplementary\s+|Extended\s+Data\s+)?"
    r"(?P<kind>Figs?\.|Figures?|Tables?|Notes?|Movies?|Videos?)\s*"
    r"(?P<bodyno>S?\d+(?:[a-z](?:\s*[–-]\s*[a-z](?![a-z]))?(?:\s*,\s*[a-z](?![a-z]))*)?"
    r"(?:\s*(?:[–-]|to|,|\band\b)\s*S?\d+(?:[a-z])?)*)",
    re.I,
)

# Built-in fallback compound registry (overridden by scripts/_shared/shared_compounds.json once vendored)
_FALLBACK_ALWAYS_HYPHEN = {
    "signed-rank", "half-hourly", "two-sided", "two-tailed", "one-sided", "one-tailed",
    "cross-validated", "t-test", "t-tests", "leave-one-out", "leave-one-forest-out",
    "block-cross-validated", "cross-sectional",
}
_FALLBACK_HYPHEN_ATTRIBUTIVE = {
    "warm-season", "cold-season", "dry-season", "wet-season", "full-year",
    "open-water", "gap-filling", "long-term", "short-term", "near-zero", "near-surface",
    "single-source", "dual-source", "wind-forced", "tower-forced", "direct-longwave",
    "multi-site", "multi-level", "high-resolution", "low-resolution", "large-scale", "small-scale",
    "non-urban", "non-woody", "open-woody", "surface-air", "zero-crossing", "cross-site",
    "forest-floor", "energy-balance", "measurement-error", "multiple-testing",
    "real-time", "steady-state", "well-known", "full-profile",
}
_FALLBACK_OPEN_ALWAYS = {
    "sensible heat", "latent heat", "eddy covariance", "net radiation", "wind speed",
    "air temperature", "surface temperature", "canopy height", "land surface",
    "soil moisture", "soil temperature", "friction velocity", "water vapor", "water vapour",
    "carbon dioxide", "boundary layer", "potential temperature", "time series", "least squares",
}
_FALLBACK_NEVER_HYPHEN = {
    "statistically significant", "highly significant", "spatially explicit",
    "newly developed", "widely used", "closely related", "directly measured",
    "strongly correlated", "weakly correlated", "relatively small", "relatively large",
    "broadly consistent", "generally consistent", "linearly related", "positively correlated",
    "negatively correlated",
}
_LY_ADVERB_RE = re.compile(r"^[a-z]{4,}ly$", re.I)
_LY_NON_ADVERBS = {"early", "hourly", "daily", "weekly", "monthly", "yearly", "family", "friendly", "likely", "unlikely", "only", "supply", "apply", "reply", "anomaly", "butterfly"}

UNIT_ADJ_OPEN_RE = re.compile(r"^(?P<num>\d+(?:\.\d+)?)\s+(?P<unit>s|ms|min|h|hr|d|yr|m|cm|mm|km|kg|g|K|°C|Hz|deg)$")
UNIT_ADJ_HYPH_RE = re.compile(r"^(?P<num>\d+(?:\.\d+)?)-(?P<unit>s|ms|min|h|hr|d|yr|m|cm|mm|km|kg|g|K|°C|Hz|deg)$")

UNIT_COMPAT_HEADS = {
    "interval", "intervals", "step", "steps", "record", "records", "derivative", "derivatives",
    "average", "averages", "window", "windows", "resolution", "resolutions", "observation", "observations",
    "period", "periods", "sampling", "mean", "means", "flux", "fluxes", "data", "series", "run", "runs",
    "core", "cores", "profile", "profiles", "tower", "towers", "plot", "plots", "transect", "transects",
    "depth", "depths", "layer", "layers", "grid", "grids", "sensor", "sensors", "height", "heights",
    "buffer", "buffers", "sample", "samples", "dose", "doses", "pellet", "pellets", "mixture", "mixtures",
    "difference", "differences", "increment", "increments", "threshold", "thresholds", "bin", "bins",
    "eddy",  # e.g. "30 min flux network records"
}

ATTRIBUTIVE_HEADS = UNIT_COMPAT_HEADS | {
    "study", "studies", "effect", "effects", "trend", "trends", "comparison", "comparisons",
    "analysis", "analyses", "model", "models", "validation", "procedure", "procedures",
    "method", "methods", "result", "results", "dataset", "datasets", "experiment", "experiments",
    "estimate", "estimates", "application", "applications", "monitoring", "site", "sites",
    "response", "responses", "temperature", "temperatures", "gradient", "gradients", "slope", "slopes",
    "value", "values", "variance", "correction", "corrections", "adjustment", "adjustments",
    "problem", "problems", "closure", "equation", "equations", "residual", "residuals",
    "component", "components", "algorithm", "algorithms", "test", "tests", "statistic", "statistics",
    "responsiveness", "network", "footprint", "litter", "respiration", "uncertainty", "uncertainties",
    "random", "sensible", "latent", "flux", "fluxes", "change", "changes", "pattern", "patterns",
    "behavior", "behaviour", "regime", "regimes", "dynamics", "coupling", "signal", "signals",
    "bias", "biases", "error", "errors", "cooling", "warming", "heating", "energy", "heat",
    "conditions", "condition", "climate", "weather", "radiation", "surface", "canopy", "forest",
    "forests", "wetland", "wetlands", "soil", "soils", "water", "air", "wind", "p-value", "p-values",
}

NON_ATTRIBUTIVE_RIGHT = {
    "of", "in", "on", "at", "over", "during", "for", "from", "to", "with", "without", "by",
    "between", "across", "under", "within", "into", "than", "as", "is", "are", "was", "were",
    "be", "been", "being", "has", "have", "had", "can", "could", "may", "might", "will",
    "would", "should", "that", "which", "who", "when", "where", "while", "and", "or", "but",
    "nor", "yet", "so", "because", "although", "though", "if", "unless", "after", "before",
}
NOUN_SUFFIX_RE = re.compile(r"(?:tion|sion|ment|ness|ity|ance|ence|ure|ism|ogy|ics|ers?|ors?)$", re.I)
STACK_STOP_WORDS = NON_ATTRIBUTIVE_RIGHT | ARTICLES | {"this", "that", "these", "those", "its", "their", "our", "my", "your", "his", "her", "each", "every", "all", "some", "any", "no", "not", "very", "more", "most", "less", "least"}


def _load_compound_sets() -> tuple[set[str], set[str], set[str], set[str]]:
    if SHARED_COMPOUNDS_PATH.exists():
        try:
            raw = json.loads(SHARED_COMPOUNDS_PATH.read_text(encoding="utf-8"))
            def _norm_set(val):
                if isinstance(val, list):
                    return {str(x).lower() for x in val if isinstance(x, str)}
                if isinstance(val, dict):
                    return {str(k).lower() for k in val.keys()}
                return set()
            ah = _norm_set(raw.get("always_hyphen")) or set(_FALLBACK_ALWAYS_HYPHEN)
            ha = _norm_set(raw.get("hyphen_attributive")) or set(_FALLBACK_HYPHEN_ATTRIBUTIVE)
            oa = _norm_set(raw.get("open_always")) or set(_FALLBACK_OPEN_ALWAYS)
            nh = _norm_set(raw.get("never_hyphen")) or set(_FALLBACK_NEVER_HYPHEN)
            return ah, ha, oa, nh
        except Exception:
            pass
    return set(_FALLBACK_ALWAYS_HYPHEN), set(_FALLBACK_HYPHEN_ATTRIBUTIVE), set(_FALLBACK_OPEN_ALWAYS), set(_FALLBACK_NEVER_HYPHEN)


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
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[-1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1] <= 2


def _extract_crossref_signature(text: str) -> list[tuple[str, str, str]]:
    out = []
    for m in CROSSREF_ANCHOR_RE.finditer(text):
        dom = re.sub(r"\s+", " ", (m.group("dom") or "main").strip().lower())
        kind = m.group("kind").lower().rstrip(".")
        if kind in ("fig", "figs", "figure", "figures"):
            kind = "fig"
        elif kind in ("table", "tables"):
            kind = "table"
        elif kind in ("note", "notes"):
            kind = "note"
        body = re.sub(r"\s+", "", m.group("bodyno").lower()).replace("–", "-")
        out.append((dom, kind, body))
    return out


def _max_nominal_stack_len(text: str) -> int:
    best = 0
    for chunk in re.split(r"[.,;:!?()\[\]—–/]", text):
        run = 0
        for tok in re.findall(r"[A-Za-z][A-Za-z\-]*", chunk):
            low = tok.lower()
            if low in STACK_STOP_WORDS or low.endswith("ed") or low.endswith("ing") or low.endswith("ly"):
                run = 0
            else:
                run += 1
                if run > best:
                    best = run
    return best


def _inspect_spelling_witness(
    before: str,
    after: str,
    non_equal: list,
    full_before: str,
    target_dialect: str | None,
) -> tuple[bool, set[str], list[str], list[str]]:
    """Return (is_witness, witnessed_tokens, extra_flags, extra_rejects)."""
    lex = get_lexicon()
    if not non_equal or len(non_equal) > 2:
        return False, set(), [], []
    witnessed: set[str] = set()
    flags: list[str] = []
    rejects: list[str] = []
    all_pairs = True

    for tag, a0, a1, b0, b1 in non_equal:
        old_seg = before[a0:a1].strip()
        new_seg = after[b0:b1].strip()
        if tag != "replace" or not re.fullmatch(r"[A-Za-z]+", old_seg) or not re.fullmatch(r"[A-Za-z]+", new_seg):
            all_pairs = False
            break
        ok_pair, fam, _ = lex.is_verified_pair_swap(old_seg, new_seg)
        if not ok_pair:
            all_pairs = False
            break
        # Verify sense/context rule if entry requires it
        entry_old = lex.entries.get(old_seg.lower())
        entry_new = lex.entries.get(new_seg.lower())
        if entry_old and entry_old.context_rule:
            # Locate old_seg in full_before
            pos = full_before.find(before)
            abs_start = (pos + a0) if pos >= 0 else a0
            _, eff, _, _ = lex.classify_occurrence(full_before, abs_start, abs_start + len(old_seg), old_seg)
            if eff is None:
                flags.append(f"P019_ambiguous_sense_context:{old_seg}->{new_seg}")
                all_pairs = False
                break
        if target_dialect == "UNRESOLVED_MIXED":
            flags.append(f"P019_needs_dialect_decision:{old_seg}->{new_seg}")
            all_pairs = False
            break
        if target_dialect and entry_new and lex.is_opposite_for_target(entry_new, target_dialect):
            rejects.append(f"Anti-Rule P019: dialect injection ({old_seg} -> {new_seg} conflicts with target '{target_dialect}')")
            all_pairs = False
            break
        witnessed.add(old_seg.lower())
        witnessed.add(new_seg.lower())

    return (all_pairs and bool(witnessed)), witnessed, flags, rejects


def _inspect_hyphenation_witness(
    before: str,
    after: str,
    non_equal: list,
    full_before: str,
    is_strict: bool,
) -> tuple[bool, set[str], list[str], list[str]]:
    """Validate mechanical hyphen <-> space swap against compound registry & right-head context.

    Returns (is_witness, witnessed_tokens, extra_flags, extra_rejects).
    """
    if not non_equal:
        return False, set(), [], []
    # Disallow en-dash, em-dash, minus as hyphenation witness
    for _, a0, a1, b0, b1 in non_equal:
        seg_a = before[a0:a1]
        seg_b = after[b0:b1]
        if any(ch in seg_a or ch in seg_b for ch in ("–", "—", "−")):
            return False, set(), ["P020_non_ascii_dash_in_hyphenation"], []

    # Check that before and after differ strictly by ASCII '-' <-> ' '
    norm_a = re.sub(r"[- ]+", " ", before)
    norm_b = re.sub(r"[- ]+", " ", after)
    if norm_a != norm_b:
        return False, set(), [], []

    always_h, attr_h, open_always, never_h = _load_compound_sets()
    witnessed: set[str] = set()
    flags: list[str] = []
    rejects: list[str] = []
    ok_all = True

    para_off = full_before.find(before)
    if para_off < 0:
        para_off = 0
        full_before = before

    # Extract each changed compound token span in before/after
    for _, a0, a1, b0, b1 in non_equal:
        # Expand to enclosing word/hyphen/space compound boundaries in before/after
        la, ra = a0, a1
        while la > 0 and (before[la - 1].isalnum() or before[la - 1] in "-°"):
            la -= 1
        while ra < len(before) and (before[ra].isalnum() or before[ra] in "-°"):
            ra += 1
        lb, rb = b0, b1
        while lb > 0 and (after[lb - 1].isalnum() or after[lb - 1] in "-°"):
            lb -= 1
        while rb < len(after) and (after[rb].isalnum() or after[rb] in "-°"):
            rb += 1

        old_c = before[la:ra].strip()
        new_c = after[lb:rb].strip()
        old_open = re.sub(r"[- ]+", " ", old_c).lower()
        new_hyph = re.sub(r"[- ]+", "-", new_c).lower()
        open_to_hyphen = ("-" not in old_c and "-" in new_c)
        hyphen_to_open = ("-" in old_c and "-" not in new_c)
        if not (open_to_hyphen or hyphen_to_open):
            ok_all = False
            break

        abs_left = para_off + la
        abs_right = para_off + ra
        left_ctx = full_before[:abs_left]
        right_ctx = full_before[abs_right:]

        m_right = re.match(r"^\s*([A-Za-z][A-Za-z\-]*|[.,;:!?)]|$)", right_ctx)
        right_tok = m_right.group(1) if m_right else ""
        right_low = right_tok.lower()

        if open_to_hyphen:
            parts = old_open.split()
            # 1. Never-hyphen (-ly adverb + adj)
            if old_open in never_h or (len(parts) == 2 and _LY_ADVERB_RE.match(parts[0]) and parts[0] not in _LY_NON_ADVERBS):
                rejects.append(f"Anti-Rule P020: -ly adverb modifier '{old_c}' must not be hyphenated")
                ok_all = False
                break
            # 2. Open-always established domain terms
            if old_open in open_always:
                rejects.append(f"Anti-Rule P020: '{old_c}' is an established open domain term (open_always)")
                ok_all = False
                break
            # 3. Unit-adjective rule (e.g. "30 min records" -> "30-min records")
            m_unit = UNIT_ADJ_OPEN_RE.fullmatch(old_c)
            if m_unit and UNIT_ADJ_HYPH_RE.fullmatch(new_c):
                # Reject preceding sign or range connector (e.g., "5–10 m", "±5 m")
                if re.search(r"[+\-−–±×/]\s*$", left_ctx):
                    flags.append(f"P020_unit_range_or_sign:{old_c}")
                    ok_all = False
                    break
                if right_low in UNIT_COMPAT_HEADS:
                    witnessed.update(words(old_c) + words(new_c))
                    continue
                if is_strict:
                    rejects.append(f"Anti-Rule P020: non-attributive unit modifier '{old_c}' lacks compatible head noun")
                else:
                    flags.append(f"P020_non_attributive_unit:{old_c}")
                ok_all = False
                break
            # 4. t test(s) -> t-test(s)
            if old_c in ("t test", "t tests") and new_c in ("t-test", "t-tests"):
                if re.search(r"\b(?:a|an|the|paired|unpaired|two-sample|one-sample|student['’]?s|welch['’]?s|using|used|performed|conducted)\s+$", left_ctx, re.I):
                    witnessed.update(words(old_c) + words(new_c))
                    continue
                flags.append("P020_missing_ttest_context")
                ok_all = False
                break
            # 5. Registered always_hyphen or hyphen_attributive (require verified head context!)
            is_leave_one = bool(re.fullmatch(r"leave one [a-z]+ out", old_open))
            if new_hyph in always_h or new_hyph in attr_h or is_leave_one:
                # Special check for "signed rank" -> needs test/procedure/comparison or preceding Wilcoxon
                if old_open == "signed rank":
                    if right_low in ("test", "tests", "procedure", "procedures", "comparison", "comparisons", "statistic", "statistics") or re.search(r"\bwilcoxon\s+$", left_ctx, re.I):
                        witnessed.update(words(old_c) + words(new_c))
                        continue
                    flags.append("P020_missing_head_context:signed_rank")
                    ok_all = False
                    break
                if not right_tok:
                    flags.append(f"P020_missing_head_context:{old_c}")
                    ok_all = False
                    break
                if right_tok in ".,;:!?)" or right_low in NON_ATTRIBUTIVE_RIGHT:
                    if is_strict:
                        rejects.append(f"Anti-Rule P020: non-attributive/nominal '{old_c}' before '{right_tok}' must remain open")
                    else:
                        flags.append(f"P020_non_attributive_hyphenation:{old_c}")
                    ok_all = False
                    break
                if right_low in ATTRIBUTIVE_HEADS or NOUN_SUFFIX_RE.search(right_low):
                    witnessed.update(words(old_c) + words(new_c))
                    continue
                flags.append(f"P020_unverified_head:{old_c}+{right_tok}")
                ok_all = False
                break
            # Unregistered compound hyphenation -> no automatic witness (falls through to normal checks)
            ok_all = False
            break
        elif hyphen_to_open:
            if old_c.lower() in always_h:
                if is_strict:
                    rejects.append(f"Anti-Rule P020: '{old_c}' is always-hyphenated and should not be opened")
                else:
                    flags.append(f"P020_hyphenation_regression:{old_c}")
                ok_all = False
                break
            if old_open in open_always:
                witnessed.update(words(old_c) + words(new_c))
                continue
            # Removing hyphen from non-attributive position (e.g. "in the warm-season.") is valid
            if not right_tok or right_tok in ".,;:!?)" or right_low in NON_ATTRIBUTIVE_RIGHT:
                witnessed.update(words(old_c) + words(new_c))
                continue
            ok_all = False
            break

    return (ok_all and bool(witnessed)), witnessed, flags, rejects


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
    elif issue == "hyphenation":
        has_hyph = any(
            "-" in (before[a0:a1] + after[b0:b1])
            for _, a0, a1, b0, b1 in non_equal
        )
        if not has_hyph:
            return "issue_diff_mismatch:hyphenation"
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
        lex = get_lexicon()
        for rw in rem_set:
            for aw in add_set:
                if _edit_distance_le2(rw, aw) or lex.is_verified_pair_swap(rw, aw)[0]:
                    matched = True
                    break
        if not matched:
            return "issue_diff_mismatch:spelling"
    return None


def _touches_citation_adjacency(before: str, after: str, non_equal: list, context: dict | None) -> bool:
    """P021: True if diff touches a numeric citation span or a single punctuation mark immediately adjacent to any citation.

    Note: Edits strictly inside plain author-year or Word citation fields (without touching adjacent
    punctuation) continue to flow to reference_protection.assert_safe_edit -> QUERY
    ('citation_manager_or_reference_list_read_only') for V3.2 backward compatibility.
    """
    if context and context.get("citation_spans"):
        edit_off = int(context.get("edit_offset", 0))
        c_spans = context["citation_spans"]
        full_b = context.get("before_paragraph") or before
        for _, a0, a1, _, _ in non_equal:
            lo, hi = edit_off + a0, edit_off + a1
            for item in c_spans:
                if len(item) == 3:
                    cs, ce, ckind = item
                else:
                    cs, ce, ckind = item[0], item[1], "NUMERIC"
                is_numeric = any(k in str(ckind).upper() for k in ("SUPERSCRIPT", "NUMERIC"))
                left_punct = (cs > 0 and full_b[cs - 1] in ".,;:")
                right_punct = (ce < len(full_b) and full_b[ce] in ".,;:")
                # Check touching adjacent single punctuation char on left or right
                if left_punct:
                    if (lo < hi and lo < cs and hi > cs - 1) or (lo == hi and cs - 1 <= lo <= cs):
                        return True
                if right_punct:
                    if (lo < hi and lo < ce + 1 and hi > ce) or (lo == hi and ce <= lo <= ce + 1):
                        return True
                # For numeric citations (e.g. superscript 1-3 or [1-3]), block touching the citation itself too
                if is_numeric:
                    if (lo < hi and lo < ce and hi > cs) or (lo == hi and cs <= lo <= ce):
                        return True

    # Standalone check for bracketed/Unicode-superscript/author-year punctuation adjacency
    for m in STANDALONE_CITE_ADJ_RE.finditer(before):
        cs, ce = m.start(), m.end()
        raw_c = m.group(0)
        is_numeric = raw_c.startswith("[") or any(ch in "⁰¹²³⁴⁵⁶⁷⁸⁹" for ch in raw_c)
        left_punct = (cs > 0 and before[cs - 1] in ".,;:")
        right_punct = (ce < len(before) and before[ce] in ".,;:")
        for _, a0, a1, _, _ in non_equal:
            if left_punct and ((a0 < a1 and a0 < cs and a1 > cs - 1) or (a0 == a1 and cs - 1 <= a0 <= cs)):
                return True
            if right_punct and ((a0 < a1 and a0 < ce + 1 and a1 > ce) or (a0 == a1 and ce <= a0 <= ce + 1)):
                return True
            if is_numeric and ((a0 < a1 and a0 < ce and a1 > cs) or (a0 == a1 and cs <= a0 <= ce)):
                return True
    return False


def gate_one(
    edit: dict,
    mode: str = "L1",
    anti_ai: str = "STANDARD",
    *,
    manuscript_dialect: str | None = None,
    uk_variant: str | None = None,
    context: dict | None = None,
    contract_mode: bool = False,
) -> dict:
    mode_norm = normalize_mode(mode)
    is_coarse = mode_norm in ("COARSE", "L1")
    is_strict = (anti_ai or "STANDARD").upper() == "STRICT"
    before = edit.get("before")
    after = edit.get("after")
    category = str(edit.get("category", "")).lower()
    is_mech = (category == "mech") or (str(edit.get("proposal_class", "")).upper() == "MECH")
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

    # Word-level opcode analysis
    opcodes = word_level_opcodes(before, after)
    non_equal = [op for op in opcodes if op[0] != "equal"]
    inserted_text = " ".join(after[b0:b1] for _, _, _, b0, b1 in non_equal)
    inserted_words = set(words(inserted_text))
    before_words_set = set(wb)
    newly_added_words = inserted_words - before_words_set

    # V4.2 P021: Citation adjacency guard (blocks touching citation spans or single adjacent punctuation)
    if _touches_citation_adjacency(before, after, non_equal, context):
        reject_reasons.append("Anti-Rule P021: edit touches a citation span or its immediately adjacent punctuation mark")

    # V4.2 P022: Cross-reference anchor immutability (Fig. 2b -> Fig. 2, Table 5 -> Table 4)
    if _extract_crossref_signature(before) != _extract_crossref_signature(after):
        reject_reasons.append("Anti-Rule P022: edit alters figure/table/supplementary cross-reference anchor or panel label")

    # V4.2 P017: Sentence-boundary contract guard + merge symmetry check (using shared _shared splitter)
    sents_b = split_sentences_local(before, min_words=1, keep_fragments=True)
    sents_a = split_sentences_local(after, min_words=1, keep_fragments=True)
    if len(sents_a) < len(sents_b):
        # Merge symmetry: merged sentence must not re-trigger Stage 1 >28w or >16w trailing clause
        for sa in sents_a:
            if len(WORD_TOKEN_RE.findall(sa)) > 28:
                reject_reasons.append("Merge symmetry guard: merged sentence exceeds 28 words and would re-trigger Stage 1 split")
                break
            m_tr = TRAILING_CLAUSE_RE.search(sa)
            if m_tr and len(WORD_TOKEN_RE.findall(m_tr.group(1))) > 16:
                reject_reasons.append("Merge symmetry guard: merged sentence has trailing >16-word relative/contrast clause")
                break
    if contract_mode and len(sents_a) != len(sents_b):
        reject_reasons.append("Anti-Rule P017: sentence boundary split/merge is owned by Stage 1 in contract mode")

    # V4.2 P018: Noun-stack lengthening guard in contract mode
    if contract_mode:
        sb_len = _max_nominal_stack_len(before)
        sa_len = _max_nominal_stack_len(after)
        if sa_len >= 4 and sa_len > sb_len:
            if is_strict:
                reject_reasons.append(f"Anti-Rule P018: edit lengthens prenominal noun stack ({sb_len}->{sa_len} slots) in contract mode")
            else:
                flags.append(f"P018_noun_stack_lengthening:{sb_len}->{sa_len}")

    # V4.2 P019 (Dialect injection + mechanical spelling witness) & P020 (Hyphenation witness)
    lex = get_lexicon()
    target_dialect = lex.normalize_target_dialect(
        manuscript_dialect or edit.get("manuscript_dialect"),
        uk_variant or edit.get("uk_variant"),
    )
    full_before = (context or {}).get("before_paragraph") or before
    full_after = (context or {}).get("after_paragraph") or after

    # Global P019 opposite-dialect injection guard across ALL issues when dialect is resolved
    if target_dialect and target_dialect != "UNRESOLVED_MIXED":
        for nw in sorted(newly_added_words):
            entry = lex.entries.get(nw)
            if entry and lex.is_opposite_for_target(entry, target_dialect):
                if entry.context_rule:
                    # Verify sense context in after before rejecting
                    m_nw = re.search(rf"\b{re.escape(nw)}\b", full_after, re.I)
                    if m_nw:
                        _, eff, _, _ = lex.classify_occurrence(full_after, m_nw.start(), m_nw.end(), m_nw.group(0))
                        if eff is None:
                            continue
                reject_reasons.append(f"Anti-Rule P019: opposite-dialect spelling '{nw}' injected against target '{target_dialect}'")

    mech_witness = False
    witnessed_tokens: set[str] = set()
    if issue == "spelling" or is_mech:
        ok_sp, sp_toks, sp_flags, sp_rejects = _inspect_spelling_witness(before, after, non_equal, full_before, target_dialect)
        flags.extend(sp_flags)
        reject_reasons.extend(sp_rejects)
        if ok_sp:
            mech_witness = True
            witnessed_tokens |= sp_toks
            response["mechanical_witness"] = "spelling"

    if not mech_witness and (issue == "hyphenation" or is_mech):
        ok_hy, hy_toks, hy_flags, hy_rejects = _inspect_hyphenation_witness(before, after, non_equal, full_before, is_strict)
        flags.extend(hy_flags)
        reject_reasons.extend(hy_rejects)
        if ok_hy:
            mech_witness = True
            witnessed_tokens |= hy_toks
            response["mechanical_witness"] = "hyphenation"

    if is_mech and not mech_witness and not flags and not reject_reasons:
        flags.append("mech_proposal_unverified")

    # Word-order permutation check (same multiset of words, changed sequence order)
    if not rem_c and not add_c and wb != wa:
        flags.append("word_order_permutation")

    # Protected single-word and phrase qualifiers (Counter-based: catches duplicate negation drop!)
    qual_changed = sorted(((set(rem_c.keys()) | set(add_c.keys())) - witnessed_tokens) & PROTECTED_SINGLE_QUALIFIERS)
    if qual_changed:
        flags.append("logical_scope_change:" + ",".join(qual_changed))
    bl, al = before.lower(), after.lower()
    for phrase in PROTECTED_PHRASE_QUALIFIERS:
        if bl.count(phrase) != al.count(phrase):
            flags.append("protected_qualifier_phrase:" + phrase.replace(" ", "_"))

    # Citation / statistical reference count check
    if len(CITE_STAT_RE.findall(before)) != len(CITE_STAT_RE.findall(after)):
        flags.append("citation_or_statistical_reference_change")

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
    p007_rem = (set(rem_c.keys()) - witnessed_tokens) & P007_CORE_NOUNS
    p007_add = (set(add_c.keys()) - witnessed_tokens) & P007_CORE_NOUNS
    if p007_rem and p007_add and p007_rem != p007_add:
        flags.append("P007_core_noun_shift:" + ",".join(sorted(p007_rem)) + "->" + ",".join(sorted(p007_add)))

    # Explicit P009: Metric-class term deleted or substituted
    metric_changed = sorted(((set(rem_c.keys()) | set(add_c.keys())) - witnessed_tokens) & METRIC_CLASS_TERMS)
    if metric_changed:
        flags.append("P009_metric_class_shift:" + ",".join(metric_changed))

    # Bidirectional Claim-Strength Ladder (epistemic & causal)
    for ladder_name, tier_map in (("epistemic", EPISTEMIC_TIER), ("causal", CAUSAL_TIER)):
        rem_tiers = [tier_map[w] for w in rem_c if w in tier_map and w not in witnessed_tokens]
        add_tiers = [tier_map[w] for w in add_c if w in tier_map and w not in witnessed_tokens]
        if rem_tiers and add_tiers:
            max_r, max_a = max(rem_tiers), max(add_tiers)
            if max_a > max_r:
                if is_strict and ((ladder_name == "causal" and max_a >= 3) or (ladder_name == "epistemic" and max_a >= 4)):
                    reject_reasons.append(f"Claim escalation blocked in STRICT ({ladder_name} tier {max_r}->{max_a})")
                else:
                    flags.append(f"claim_escalation:{ladder_name}_{max_r}_to_{max_a}")
            elif max_a < max_r:
                flags.append(f"claim_weakening:{ladder_name}_{max_r}_to_{max_a}")
        elif not rem_tiers and add_tiers and ladder_name == "epistemic" and max(add_tiers) == 1:
            flags.append("claim_weakening:new_epistemic_hedge")
        elif not rem_tiers and add_tiers and ((ladder_name == "epistemic" and max(add_tiers) >= 4) or (ladder_name == "causal" and max(add_tiers) >= 3)):
            if is_strict:
                reject_reasons.append(f"Unwarranted high-tier {ladder_name} verb introduced in STRICT")
            else:
                flags.append(f"claim_escalation:new_{ladder_name}_tier_{max(add_tiers)}")

    # Directional synonym/style pairs (single-word swap)
    is_approved_simplify = False
    if len(removed) == 1 and len(added) == 1 and not mech_witness:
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

    # Generic SCIENCE_SENSITIVE check (neutralizing ONLY verified mechanical witness tokens like modelled->modeled!)
    science_changes = sorted(((set(removed) | set(added)) - witnessed_tokens) & SCIENCE_SENSITIVE)
    if science_changes and not is_approved_simplify:
        flags.append("scientific_semantics:" + ",".join(science_changes))

    # Newly injected AI-obscurity & bloat guards
    bad_buzz = sorted((newly_added_words - witnessed_tokens) & UNAMBIGUOUS_AI_BUZZ)
    if bad_buzz:
        if is_strict:
            reject_reasons.append("AI buzzword injected in STRICT: " + ",".join(bad_buzz))
        else:
            flags.append("ai_buzzword_injected:" + ",".join(bad_buzz))

    for sw in sorted((newly_added_words - witnessed_tokens) & SENSE_GUARDED_AI):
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

    # Newly coined hyphenated compound injected (exempting witnessed conventional hyphenation only)
    if COINED_COMPOUND_RE:
        before_comps = {m.group(0).lower() for m in COINED_COMPOUND_RE.finditer(before)}
        after_comps = {m.group(0).lower() for m in COINED_COMPOUND_RE.finditer(after)}
        new_coined = sorted(
            c for c in (after_comps - before_comps)
            if c not in DOMAIN_SAFE_COMPOUNDS and c not in witnessed_tokens
        )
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

    # Section-aware checks
    if section == "results":
        if (newly_added_words - witnessed_tokens) & HEDGE_WORDS:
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
        and category in ("must_fix", "idiomatic", "mech")
    )

    if is_mech and max_atomic_w > 2:
        flags.append(f"mech_span_exceeds_2_tokens({max_atomic_w}>2)")
    elif not is_mech and max_atomic_w > MAX_ATOMIC_WORDS[mode_norm]:
        flags.append(f"span_exceeds_word_scale_for_{mode_norm}({max_atomic_w}>{MAX_ATOMIC_WORDS[mode_norm]}_words)")
    elif (similarity < MIN_SIM[mode_norm] or local_sim < MIN_LOCAL_SIM[mode_norm]) and not (atomic_prep or atomic_word_in_context or mech_witness):
        flags.append("too_much_rewriting_for_" + mode_norm)

    if is_coarse and issue == "structure":
        flags.append("structural_change_in_" + mode_norm)

    if issue == "other" and category not in ("must_fix", "mech"):
        flags.append("unsupported_general_style_edit")

    # Mechanical issue-vs-diff consistency cross-check (QUERY only, never downgrades REJECT)
    if issue in ("article", "preposition", "punctuation", "hyphenation", "agreement", "spelling") and not mech_witness:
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


def gate_edits(
    edits: list,
    mode: str = "L1",
    anti_ai: str = "STANDARD",
    *,
    manuscript_dialect: str | None = None,
    uk_variant: str | None = None,
    contexts: dict[int, dict] | None = None,
    contract_mode: bool = False,
) -> list:
    out = []
    seen = set()
    for i, e in enumerate(edits):
        ctx = contexts.get(i) if isinstance(contexts, dict) else None
        result = gate_one(
            e,
            mode,
            anti_ai,
            manuscript_dialect=manuscript_dialect,
            uk_variant=uk_variant,
            context=ctx,
            contract_mode=contract_mode,
        )
        result["proposal_id"] = i + 1
        if result["status"] == "ACCEPT":
            key = (e.get("paragraph_index"), e.get("before"))
            if key in seen:
                result.update(status="QUERY", reason="Duplicate target; potential overlapping edits")
            seen.add(key)
        out.append(result)
    return out


def main():
    from manuscript_io import ensure_utf8_stdio
    ensure_utf8_stdio()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("proposals")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--mode", choices=sorted(ALLOWED_MODES), default="L1")
    ap.add_argument("--anti-ai", choices=("OFF", "STANDARD", "STRICT"), default="STANDARD")
    ap.add_argument("--manuscript-dialect", choices=("auto", "us", "uk", "uk_oxford", "uk_ise"), default=None)
    ap.add_argument("--uk-variant", choices=("ise", "ize"), default=None)
    ap.add_argument("--contract-mode", action="store_true")
    args = ap.parse_args()
    payload = json.loads(Path(args.proposals).read_text(encoding="utf-8"))
    edits = payload.get("edits") if isinstance(payload, dict) else payload
    if not isinstance(edits, list):
        raise SystemExit('proposals must be a list or {"edits":[]}')
    out = gate_edits(
        edits,
        args.mode,
        args.anti_ai,
        manuscript_dialect=args.manuscript_dialect,
        uk_variant=args.uk_variant,
        contract_mode=args.contract_mode,
    )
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
