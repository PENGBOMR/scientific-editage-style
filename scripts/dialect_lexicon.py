#!/usr/bin/env python3
"""Curated UK/US/Oxford-UK spelling lexicon loader and context guards (V4.2.0).

Pure Python stdlib. Shared by check_spelling.py and editorial_gate.py (P019).
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
LEXICON_PATH = ROOT / "lexicons" / "dialect_pairs.json"

UNIT_LENGTH_FOLLOW = {
    "long", "wide", "high", "deep", "apart", "upstream", "downstream",
    "above", "below", "thick", "tall", "away", "across", "north", "south", "east", "west",
}
UNIT_LENGTH_GUARDED_BASES = {"meter", "meters", "metre", "metres", "micrometer", "micrometers", "micrometre", "micrometres"}

NV_DETS = {"a", "an", "the", "this", "that", "these", "those", "my", "our", "your", "their", "its"}
NV_MODS = {
    "software", "commercial", "standard", "common", "usual", "research",
    "laboratory", "clinical", "good", "best", "open", "public", "annual",
    "valid", "active", "current", "existing", "field", "sampling", "data",
}
NV_MODALS = {"can", "could", "may", "might", "must", "shall", "should", "will", "would"}
NV_RIGHT_NOUN_BOUNDARY = {
    "of", "in", "on", "at", "for", "from", "to", "with", "by", "as", "and", "or", "but",
    "is", "are", "was", "were", "has", "have", "had", "will", "would", "can", "could",
    "may", "might", "must", "shall", "should", "expires", "expired", "requires", "required",
    "allows", "allowed", "covers", "covered", "remains", "remained", "varies", "varied",
}

PREV_NUM_RE = re.compile(r"(?:^|[\s(\[])\d+(?:\.\d+)?\s+$")
TOKEN_BEFORE_RE = re.compile(r"[A-Za-z]+")
TOKEN_AFTER_RE = re.compile(r"^\s*([A-Za-z]+|[.,;:!?)])")


@dataclass(frozen=True)
class DialectEntry:
    family: str
    axis: str
    surface: str
    variant: str          # "uk" | "us" | "uk_ise" | "ize_shared" | "uk_pref" | "us_pref" | "nv_guarded"
    uk_form: str | None
    us_form: str | None
    uk_oxford_form: str | None
    uk_ise_form: str | None
    evidence: str         # "strong_uk" | "strong_us" | "shared" | "context_guarded"
    context_rule: str | None = None


def _preserve_case(template: str, replacement: str | None) -> str | None:
    if replacement is None:
        return None
    if template.islower():
        return replacement.lower()
    if template[0].isupper() and template[1:].islower():
        return replacement[0].upper() + replacement[1:].lower()
    # Mixed case or ALL CAPS: refuse automatic replacement
    return None


def preserve_surface_case(template: str, replacement: str | None) -> str | None:
    return _preserve_case(template, replacement)


class DialectLexicon:
    def __init__(self, path: Path = LEXICON_PATH):
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.hard_excluded: set[str] = {w.lower() for w in raw.get("hard_excluded_surfaces", [])}
        self.entries: dict[str, DialectEntry] = {}
        self.non_iupac: dict[str, str] = {u.lower(): s.lower() for u, s in raw.get("non_iupac_advisory", [])}
        self.pair_map: dict[tuple[str, str], tuple[str, str]] = {}

        def _register(entry: DialectEntry):
            s = entry.surface.lower()
            if s in self.hard_excluded:
                raise ValueError(f"Dialect lexicon surface '{s}' violates hard_excluded_surfaces")
            prev = self.entries.get(s)
            if prev is not None and prev != entry:
                raise ValueError(f"Conflicting duplicate dialect surface '{s}': {prev} vs {entry}")
            self.entries[s] = entry

        for fam in raw.get("families", []):
            fid = fam["id"]
            axis = fam["axis"]
            ev = fam.get("evidence", "strong")
            crule = fam.get("context_rule")
            for uk_w, us_w in fam.get("pairs", []):
                uk_l, us_l = uk_w.lower(), us_w.lower()
                if ev == "strong":
                    _register(DialectEntry(fid, axis, uk_l, "uk", uk_l, us_l, uk_l, uk_l, "strong_uk", crule))
                    _register(DialectEntry(fid, axis, us_l, "us", uk_l, us_l, uk_l, uk_l, "strong_us", crule))
                elif ev == "shared_variant":
                    _register(DialectEntry(fid, axis, uk_l, "uk_pref", uk_l, us_l, uk_l, uk_l, "shared", crule))
                    _register(DialectEntry(fid, axis, us_l, "us_pref", uk_l, us_l, uk_l, uk_l, "shared", crule))
                elif ev == "context_guarded":
                    _register(DialectEntry(fid, axis, uk_l, "nv_guarded", uk_l, us_l, uk_l, uk_l, "context_guarded", crule))
                    _register(DialectEntry(fid, axis, us_l, "nv_guarded", uk_l, us_l, uk_l, uk_l, "context_guarded", crule))
                self.pair_map[(uk_l, us_l)] = (fid, "uk_to_us")
                self.pair_map[(us_l, uk_l)] = (fid, "us_to_uk")
            for us_only in fam.get("us_only", []):
                u = us_only.lower()
                # e.g. "analyzes": unambiguous US verb; UK verb form is "analyses" (not registered as UK hit)
                uk_target = u[:-3] + "ses" if u.endswith("zes") else None
                _register(DialectEntry(fid, axis, u, "us", uk_target, u, uk_target, uk_target, "strong_us", crule))
                if uk_target:
                    self.pair_map[(u, uk_target)] = (fid, "us_to_uk")
                    self.pair_map[(uk_target, u)] = (fid, "uk_to_us")

        for stem in raw.get("ize_stems", []):
            st = stem.lower()
            if not st.endswith("ize"):
                raise ValueError(f"ize_stem must end in 'ize': {st}")
            base_ise = st[:-3] + "ise"
            fid = f"ize_{st}"
            forms = [
                (base_ise, st),
                (base_ise + "s", st + "s"),
                (base_ise + "d", st + "d"),
                (base_ise[:-1] + "ing", st[:-1] + "ing"),
                (base_ise[:-1] + "ation", st[:-1] + "ation"),
                (base_ise[:-1] + "ations", st[:-1] + "ations"),
            ]
            for ise_w, ize_w in forms:
                if ise_w in self.hard_excluded or ize_w in self.hard_excluded:
                    raise ValueError(f"Generated ize/ise form collides with hard_excluded: {ise_w}/{ize_w}")
                _register(DialectEntry(fid, "ize", ise_w, "uk_ise", ise_w, ize_w, ize_w, ise_w, "strong_uk", None))
                _register(DialectEntry(fid, "ize", ize_w, "ize_shared", ize_w, ize_w, ize_w, ise_w, "shared", None))
                self.pair_map[(ise_w, ize_w)] = (fid, "ise_to_ize")
                self.pair_map[(ize_w, ise_w)] = (fid, "ize_to_ise")

    def classify_occurrence(
        self,
        text: str,
        start: int,
        end: int,
        surface: str,
    ) -> tuple[DialectEntry | None, str | None, str | None, str | None]:
        """Classify one surface occurrence in context.

        Returns (entry, effective_evidence, replacement_us, replacement_uk_ise_or_ox).
        effective_evidence is one of:
          "strong_uk" | "strong_us" | "shared" | "unresolved" | None (skip completely)
        """
        low = surface.lower()
        if low in self.hard_excluded:
            return None, None, None, None
        entry = self.entries.get(low)
        if entry is None:
            return None, None, None, None

        left = text[:start]
        right = text[end:]

        if entry.context_rule == "lowercase_non_unit":
            if not surface.islower():
                return None, None, None, None
            if PREV_NUM_RE.search(left):
                return None, None, None, None
            return entry, "shared", _preserve_case(surface, entry.us_form), _preserve_case(surface, entry.uk_form)

        if entry.context_rule == "unit_length_only":
            if low in UNIT_LENGTH_GUARDED_BASES:
                m_after = TOKEN_AFTER_RE.match(right)
                nxt = m_after.group(1).lower() if m_after else ""
                if PREV_NUM_RE.search(left) and nxt in UNIT_LENGTH_FOLLOW:
                    return entry, entry.evidence, _preserve_case(surface, entry.us_form), _preserve_case(surface, entry.uk_form)
                # Preserve flow meter, etc. silently unless unambiguous
                return None, None, None, None
            # kilometre/centimetre/millimetre/nanometre are unambiguous length units
            return entry, entry.evidence, _preserve_case(surface, entry.us_form), _preserve_case(surface, entry.uk_form)

        if entry.context_rule == "noun_verb_practice_licence":
            return self._classify_nv(entry, surface, left, right)

        return entry, entry.evidence, _preserve_case(surface, entry.us_form), _preserve_case(surface, entry.uk_form)

    def _classify_nv(
        self,
        entry: DialectEntry,
        surface: str,
        left: str,
        right: str,
    ) -> tuple[DialectEntry | None, str | None, str | None, str | None]:
        low = surface.lower()
        # Unambiguous UK-only forms
        if low in ("licence", "licences", "practise", "practised", "practising"):
            return entry, "strong_uk", _preserve_case(surface, entry.us_form), _preserve_case(surface, entry.uk_form)
        # Unambiguous US-only verb inflections
        if low in ("practiced", "practicing"):
            return entry, "strong_us", _preserve_case(surface, entry.us_form), _preserve_case(surface, entry.uk_form)

        left_toks = [t.lower() for t in TOKEN_BEFORE_RE.findall(left[-80:])]
        m_after = TOKEN_AFTER_RE.match(right)
        right_tok = m_after.group(1).lower() if m_after else ""

        # Check NOUN evidence: determiner + 0..2 registered modifiers, followed by noun boundary
        has_noun_left = False
        if left_toks:
            if left_toks[-1] in NV_DETS:
                has_noun_left = True
            elif len(left_toks) >= 2 and left_toks[-2] in NV_DETS and left_toks[-1] in NV_MODS:
                has_noun_left = True
            elif len(left_toks) >= 3 and left_toks[-3] in NV_DETS and left_toks[-2] in NV_MODS and left_toks[-1] in NV_MODS:
                has_noun_left = True
        has_noun_right = (not right_tok) or (right_tok in ".,;:!?)") or (right_tok in NV_RIGHT_NOUN_BOUNDARY)

        # Check VERB evidence: immediately after modal auxiliary
        has_verb_left = bool(left_toks and left_toks[-1] in NV_MODALS)

        if low in ("license", "licenses"):
            if has_noun_left and has_noun_right:
                return entry, "strong_us", _preserve_case(surface, entry.us_form), _preserve_case(surface, entry.uk_form)
            return None, None, None, None

        if low == "practice":
            if has_verb_left:
                return entry, "strong_us", _preserve_case(surface, entry.us_form), _preserve_case(surface, entry.uk_form)
            # "to practice" or "from theory to practice" is NOT licensed -> abstain
            return None, None, None, None

        if low == "practises":
            # UK verb 3rd-person singular (unambiguous since plural noun is "practices")
            return entry, "strong_uk", _preserve_case(surface, "practices"), _preserve_case(surface, "practises")

        # "practices": shared plural noun; do not touch
        return None, None, None, None

    def normalize_target_dialect(self, dialect: str | None, uk_variant: str | None = None) -> str | None:
        if not dialect:
            return None
        d = dialect.strip().lower()
        if d in ("auto", "none", ""):
            return None
        if d == "us":
            return "us"
        if d == "uk_oxford":
            return "uk_oxford"
        if d == "uk_ise":
            return "uk_ise"
        if d == "uk":
            if uk_variant and uk_variant.lower() == "ize":
                return "uk_oxford"
            if uk_variant and uk_variant.lower() == "ise":
                return "uk_ise"
            return "uk"
        if d == "unresolved_mixed":
            return "UNRESOLVED_MIXED"
        return d

    def is_opposite_for_target(self, entry: DialectEntry, target: str, effective_evidence: str | None = None) -> bool:
        """Return True iff entry is a confirmed opposite-dialect spelling for resolved target."""
        var = entry.variant
        if var == "nv_guarded":
            if effective_evidence == "strong_us":
                var = "us"
            elif effective_evidence == "strong_uk":
                var = "uk"
            else:
                return False
        if target == "us":
            return var in ("uk", "uk_ise")
        if target == "uk_oxford":
            return var in ("us", "uk_ise")
        if target == "uk_ise":
            return var in ("us", "ize_shared")
        if target == "uk":
            return var == "us"
        return False

    def target_form(self, entry: DialectEntry, target: str) -> str | None:
        if target == "us":
            return entry.us_form
        if target == "uk_oxford":
            return entry.uk_oxford_form
        if target == "uk_ise":
            return entry.uk_ise_form
        if target == "uk":
            return entry.uk_form
        return None

    def is_verified_pair_swap(self, old_w: str, new_w: str) -> tuple[bool, str | None, str | None]:
        """Return (ok, family_id, direction) if (old_w, new_w) is a curated exact inflected dialect pair."""
        ol, nl = old_w.lower(), new_w.lower()
        if ol == nl:
            return False, None, None
        info = self.pair_map.get((ol, nl))
        if not info:
            return False, None, None
        # Ensure case preservation is clean
        if _preserve_case(old_w, nl) is None:
            return False, None, None
        return True, info[0], info[1]


_DEFAULT_LEXICON: DialectLexicon | None = None


def get_lexicon() -> DialectLexicon:
    global _DEFAULT_LEXICON
    if _DEFAULT_LEXICON is None:
        _DEFAULT_LEXICON = DialectLexicon()
    return _DEFAULT_LEXICON
