# VENDORED — DO NOT EDIT; edit upstream in PENGBOMR/human-plain-scientific-writing
"""Shared pure-stdlib sentence splitting and section-aware cadence engine.

Used by Stage 1 (human-plain-scientific-writing V1.3.0, absolute owner) and
Stage 2 (scientific-editage-style V4.2.0, delta non-regression guard).
Zero external dependencies (Python 3.10+ stdlib only).
"""

from __future__ import annotations

from dataclasses import dataclass
import re
import statistics

from .manuscript_structure import (
    NARRATIVE_SECTIONS,
    load_shared_compounds,
)

UNIT_TOKENS = frozenset({
    "ha", "yr", "yrs", "kg", "kgn", "kgc", "pgc", "pgn", "tgc", "tgn",
    "mg", "g", "cm", "mm", "km", "m", "t", "tg", "pg", "l", "mj",
    "s", "ms", "min", "mins", "h", "hr", "hrs", "d", "k", "w", "j",
    "pa", "kpa", "hpa", "mpa", "hz", "khz", "mol", "ppm", "ppb", "sr", "deg",
})

_PROTECTED_ABBREVS = (
    r"\bet al\.", r"\be\.g\.", r"\bi\.e\.", r"\bvs\.", r"\bcf\.", r"\bca\.",
    r"\bFig\.", r"\bFigs\.", r"\bEq\.", r"\bEqs\.", r"\bRef\.", r"\bRefs\.",
    r"\bNo\.", r"\bVol\.", r"\bDr\.", r"\bProf\.", r"\bMr\.", r"\bMrs\.", r"\bMs\.",
    r"\bSp\.", r"\bspp\.", r"\bapprox\.", r"\bSuppl\.", r"\bTab\.", r"\bTabs\.",
    r"\bU\.S\.", r"\bU\.K\.", r"\bVer\.", r"\bver\.",
)

_ABBREV_PATTERNS = [re.compile(pat) for pat in _PROTECTED_ABBREVS]
_URL_RE = re.compile(r"https?://\S+")
_DOI_RE = re.compile(r"\b10\.\d{4,9}/\S+")
_MASK_TAG_RE = re.compile(r"<(?:VER|TIME|DATE|DOI|REF|CITE|NUM|DEPTH_LIST)>")
_TERMINAL_PUNCT_RE = re.compile(r"[.!?][\"'\u201d\u2019\)\]]*\s*$")

_PROSE_WORD_RE = re.compile(r"[A-Za-z]+(?:['\u2019\-][A-Za-z]+)*")


@dataclass(frozen=True)
class SentenceRecord:
    paragraph_index: int
    local_index: int        # 1-based within paragraph
    section: str
    section_id: str
    text: str
    word_count: int
    eligible: bool = True


def _normalize_ligatures(text: str) -> str:
    t = (
        text.replace("\ufb01", "fi")
        .replace("\ufb02", "fl")
        .replace("\ufb00", "ff")
        .replace("\ufb03", "ffi")
        .replace("\ufb04", "ffl")
    )
    return re.sub(r"([a-z])-\r?\n\s*([a-z])", r"\1\2", t)


def split_sentences_local(text: str, *, min_words: int = 1, keep_fragments: bool = False) -> list[str]:
    """Split one paragraph into ordered sentences without splitting decimals, versions, or abbrevs."""
    if not text or not text.strip():
        return []
    t = _normalize_ligatures(text.replace("\ufffc", " "))
    # Protect URLs and DOIs
    protected: list[str] = []

    def _stash(m: re.Match[str]) -> str:
        protected.append(m.group(0))
        return f"<PROT{len(protected) - 1}>"

    t = _URL_RE.sub(_stash, t)
    t = _DOI_RE.sub(_stash, t)

    for pat in _ABBREV_PATTERNS:
        t = pat.sub(lambda m: m.group(0).replace(".", "<DOT>"), t)

    # Protect version strings (v1.4, 2.3.3, 3.13, etc.) and decimal numbers
    t = re.sub(r"\bv\.(\d)", r"v<DOT>\1", t)
    t = re.sub(r"(?<=\d)\.(?=\d)", "<DOT>", t)
    # Protect single capital initials before a capitalized surname (e.g. J. Smith)
    t = re.sub(r"(?<![A-Za-z])\b([A-Z])\.(?=\s+[A-Z][a-z])", r"\1<DOT>", t)
    # Protect technical dot notation (.cv, .se, .mean, etc.)
    t = re.sub(r"(?<=[A-Za-z])\.(?=cv\b|CV\b|se\b|mean\b|diff\b|hp\b)", "<DOT>", t)
    # Protect a.m. / p.m.
    t = re.sub(r"\b([ap])\.m\.", r"\1<DOT>m<DOT>", t, flags=re.I)

    # Split at sentence-ending punctuation followed by whitespace and sentence starter
    raw_parts = re.split(
        r"(?<=[.!?])(?:[\"\u201d'\u2019\)\]]*)(?:\s+)(?=[A-Z0-9\u201c\"\(]|<[A-Z])|\n+",
        t,
    )

    sents: list[str] = []
    for part in raw_parts:
        s = part.replace("<DOT>", ".")
        for idx, orig in enumerate(protected):
            s = s.replace(f"<PROT{idx}>", orig)
        s = re.sub(r"\s+", " ", s).strip()
        if not s:
            continue
        words = _PROSE_WORD_RE.findall(s)
        if len(words) < min_words:
            continue
        if not keep_fragments and not _TERMINAL_PUNCT_RE.search(s) and len(words) < 5:
            continue
        sents.append(s)
    return sents


