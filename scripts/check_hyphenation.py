#!/usr/bin/env python3
"""Deterministic compound-modifier hyphenation consistency checker (V4.2.0).

Consumes scripts/_shared/shared_compounds.json (byte-identical with Stage 1).
Zero-NLP, lexicon- and evidence-gated:
- Never ships a generic ADJ NOUN NOUN -> hyphenate rule (protects open_always
  domain terms like 'sensible heat flux', 'eddy covariance measurements',
  'net radiation', 'potential temperature').
- Distinguishes ATTRIBUTIVE vs NOMINAL (NOUN_PHRASE_OPEN) vs PREDICATIVE vs AMBIGUOUS
  (AMBIGUOUS is silently suppressed; 'during the warm season' + 'warm-season towers'
  is NOT a conflict!).
- Flags:
  1. Same-role intra-document conflicts (e.g. 'warm-season towers' vs 'warm season towers',
     'half-hourly' vs 'half hourly', 'eddy-covariance' vs 'eddy covariance').
  2. Lexicon-gated missing hyphens: always_hyphen ('signed rank', 'half hourly', 't test(s)'),
     attributive hyphen_attributive ('warm season', 'open water', 'gap filling', 'long term'),
     attributive unit adjectives ('30 min records', '1 h derivatives', '5 m tower').
  3. Over-hyphenation of open_always terms ('sensible-heat', 'eddy-covariance'), nominal
     positions ('during the warm-season.'), and -ly adverbs ('statistically-significant').
  4. Ambiguous >=4-slot prenominal stacks (e.g. 'direct longwave towers') routed to Stage 1
     (route_to='stage1') rather than blindly hyphenated.
- All findings default to REVIEW (grouped by pattern for low noise).
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re

from _shared import Document, load_shared_compounds
from manuscript_io import ensure_utf8_stdio, load_profile_config, load_structured, masked_paragraph_text, paragraph_zone

ELIGIBLE_ZONES = {"abstract", "main", "methods", "legends", "tables", "unknown"}
ELIGIBLE_ROLES = {"PROSE", "LIST_ITEM", "CAPTION", "TABLE_CELL"}

FUNC_NEXT = {
    "of", "in", "on", "at", "over", "during", "for", "from", "to", "with", "without", "by",
    "between", "across", "under", "within", "into", "onto", "than", "as", "is", "are", "was",
    "were", "be", "been", "being", "has", "have", "had", "can", "could", "may", "might",
    "will", "would", "should", "must", "shall", "that", "which", "who", "whom", "whose",
    "when", "where", "while", "whereas", "because", "although", "though", "if", "unless",
    "but", "nor", "yet", "so", "not", "also", "only", "still", "then", "thus", "therefore",
    "however", "moreover", "furthermore", "remained", "remains", "varied", "varies",
    "increased", "decreased", "declined", "rose", "fell", "changed", "showed", "exhibited",
    "keeps", "kept", "shows", "show", "gives", "gave", "uses", "used", "takes", "took",
    "makes", "made", "runs", "ran", "falls", "rises", "acts", "acted", "loses", "lost",
    "gains", "gained", "holds", "held", "sets", "set", "fits", "fit", "cuts", "cut",
    "leaves", "left", "stays", "stayed", "drives", "drove", "links", "linked",
    "shifts", "shifted", "drops", "dropped", "climbs", "climbed", "reverses", "reversed",
    "equals", "equaled", "equalled", "follows", "followed", "spans", "spanned",
    "covers", "covered", "produces", "produced", "yields", "yielded", "reduces", "reduced",
    "weakens", "weakened", "strengthens", "strengthened", "differs", "differed",
    "exceeds", "exceeded", "matches", "matched", "captures", "captured", "predicts", "predicted",
    "explains", "explained", "reflects", "reflected", "depends", "depended",
    "starts", "started", "ends", "ended", "turns", "turned", "places", "placed",
    "bounds", "bounded", "shapes", "shaped", "occurs", "occurred", "persists", "persisted",
    "emerges", "emerged", "improves", "improved", "worsens", "worsened",
    "provides", "provided", "requires", "required", "combines", "combined",
    "retains", "retained", "removes", "removed", "solves", "solved", "enters", "entered",
    "avoids", "avoided", "failed", "fails", "continued", "continues", "reopened", "cooled",
}
# Strict subset of always_hyphen compounds that MUST be hyphenated when written open
# (excludes journal-variable statistical forms like Nature's open 'P value' / 'U test' / 'F test')
STRICT_ALWAYS_HYPHEN_OPEN = {
    "signed-rank", "half-hourly", "two-sided", "two-tailed", "one-sided", "one-tailed",
    "cross-validated", "cross-sectional", "t-test", "t-tests",
    "leave-one-out", "leave-one-forest-out", "leave-one-site-out",
    "leave-one-station-out", "leave-one-tower-out", "block-cross-validated",
}
COORD = {"and", "or"}
COPULAS = {"is", "are", "was", "were", "be", "been", "being", "remained", "remains", "became", "becomes", "seems", "seemed", "appears", "appeared"}
DETS = {"the", "a", "an", "this", "these", "those", "each", "every", "its", "their", "our", "my", "your"}
NOUN_SUFFIX_RE = re.compile(r"(?:tion|sion|ment|ness|ity|ance|ence|ure|ism|ogy|ics|ers?|ors?)$", re.I)
ADJ_SUFFIX_RE = re.compile(r"(?:al|ive|ous|ic|ary|ent|ant|able|ible|ly)$", re.I)

# Curated head-noun families per GPT §3.2 & Claude §d2
CURATED_PAIR_HEADS: dict[tuple[str, str], set[str]] = {
    ("half", "hourly"): {"record", "records", "observation", "observations", "step", "steps", "average", "averages", "measurement", "measurements", "data", "series", "interval", "intervals", "scale", "resolution", "eddy", "sensible", "latent", "temperature", "wind", "radiation", "random", "flux", "uncertainty", "uncertainties"},
    ("eddy", "covariance"): {"sensible", "latent", "flux", "fluxes", "site", "sites", "record", "records", "observation", "observations", "measurement", "measurements", "tower", "towers", "data", "dataset", "datasets", "network", "system", "systems", "station", "stations", "method", "technique"},
    ("warm", "season"): {"tower", "towers", "site", "sites", "record", "records", "response", "responses", "temperature", "temperatures", "mean", "means", "observation", "observations", "flux", "fluxes", "slope", "slopes", "evening", "midday", "nighttime", "daytime", "data", "period", "average", "averages", "cooling", "warming", "coupling", "decoupling", "gradient", "gradients", "profile", "profiles"},
    ("cold", "season"): {"tower", "towers", "site", "sites", "record", "records", "response", "responses", "temperature", "temperatures", "mean", "means", "observation", "observations", "flux", "fluxes", "slope", "slopes", "data", "period", "average", "averages"},
    ("potential", "temperature"): {"gradient", "gradients", "profile", "profiles", "inversion", "inversions", "difference", "differences", "measurement", "measurements", "lapse", "stratification", "deficit"},
    ("forest", "floor"): {"temperature", "temperatures", "sensor", "sensors", "flux", "fluxes", "litter", "respiration", "air", "surface", "microclimate", "cooling", "warming", "level", "data", "measurement", "measurements"},
    ("near", "zero"): {"value", "values", "response", "responses", "gradient", "gradients", "slope", "slopes", "flux", "fluxes", "bias", "biases", "difference", "differences", "change", "changes", "sensitivity", "correlation", "offset", "residual", "residuals", "net"},
    ("measurement", "error"): {"model", "models", "variance", "variances", "correction", "corrections", "estimate", "estimates", "term", "terms", "bias", "attenuation", "regression", "framework", "adjustment"},
    ("multiple", "testing"): {"correction", "corrections", "procedure", "procedures", "adjustment", "adjustments", "problem", "problems", "control", "threshold", "thresholds"},
    ("energy", "balance"): {"closure", "equation", "equations", "residual", "residuals", "correction", "corrections", "component", "components", "model", "models", "budget", "partitioning", "ratio", "imbalance"},
    ("open", "water"): {"tower", "towers", "site", "sites", "observation", "observations", "measurement", "measurements", "eddy", "flux", "fluxes", "surface", "surfaces", "evaporation", "evapotranspiration", "record", "records", "area", "areas", "habitat", "habitats", "wetland", "wetlands"},
    ("gap", "filling"): {"method", "methods", "algorithm", "algorithms", "procedure", "procedures", "approach", "approaches", "model", "models", "scheme", "schemes", "step", "steps", "uncertainty", "error", "data", "records", "bias", "impact", "effects"},
    ("direct", "longwave"): {"tower", "towers", "site", "sites", "observation", "observations", "measurement", "measurements", "sensor", "sensors", "data", "record", "records", "pyrgeometer", "pyrgeometers", "subset", "network"},
}

REGISTERED_NOUN_PHRASES = {
    ("warm", "season"), ("cold", "season"), ("growing", "season"), ("forest", "floor"),
    ("eddy", "covariance"), ("energy", "balance"), ("potential", "temperature"),
    ("measurement", "error"), ("multiple", "testing"), ("open", "water"), ("gap", "filling"),
    ("long", "term"), ("short", "term"), ("real", "time"), ("steady", "state"),
    ("sensible", "heat"), ("latent", "heat"), ("net", "radiation"), ("boundary", "layer"),
    ("land", "surface"), ("soil", "moisture"), ("soil", "temperature"), ("air", "temperature"),
    ("surface", "temperature"), ("wind", "speed"), ("canopy", "height"), ("water", "vapor"),
    ("water", "vapour"), ("carbon", "dioxide"), ("friction", "velocity"), ("time", "series"),
    ("least", "squares"),
}

COMMON_HEADS = {
    "flux", "fluxes", "data", "dataset", "datasets", "observation", "observations",
    "measurement", "measurements", "method", "methods", "algorithm", "algorithms",
    "test", "tests", "statistic", "statistics", "tower", "towers", "site", "sites",
    "station", "stations", "interval", "intervals", "period", "periods", "slope", "slopes",
    "responsiveness", "profile", "profiles", "gradient", "gradients", "analysis", "analyses",
    "average", "averages", "mean", "means", "record", "records", "network", "networks",
    "footprint", "footprints", "study", "studies", "effect", "effects", "trend", "trends",
    "comparison", "comparisons", "model", "models", "validation", "procedure", "procedures",
    "result", "results", "experiment", "experiments", "estimate", "estimates", "application",
    "applications", "monitoring", "sensor", "sensors", "resolution", "scale", "scales",
    "series", "window", "windows", "step", "steps", "derivative", "derivatives",
    "uncertainty", "uncertainties", "error", "errors", "bias", "biases", "variance",
    "correction", "corrections", "adjustment", "adjustments", "closure", "equation", "equations",
    "residual", "residuals", "component", "components", "temperature", "temperatures",
    "cooling", "warming", "heating", "coupling", "decoupling", "regime", "regimes",
    "pattern", "patterns", "response", "responses", "behavior", "behaviour", "change", "changes",
    "difference", "differences", "value", "values", "level", "levels", "layer", "layers",
    "depth", "depths", "height", "heights", "core", "cores", "plot", "plots", "transect", "transects",
    "grid", "grids", "sample", "samples", "p-value", "p-values", "threshold", "thresholds",
    "subset", "subsets", "group", "groups", "category", "categories", "class", "classes",
    "ecosystem", "ecosystems", "forest", "forests", "wetland", "wetlands", "canopy", "surface",
}

UNIT_HEADS_BY_DIM = {
    "time": {"interval", "intervals", "step", "steps", "record", "records", "derivative", "derivatives", "average", "averages", "window", "windows", "resolution", "observation", "observations", "period", "periods", "sampling", "mean", "means", "bin", "bins", "flux", "fluxes", "eddy", "data", "series", "run", "runs", "lag", "lags", "cycle", "cycles", "segment", "segments"},
    "length": {"core", "cores", "profile", "profiles", "tower", "towers", "plot", "plots", "transect", "transects", "depth", "depths", "layer", "layers", "grid", "grids", "resolution", "sensor", "sensors", "height", "heights", "buffer", "buffers", "spacing", "band", "bands", "pixel", "pixels", "cell", "cells", "fetch"},
    "mass": {"sample", "samples", "dose", "doses", "pellet", "pellets", "mixture", "mixtures", "aliquot", "aliquots"},
    "temp": {"difference", "differences", "increment", "increments", "threshold", "thresholds", "step", "steps", "bin", "bins", "gradient", "gradients", "warming", "cooling"},
}
UNIT_DIM = {
    "s": "time", "ms": "time", "min": "time", "h": "time", "hr": "time", "d": "time", "day": "time", "yr": "time",
    "m": "length", "cm": "length", "mm": "length", "km": "length",
    "kg": "mass", "g": "mass", "mg": "mass",
    "K": "temp", "°C": "temp",
}

HYPH_BIGRAM_RE = re.compile(r"(?<![A-Za-z0-9\-\u2010\u2011])([A-Za-z]{2,})[\-\u2010\u2011]([A-Za-z]{2,})(?![A-Za-z0-9\-\u2010\u2011])")
SUSPENDED_HYPH_RE = re.compile(r"\b[A-Za-z]+-\s+(?:and|or)\s+[A-Za-z]+-[A-Za-z]+\b", re.I)
UNIT_OPEN_RE = re.compile(r"(?<![\w.+\-\u2212\u2013])(\d+(?:\.\d+)?)[ \t\u00a0\u202f]+(s|ms|min|h|hr|d|m|cm|mm|km|kg|g|K|°C)(?![A-Za-z0-9/°²³⁻])")
TTEST_OPEN_RE = re.compile(r"(?<![A-Za-z0-9\-])(t)[ \t]+(tests?)\b")
SIGNED_RANK_OPEN_RE = re.compile(r"\b(signed)[ \t]+(rank)\b", re.I)
TWO_TAILED_OPEN_RE = re.compile(r"\b(two|one)[ \t]+(tailed|sided)\b", re.I)
LEAVE_ONE_OPEN_RE = re.compile(r"\b(leave)[ \t]+(one)(?:[ \t]+([a-z]+))?[ \t]+(out)\b", re.I)
LY_HYPH_RE = re.compile(r"\b([a-z]{4,}ly)-([a-z]{3,})\b", re.I)
LY_NON_ADVERBS = {"early", "hourly", "daily", "weekly", "monthly", "yearly", "family", "friendly", "likely", "unlikely", "only", "supply", "apply", "reply", "anomaly", "butterfly"}
DIRECT_LONGWAVE_STACK_RE = re.compile(r"\bdirect\s+longwave\s+(?:towers?|sites?|stations?|observations?|measurements?|subset)\b", re.I)


def _bootstrap_doc_nouns(doc: Document) -> set[str]:
    counts: Counter[str] = Counter()
    for p in doc.paragraphs:
        if paragraph_zone(p) not in ELIGIBLE_ZONES:
            continue
        toks = re.findall(r"[A-Za-z]+", masked_paragraph_text(p))
        for w1, w2 in zip(toks, toks[1:]):
            if w1.lower() in DETS:
                w2l = w2.lower()
                if len(w2l) >= 3 and not ADJ_SUFFIX_RE.search(w2l):
                    counts[w2l] += 1
    return {w for w, c in counts.items() if c >= 2}


def _classify_role(
    text: str,
    start: int,
    end: int,
    pair: tuple[str, str],
    doc_nouns: set[str],
) -> tuple[str, str | None]:
    """Classify compound occurrence role: ATTRIBUTIVE | NOUN_PHRASE_OPEN | PREDICATIVE | AMBIGUOUS.

    Returns (role, parsed_head_or_None).
    """
    left = text[:start]
    right = text[end:]

    # Skip suspended hyphens immediately adjacent (e.g. "warm- and cold-season")
    if re.search(r"-\s+(?:and|or)\s+$", left, re.I) or re.match(r"^-\s+(?:and|or)\b", right, re.I):
        return "AMBIGUOUS", None

    # Inspect left token for copula (predicative check)
    left_words = re.findall(r"[A-Za-z]+", left[-40:])
    prev_w = left_words[-1].lower() if left_words else ""

    # Inspect right token immediately following the compound
    m_r = re.match(r"^[ \t\u00a0\u202f]*([.,;:!?)\]]|[A-Za-z][A-Za-z\-]*|$)", right)
    nxt = m_r.group(1) if m_r else ""
    nxt_l = nxt.lower()

    is_boundary = (not nxt) or (nxt in ".,;:!?)]") or (nxt_l in FUNC_NEXT)
    if is_boundary:
        if prev_w in COPULAS or (len(left_words) >= 2 and left_words[-2].lower() in COPULAS and prev_w in ("very", "nearly", "almost", "quite", "relatively", "still")):
            return "PREDICATIVE", None
        if pair in REGISTERED_NOUN_PHRASES:
            return "NOUN_PHRASE_OPEN", None
        return "NOMINAL", None

    if nxt_l in COORD:
        return "AMBIGUOUS", None

    # Check curated pair-specific heads first, then common heads / doc nouns / noun suffixes
    pair_heads = CURATED_PAIR_HEADS.get(pair, set())
    # Also inspect next 2 tokens for compound heads like "soil carbon flux", "random river uncertainty"
    r_toks = re.findall(r"[A-Za-z][A-Za-z\-]*", right[:60])[:4]
    first_head = r_toks[0].lower() if r_toks else nxt_l
    first_base = first_head.split("-")[0]

    if first_head in pair_heads or first_base in pair_heads:
        return "ATTRIBUTIVE", first_head
    if first_head in COMMON_HEADS or first_head in doc_nouns or NOUN_SUFFIX_RE.search(first_head):
        return "ATTRIBUTIVE", first_head

    # Check if next token is an adjective/modifier followed by a confirmed head noun (e.g. "warm season evening slopes")
    if len(r_toks) >= 2:
        second = r_toks[1].lower()
        if first_head not in FUNC_NEXT and (second in pair_heads or second in COMMON_HEADS or second in doc_nouns or NOUN_SUFFIX_RE.search(second)):
            return "ATTRIBUTIVE", f"{first_head} {second}"

    return "AMBIGUOUS", None


def _loc(p, s: int, e: int) -> dict:
    return {
        "part": p.part,
        "paragraph_index": p.index,
        "line": p.line,
        "section_id": p.section_id,
        "start": s,
        "end": e,
    }


def audit_document(doc: Document, *, profile: dict | None = None) -> dict:
    cfg = profile or {}
    compounds = load_shared_compounds()
    always_h = {x.lower() for x in compounds.get("always_hyphen", [])}
    attr_h = {x.lower() for x in compounds.get("hyphen_attributive", [])}
    open_always = {tuple(x.lower().split()) for x in compounds.get("open_always", []) if len(x.split()) == 2}
    never_h = {tuple(x.lower().split()) for x in compounds.get("never_hyphen", []) if len(x.split()) == 2}
    leave_entities = {x.lower() for x in compounds.get("productive_triple_hyphens_ok", {}).get("leave_out_entities", [])}

    # Profile overrides for compound preferences (e.g. {"eddy covariance": "open", "open water": "hyphen"})
    comp_prefs = {str(k).lower().replace("-", " "): str(v).lower() for k, v in (cfg.get("compound_preferences") or {}).items()}
    unit_policy = str(cfg.get("unit_adjective_hyphen", "review")).lower()

    doc_nouns = _bootstrap_doc_nouns(doc)
    paragraphs_scanned = 0

    # Collect occurrences of hyphenated and open bigrams
    # pair_occ[(w1, w2)] = list of dicts {form: "hyphen"|"open", role, head, loc, text}
    pair_occ: dict[tuple[str, str], list[dict]] = {}
    observed_hyphen_pairs: set[tuple[str, str]] = set()
    candidates: list[dict] = []
    stage1_routes: list[dict] = []

    eligible_paras = []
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
        # Mask suspended hyphen spans so they never produce false conflicts
        for sm in SUSPENDED_HYPH_RE.finditer(masked):
            masked = masked[:sm.start()] + (" " * (sm.end() - sm.start())) + masked[sm.end():]
        eligible_paras.append((p, masked))

        # Pass 1: collect all hyphenated bigrams
        for m in HYPH_BIGRAM_RE.finditer(masked):
            w1, w2 = m.group(1).lower(), m.group(2).lower()
            pair = (w1, w2)
            observed_hyphen_pairs.add(pair)
            role, head = _classify_role(masked, m.start(), m.end(), pair, doc_nouns)
            pair_occ.setdefault(pair, []).append({
                "form": "hyphen",
                "surface": m.group(0),
                "role": role,
                "head": head,
                "loc": _loc(p, m.start(), m.end()),
                "excerpt": p.text[max(0, m.start() - 25): min(len(p.text), m.end() + 30)].strip(),
            })

    # Also track all curated 2-word pairs from always_h, attr_h, open_always
    tracked_pairs = set(observed_hyphen_pairs)
    for item in always_h | attr_h:
        parts = item.split("-")
        if len(parts) == 2:
            tracked_pairs.add((parts[0], parts[1]))
    tracked_pairs |= open_always
    tracked_pairs |= set(CURATED_PAIR_HEADS.keys())

    # Pass 2: collect open occurrences of tracked pairs + Layer 2 deterministic rules
    for p, masked in eligible_paras:
        # 2a. Open occurrences of tracked pairs
        # Scan word bigrams efficiently
        wtoks = [(m.group(0), m.start(), m.end()) for m in re.finditer(r"[A-Za-z]+", masked)]
        for idx in range(len(wtoks) - 1):
            w1_raw, s1, e1 = wtoks[idx]
            w2_raw, s2, e2 = wtoks[idx + 1]
            # Must be separated strictly by horizontal whitespace (no punctuation or hyphen)
            between = masked[e1:s2]
            if not re.fullmatch(r"[ \t\u00a0\u202f]+", between):
                continue
            pair = (w1_raw.lower(), w2_raw.lower())
            if pair not in tracked_pairs:
                continue
            # Ensure not part of a hyphenated chain on either side
            if (s1 > 0 and masked[s1 - 1] in "-\u2010\u2011") or (e2 < len(masked) and masked[e2] in "-\u2010\u2011"):
                continue
            role, head = _classify_role(masked, s1, e2, pair, doc_nouns)
            pair_occ.setdefault(pair, []).append({
                "form": "open",
                "surface": masked[s1:e2],
                "role": role,
                "head": head,
                "loc": _loc(p, s1, e2),
                "excerpt": p.text[max(0, s1 - 25): min(len(p.text), e2 + 30)].strip(),
            })

        # 2b. Unit-adjective open rule: "30 min records", "1 h derivatives", "5 m tower"
        for m in UNIT_OPEN_RE.finditer(masked):
            num_s, unit_s = m.group(1), m.group(2)
            dim = UNIT_DIM.get(unit_s)
            if not dim:
                continue
            right = masked[m.end():]
            # Reject following unit/exponent/operator ("60 W m⁻²", "30 min per day", "30 min × 2")
            if re.match(r"^[ \t]*(?:per\b|/|×|m[⁻\-²³]|W\b|s[⁻\-]|K\b|Hz\b)", right):
                continue
            r_words = re.findall(r"[A-Za-z][A-Za-z\-]*", right[:55])[:3]
            if not r_words:
                continue
            # Permit at most 2 recognized modifiers before a dimension-compatible head
            compat = UNIT_HEADS_BY_DIM[dim]
            matched_head = None
            for rw in r_words[:3]:
                rl = rw.lower()
                if rl in FUNC_NEXT or rl in COORD:
                    break
                if rl in compat:
                    matched_head = rw
                    break
            if matched_head:
                candidates.append({
                    "rule_id": "UNIT_ADJECTIVE_HYPHEN",
                    "severity": "FAIL" if unit_policy == "hyphen" else "REVIEW",
                    "loc": _loc(p, m.start(), m.end()),
                    "usage": "ATTRIBUTIVE",
                    "head": matched_head,
                    "before": m.group(0),
                    "after": f"{num_s}-{unit_s}",
                    "excerpt": p.text[max(0, m.start() - 20): min(len(p.text), m.end() + 30)].strip(),
                })

        # 2c. Open "t test(s)" (case-sensitive 't')
        for m in TTEST_OPEN_RE.finditer(masked):
            left = masked[:m.start()]
            if re.search(r"\b(?:a|an|the|paired|unpaired|two-sample|one-sample|student['’]?s|welch['’]?s|using|used|performed|conducted|via|by|with)\s+$", left, re.I):
                candidates.append({
                    "rule_id": "ALWAYS_HYPHEN_TTEST",
                    "severity": "REVIEW",
                    "loc": _loc(p, m.start(), m.end()),
                    "usage": "ATTRIBUTIVE",
                    "head": m.group(2),
                    "before": m.group(0),
                    "after": f"t-{m.group(2)}",
                    "excerpt": p.text[max(0, m.start() - 25): min(len(p.text), m.end() + 25)].strip(),
                })

        # 2d. Open "signed rank"
        for m in SIGNED_RANK_OPEN_RE.finditer(masked):
            left = masked[:m.start()]
            right = masked[m.end():]
            m_rw = re.match(r"^\s*([A-Za-z][A-Za-z\-]*)", right)
            rw = m_rw.group(1).lower() if m_rw else ""
            if rw in ("test", "tests", "procedure", "procedures", "comparison", "comparisons", "statistic", "statistics") or re.search(r"\bwilcoxon\s+$", left, re.I):
                candidates.append({
                    "rule_id": "ALWAYS_HYPHEN_SIGNED_RANK",
                    "severity": "REVIEW",
                    "loc": _loc(p, m.start(), m.end()),
                    "usage": "ATTRIBUTIVE",
                    "head": rw or "Wilcoxon",
                    "before": m.group(0),
                    "after": f"{m.group(1)}-{m.group(2)}",
                    "excerpt": p.text[max(0, m.start() - 25): min(len(p.text), m.end() + 25)].strip(),
                })

        # 2e. Open "two tailed" / "two sided" / "one tailed" / "one sided"
        for m in TWO_TAILED_OPEN_RE.finditer(masked):
            right = masked[m.end():]
            m_rw = re.match(r"^\s*([A-Za-z][A-Za-z\-]*)", right)
            rw = m_rw.group(1).lower() if m_rw else ""
            if rw in ("test", "tests", "procedure", "procedures", "comparison", "comparisons", "p-value", "p-values", "wilcoxon", "sign", "signed-rank", "t-test", "t-tests", "bootstrap", "permutation", "probability", "significance"):
                candidates.append({
                    "rule_id": "ALWAYS_HYPHEN_STAT_MODIFIER",
                    "severity": "REVIEW",
                    "loc": _loc(p, m.start(), m.end()),
                    "usage": "ATTRIBUTIVE",
                    "head": rw,
                    "before": m.group(0),
                    "after": f"{m.group(1)}-{m.group(2)}",
                    "excerpt": p.text[max(0, m.start() - 25): min(len(p.text), m.end() + 25)].strip(),
                })

        # 2f. Open "leave one [ENTITY] out"
        for m in LEAVE_ONE_OPEN_RE.finditer(masked):
            ent = m.group(3)
            if ent and ent.lower() not in leave_entities:
                continue
            right = masked[m.end():]
            m_rw = re.match(r"^\s*([A-Za-z][A-Za-z\-]*)", right)
            rw = m_rw.group(1).lower() if m_rw else ""
            if rw in COMMON_HEADS or rw in doc_nouns or NOUN_SUFFIX_RE.search(rw):
                after = f"{m.group(1)}-{m.group(2)}-{ent}-{m.group(4)}" if ent else f"{m.group(1)}-{m.group(2)}-{m.group(4)}"
                candidates.append({
                    "rule_id": "ALWAYS_HYPHEN_LEAVE_ONE_OUT",
                    "severity": "REVIEW",
                    "loc": _loc(p, m.start(), m.end()),
                    "usage": "ATTRIBUTIVE",
                    "head": rw,
                    "before": m.group(0),
                    "after": after,
                    "excerpt": p.text[max(0, m.start() - 20): min(len(p.text), m.end() + 25)].strip(),
                })

        # 2g. -ly adverb hyphenation error ("statistically-significant", "widely-used")
        for m in LY_HYPH_RE.finditer(masked):
            w1, w2 = m.group(1).lower(), m.group(2).lower()
            if w1 in LY_NON_ADVERBS:
                continue
            if (w1, w2) in never_h or (w1.endswith("ly") and w2 not in ("based", "driven") and w1 not in LY_NON_ADVERBS):
                candidates.append({
                    "rule_id": "NEVER_HYPHEN_LY_ADVERB",
                    "severity": "REVIEW",
                    "loc": _loc(p, m.start(), m.end()),
                    "usage": "MODIFIER",
                    "head": w2,
                    "before": m.group(0),
                    "after": f"{m.group(1)} {m.group(2)}",
                    "excerpt": p.text[max(0, m.start() - 20): min(len(p.text), m.end() + 25)].strip(),
                })

        # 2h. Ambiguous >=4-slot / 'direct longwave towers' routed to Stage 1 (never auto-hyphenated!)
        for m in DIRECT_LONGWAVE_STACK_RE.finditer(masked):
            stage1_routes.append({
                "rule_id": "ROUTE_TO_STAGE1_AMBIGUOUS_STACK",
                "route_to": "stage1",
                "loc": _loc(p, m.start(), m.end()),
                "surface": m.group(0),
                "suggestion": "Clarify modifier scope in Stage 1 (e.g., 'towers with direct longwave measurements') rather than inserting a mechanical hyphen.",
                "excerpt": p.text[max(0, m.start() - 20): min(len(p.text), m.end() + 25)].strip(),
            })

    # Analyze Detector (i) same-role variants & Detector (ii) lexicon-gated attributive compounds
    variants: list[dict] = []
    findings: list[dict] = []
    seen_candidate_locs: set[tuple[int, int, int]] = {
        (c["loc"]["paragraph_index"], c["loc"]["start"], c["loc"]["end"]) for c in candidates
    }

    for pair, occs in sorted(pair_occ.items()):
        open_str = f"{pair[0]} {pair[1]}"
        hyph_str = f"{pair[0]}-{pair[1]}"
        pref = comp_prefs.get(open_str)
        if pref is None:
            if pair in open_always:
                pref = "open"
            elif hyph_str in always_h:
                pref = "hyphen"
            elif hyph_str in attr_h:
                pref = "hyphen_attributive"

        attr_open = [o for o in occs if o["form"] == "open" and o["role"] == "ATTRIBUTIVE"]
        attr_hyph = [o for o in occs if o["form"] == "hyphen" and o["role"] == "ATTRIBUTIVE"]
        nom_hyph = [o for o in occs if o["form"] == "hyphen" and o["role"] in ("NOMINAL", "NOUN_PHRASE_OPEN", "PREDICATIVE")]

        # 1. Same-role ATTRIBUTIVE conflict (both open and hyphenated appear in attributive use!)
        if attr_open and attr_hyph:
            # For generic (non-curated) pairs, require a shared literal head family to avoid unrelated false conflicts
            is_curated = (pair in CURATED_PAIR_HEADS or pair in open_always or hyph_str in always_h or hyph_str in attr_h)
            open_heads = {o["head"] for o in attr_open if o["head"]}
            hyph_heads = {o["head"] for o in attr_hyph if o["head"]}
            if is_curated or (open_heads & hyph_heads):
                preferred_form = (
                    open_str if pref == "open"
                    else (hyph_str if pref in ("hyphen", "hyphen_attributive")
                          else (hyph_str if len(attr_hyph) > len(attr_open) else (open_str if len(attr_open) > len(attr_hyph) else None)))
                )
                vrow = {
                    "pair": [pair[0], pair[1]],
                    "usage": "ATTRIBUTIVE",
                    "head_family": open_str.replace(" ", "_"),
                    "open": [o["loc"] for o in attr_open],
                    "hyphenated": [o["loc"] for o in attr_hyph],
                    "open_heads": sorted(open_heads),
                    "hyphenated_heads": sorted(hyph_heads),
                    "preferred": preferred_form,
                }
                variants.append(vrow)
                findings.append({
                    "code": "ATTRIBUTIVE_CONFLICT",
                    "severity": "REVIEW",
                    "loc": attr_open[0]["loc"],
                    "related": ([o["loc"] for o in attr_open[1:5]] + [o["loc"] for o in attr_hyph[:5]])[:10],
                    "message": (
                        f"Intra-document attributive hyphenation mix for '{open_str}': "
                        f"{len(attr_open)} open vs {len(attr_hyph)} hyphenated"
                        + (f" (policy recommends '{preferred_form}')" if preferred_form else " (choose one form consistently)")
                    ),
                    "details": {
                        "pair": [pair[0], pair[1]],
                        "open_count": len(attr_open),
                        "hyphenated_count": len(attr_hyph),
                        "open_heads": sorted(open_heads),
                        "hyphenated_heads": sorted(hyph_heads),
                        "preferred": preferred_form,
                    },
                })
                # Mark open locs seen so we don't duplicate them as a separate lexicon candidate
                for o in attr_open:
                    seen_candidate_locs.add((o["loc"]["paragraph_index"], o["loc"]["start"], o["loc"]["end"]))

        # 2. open_always over-hyphenated (e.g., "sensible-heat", "eddy-covariance", "potential-temperature")
        if pair in open_always and not (attr_open and attr_hyph):
            all_hyph = [o for o in occs if o["form"] == "hyphen"]
            if all_hyph:
                findings.append({
                    "code": "OPEN_ALWAYS_HYPHENATED",
                    "severity": "REVIEW",
                    "loc": all_hyph[0]["loc"],
                    "related": [o["loc"] for o in all_hyph[1:10]],
                    "message": f"Established open domain term '{open_str}' appears hyphenated {len(all_hyph)} time(s); prefer open '{open_str}'.",
                    "details": {"pair": [pair[0], pair[1]], "count": len(all_hyph), "preferred": open_str},
                })

        # 3. NOMINAL/PREDICATIVE over-hyphenation ONLY for explicitly registered hyphen_attributive pairs
        # (never flag proper names like STEMMUS-SCOPE / AU-ASM / Noah-MP or permanent words like trade-off / pre-evening)
        if nom_hyph and hyph_str in attr_h and hyph_str not in always_h and pair not in open_always:
            # Exclude uppercase proper names / site codes
            lower_nom = [o for o in nom_hyph if not any(ch.isupper() for ch in o["surface"][1:])]
            if lower_nom:
                findings.append({
                    "code": "NOMINAL_OVER_HYPHENATED",
                    "severity": "REVIEW",
                    "loc": lower_nom[0]["loc"],
                    "related": [o["loc"] for o in lower_nom[1:10]],
                    "message": f"Attributive compound '{hyph_str}' appears hyphenated {len(lower_nom)} time(s) in nominal/predicative position; prefer open '{open_str}'.",
                    "details": {"pair": [pair[0], pair[1]], "count": len(lower_nom), "preferred": open_str},
                })

        # 4. Lexicon-gated missing hyphens on open attributive uses (half hourly, warm season, open water, gap filling, long term, etc.)
        if hyph_str in STRICT_ALWAYS_HYPHEN_OPEN and open_str not in ("signed rank", "t test", "t tests", "two tailed", "two sided", "one tailed", "one sided"):
            all_open = [o for o in occs if o["form"] == "open" and o["role"] != "AMBIGUOUS"]
            for o in all_open:
                key = (o["loc"]["paragraph_index"], o["loc"]["start"], o["loc"]["end"])
                if key in seen_candidate_locs:
                    continue
                seen_candidate_locs.add(key)
                candidates.append({
                    "rule_id": "ALWAYS_HYPHEN_OPEN",
                    "severity": "REVIEW",
                    "loc": o["loc"],
                    "usage": o["role"],
                    "head": o["head"],
                    "before": o["surface"],
                    "after": hyph_str if o["surface"].islower() else (hyph_str[0].upper() + hyph_str[1:]),
                    "excerpt": o["excerpt"],
                })
        elif hyph_str in attr_h and pair not in open_always and pair != ("direct", "longwave"):
            for o in attr_open:
                key = (o["loc"]["paragraph_index"], o["loc"]["start"], o["loc"]["end"])
                if key in seen_candidate_locs:
                    continue
                seen_candidate_locs.add(key)
                candidates.append({
                    "rule_id": "COMPOUND_STYLE_CANDIDATE" if open_str in ("open water", "gap filling") else "HYPHEN_ATTRIBUTIVE_OPEN",
                    "severity": "REVIEW",
                    "loc": o["loc"],
                    "usage": "ATTRIBUTIVE",
                    "head": o["head"],
                    "before": o["surface"],
                    "after": hyph_str if o["surface"].islower() else (hyph_str[0].upper() + hyph_str[1:]),
                    "excerpt": o["excerpt"],
                })

    # Group candidates by (rule_id, before.lower()) to respect the noise budget (<=10 examples per group)
    by_group: dict[tuple[str, str], list[dict]] = {}
    for c in candidates:
        by_group.setdefault((c["rule_id"], c["before"].lower()), []).append(c)

    for (rule_id, bkey), grp in sorted(by_group.items()):
        sev = "FAIL" if any(c.get("severity") == "FAIL" for c in grp) else "REVIEW"
        findings.append({
            "code": rule_id,
            "severity": sev,
            "loc": grp[0]["loc"],
            "related": [c["loc"] for c in grp[1:10]],
            "message": f"{rule_id}: '{grp[0]['before']}' -> '{grp[0]['after']}' ({len(grp)} occurrence(s), e.g. before '{grp[0]['head']}').",
            "details": {
                "rule_id": rule_id,
                "before": grp[0]["before"],
                "after": grp[0]["after"],
                "count": len(grp),
                "heads": sorted({c["head"] for c in grp if c.get("head")}),
                "examples": grp[:10],
            },
        })

    if stage1_routes:
        findings.append({
            "code": "ROUTE_TO_STAGE1_AMBIGUOUS_STACK",
            "severity": "REVIEW",
            "loc": stage1_routes[0]["loc"],
            "related": [r["loc"] for r in stage1_routes[1:10]],
            "message": f"{len(stage1_routes)} ambiguous modifier stack(s) routed to Stage 1 for unpacking instead of mechanical hyphenation (e.g. '{stage1_routes[0]['surface']}').",
            "details": {"route_to": "stage1", "count": len(stage1_routes), "examples": stage1_routes[:10]},
        })

    # Sort findings deterministically
    findings.sort(key=lambda f: (
        (f["loc"]["paragraph_index"] if f["loc"] else -1),
        (f["loc"]["start"] if f["loc"] else -1),
        f["code"],
    ))

    status = "FAIL" if any(f["severity"] == "FAIL" for f in findings) else ("REVIEW" if any(f["severity"] == "REVIEW" for f in findings) else "PASS")
    return {
        "schema_version": 1,
        "status": status,
        "findings": findings,
        "coverage": [f"paragraphs_scanned={paragraphs_scanned}", "registry=shared_compounds/1"],
        "data": {
            "variants": variants,
            "candidates": candidates,
            "stage1_routes": stage1_routes,
        },
    }


def audit(path: str | Path, *, profile: dict | Path | None = None) -> dict:
    doc = load_structured(path)
    cfg = load_profile_config(profile) if isinstance(profile, (str, Path)) else (profile or {})
    res = audit_document(doc, profile=cfg)
    res["file"] = str(path)
    return res


def main():
    ensure_utf8_stdio()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file", type=Path)
    ap.add_argument("--profile", type=Path, default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    res = audit(args.file, profile=args.profile)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"Hyphenation consistency audit: {res['status']} — {args.file}")
        for f in res["findings"]:
            print(f"[{f['severity']}] {f['code']}: {f['message']}")
    raise SystemExit(1 if res["status"] == "FAIL" else 0)


if __name__ == "__main__":
    main()
