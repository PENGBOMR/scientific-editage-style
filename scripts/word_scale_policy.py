#!/usr/bin/env python3
"""Single source of truth for V4.1 word-scale thresholds, tokenization, and sentence density.

Imported by editorial_gate.py, micro_redline.py, v3_pipeline.py, and ai_style_audit.py
so word-span caps, similarity thresholds, Unicode-lossless tokenization, and
sentence-density formulas never drift across modules.
"""
from __future__ import annotations

from difflib import SequenceMatcher
import re
import unicodedata

ALLOWED_MODES = {"COARSE", "FINE", "L1", "L2", "L3"}

# Unified atomic word-span caps (empirical pure-Editage A-corpus:
# COARSE n=3,052 p99=4 -> cap 6; FINE n=3,955 p99=10 -> cap 10).
MAX_ATOMIC_WORDS = {
    "COARSE": 6,
    "L1": 6,
    "FINE": 10,
    "L2": 10,
    "L3": 45,
}

# Global edit similarity floors (backward compatible with V4.0 gate & redline)
MIN_SIM = {
    "COARSE": 0.84,
    "L1": 0.84,
    "FINE": 0.68,
    "L2": 0.68,
    "L3": 0.48,
}

REDLINE_MIN_SIM = {
    "COARSE": 0.70,
    "L1": 0.70,
    "FINE": 0.60,
    "L2": 0.60,
    "L3": 0.40,
}

# Local similarity floor computed on a ±4-token window around changed spans
# (prevents long unchanged context strings from diluting similarity checks).
LOCAL_WINDOW_TOKENS = 4
MIN_LOCAL_SIM = {
    "COARSE": 0.72,
    "L1": 0.72,
    "FINE": 0.52,
    "L2": 0.52,
    "L3": 0.30,
}

# Empirically calibrated soft-QUERY sentence token-change density caps
# (10 pure-Editage single-vendor manuscripts: COARSE micro subset p95=0.238 -> 0.25;
# FINE all pure-Editage sentences n=1,727 p90=0.457 -> 0.45).
# Exceeding demotes 'idiomatic' edits in that sentence to QUERY while keeping 'must_fix'.
SENTENCE_DENSITY_CAP = {
    "COARSE": 0.25,
    "L1": 0.25,
    "FINE": 0.45,
    "L2": 0.45,
    "L3": 1.00,
}

# Unicode-lossless tokenizer:
# - Each CJK character is its own token
# - Non-CJK Unicode word runs (including Latin/accented/Greek letters & digits)
# - Explicit underscore token
# - Whitespace runs
# - Any remaining single symbol/punctuation character
CJK_RANGE = r"\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
TOKEN_RE = re.compile(
    rf"[{CJK_RANGE}]"
    rf"|(?:[^\W_{CJK_RANGE}]+(?:['’][^\W_{CJK_RANGE}]+)*)"
    rf"|_"
    rf"|\s+"
    rf"|[^\w\s]",
    re.UNICODE,
)

WORD_TOKEN_RE = re.compile(
    rf"[{CJK_RANGE}]|(?:[^\W_{CJK_RANGE}]+(?:['’\-][^\W_{CJK_RANGE}]+)*)",
    re.UNICODE,
)

# Protected mathematical/statistical/unit operator symbols checked by same_numbers_and_operators()
NUM_RE = re.compile(r"(?<![A-Za-z])[-+]?\d+(?:[.,]\d+)*(?:[Ee][-+]?\d+)?")
OP_SYMBOL_RE = re.compile(r"[<>≤≥=±%‰×~≈]")

# Abbreviation-safe sentence splitter (case-sensitive single-capital initial \b[A-Z]\.)
ABBREV_END_RE = re.compile(
    r"(?:(?i:\b(?:et\s+al|Fig|Figs|Eq|Eqs|Tab|Ref|Refs|No|Vol|Dr|Prof|Mr|Ms|Mrs|vs|cf|ca|approx|sp|spp|var|subsp|e\.g|i\.e|etc)\.)|\b[A-Z]\.)$"
)


def normalize_mode(mode: str | None) -> str:
    m = (mode or "L1").upper()
    return m if m in ALLOWED_MODES else "L1"


def tokenize_with_offsets(s: str) -> list[tuple[str, int, int]]:
    """Split s into (token, start, end) with a strict lossless invariant."""
    out = [(m.group(0), m.start(), m.end()) for m in TOKEN_RE.finditer(s)]
    if "".join(t[0] for t in out) != s:
        raise ValueError(f"Tokenizer lossless invariant violated for input length {len(s)}")
    return out


def count_words_in_span(s: str) -> int:
    return len(WORD_TOKEN_RE.findall(s))