def prose_word_count(sentence: str, *, compounds: dict | None = None) -> int:
    """Count lexical prose words with hyphen-neutral compound normalization.

    Registered hyphenated compounds (e.g. warm-season, signed-rank, half-hourly)
    and their open equivalents (warm season, signed rank, half hourly) produce the
    exact same word count without artificially shrinking multi-word scientific terms
    (like sensible heat flux or land surface models) below the human corpus baseline.
    """
    if not sentence:
        return 0
    s = (
        sentence.replace("\u2010", "-")
        .replace("\u2011", "-")
        .replace("\u00ad", "")
        .replace("\ufffc", " ")
    )
    s = _URL_RE.sub(" ", s)
    s = _DOI_RE.sub(" ", s)
    s = _MASK_TAG_RE.sub(" ", s)
    reg = compounds or load_shared_compounds()

    from .manuscript_structure import _get_hyphen_neutral_patterns
    phrase_re, unit_re = _get_hyphen_neutral_patterns(reg)
    # Strip numeric+unit modifiers symmetrically (30 min == 30-min -> 0 non-numeric words)
    s = unit_re.sub(" ", s)
    # Normalize registered compounds to space-separated words so hyphenation never shifts word count
    s = phrase_re.sub(lambda m: m.group(0).replace("-", " "), s)
    toks = _PROSE_WORD_RE.findall(s)
    return sum(1 for t in toks if t.lower() not in UNIT_TOKENS)


def scope_for_section(section: str, *, is_excerpt: bool = False) -> str:
    if is_excerpt:
        return "EXCERPT"
    sec = (section or "").upper()
    if sec == "ABSTRACT":
        return "ABSTRACT"
    if sec == "METHODS":
        return "METHODS"
    if sec in NARRATIVE_SECTIONS:
        return "NARRATIVE"
    return "OTHER"


def _find_paragraph_runs(
    records: list[SentenceRecord],
    max_words: int,
    warn_len: int,
    fail_len: int | None,
) -> list[dict]:
    """Find maximal contiguous streaks of eligible sentences with word_count <= max_words."""
    runs: list[dict] = []
    cur_start: int | None = None
    cur_len = 0
    for rec in records:
        if rec.eligible and rec.word_count <= max_words:
            if cur_start is None:
                cur_start = rec.local_index
            cur_len += 1
        else:
            if cur_start is not None and cur_len >= warn_len:
                sev = "FAIL" if (fail_len is not None and cur_len >= fail_len) else "WARN"
                runs.append({
                    "first": cur_start,
                    "last": cur_start + cur_len - 1,
                    "max_words": max_words,
                    "length": cur_len,
                    "strict_severity": sev,
                })
            cur_start = None
            cur_len = 0
    if cur_start is not None and cur_len >= warn_len:
        sev = "FAIL" if (fail_len is not None and cur_len >= fail_len) else "WARN"
        runs.append({
            "first": cur_start,
            "last": cur_start + cur_len - 1,
            "max_words": max_words,
            "length": cur_len,
            "strict_severity": sev,
        })
    return runs


def _scope_stats(lengths: list[int]) -> dict:
    n = len(lengths)
    if n == 0:
        return {
            "n": 0,
            "mean_words": None,
            "median_words": None,
            "sd_words": None,
            "cv_words": None,
            "pct_le12_words": None,
            "pct_le15_words": None,
            "pct_le20_words": None,
            "pct_gt35_words": None,
        }
    mean_v = statistics.mean(lengths)
    med_v = statistics.median(lengths)
    sd_v = statistics.pstdev(lengths) if n >= 2 else 0.0
    cv_v = (sd_v / mean_v) if mean_v > 0 else None
    pct12 = 100.0 * sum(1 for x in lengths if x <= 12) / n
    pct15 = 100.0 * sum(1 for x in lengths if x <= 15) / n
    pct20 = 100.0 * sum(1 for x in lengths if x <= 20) / n
    pct35 = 100.0 * sum(1 for x in lengths if x > 35) / n
    return {
        "n": n,
        "mean_words": round(mean_v, 3),
        "median_words": round(med_v, 3),
        "sd_words": round(sd_v, 3),
        "cv_words": round(cv_v, 3) if cv_v is not None else None,
        "pct_le12_words": round(pct12, 3),
        "pct_le15_words": round(pct15, 3),
        "pct_le20_words": round(pct20, 3),
        "pct_gt35_words": round(pct35, 3),
        "_raw": {
            "mean": mean_v,
            "median": med_v,
            "pct12": pct12,
            "pct15": pct15,
            "pct20": pct20,
            "pct35": pct35,
        },
    }