def word_level_opcodes(before: str, after: str) -> list[tuple[str, int, int, int, int]]:
    """Compute word/token-aligned diff opcodes returning (tag, a0, a1, b0, b1) char offsets.

    Lossless on Unicode (Greek, superscripts, accents, CJK, symbols), never slices
    mid-word, and coalesces single whitespace tokens between adjacent changed words.
    """
    tb = tokenize_with_offsets(before)
    ta = tokenize_with_offsets(after)
    b_toks = [x[0] for x in tb]
    a_toks = [x[0] for x in ta]
    raw_ops = SequenceMatcher(None, b_toks, a_toks, autojunk=False).get_opcodes()

    char_ops = []
    for tag, i1, i2, j1, j2 in raw_ops:
        a0 = tb[i1][1] if i1 < len(tb) else len(before)
        a1 = tb[i2 - 1][2] if (i2 > i1 and i2 - 1 < len(tb)) else a0
        b0 = ta[j1][1] if j1 < len(ta) else len(after)
        b1 = ta[j2 - 1][2] if (j2 > j1 and j2 - 1 < len(ta)) else b0
        char_ops.append([tag, a0, a1, b0, b1])

    merged = []
    for op in char_ops:
        if not merged:
            merged.append(op)
            continue
        prev = merged[-1]
        if prev[0] != "equal" and op[0] != "equal":
            merged[-1] = ["replace", prev[1], op[2], prev[3], op[4]]
        elif (
            len(merged) >= 2
            and merged[-1][0] == "equal"
            and merged[-2][0] != "equal"
            and op[0] != "equal"
            and before[merged[-1][1] : merged[-1][2]].isspace()
            and after[merged[-1][3] : merged[-1][4]].isspace()
        ):
            merged.pop()
            prev_edit = merged.pop()
            merged.append(["replace", prev_edit[1], op[2], prev_edit[3], op[4]])
        else:
            merged.append(op)

    return [tuple(x) for x in merged]


def normalize_typography(s: str) -> str:
    """Normalize invisible spaces, curly quotes, and minus/dash variants for ghost-edit detection."""
    s = unicodedata.normalize("NFC", s)
    trans = str.maketrans({
        "\u00a0": " ",  # NBSP
        "\u2009": " ",  # thin space
        "\u202f": " ",  # narrow NBSP
        "\u2007": " ",  # figure space
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2212": "-",  # minus sign
    })
    return s.translate(trans)


def is_invisible_only_diff(a: str, b: str) -> bool:
    """True when a != b solely due to invisible space/curly-quote/NFC differences."""
    return a != b and normalize_typography(a) == normalize_typography(b)


def local_window_similarity(before: str, after: str, window_tokens: int = LOCAL_WINDOW_TOKENS) -> float:
    """Compute SequenceMatcher similarity within a bounded ±window_tokens around the edits."""
    tb = tokenize_with_offsets(before)
    ta = tokenize_with_offsets(after)
    b_toks = [x[0] for x in tb]
    a_toks = [x[0] for x in ta]
    raw_ops = SequenceMatcher(None, b_toks, a_toks, autojunk=False).get_opcodes()
    non_eq = [op for op in raw_ops if op[0] != "equal"]
    if not non_eq:
        return 1.0
    # Expand non-whitespace window around first and last non-equal token
    b_start = max(0, non_eq[0][1] - window_tokens * 2)
    b_end = min(len(b_toks), non_eq[-1][2] + window_tokens * 2)
    a_start = max(0, non_eq[0][3] - window_tokens * 2)
    a_end = min(len(a_toks), non_eq[-1][4] + window_tokens * 2)
    sub_b = "".join(b_toks[b_start:b_end])
    sub_a = "".join(a_toks[a_start:a_end])
    if not sub_b and not sub_a:
        return 1.0
    return SequenceMatcher(None, sub_b, sub_a, autojunk=False).ratio()


def same_numbers_and_operators(a: str, b: str) -> tuple[bool, str]:
    """Verify both numerical tokens and mathematical/statistical operator symbols match."""
    if NUM_RE.findall(a) != NUM_RE.findall(b):
        return False, "numerical tokens altered"
    if OP_SYMBOL_RE.findall(a) != OP_SYMBOL_RE.findall(b):
        return False, "mathematical or statistical operator/symbol altered (< > ≤ ≥ = ± % ‰ × ~ ≈)"
    return True, ""


def split_sentences_with_offsets(text: str) -> list[tuple[int, int, str]]:
    """Split paragraph text into abbreviation-safe (start, end, sentence) spans."""
    if not text or not text.strip():
        return []
    spans = []
    start = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in ".!?":
            # Consume consecutive punctuation or closing quote/paren
            j = i + 1
            while j < n and text[j] in ".'’\")]}":
                j += 1
            at_end = (j >= n)
            followed_by_space = (not at_end and text[j].isspace())
            # Do not split decimals like 3.14 or abbreviations like et al. / Fig.
            prev_piece = text[start : i + 1]
            is_decimal = (ch == "." and i > 0 and text[i - 1].isdigit() and i + 1 < n and text[i + 1].isdigit())
            is_abbrev = (ch == "." and bool(ABBREV_END_RE.search(prev_piece)))
            if (at_end or followed_by_space) and not is_decimal and not is_abbrev:
                seg = text[start:j]
                if seg.strip():
                    spans.append((start, j, seg))
                while j < n and text[j].isspace():
                    j += 1
                start = j
                i = j
                continue
        i += 1
    if start < n and text[start:].strip():
        spans.append((start, n, text[start:]))
    return spans


def sentence_token_change_ratio(before_sent: str, after_sent: str) -> tuple[float, int, int]:
    """Compute token-change density = changed_word_tokens / max(1, old_word_tokens).

    Matches the exact formula used to calibrate SENTENCE_DENSITY_CAP on the A-corpus.
    """
    old_t = [w.lower() for w in WORD_TOKEN_RE.findall(before_sent)]
    new_t = [w.lower() for w in WORD_TOKEN_RE.findall(after_sent)]
    if not old_t:
        return 0.0, 0, 0
    sm = SequenceMatcher(None, old_t, new_t, autojunk=False)
    changed = sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal")
    return changed / len(old_t), changed, len(old_t)