def evaluate_cadence(
    sentence_records: list[SentenceRecord],
    *,
    is_excerpt: bool = False,
    strict_cadence: bool = False,
) -> dict:
    """Evaluate section-aware two-sided cadence and emit at most ONE CHOPPY_CADENCE finding.

    Returns a dictionary with per-scope stats, paragraph-level short streaks,
    `strict_would_fail`, and `finding` (None or single aggregated CHOPPY_CADENCE dict).
    """
    by_scope: dict[str, list[int]] = {"NARRATIVE": [], "METHODS": [], "ABSTRACT": [], "EXCERPT": []}
    by_para: dict[tuple[int, str, str], list[SentenceRecord]] = {}

    for rec in sentence_records:
        sc = scope_for_section(rec.section, is_excerpt=is_excerpt)
        if sc == "OTHER":
            continue
        if rec.eligible:
            by_scope[sc].append(rec.word_count)
        key = (rec.paragraph_index, rec.section_id, sc)
        by_para.setdefault(key, []).append(rec)

    scope_reports: dict[str, dict] = {}
    for sc in ("NARRATIVE", "METHODS", "ABSTRACT", "EXCERPT"):
        st = _scope_stats(by_scope[sc])
        scope_reports[sc] = st

    # Paragraph-local short-sentence streaks (<=14w primary, reset at paragraph/ineligible boundaries)
    streak_cutoffs = {
        "NARRATIVE": (4, 5),
        "METHODS": (5, 7),
        "ABSTRACT": (4, 6),
        "EXCERPT": (4, 5),
    }

    offending_paragraphs: list[dict] = []
    max_streak_by_scope: dict[str, int] = {"NARRATIVE": 0, "METHODS": 0, "ABSTRACT": 0, "EXCERPT": 0}
    streak_fail_scopes: set[str] = set()
    streak_warn_scopes: set[str] = set()

    for (p_idx, sec_id, sc), recs in sorted(by_para.items()):
        recs_sorted = sorted(recs, key=lambda r: r.local_index)
        warn_len, fail_len = streak_cutoffs[sc]
        runs_14 = _find_paragraph_runs(recs_sorted, 14, warn_len, fail_len)
        if runs_14:
            max_len = max(r["length"] for r in runs_14)
            max_streak_by_scope[sc] = max(max_streak_by_scope[sc], max_len)
            has_fail = any(r["strict_severity"] == "FAIL" for r in runs_14)
            if has_fail:
                streak_fail_scopes.add(sc)
            else:
                streak_warn_scopes.add(sc)
            offending_paragraphs.append({
                "paragraph_index": p_idx,
                "section_id": sec_id,
                "scope": sc,
                "sentence_lengths": [r.word_count for r in recs_sorted if r.eligible],
                "offending_runs": runs_14,
            })

    # Core metric evaluations on unrounded values
    core_fails: list[str] = []
    core_warns: list[str] = []

    nar = scope_reports["NARRATIVE"]
    nar_n = nar["n"]
    if nar_n >= 10:
        raw = nar["_raw"]
        if raw["mean"] < 19.0:
            core_fails.append(f"narrative.mean={nar['mean_words']:.1f}w (<19.0w)")
        elif raw["mean"] < 20.5:
            core_warns.append(f"narrative.mean={nar['mean_words']:.1f}w (<20.5w)")

        if raw["pct20"] > 63.0:
            core_fails.append(f"narrative.<=20w={nar['pct_le20_words']:.1f}% (>63%)")
        elif raw["pct20"] > 58.0:
            core_warns.append(f"narrative.<=20w={nar['pct_le20_words']:.1f}% (>58%)")

        if raw["pct15"] > 38.0:
            core_fails.append(f"narrative.<=15w={nar['pct_le15_words']:.1f}% (>38%)")
        elif raw["pct15"] > 35.0:
            core_warns.append(f"narrative.<=15w={nar['pct_le15_words']:.1f}% (>35%)")

        if nar_n >= 100:
            if raw["pct35"] < 3.0:
                core_fails.append(f"narrative.>35w={nar['pct_gt35_words']:.1f}% (<3.0%)")
            elif raw["pct35"] < 6.0:
                core_warns.append(f"narrative.>35w={nar['pct_gt35_words']:.1f}% (<6.0%)")
        elif nar_n >= 60:
            if raw["pct35"] < 6.0:
                core_warns.append(f"narrative.>35w={nar['pct_gt35_words']:.1f}% (<6.0%)")

    meth = scope_reports["METHODS"]
    meth_n = meth["n"]
    if meth_n >= 10:
        raw_m = meth["_raw"]
        if raw_m["mean"] < 17.5:
            core_fails.append(f"methods.mean={meth['mean_words']:.1f}w (<17.5w)")
        elif raw_m["mean"] < 19.0:
            core_warns.append(f"methods.mean={meth['mean_words']:.1f}w (<19.0w)")

    abst = scope_reports["ABSTRACT"]
    abst_n = abst["n"]
    if abst_n >= 5:
        raw_a = abst["_raw"]
        if raw_a["mean"] < 15.0:
            core_fails.append(f"abstract.mean={abst['mean_words']:.1f}w (<15.0w)")
        elif raw_a["mean"] < 18.0:
            core_warns.append(f"abstract.mean={abst['mean_words']:.1f}w (<18.0w)")

    # Strip internal _raw helper before serializing
    public_scopes: dict[str, dict] = {}
    for sc, st in scope_reports.items():
        clean_st = {k: v for k, v in st.items() if k != "_raw"}
        clean_st["max_short_streak"] = max_streak_by_scope[sc]
        public_scopes[sc] = clean_st

    total_eligible = sum(len(v) for v in by_scope.values())
    nar_core_fails = [c for c in core_fails if c.startswith("narrative.")]
    nar_core_warns = [c for c in core_warns if c.startswith("narrative.")]

    strict_would_fail = False
    if not is_excerpt:
        if (nar_n >= 25 and len(nar_core_fails) >= 2) or ("NARRATIVE" in streak_fail_scopes):
            strict_would_fail = True
        if (meth_n >= 25 and any(c.startswith("methods.") for c in core_fails)) or ("METHODS" in streak_fail_scopes):
            strict_would_fail = True
        if (abst_n >= 5 and any(c.startswith("abstract.") for c in core_fails)) or ("ABSTRACT" in streak_fail_scopes):
            strict_would_fail = True

    triggered = bool(
        strict_would_fail
        or len(nar_core_fails) >= 1
        or len(nar_core_warns) >= 2
        or bool(streak_fail_scopes)
        or bool(streak_warn_scopes)
        or any(c.startswith(("methods.", "abstract.")) for c in core_fails + core_warns)
    )

    finding = None
    if triggered:
        if is_excerpt and total_eligible < 10:
            severity = "ADVISORY"
            strict_would_fail = False
        elif is_excerpt and total_eligible < 25:
            severity = "WARN"
            strict_would_fail = False
        elif strict_cadence and strict_would_fail:
            severity = "FAIL"
        else:
            severity = "WARN"

        parts_summary = []
        if core_fails:
            parts_summary.append("core_fail=[" + ", ".join(core_fails) + "]")
        if core_warns:
            parts_summary.append("core_warn=[" + ", ".join(core_warns) + "]")
        if offending_paragraphs:
            p_list = [f"P{op['paragraph_index']}(len={max(r['length'] for r in op['offending_runs'])})" for op in offending_paragraphs[:6]]
            parts_summary.append("streaks<=14w=[" + ", ".join(p_list) + "]")

        finding = {
            "code": "CHOPPY_CADENCE",
            "severity": severity,
            "sent_idx": 0,
            "strict_would_fail": strict_would_fail,
            "core_fails": core_fails,
            "core_warns": core_warns,
            "max_narrative_streak": max_streak_by_scope["NARRATIVE"],
            "offending_paragraphs": offending_paragraphs,
            "detail": (
                f"Choppy/staccato sentence cadence detected ({'; '.join(parts_summary)}; "
                f"strict_would_fail={strict_would_fail}). Join adjacent short sentences that share a subject "
                f"or contrast using subordination/colon (<=28w merged), without adding filler words."
            ),
            "sentence": "",
        }

    return {
        "is_excerpt": is_excerpt,
        "total_eligible_sentences": total_eligible,
        "strict_would_fail": strict_would_fail,
        "scopes": public_scopes,
        "offending_paragraphs": offending_paragraphs,
        "finding": finding,
    }
