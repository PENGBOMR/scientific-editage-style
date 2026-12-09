# VENDORED — DO NOT EDIT; edit upstream in PENGBOMR/human-plain-scientific-writing
"""Shared pure-stdlib OOXML/Markdown/Text manuscript structure projection.

Provides run-aware, style-inherited, superscript-classified, and zone-classified
document loading for both Stage 1 (human-plain-scientific-writing) and
Stage 2 (scientific-editage-style). Zero third-party dependencies (stdlib only).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

W_URIS = frozenset({
    "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "http://purl.oclc.org/ooxml/wordprocessingml/main",
})
M_URIS = frozenset({
    "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "http://purl.oclc.org/ooxml/officeDocument/math",
})
MC_URIS = frozenset({
    "http://schemas.openxmlformats.org/markup-compatibility/2006",
})

MAX_XML_PART_BYTES = 64 * 1024 * 1024  # 64 MiB uncompressed safety cap

SUPPORTED_MC_PREFIXES = frozenset({"w", "w14", "w15", "w16", "w16cid", "m"})

SUP_UNICODE_TRANS = str.maketrans({
    "\u2070": "0",
    "\u00b9": "1",
    "\u00b2": "2",
    "\u00b3": "3",
    "\u2074": "4",
    "\u2075": "5",
    "\u2076": "6",
    "\u2077": "7",
    "\u2078": "8",
    "\u2079": "9",
    "\u207a": "+",
    "\u207b": "-",
    "\u2212": "-",
})

SUP_UNICODE_CHARS = "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079\u207a\u207b"
UNICODE_SUP_SEQ_RE = re.compile(
    rf"[{SUP_UNICODE_CHARS}]+(?:[\u2013\-,][{SUP_UNICODE_CHARS}]+)*"
)

CITE_FIELD_INSTR_RE = re.compile(
    r"^\s*(?:CITATION\b|ADDIN\s+(?:EN\.CITE|ZOTERO_ITEM|CSL_CITATION|Mendeley|NE\.Ref))",
    re.I,
)
BIB_FIELD_INSTR_RE = re.compile(
    r"^\s*(?:BIBLIOGRAPHY\b|ADDIN\s+(?:EN\.REFLIST|ZOTERO_BIBL|Mendeley_BIB))",
    re.I,
)
REF_FIELD_INSTR_RE = re.compile(r"^\s*(?:REF|PAGEREF|SEQ|HYPERLINK)\b", re.I)

H_SPACE = r"[ \t\u00a0\u202f]"
POS_INT = r"[1-9][0-9]{0,4}"
CITE_RANGE = rf"{POS_INT}(?:{H_SPACE}*[\-\u2013\u2014]{H_SPACE}*{POS_INT})?"
CITE_SUP_RE = re.compile(
    rf"^{H_SPACE}*[\(\[]?{CITE_RANGE}(?:{H_SPACE}*[,;]{H_SPACE}*{CITE_RANGE})*[\)\]]?[,;.]?{H_SPACE}*$"
)
AFFIL_ATOM = r"(?:[1-9][0-9]{0,2}|[a-z]|[\*\u2020\u2021\u00a7\u00b6#\u2709])"
AFFIL_SUP_RE = re.compile(
    rf"^{H_SPACE}*{AFFIL_ATOM}(?:{H_SPACE}*[,;\-\u2013]{H_SPACE}*{AFFIL_ATOM})*[\*\u2020\u2021\u00a7\u00b6#\u2709]?,?{H_SPACE}*$"
)
UNIT_PREV_TOKENS = frozenset({
    "m", "s", "K", "W", "J", "g", "kg", "mol", "Pa", "kPa", "hPa", "MPa",
    "h", "hr", "d", "yr", "ha", "L", "mL", "cm", "mm", "km", "um", "\u03bcm",
    "\u00b5m", "ppm", "ppb", "\u00b0C", "N", "C", "Hz", "kHz", "sr", "kB",
})
STOPWORDS_2 = frozenset({
    "in", "on", "at", "to", "of", "by", "as", "is", "it", "we", "or", "an",
    "no", "so", "up", "if", "do", "be", "us", "my", "he", "me", "am", "go",
})
GREEK_MATH_RE = re.compile(r"[\u0391-\u03a9\u03b1-\u03c9\u0394\u2202\u2207]")

# Section heading aliases (normalized: strip numbering, collapse spaces, strip trailing : or .)
SECTION_ALIASES: dict[str, tuple[str, str]] = {
    # (section, role_of_body)
    "abstract": ("ABSTRACT", "PROSE"),
    "summary": ("ABSTRACT", "PROSE"),
    "introduction": ("INTRODUCTION", "PROSE"),
    "background": ("INTRODUCTION", "PROSE"),
    "main": ("INTRODUCTION", "PROSE"),
    "results": ("RESULTS", "PROSE"),
    "findings": ("RESULTS", "PROSE"),
    "results and discussion": ("RESULTS_AND_DISCUSSION", "PROSE"),
    "discussion": ("DISCUSSION", "PROSE"),
    "outlook": ("DISCUSSION", "PROSE"),
    "conclusion": ("CONCLUSIONS", "PROSE"),
    "conclusions": ("CONCLUSIONS", "PROSE"),
    "concluding remarks": ("CONCLUSIONS", "PROSE"),
    "methods": ("METHODS", "PROSE"),
    "method": ("METHODS", "PROSE"),
    "online methods": ("METHODS", "PROSE"),
    "materials and methods": ("METHODS", "PROSE"),
    "methodology": ("METHODS", "PROSE"),
    "data and methods": ("METHODS", "PROSE"),
    "experimental procedures": ("METHODS", "PROSE"),
    "experimental section": ("METHODS", "PROSE"),
    "references": ("REFERENCES", "REFERENCE"),
    "bibliography": ("REFERENCES", "REFERENCE"),
    "literature cited": ("REFERENCES", "REFERENCE"),
    "works cited": ("REFERENCES", "REFERENCE"),
    "reference list": ("REFERENCES", "REFERENCE"),
    "\u53c2\u8003\u6587\u732e": ("REFERENCES", "REFERENCE"),
    "\u53c2\u8003\u6587\u732e\u76ee\u5f55": ("REFERENCES", "REFERENCE"),
    "data availability": ("DATA_AVAILABILITY", "BACK_MATTER"),
    "data and code availability": ("DATA_AVAILABILITY", "BACK_MATTER"),
    "code availability": ("CODE_AVAILABILITY", "BACK_MATTER"),
    "materials availability": ("BACK_MATTER", "BACK_MATTER"),
    "acknowledgement": ("ACKNOWLEDGEMENTS", "BACK_MATTER"),
    "acknowledgements": ("ACKNOWLEDGEMENTS", "BACK_MATTER"),
    "acknowledgment": ("ACKNOWLEDGEMENTS", "BACK_MATTER"),
    "acknowledgments": ("ACKNOWLEDGEMENTS", "BACK_MATTER"),
    "author contributions": ("AUTHOR_CONTRIBUTIONS", "BACK_MATTER"),
    "author contribution": ("AUTHOR_CONTRIBUTIONS", "BACK_MATTER"),
    "competing interests": ("COMPETING_INTERESTS", "BACK_MATTER"),
    "competing interest": ("COMPETING_INTERESTS", "BACK_MATTER"),
    "conflict of interest": ("COMPETING_INTERESTS", "BACK_MATTER"),
    "conflicts of interest": ("COMPETING_INTERESTS", "BACK_MATTER"),
    "declaration of interests": ("COMPETING_INTERESTS", "BACK_MATTER"),
    "declaration of competing interest": ("COMPETING_INTERESTS", "BACK_MATTER"),
    "funding": ("FUNDING", "BACK_MATTER"),
    "ethics": ("BACK_MATTER", "BACK_MATTER"),
    "ethics declarations": ("BACK_MATTER", "BACK_MATTER"),
    "additional information": ("BACK_MATTER", "BACK_MATTER"),
    "reporting summary": ("BACK_MATTER", "BACK_MATTER"),
    "peer review": ("BACK_MATTER", "BACK_MATTER"),
    "peer review information": ("BACK_MATTER", "BACK_MATTER"),
    "supplementary information": ("SUPPLEMENTARY_INFORMATION", "BACK_MATTER"),
    "supplementary materials": ("SUPPLEMENTARY_INFORMATION", "BACK_MATTER"),
    "supplementary material": ("SUPPLEMENTARY_INFORMATION", "BACK_MATTER"),
    "figure legends": ("FIGURE_LEGENDS", "CAPTION"),
    "figure legend": ("FIGURE_LEGENDS", "CAPTION"),
    "figure captions": ("FIGURE_LEGENDS", "CAPTION"),
    "figure caption": ("FIGURE_LEGENDS", "CAPTION"),
    "extended data figure legends": ("FIGURE_LEGENDS", "CAPTION"),
    "tables": ("TABLES", "CAPTION"),
    "table captions": ("TABLES", "CAPTION"),
    "table caption": ("TABLES", "CAPTION"),
    "extended data tables": ("TABLES", "CAPTION"),
    "figures": ("FIGURES", "CAPTION"),
    "extended data": ("BACK_MATTER", "BACK_MATTER"),
    "graphical abstract": ("GRAPHICAL_ABSTRACT", "FRONT_LABEL"),
    "graphical abstract caption": ("GRAPHICAL_ABSTRACT", "FRONT_LABEL"),
    "highlights": ("FRONT_MATTER", "FRONT_LABEL"),
    "keywords": ("FRONT_MATTER", "FRONT_LABEL"),
    "key words": ("FRONT_MATTER", "FRONT_LABEL"),
}

NARRATIVE_SECTIONS = frozenset({
    "INTRODUCTION",
    "RESULTS",
    "RESULTS_AND_DISCUSSION",
    "DISCUSSION",
    "CONCLUSIONS",
    "BODY",
})

BACK_MATTER_SECTIONS = frozenset({
    "REFERENCES",
    "DATA_AVAILABILITY",
    "CODE_AVAILABILITY",
    "ACKNOWLEDGEMENTS",
    "AUTHOR_CONTRIBUTIONS",
    "COMPETING_INTERESTS",
    "FUNDING",
    "SUPPLEMENTARY_INFORMATION",
    "FIGURE_LEGENDS",
    "TABLES",
    "FIGURES",
    "GRAPHICAL_ABSTRACT",
    "BACK_MATTER",
})

RUNIN_BACK_RE = re.compile(
    r"^(?:Data(?:\s+and\s+code)?\s+availability|Code\s+availability|Materials?\s+availability|"
    r"Acknowledge?ments?|Author\s+contributions?|Competing\s+interests?|Conflicts?\s+of\s+interest|"
    r"Declaration\s+of\s+(?:competing\s+)?interests?|Funding|Additional\s+information|"
    r"Peer\s+review\s+information|Supplementary\s+information|Correspondence(?:\s+and\s+requests)?)"
    r"\s*[.:]",
    re.I,
)

INLINE_ABSTRACT_RE = re.compile(r"^(?:Abstract|Summary)\s*:\s*(.+)$", re.I)
INLINE_KEYWORDS_RE = re.compile(r"^Key\s*words?\s*[:\uff1a]", re.I)

CAPTION_LEAD_RE = re.compile(
    r"^(?:(?:Supplementary|Extended\s+Data)\s+)?"
    r"(?:Fig(?:ure)?\.?|Table|Box)\s*S?\d+[a-z]?"
    r"(?:\s*[|:\u2014\u2013]|\.\s+[A-Z]|\s*$)",
    re.I,
)
SUBPANEL_CAPTION_RE = re.compile(r"^[a-z],\s+[A-Z]")

INSTITUTION_CUE_RE = re.compile(
    r"\b(?:universit(?:y|ies|e|at|ät)|institut(?:e|ion|o)?|department|dept\.?|school\s+of|"
    r"school\b|laborator(?:y|ies)|cent(?:er|re)|faculty|college|academy|ministry|"
    r"research\s+station|key\s+lab|administration|observatory|hospital|museum|agency)\b",
    re.I,
)
EMAIL_RE = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
CORRESP_LEAD_RE = re.compile(
    r"^[\s\*\u2020\u2021\u00a7\u2709]*(?:correspond(?:ence|ing\s+author)|e-?mail|contact|orcid)\b",
    re.I,
)
EQUAL_CONTRIB_RE = re.compile(r"\bcontributed\s+equally\b", re.I)
FINITE_VERB_HINT_RE = re.compile(
    r"\b(?:is|are|was|were|has|have|had|can|could|may|might|will|would|should|must|"
    r"show(?:s|ed)?|find(?:s)?|found|increase(?:s|d)?|decrease(?:s|d)?|relate(?:s|d)?|"
    r"revers(?:e|es|ed)|measure(?:s|d)?|estimate(?:s|d)?|compare(?:s|d)?|remain(?:s|ed)?|"
    r"suggest(?:s|ed)?|indicate(?:s|d)?|explain(?:s|ed)?|provide(?:s|d)?|use(?:s|d)?)\b"
)
AUTHOR_NAME_PARTICLES = frozenset({"de", "del", "della", "van", "von", "da", "di", "la", "le", "dos", "das"})
PLAIN_EQ_RE = re.compile(
    r"^[A-Za-z\u0391-\u03a9\u03b1-\u03c9\u0394][A-Za-z0-9_\u0391-\u03a9\u03b1-\u03c9\u2070-\u209f\u00b2\u00b3\u2032'*]{0,12}"
    r"\s*=\s*[^=]{1,120}(?:\(\d+\))?\s*$"
)
EQ_NUM_END_RE = re.compile(r"\(\d+(?:\.\d+)?\)\s*$")
HEADING_STYLE_RE = re.compile(r"^(?:heading\s*([1-6])|title|subtitle|toc\s*heading)$", re.I)
CAPTION_STYLE_RE = re.compile(r"^(?:caption|figure\s*caption|table\s*caption|legend)$", re.I)


class InputError(ValueError):
    """Raised when an input document is malformed, corrupted, or unsafe."""


@dataclass(frozen=True)
class Span:
    start: int
    end: int


@dataclass(frozen=True)
class Inline:
    span: Span
    kind: str
    value: str
    field_id: int | None = None
    node_path: tuple[int, ...] | None = None


@dataclass(frozen=True)
class Paragraph:
    index: int
    part: str
    node_path: tuple[int, ...] | None
    line: int | None
    text: str
    style_id: str | None
    outline_level: int | None
    role: str
    section: str
    section_id: str
    inlines: tuple[Inline, ...]
    num_id: int | None
    num_level: int | None
    # Additive metadata fields (default-valued to preserve exact 13-arg signature)
    style_name: str | None = None
    all_bold: bool = False
    first_run_bold: bool = False
    in_table: bool = False
    physical_indices: tuple[int, ...] = ()
    italic_spans: tuple[Span, ...] = ()
    has_math: bool = False


@dataclass(frozen=True)
class Document:
    paragraphs: tuple[Paragraph, ...]
    source_sha256: str
    text_sha256: str
    coverage: tuple[str, ...]
    has_revisions: bool
    numbering: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Shared compound registry loader & validator
# ---------------------------------------------------------------------------

_COMPOUNDS_CACHE: dict | None = None


def _shared_dir() -> Path:
    return Path(__file__).resolve().parent


def validate_shared_compounds(data: dict) -> dict:
    """Fail fast on exact contradictory entries across disjoint compound buckets."""
    buckets = {
        "always_hyphen": {x.lower().replace(" ", "-") for x in data.get("always_hyphen", [])},
        "hyphen_attributive": {x.lower().replace(" ", "-") for x in data.get("hyphen_attributive", [])},
        "open_always": {x.lower().replace(" ", "-") for x in data.get("open_always", [])},
        "never_hyphen": {x.lower().replace(" ", "-") for x in data.get("never_hyphen", [])},
    }
    names = list(buckets.keys())
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            overlap = buckets[names[i]] & buckets[names[j]]
            if overlap:
                raise ValueError(
                    f"Contradictory shared_compounds.json entries between "
                    f"{names[i]} and {names[j]}: {sorted(overlap)[:5]}"
                )
    return data


def load_shared_compounds(force_reload: bool = False) -> dict:
    global _COMPOUNDS_CACHE
    if _COMPOUNDS_CACHE is not None and not force_reload:
        return _COMPOUNDS_CACHE
    path = _shared_dir() / "shared_compounds.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    validate_shared_compounds(data)
    _COMPOUNDS_CACHE = data
    return data


def is_productive_triple_hyphen(token: str, compounds: dict | None = None) -> bool:
    """Return True if a >=2-hyphen token matches a licensed productive family."""
    reg = compounds or load_shared_compounds()
    norm = token.lower().replace("\u2010", "-").replace("\u2011", "-")
    if norm.count("-") < 2:
        return False
    prod = reg.get("productive_triple_hyphens_ok", {})
    if norm in set(prod.get("exact", [])):
        return True
    if norm in set(reg.get("always_hyphen", [])) or norm in set(reg.get("hyphen_attributive", [])):
        return True

    # leave-one-<entity>-out
    entities = set(prod.get("leave_out_entities", []))
    m_leave = re.fullmatch(r"leave-one-([a-z][a-z0-9]*(?:-[a-z][a-z0-9]*){0,2})-out", norm)
    if m_leave and m_leave.group(1) in entities:
        return True

    # A-to-B ordered pairs and reversals
    segs = norm.split("-")
    if len(segs) == 3 and segs[1] == "to":
        pairs = set()
        for pair in prod.get("to_bridge_pairs", []):
            if len(pair) == 2:
                pairs.add((pair[0].lower(), pair[1].lower()))
                pairs.add((pair[1].lower(), pair[0].lower()))
        if (segs[0], segs[2]) in pairs:
            return True

    # Numeric-anchored unit compound like 30-min-averaged, 5-m-tall
    units = {u.lower() for u in reg.get("unit_adjective_hyphen", {}).get("units", [])}
    num_suffixes = set(prod.get("numeric_anchored_suffixes", []))
    if len(segs) == 3 and re.fullmatch(r"\d+(?:\.\d+)?", segs[0]) and segs[1] in units and segs[2] in num_suffixes:
        return True
    if len(segs) >= 3 and re.fullmatch(r"\d+(?:\.\d+)?", segs[0]) and segs[1] in units:
        return True

    # Standard function-word bridged idioms with known physical/structural words (e.g. out-of-bag, day-to-day)
    if len(segs) == 3 and segs[0] == segs[2] and segs[1] in ("to", "by", "for"):
        return True

    return False


# ---------------------------------------------------------------------------
# Canonical text & hyphen-neutral word counting
# ---------------------------------------------------------------------------

def canonical_text(doc: Document) -> str:
    """Canonical text v1 resilient to Word rsid/save churn (UTF-8 NFC)."""
    lines: list[str] = []
    for p in doc.paragraphs:
        if not p.text:
            continue
        # Substitute MATH inline placeholders with their m:t text
        math_by_pos = {
            inl.span.start: inl.value
            for inl in p.inlines
            if inl.kind == "MATH" and inl.span.end - inl.span.start == 1
        }
        if math_by_pos or "\ufffc" in p.text:
            buf: list[str] = []
            for idx, ch in enumerate(p.text):
                if ch == "\ufffc":
                    val = math_by_pos.get(idx, "")
                    if val:
                        buf.append(val)
                else:
                    buf.append(ch)
            raw = "".join(buf)
        else:
            raw = p.text
        norm = unicodedata.normalize("NFC", raw).replace("\u00a0", " ").replace("\u00ad", "")
        for subline in norm.split("\n"):
            collapsed = re.sub(r"[ \t]+", " ", subline).rstrip(" ")
            stripped = collapsed.strip()
            if stripped:
                lines.append(stripped)
    return "\n".join(lines)


def canonical_text_sha256(doc: Document) -> str:
    return hashlib.sha256(canonical_text(doc).encode("utf-8")).hexdigest()


_HYPHEN_NEUTRAL_RE_CACHE: tuple[re.Pattern[str], re.Pattern[str]] | None = None


def _get_hyphen_neutral_patterns(compounds: dict | None = None) -> tuple[re.Pattern[str], re.Pattern[str]]:
    global _HYPHEN_NEUTRAL_RE_CACHE
    if _HYPHEN_NEUTRAL_RE_CACHE is not None and compounds is None:
        return _HYPHEN_NEUTRAL_RE_CACHE
    reg = compounds or load_shared_compounds()
    all_phrases: set[str] = set()
    for key in ("always_hyphen", "hyphen_attributive", "open_always", "conventional_surface_forms"):
        for item in reg.get(key, []):
            norm = item.lower().replace("\u2010", "-").replace("\u2011", "-")
            parts = [p for p in re.split(r"[-\s]+", norm) if p]
            if len(parts) >= 2:
                all_phrases.add(" ".join(parts))
    for item in reg.get("productive_triple_hyphens_ok", {}).get("exact", []):
        parts = [p for p in re.split(r"[-\s]+", item.lower()) if p]
        if len(parts) >= 2:
            all_phrases.add(" ".join(parts))

    # Longest-first alternation matching either space or hyphen between parts
    sorted_phrases = sorted(all_phrases, key=lambda s: (-len(s.split()), -len(s)))
    alts = [r"[\s\-]+".join(re.escape(w) for w in ph.split()) for ph in sorted_phrases]
    phrase_re = re.compile(r"(?<!\w)(?:" + "|".join(alts) + r")(?!\w)", re.I)

    units = sorted({re.escape(u) for u in reg.get("unit_adjective_hyphen", {}).get("units", [])}, key=len, reverse=True)
    unit_re = re.compile(r"(?<!\w)\d+(?:\.\d+)?(?:\s+|-)(" + "|".join(units) + r")(?!\w)")
    res = (phrase_re, unit_re)
    if compounds is None:
        _HYPHEN_NEUTRAL_RE_CACHE = res
    return res


CJK_RANGE = r"\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
WORD_TOKEN_RE = re.compile(
    rf"[{CJK_RANGE}]|(?:[^\W_{CJK_RANGE}]+(?:['\u2019\-][^\W_{CJK_RANGE}]+)*)",
    re.UNICODE,
)


def hyphen_neutral_word_count(text: str, compounds: dict | None = None) -> int:
    """Count words so open and hyphenated forms of shared compounds yield identical counts."""
    if not text:
        return 0
    norm = (
        unicodedata.normalize("NFC", text)
        .replace("\u2010", "-")
        .replace("\u2011", "-")
        .replace("\u00ad", "")
        .replace("\ufffc", " ")
    )
    phrase_re, unit_re = _get_hyphen_neutral_patterns(compounds)
    # Collapse registered multi-word compounds & unit-adjectives into single virtual tokens
    collapsed = unit_re.sub(" UNITCOMP ", norm)
    collapsed = phrase_re.sub(" COMP ", collapsed)
    return len(WORD_TOKEN_RE.findall(collapsed))


# ---------------------------------------------------------------------------
# XML namespace & tag helpers
# ---------------------------------------------------------------------------

def _split_tag(tag: str) -> tuple[str, str]:
    if tag.startswith("{"):
        end = tag.find("}")
        return tag[1:end], tag[end + 1 :]
    return "", tag


def _is_w(el: ET.Element, local: str) -> bool:
    uri, name = _split_tag(el.tag)
    return name == local and uri in W_URIS


def _is_m(el: ET.Element, local: str) -> bool:
    uri, name = _split_tag(el.tag)
    return name == local and uri in M_URIS


def _is_mc(el: ET.Element, local: str) -> bool:
    uri, name = _split_tag(el.tag)
    return name == local and uri in MC_URIS


def _w_attr(el: ET.Element, local: str) -> str | None:
    for k, v in el.attrib.items():
        uri, name = _split_tag(k)
        if name == local and (uri in W_URIS or uri == ""):
            return v
    return None


def _find_w(parent: ET.Element, local: str) -> ET.Element | None:
    for ch in parent:
        if _is_w(ch, local):
            return ch
    return None


def _bool_rpr_flag(rpr: ET.Element | None, local: str) -> bool | None:
    if rpr is None:
        return None
    node = _find_w(rpr, local)
    if node is None:
        return None
    val = _w_attr(node, "val")
    if val is None:
        return True
    return val.lower() not in ("0", "false", "off")


def _vert_align_from_rpr(rpr: ET.Element | None) -> str | None:
    if rpr is None:
        return None
    va = _find_w(rpr, "vertAlign")
    if va is None:
        return None
    val = _w_attr(va, "val")
    return val.lower() if val else None


def _safe_read_xml(zf: zipfile.ZipFile, member: str, required: bool = True) -> ET.Element | None:
    try:
        info = zf.getinfo(member)
    except KeyError:
        if required:
            raise InputError(f"INPUT_ERROR: missing required DOCX part {member}")
        return None
    if info.file_size > MAX_XML_PART_BYTES:
        raise InputError(f"INPUT_ERROR: XML part {member} exceeds 64 MiB limit ({info.file_size} bytes)")
    raw = zf.read(member)
    if len(raw) > MAX_XML_PART_BYTES:
        raise InputError(f"INPUT_ERROR: XML part {member} exceeds 64 MiB limit")
    if b"<!doctype" in raw[:4096].lower() or b"<!entity" in raw[:4096].lower():
        raise InputError(f"INPUT_ERROR: XML DOCTYPE/ENTITY disallowed in {member}")
    try:
        return ET.fromstring(raw)
    except ET.ParseError as exc:
        raise InputError(f"INPUT_ERROR: malformed XML in {member}: {exc}") from exc


# ---------------------------------------------------------------------------
# word/styles.xml & word/numbering.xml resolvers
# ---------------------------------------------------------------------------

class _StyleResolver:
    def __init__(self, styles_root: ET.Element | None, coverage: list[str]):
        self.styles: dict[str, dict] = {}
        self.doc_defaults: dict[str, object] = {
            "vertAlign": None,
            "vanish": None,
            "b": None,
            "i": None,
        }
        self.coverage = coverage
        if styles_root is None:
            return

        dd = _find_w(styles_root, "docDefaults")
        if dd is not None:
            rpr_def = _find_w(dd, "rPrDefault")
            rpr = _find_w(rpr_def, "rPr") if rpr_def is not None else None
            if rpr is not None:
                self.doc_defaults["vertAlign"] = _vert_align_from_rpr(rpr)
                self.doc_defaults["vanish"] = _bool_rpr_flag(rpr, "vanish")
                self.doc_defaults["b"] = _bool_rpr_flag(rpr, "b")
                self.doc_defaults["i"] = _bool_rpr_flag(rpr, "i")

        for st in styles_root:
            if not _is_w(st, "style"):
                continue
            sid = _w_attr(st, "styleId")
            if not sid:
                continue
            name_el = _find_w(st, "name")
            based_el = _find_w(st, "basedOn")
            ppr = _find_w(st, "pPr")
            rpr = _find_w(st, "rPr")
            ol = None
            num_id = None
            num_lvl = None
            if ppr is not None:
                ol_el = _find_w(ppr, "outlineLvl")
                if ol_el is not None:
                    v = _w_attr(ol_el, "val")
                    if v is not None and v.isdigit():
                        ol = int(v)
                numpr = _find_w(ppr, "numPr")
                if numpr is not None:
                    nid_el = _find_w(numpr, "numId")
                    lvl_el = _find_w(numpr, "ilvl")
                    if nid_el is not None:
                        nv = _w_attr(nid_el, "val")
                        if nv is not None and nv.isdigit():
                            num_id = int(nv)
                    if lvl_el is not None:
                        lv = _w_attr(lvl_el, "val")
                        if lv is not None and lv.isdigit():
                            num_lvl = int(lv)
            self.styles[sid] = {
                "type": _w_attr(st, "type") or "",
                "name": _w_attr(name_el, "val") if name_el is not None else sid,
                "basedOn": _w_attr(based_el, "val") if based_el is not None else None,
                "outlineLvl": ol,
                "num_id": num_id,
                "num_level": num_lvl,
                "vertAlign": _vert_align_from_rpr(rpr),
                "vanish": _bool_rpr_flag(rpr, "vanish"),
                "b": _bool_rpr_flag(rpr, "b"),
                "i": _bool_rpr_flag(rpr, "i"),
            }

    def style_name(self, style_id: str | None) -> str | None:
        if not style_id:
            return None
        info = self.styles.get(style_id)
        return info["name"] if info else style_id

    def _walk_chain(self, style_id: str | None, prop: str, report_broken: bool = False):
        visited: set[str] = set()
        cur = style_id
        while cur:
            if cur in visited:
                if report_broken and "ALIGNMENT_UNRESOLVED" not in self.coverage:
                    self.coverage.append("ALIGNMENT_UNRESOLVED")
                return None
            visited.add(cur)
            info = self.styles.get(cur)
            if info is None:
                if report_broken and "ALIGNMENT_UNRESOLVED" not in self.coverage:
                    self.coverage.append("ALIGNMENT_UNRESOLVED")
                return None
            val = info.get(prop)
            if val is not None:
                return val
            cur = info.get("basedOn")
        return None

    def resolve_outline_level(self, ppr: ET.Element | None, pstyle_id: str | None) -> int | None:
        if ppr is not None:
            ol_el = _find_w(ppr, "outlineLvl")
            if ol_el is not None:
                v = _w_attr(ol_el, "val")
                if v is not None and v.isdigit():
                    return int(v)
        return self._walk_chain(pstyle_id, "outlineLvl")

    def resolve_num_pr(self, ppr: ET.Element | None, pstyle_id: str | None) -> tuple[int | None, int | None]:
        num_id = None
        num_lvl = None
        if ppr is not None:
            numpr = _find_w(ppr, "numPr")
            if numpr is not None:
                nid_el = _find_w(numpr, "numId")
                lvl_el = _find_w(numpr, "ilvl")
                if nid_el is not None:
                    nv = _w_attr(nid_el, "val")
                    if nv is not None and nv.isdigit():
                        num_id = int(nv)
                if lvl_el is not None:
                    lv = _w_attr(lvl_el, "val")
                    if lv is not None and lv.isdigit():
                        num_lvl = int(lv)
        if num_id is None:
            num_id = self._walk_chain(pstyle_id, "num_id")
        if num_lvl is None and num_id is not None:
            num_lvl = self._walk_chain(pstyle_id, "num_level")
        if num_id == 0:
            return None, None
        return num_id, num_lvl

    def resolve_run_prop(
        self,
        prop: str,
        rpr: ET.Element | None,
        rstyle_id: str | None,
        pstyle_id: str | None,
        report_broken: bool = False,
    ):
        if prop == "vertAlign":
            v = _vert_align_from_rpr(rpr)
        else:
            v = _bool_rpr_flag(rpr, prop)
        if v is not None:
            return v
        if rstyle_id:
            v = self._walk_chain(rstyle_id, prop, report_broken=report_broken)
            if v is not None:
                return v
        if pstyle_id:
            v = self._walk_chain(pstyle_id, prop, report_broken=report_broken)
            if v is not None:
                return v
        return self.doc_defaults.get(prop)


def _parse_numbering(num_root: ET.Element | None) -> dict:
    if num_root is None:
        return {}
    abstracts: dict[int, dict[int, dict]] = {}
    nums: dict[int, dict] = {}
    for ch in num_root:
        if _is_w(ch, "abstractNum"):
            aid_s = _w_attr(ch, "abstractNumId")
            if not (aid_s and aid_s.isdigit()):
                continue
            aid = int(aid_s)
            lvls: dict[int, dict] = {}
            for sub in ch:
                if _is_w(sub, "lvl"):
                    ilvl_s = _w_attr(sub, "ilvl")
                    if not (ilvl_s and ilvl_s.isdigit()):
                        continue
                    ilvl = int(ilvl_s)
                    start_el = _find_w(sub, "start")
                    fmt_el = _find_w(sub, "numFmt")
                    txt_el = _find_w(sub, "lvlText")
                    start_v = _w_attr(start_el, "val") if start_el is not None else None
                    lvls[ilvl] = {
                        "start": int(start_v) if (start_v and start_v.isdigit()) else 1,
                        "numFmt": _w_attr(fmt_el, "val") if fmt_el is not None else "decimal",
                        "lvlText": _w_attr(txt_el, "val") if txt_el is not None else "%1.",
                    }
            abstracts[aid] = lvls
        elif _is_w(ch, "num"):
            nid_s = _w_attr(ch, "numId")
            if not (nid_s and nid_s.isdigit()):
                continue
            nid = int(nid_s)
            aid_el = _find_w(ch, "abstractNumId")
            aid_v = _w_attr(aid_el, "val") if aid_el is not None else None
            aid = int(aid_v) if (aid_v and aid_v.isdigit()) else None
            overrides: dict[int, int] = {}
            for sub in ch:
                if _is_w(sub, "lvlOverride"):
                    ilvl_s = _w_attr(sub, "ilvl")
                    so_el = _find_w(sub, "startOverride")
                    so_v = _w_attr(so_el, "val") if so_el is not None else None
                    if ilvl_s and ilvl_s.isdigit() and so_v and so_v.isdigit():
                        overrides[int(ilvl_s)] = int(so_v)
            nums[nid] = {"abstractNumId": aid, "startOverrides": overrides}
    return {"abstract": abstracts, "num": nums}


# ---------------------------------------------------------------------------
# DOCX paragraph extraction
# ---------------------------------------------------------------------------

def _extract_math_text(math_el: ET.Element) -> str:
    parts: list[str] = []
    for node in math_el.iter():
        if _is_m(node, "t") and node.text:
            parts.append(node.text)
    return "".join(parts)


def _select_mc_branch(ac_el: ET.Element, coverage: list[str]) -> ET.Element | None:
    fallback = None
    for ch in ac_el:
        if _is_mc(ch, "Choice"):
            req = (ch.attrib.get("Requires") or "").strip().split()
            if req and all(tok in SUPPORTED_MC_PREFIXES for tok in req):
                return ch
        elif _is_mc(ch, "Fallback"):
            fallback = ch
    if fallback is not None:
        return fallback
    if "ALTERNATE_CONTENT_SKIPPED" not in coverage:
        coverage.append("ALTERNATE_CONTENT_SKIPPED")
    return None


def _classify_field_kind(instr: str) -> str:
    if CITE_FIELD_INSTR_RE.match(instr):
        return "FIELD_CITE"
    if BIB_FIELD_INSTR_RE.match(instr):
        return "FIELD_BIB"
    if REF_FIELD_INSTR_RE.match(instr):
        return "FIELD_REF"
    return "FIELD_OTHER"


def _scan_unicode_superscripts(text: str, existing_inlines: list[Inline]) -> list[Inline]:
    """Detect Unicode superscript runs (e.g. m⁻², 10⁻³, R², towers²⁸⁻³¹) outside styled runs."""
    occupied = [
        (inl.span.start, inl.span.end)
        for inl in existing_inlines
        if inl.kind in ("SUP_RAW", "SUB", "MATH") and inl.span.end > inl.span.start
    ]
    added: list[Inline] = []
    for m in UNICODE_SUP_SEQ_RE.finditer(text):
        a, b = m.start(), m.end()
        if any(a < oe and b > os_ for os_, oe in occupied):
            continue
        added.append(Inline(span=Span(a, b), kind="SUP_RAW", value=m.group(0)))
    return added


def _merge_adjacent_vert_inlines(inlines: list[Inline], text: str) -> list[Inline]:
    """Merge contiguous SUP_RAW/SUB runs sharing alignment and field_id."""
    if not inlines:
        return []
    vert = [inl for inl in inlines if inl.kind in ("SUP_RAW", "SUB")]
    other = [inl for inl in inlines if inl.kind not in ("SUP_RAW", "SUB")]
    vert.sort(key=lambda x: (x.span.start, x.span.end))
    merged: list[Inline] = []
    for inl in vert:
        if (
            merged
            and merged[-1].kind == inl.kind
            and merged[-1].field_id == inl.field_id
            and merged[-1].span.end == inl.span.start
        ):
            prev = merged[-1]
            new_span = Span(prev.span.start, inl.span.end)
            merged[-1] = Inline(
                span=new_span,
                kind=prev.kind,
                value=text[new_span.start : new_span.end],
                field_id=prev.field_id,
                node_path=prev.node_path,
            )
        else:
            merged.append(inl)
    combined = other + merged
    combined.sort(key=lambda x: (x.span.start, x.span.end))
    return combined


def _extract_docx_raw(raw_bytes: bytes) -> tuple[list[dict], list[str], bool, dict]:
    coverage: list[str] = []
    has_revisions = False
    try:
        import io
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes), "r")
    except zipfile.BadZipFile as exc:
        raise InputError(f"INPUT_ERROR: invalid DOCX ZIP archive: {exc}") from exc

    with zf:
        infos = zf.infolist()
        names = [info.filename for info in infos]
        if len(names) != len(set(names)):
            raise InputError("INPUT_ERROR: duplicate ZIP member names in DOCX")

        doc_root = _safe_read_xml(zf, "word/document.xml", required=True)
        styles_root = _safe_read_xml(zf, "word/styles.xml", required=False)
        num_root = _safe_read_xml(zf, "word/numbering.xml", required=False)
        if styles_root is None:
            coverage.append("STYLES_PART_MISSING")

    body = _find_w(doc_root, "body")
    if body is None:
        raise InputError("INPUT_ERROR: DOCX missing <w:body>")

    # Detect revisions anywhere in body
    for node in body.iter():
        uri, local = _split_tag(node.tag)
        if uri in W_URIS and local in ("ins", "del", "moveFrom", "moveTo", "rPrChange", "pPrChange", "sectPrChange", "tblPrChange"):
            has_revisions = True
            break

    resolver = _StyleResolver(styles_root, coverage)
    numbering = _parse_numbering(num_root)

    # Walk body in XML order collecting (p_el, node_path, in_table)
    p_entries: list[tuple[ET.Element, tuple[int, ...], bool]] = []

    def walk_blocks(container: ET.Element, path: tuple[int, ...], in_table: bool):
        for idx, ch in enumerate(list(container)):
            cpath = path + (idx,)
            if _is_w(ch, "p"):
                p_entries.append((ch, cpath, in_table))
            elif _is_w(ch, "del") or _is_w(ch, "moveFrom") or _is_w(ch, "sdtPr"):
                continue
            elif _is_w(ch, "tbl"):
                walk_blocks(ch, cpath, True)
            elif _is_w(ch, "tr") or _is_w(ch, "tc") or _is_w(ch, "sdt") or _is_w(ch, "sdtContent") or _is_w(ch, "customXml") or _is_w(ch, "ins") or _is_w(ch, "moveTo"):
                walk_blocks(ch, cpath, in_table)
            elif _is_mc(ch, "AlternateContent"):
                branch = _select_mc_branch(ch, coverage)
                if branch is not None:
                    walk_blocks(branch, cpath, in_table)

    walk_blocks(body, (), False)

    # Persistent complex field stack across paragraphs
    field_stack: list[dict] = []
    next_field_id = 1
    raw_paras: list[dict] = []

    for phys_idx, (p_el, node_path, in_table) in enumerate(p_entries, 1):
        ppr = _find_w(p_el, "pPr")
        pstyle_id = None
        del_para_mark = False
        if ppr is not None:
            ps_el = _find_w(ppr, "pStyle")
            if ps_el is not None:
                pstyle_id = _w_attr(ps_el, "val")
            ppr_rpr = _find_w(ppr, "rPr")
            if ppr_rpr is not None and _find_w(ppr_rpr, "del") is not None:
                del_para_mark = True

        pstyle_name = resolver.style_name(pstyle_id)
        outline_level = resolver.resolve_outline_level(ppr, pstyle_id)
        num_id, num_level = resolver.resolve_num_pr(ppr, pstyle_id)

        chunks: list[str] = []
        pos = 0
        inlines: list[Inline] = []
        italic_spans: list[Span] = []
        bold_flags: list[bool] = []
        has_math = False

        # Track open field result starts within this paragraph
        for fentry in field_stack:
            fentry["para_start"] = pos

        def emit(s: str, *, vert: str | None = None, is_bold: bool = False, is_italic: bool = False, cur_fid: int | None = None):
            nonlocal pos
            if not s:
                return
            start = pos
            chunks.append(s)
            pos += len(s)
            if s.strip():
                bold_flags.append(bool(is_bold))
            if is_italic and s.strip():
                italic_spans.append(Span(start, pos))
            if vert == "superscript":
                inlines.append(Inline(Span(start, pos), "SUP_RAW", s, field_id=cur_fid))
            elif vert == "subscript":
                inlines.append(Inline(Span(start, pos), "SUB", s, field_id=cur_fid))

        def walk_inline(node: ET.Element, *, nested: bool = False):
            nonlocal next_field_id, pos, has_math
            for ch in list(node):
                if nested and _is_w(ch, "p"):
                    continue
                if _is_w(ch, "pPr") or _is_w(ch, "del") or _is_w(ch, "moveFrom") or _is_w(ch, "rPrChange") or _is_w(ch, "pPrChange"):
                    continue
                if _is_mc(ch, "AlternateContent"):
                    branch = _select_mc_branch(ch, coverage)
                    if branch is not None:
                        walk_inline(branch, nested=True)
                    continue
                if _is_m(ch, "oMathPara") or _is_m(ch, "oMath"):
                    has_math = True
                    mtxt = _extract_math_text(ch)
                    cur_fid = field_stack[-1]["id"] if field_stack else None
                    start = pos
                    chunks.append("\ufffc")
                    pos += 1
                    inlines.append(Inline(Span(start, pos), "MATH", mtxt, field_id=cur_fid))
                    continue
                if _is_w(ch, "fldSimple"):
                    instr = _w_attr(ch, "instr") or ""
                    fid = next_field_id
                    next_field_id += 1
                    fstart = pos
                    field_stack.append({"id": fid, "state": "result", "instr": [instr], "para_start": fstart})
                    walk_inline(ch, nested=True)
                    field_stack.pop()
                    fkind = _classify_field_kind(instr)
                    inlines.append(Inline(Span(fstart, pos), fkind, instr.strip(), field_id=fid))
                    continue
                if _is_w(ch, "hyperlink") or _is_w(ch, "ins") or _is_w(ch, "moveTo") or _is_w(ch, "smartTag") or _is_w(ch, "sdt") or _is_w(ch, "sdtContent") or _is_w(ch, "customXml"):
                    if _is_w(ch, "sdt"):
                        sdtc = _find_w(ch, "sdtContent")
                        if sdtc is not None:
                            walk_inline(sdtc, nested=True)
                    else:
                        walk_inline(ch, nested=True)
                    continue
                if _is_w(ch, "r"):
                    rpr = _find_w(ch, "rPr")
                    rstyle_el = _find_w(rpr, "rStyle") if rpr is not None else None
                    rstyle_id = _w_attr(rstyle_el, "val") if rstyle_el is not None else None
                    vert = resolver.resolve_run_prop("vertAlign", rpr, rstyle_id, pstyle_id, report_broken=True)
                    vanish = bool(resolver.resolve_run_prop("vanish", rpr, rstyle_id, pstyle_id, report_broken=True))
                    is_bold = bool(resolver.resolve_run_prop("b", rpr, rstyle_id, pstyle_id))
                    is_italic = bool(resolver.resolve_run_prop("i", rpr, rstyle_id, pstyle_id))

                    for sub in list(ch):
                        if _is_w(sub, "rPr") or _is_w(sub, "delText"):
                            continue
                        if _is_w(sub, "fldChar"):
                            ft = (_w_attr(sub, "fldCharType") or "").lower()
                            if ft == "begin":
                                fid = next_field_id
                                next_field_id += 1
                                field_stack.append({"id": fid, "state": "instr", "instr": [], "para_start": pos})
                            elif ft == "separate":
                                if field_stack:
                                    field_stack[-1]["state"] = "result"
                                    field_stack[-1]["para_start"] = pos
                                elif "FIELD_PROJECTION_UNRESOLVED" not in coverage:
                                    coverage.append("FIELD_PROJECTION_UNRESOLVED")
                            elif ft == "end":
                                if field_stack:
                                    fobj = field_stack.pop()
                                    instr_str = "".join(fobj["instr"]).strip()
                                    fkind = _classify_field_kind(instr_str)
                                    fstart = fobj.get("para_start", pos)
                                    if pos >= fstart:
                                        inlines.append(Inline(Span(fstart, pos), fkind, instr_str, field_id=fobj["id"]))
                                elif "FIELD_PROJECTION_UNRESOLVED" not in coverage:
                                    coverage.append("FIELD_PROJECTION_UNRESOLVED")
                            continue
                        if _is_w(sub, "instrText"):
                            if field_stack and sub.text:
                                field_stack[-1]["instr"].append(sub.text)
                            continue
                        if _is_w(sub, "t"):
                            txt = sub.text or ""
                            if vanish:
                                if txt.strip() and "HIDDEN_TEXT_EXCLUDED" not in coverage:
                                    coverage.append("HIDDEN_TEXT_EXCLUDED")
                                continue
                            # Skip text inside field instr phase before separate
                            if field_stack and field_stack[-1]["state"] == "instr":
                                continue
                            cur_fid = field_stack[-1]["id"] if field_stack else None
                            emit(txt, vert=vert, is_bold=is_bold, is_italic=is_italic, cur_fid=cur_fid)
                        elif _is_w(sub, "tab"):
                            if not vanish:
                                emit("\t", is_bold=is_bold)
                        elif _is_w(sub, "br") or _is_w(sub, "cr"):
                            if not vanish:
                                emit("\n", is_bold=is_bold)
                        elif _is_w(sub, "noBreakHyphen"):
                            if not vanish:
                                cur_fid = field_stack[-1]["id"] if field_stack else None
                                emit("\u2011", vert=vert, is_bold=is_bold, is_italic=is_italic, cur_fid=cur_fid)
                        elif _is_w(sub, "softHyphen"):
                            continue
                        elif _is_w(sub, "drawing") or _is_w(sub, "pict") or _is_w(sub, "object"):
                            inlines.append(Inline(Span(pos, pos), "DRAWING", ""))
                        elif _is_w(sub, "footnoteReference"):
                            inlines.append(Inline(Span(pos, pos), "FOOTNOTE_REF", _w_attr(sub, "id") or ""))
                        elif _is_w(sub, "endnoteReference"):
                            inlines.append(Inline(Span(pos, pos), "ENDNOTE_REF", _w_attr(sub, "id") or ""))
                        elif _is_mc(sub, "AlternateContent"):
                            branch = _select_mc_branch(sub, coverage)
                            if branch is not None:
                                # Check for nested drawing or t inside Fallback
                                for bnode in branch.iter():
                                    if _is_w(bnode, "t") and bnode.text and not vanish:
                                        cur_fid = field_stack[-1]["id"] if field_stack else None
                                        emit(bnode.text, vert=vert, is_bold=is_bold, is_italic=is_italic, cur_fid=cur_fid)
                                    elif _is_w(bnode, "drawing") or _is_w(bnode, "pict"):
                                        inlines.append(Inline(Span(pos, pos), "DRAWING", ""))

        walk_inline(p_el, nested=False)
        text = "".join(chunks)

        # Close open field spans at paragraph boundary for this paragraph's inline view
        for fentry in field_stack:
            if fentry["state"] == "result":
                instr_str = "".join(fentry["instr"]).strip()
                fkind = _classify_field_kind(instr_str)
                fstart = fentry.get("para_start", pos)
                if pos > fstart:
                    inlines.append(Inline(Span(fstart, pos), fkind, instr_str, field_id=fentry["id"]))

        # Add Unicode superscripts found in baseline text and merge contiguous vertical spans
        inlines.extend(_scan_unicode_superscripts(text, inlines))
        inlines = _merge_adjacent_vert_inlines(inlines, text)

        raw_paras.append({
            "index": phys_idx,
            "physical_indices": (phys_idx,),
            "part": "word/document.xml",
            "node_path": node_path,
            "line": None,
            "text": text,
            "style_id": pstyle_id,
            "style_name": pstyle_name,
            "outline_level": outline_level,
            "inlines": inlines,
            "num_id": num_id,
            "num_level": num_level,
            "all_bold": bool(bold_flags) and all(bold_flags),
            "first_run_bold": bool(bold_flags) and bold_flags[0],
            "in_table": in_table,
            "italic_spans": tuple(italic_spans),
            "has_math": has_math,
            "del_para_mark": del_para_mark,
        })

    if field_stack and "FIELD_PROJECTION_UNRESOLVED" not in coverage:
        coverage.append("FIELD_PROJECTION_UNRESOLVED")

    # Join paragraphs whose paragraph mark was deleted (<w:pPr><w:rPr><w:del/>)
    joined_paras: list[dict] = []
    i = 0
    while i < len(raw_paras):
        cur = raw_paras[i]
        if cur["del_para_mark"] and i + 1 < len(raw_paras):
            nxt = raw_paras[i + 1]
            cur_is_heading = bool(cur["outline_level"] is not None or (cur["style_name"] and HEADING_STYLE_RE.match(cur["style_name"])))
            nxt_is_heading = bool(nxt["outline_level"] is not None or (nxt["style_name"] and HEADING_STYLE_RE.match(nxt["style_name"])))
            if cur["in_table"] != nxt["in_table"] or cur_is_heading or nxt_is_heading:
                if "REVISION_PROJECTION_UNSUPPORTED" not in coverage:
                    coverage.append("REVISION_PROJECTION_UNSUPPORTED")
                joined_paras.append(cur)
                i += 1
                continue
            offset = len(cur["text"])
            merged_text = cur["text"] + nxt["text"]
            shifted_inlines = list(cur["inlines"])
            for inl in nxt["inlines"]:
                shifted_inlines.append(
                    Inline(
                        span=Span(inl.span.start + offset, inl.span.end + offset),
                        kind=inl.kind,
                        value=inl.value,
                        field_id=inl.field_id,
                        node_path=inl.node_path,
                    )
                )
            shifted_inlines = _merge_adjacent_vert_inlines(shifted_inlines, merged_text)
            shifted_italics = cur["italic_spans"] + tuple(
                Span(sp.start + offset, sp.end + offset) for sp in nxt["italic_spans"]
            )
            merged_item = dict(cur)
            merged_item["text"] = merged_text
            merged_item["inlines"] = shifted_inlines
            merged_item["italic_spans"] = shifted_italics
            merged_item["physical_indices"] = cur["physical_indices"] + nxt["physical_indices"]
            merged_item["has_math"] = cur["has_math"] or nxt["has_math"]
            merged_item["del_para_mark"] = nxt["del_para_mark"]
            raw_paras[i + 1] = merged_item
            i += 1
            continue
        joined_paras.append(cur)
        i += 1

    return joined_paras, coverage, has_revisions, numbering


# ---------------------------------------------------------------------------
# Markdown / Plain-text extraction
# ---------------------------------------------------------------------------

HTML_SUP_SUB_RE = re.compile(r"<(sup|sub)>(.*?)</\1>", re.I | re.S)
MD_ATX_RE = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
MD_SETEXT_RE = re.compile(r"^ {0,3}(={3,}|-{3,})[ \t]*$")
MD_FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
MD_TABLE_SEP_RE = re.compile(r"^\|?(?:\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?$")
MD_LIST_RE = re.compile(r"^ {0,3}(?:[-*+]|\d+[.)])[ \t]+(.+)$")
MD_BOLD_LINE_RE = re.compile(r"^\*\*([^*\n]{1,140})\*\*\s*$")
MD_INLINE_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


def _strip_html_sup_sub(raw_text: str) -> tuple[str, list[Inline]]:
    """Strip paired <sup>/<sub> tags into SUP_RAW/SUB inlines with exact offsets."""
    out: list[str] = []
    inlines: list[Inline] = []
    last = 0
    pos = 0
    for m in HTML_SUP_SUB_RE.finditer(raw_text):
        before = raw_text[last : m.start()]
        if before:
            out.append(before)
            pos += len(before)
        tag = m.group(1).lower()
        inner = m.group(2)
        start = pos
        out.append(inner)
        pos += len(inner)
        kind = "SUP_RAW" if tag == "sup" else "SUB"
        inlines.append(Inline(Span(start, pos), kind, inner))
        last = m.end()
    tail = raw_text[last:]
    if tail:
        out.append(tail)
    text = "".join(out)
    inlines.extend(_scan_unicode_superscripts(text, inlines))
    inlines = _merge_adjacent_vert_inlines(inlines, text)
    return text, inlines


def _clean_md_inline(s: str) -> str:
    # Keep visible link label, strip markdown bold/italic wrappers while preserving <sup>/<sub>
    s = MD_INLINE_LINK_RE.sub(r"\1", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    s = re.sub(r"\*\*([^*\n]+)\*\*", r"\1", s)
    s = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"\1", s)
    return s


def _extract_text_raw(raw_text: str, part: str) -> list[dict]:
    if raw_text.startswith("\ufeff"):
        raw_text = raw_text[1:]
    norm_text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    lines = norm_text.split("\n")
    n_lines = len(lines)
    raw_paras: list[dict] = []
    idx = 0
    para_num = 0

    def add_para(text: str, line_no: int, *, outline: int | None = None, forced_role: str | None = None, is_list: bool = False, all_bold: bool = False, in_table: bool = False, has_math: bool = False):
        nonlocal para_num
        para_num += 1
        clean_src = _clean_md_inline(text) if (part == "markdown" and forced_role != "CODE") else text
        proj, inlines = _strip_html_sup_sub(clean_src) if forced_role != "CODE" else (clean_src, [])
        raw_paras.append({
            "index": para_num,
            "physical_indices": (para_num,),
            "part": part,
            "node_path": None,
            "line": line_no,
            "text": proj,
            "style_id": f"Heading{outline + 1}" if outline is not None else None,
            "style_name": f"Heading {outline + 1}" if outline is not None else None,
            "outline_level": outline,
            "inlines": inlines,
            "num_id": 1 if is_list else None,
            "num_level": 0 if is_list else None,
            "all_bold": all_bold,
            "first_run_bold": all_bold,
            "in_table": in_table,
            "italic_spans": (),
            "has_math": has_math,
            "forced_role": forced_role,
        })

    # Optional top-of-file YAML front matter
    if part == "markdown" and n_lines >= 3 and lines[0].strip() == "---":
        next_nonblank = next((k for k in range(1, n_lines) if lines[k].strip()), None)
        if next_nonblank is not None and re.match(r"^[A-Za-z][A-Za-z0-9_-]*:[ \t].*", lines[next_nonblank]):
            close_idx = next((k for k in range(next_nonblank + 1, n_lines) if lines[k].strip() == "---"), None)
            if close_idx is not None:
                add_para("\n".join(lines[1:close_idx]), 1, forced_role="FRONT_LABEL")
                idx = close_idx + 1

    buf_lines: list[str] = []
    buf_start_line = 1

    def flush_buf():
        nonlocal buf_lines
        if buf_lines:
            joined = " ".join(x.strip() for x in buf_lines if x.strip())
            if joined:
                add_para(joined, buf_start_line)
            buf_lines = []

    while idx < n_lines:
        raw_line = lines[idx]
        s = raw_line.strip()

        if not s:
            flush_buf()
            idx += 1
            continue

        # Fenced code block
        fm = MD_FENCE_RE.match(raw_line)
        if fm:
            flush_buf()
            fence_char = fm.group(1)[0]
            fence_len = len(fm.group(1))
            start_ln = idx + 1
            code_lines = []
            idx += 1
            while idx < n_lines:
                close_m = re.match(rf"^ {{0,3}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*$", lines[idx])
                if close_m:
                    idx += 1
                    break
                code_lines.append(lines[idx])
                idx += 1
            add_para("\n".join(code_lines), start_ln, forced_role="CODE")
            continue

        # Display math block $$ ... $$ or \[ ... \]
        if s.startswith("$$") or s.startswith("\\["):
            flush_buf()
            delim_close = "$$" if s.startswith("$$") else "\\]"
            start_ln = idx + 1
            if len(s) > 2 and s.endswith(delim_close):
                add_para(s[2:-2].strip(), start_ln, forced_role="EQUATION", has_math=True)
                idx += 1
                continue
            eq_lines = [s[2:].strip()]
            idx += 1
            while idx < n_lines:
                cur_s = lines[idx].strip()
                if cur_s.endswith(delim_close):
                    eq_lines.append(cur_s[:-2].strip())
                    idx += 1
                    break
                eq_lines.append(cur_s)
                idx += 1
            add_para(" ".join(x for x in eq_lines if x), start_ln, forced_role="EQUATION", has_math=True)
            continue

        # Markdown ATX heading
        if part == "markdown":
            hm = MD_ATX_RE.match(raw_line)
            if hm:
                flush_buf()
                lvl = min(3, len(hm.group(1)) - 1)
                add_para(hm.group(2).strip(), idx + 1, outline=lvl, all_bold=True)
                idx += 1
                continue

            # Pipe table (header + separator row)
            if "|" in s and idx + 1 < n_lines and MD_TABLE_SEP_RE.match(lines[idx + 1].strip()):
                flush_buf()
                tbl_start = idx + 1
                add_para(s, tbl_start, forced_role="TABLE_CELL", in_table=True)
                idx += 2  # skip separator
                while idx < n_lines and "|" in lines[idx].strip() and lines[idx].strip():
                    add_para(lines[idx].strip(), idx + 1, forced_role="TABLE_CELL", in_table=True)
                    idx += 1
                continue

            # Setext heading (nonblank line followed by === or ---)
            if idx + 1 < n_lines and MD_SETEXT_RE.match(lines[idx + 1]) and not buf_lines:
                if not re.match(r"^[-*+]\s+", s):
                    lvl = 0 if lines[idx + 1].strip().startswith("=") else 1
                    add_para(s, idx + 1, outline=lvl, all_bold=True)
                    idx += 2
                    continue

            # Standalone bold heading line (not ending with sentence period)
            bm = MD_BOLD_LINE_RE.match(s)
            if bm and not bm.group(1).rstrip().endswith((".", "?", "!")) and len(bm.group(1).split()) <= 18:
                flush_buf()
                add_para(bm.group(1).strip(), idx + 1, outline=1, all_bold=True)
                idx += 1
                continue

            # Thematic break (standalone --- or ***)
            if re.match(r"^ {0,3}(?:---+|\*\*\*+|___+)[ \t]*$", raw_line):
                flush_buf()
                idx += 1
                continue

        # Blockquote line (strip leading `>`)
        if part == "markdown" and s.startswith(">"):
            inner = re.sub(r"^>\s*", "", s)
            if not inner:
                flush_buf()
            else:
                if not buf_lines:
                    buf_start_line = idx + 1
                buf_lines.append(inner)
            idx += 1
            continue

        # List item
        lm = MD_LIST_RE.match(raw_line)
        if lm:
            flush_buf()
            start_ln = idx + 1
            item_lines = [lm.group(1).strip()]
            idx += 1
            while idx < n_lines and lines[idx].strip() and lines[idx].startswith(("  ", "\t")) and not MD_LIST_RE.match(lines[idx]):
                item_lines.append(lines[idx].strip())
                idx += 1
            add_para(" ".join(item_lines), start_ln, is_list=True)
            continue

        if not buf_lines:
            buf_start_line = idx + 1
        buf_lines.append(s)
        idx += 1

    flush_buf()
    return raw_paras


# ---------------------------------------------------------------------------
# Role, Section & Superscript Classification
# ---------------------------------------------------------------------------

def _normalize_heading_lookup(text: str) -> str:
    s = re.sub(r"^\s*(?:\d+(?:\.\d+)*[.)]?[ \t]+)", "", text.strip())
    s = re.sub(r"\s+", " ", s).rstrip(":.").strip().lower()
    return s


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:40] or "section"


def _strip_front_sup_markers(text: str, inlines: list[Inline]) -> str:
    """Remove superscript inline markers temporarily for author-line parsing."""
    sup_spans = sorted(
        [(inl.span.start, inl.span.end) for inl in inlines if inl.kind == "SUP_RAW"],
        reverse=True,
    )
    out = text
    for a, b in sup_spans:
        out = out[:a] + " " + out[b:]
    return re.sub(r"\s+", " ", out).strip()


def _looks_like_authors_line(rec: dict, has_following_affil: bool) -> bool:
    txt = rec["text"].strip()
    if not txt or len(txt) > 600:
        return False
    if FINITE_VERB_HINT_RE.search(txt):
        return False
    has_sup = any(inl.kind == "SUP_RAW" for inl in rec["inlines"])
    stripped = _strip_front_sup_markers(txt, rec["inlines"])
    # In plain text inside an anchored cluster, strip trailing affiliation digits like `Peng1,2,3`
    if has_following_affil:
        stripped = re.sub(r"(?<=[A-Za-z])[0-9]+(?:,[0-9]+)*[\*\u2020\u2021]?", "", stripped)
    stripped = re.sub(r"[\*\u2020\u2021\u00a7\u2709]", "", stripped)
    parts = [p.strip() for p in re.split(r"[,;&]|\band\b", stripped) if p.strip()]
    if len(parts) < 2:
        return False
    name_count = 0
    for part in parts:
        toks = [t for t in part.split() if t]
        if not (2 <= len(toks) <= 5):
            continue
        ok = True
        for t in toks:
            clean_t = t.rstrip(".")
            if clean_t.lower() in AUTHOR_NAME_PARTICLES:
                continue
            if not (clean_t and clean_t[0].isupper()):
                ok = False
                break
        if ok:
            name_count += 1
    if name_count >= 2 and (has_sup or has_following_affil or re.search(r"[\*\u2020\u2021]", txt)):
        return True
    return False


def _looks_like_affiliation(rec: dict, after_author_or_affil: bool = False) -> bool:
    txt = rec["text"].strip()
    if not txt or len(txt) > 450:
        return False
    stripped = _strip_front_sup_markers(txt, rec["inlines"])
    # Also strip leading plain-text affiliation index glued to institution name (e.g., "4Institute of...")
    stripped_plain = re.sub(r"^(?:[1-9]\d{0,1}|[a-z]|[\*\u2020\u2021])(?=[A-Z])", "", stripped)
    if not INSTITUTION_CUE_RE.search(stripped_plain):
        return False
    starts_with_sup = any(inl.kind == "SUP_RAW" and inl.span.start <= 1 for inl in rec["inlines"])
    starts_with_idx = bool(re.match(r"^(?:[1-9]\d{0,1}|[a-z]|[\*\u2020\u2021])(?:\s+|[.)]\s+|[A-Z])", txt))
    if starts_with_sup or starts_with_idx:
        return True
    if after_author_or_affil and "," in txt:
        return True
    return False


def _looks_like_correspondence(rec: dict) -> bool:
    txt = rec["text"].strip()
    if not txt or len(txt) > 300:
        return False
    if CORRESP_LEAD_RE.match(txt):
        return True
    if EMAIL_RE.search(txt) and len(txt.split()) <= 25:
        return True
    if EQUAL_CONTRIB_RE.search(txt) and len(txt.split()) <= 30:
        return True
    return False


def _classify_superscript_inline(
    inl: Inline,
    text: str,
    role: str,
    inlines_all: list[Inline],
) -> str:
    raw = inl.value.strip()
    if not raw:
        return "SUP_AMBIGUOUS"
    norm = raw.translate(SUP_UNICODE_TRANS).strip()
    if not norm:
        return "SUP_AMBIGUOUS"

    # Inside a recognized citation field -> always SUP_CITE
    for other in inlines_all:
        if other.kind == "FIELD_CITE" and other.span.start <= inl.span.start and inl.span.end <= other.span.end:
            return "SUP_CITE"

    in_front = role in ("TITLE", "AUTHORS", "AFFILIATION", "CORRESPONDENCE", "FRONT_LABEL")
    if in_front and AFFIL_SUP_RE.match(norm):
        return "SUP_AFFIL"

    # Explicit sign or symbolic/fractional exponent -> SUP_EXP
    if norm[0] in "-+":
        return "SUP_EXP"
    if re.search(r"[A-Za-z]{2,}|[\^/\u00d7\u00b7]", norm) or re.fullmatch(r"\d+\.\d+", norm):
        return "SUP_EXP"

    prev_text = text[: inl.span.start]
    prev_ch = prev_text[-1:] if prev_text else ""
    m_prev = re.search(r"(\S+?)[ \t\u00a0]*$", prev_text)
    prev_tok = m_prev.group(1) if m_prev else ""
    core = prev_tok.lstrip("([{").rstrip(".,;:)]}")

    is_list_or_range = bool(re.search(r"[,;\-\u2013\u2014]", norm))

    if prev_ch not in ".,;:)]}":
        # Numeric base `10` with power (e.g. 10³, 10⁻³)
        if core == "10" and re.fullmatch(r"\d{1,3}", norm):
            return "SUP_EXP"
        # R² / r²
        if core in ("R", "r") and norm == "2":
            return "SUP_EXP"
        # Unit base (m², km², m⁻², etc.) — not a multi-item citation list
        if core in UNIT_PREV_TOKENS and not is_list_or_range and re.fullmatch(r"\d{1,2}", norm):
            return "SUP_EXP"
        # Greek / math symbol base (σΔT², Δθ²)
        if GREEK_MATH_RE.search(core) and not is_list_or_range:
            return "SUP_EXP"
        # Short math variable (x², T², kB) excluding 2-letter stopwords
        if 1 <= len(core) <= 2 and core.isalpha() and core.lower() not in STOPWORDS_2 and not is_list_or_range and norm in ("2", "3", "0", "1"):
            return "SUP_EXP"

    # Citation numeric cluster
    if CITE_SUP_RE.match(norm):
        # Validate left anchor: word >=2 chars, closing delimiter/punct, or digit (list/range, year, or labeled ref)
        if prev_ch in ")]}\u2019\u201d.,;:":
            return "SUP_CITE"
        if len(core) >= 2 and any(c.isalpha() for c in core):
            return "SUP_CITE"
        if prev_ch.isdigit():
            if is_list_or_range or len(core) >= 4:
                return "SUP_CITE"
            if re.search(
                r"\b(?:Note|Fig|Figs|Figure|Table|Eq|Section|Part|Phase|Stage|Tier|Model|Group|Zone|Layer|Box|Appendix)\.?\s*S?\d+$",
                prev_text.rstrip(),
                re.I,
            ):
                return "SUP_CITE"
            if norm.isdigit() and int(norm) >= 4:
                return "SUP_CITE"

    # Non-front footnote marks (*, †, ‡, §, ¶, single lowercase letter — never pure digits/lists)
    if not in_front and not re.search(r"\d", norm) and AFFIL_SUP_RE.match(norm):
        return "SUP_FOOTMARK"

    return "SUP_EXP" if re.fullmatch(r"[+\-]?\d{1,3}", norm) else "SUP_AMBIGUOUS"


def _classify_document(
    raw_paras: list[dict],
    source_sha256: str,
    coverage: list[str],
    has_revisions: bool,
    numbering: dict,
) -> Document:
    # Step 1: Locate first explicit narrative/abstract heading to bound unstyled front-matter scan
    first_sec_idx: int | None = None
    has_explicit_abstract = False
    for idx, rec in enumerate(raw_paras):
        txt = rec["text"].replace("\ufffc", "").strip()
        if not txt or rec["in_table"] or rec.get("forced_role") == "CODE":
            continue
        norm_h = _normalize_heading_lookup(txt)
        if norm_h in ("abstract", "summary", "introduction", "background"):
            first_sec_idx = idx
            if norm_h in ("abstract", "summary"):
                has_explicit_abstract = True
            break
        if INLINE_ABSTRACT_RE.match(txt):
            first_sec_idx = idx
            has_explicit_abstract = True
            break

    # Step 2: Detect anchored unstyled front-matter cluster before first_sec_idx (up to 20 nonblank paras)
    front_roles: dict[int, str] = {}
    scan_limit = first_sec_idx if first_sec_idx is not None else min(len(raw_paras), 20)
    nonblank_front = [
        i for i in range(scan_limit)
        if raw_paras[i]["text"].replace("\ufffc", "").strip() and not raw_paras[i]["in_table"] and raw_paras[i].get("forced_role") is None
    ][:20]

    # Pre-scan for affiliation/correspondence anchors
    affil_indices: set[int] = set()
    corresp_indices: set[int] = set()
    for i in nonblank_front:
        if _looks_like_correspondence(raw_paras[i]):
            corresp_indices.add(i)
        elif _looks_like_affiliation(raw_paras[i], after_author_or_affil=bool(affil_indices)):
            affil_indices.add(i)

    author_indices: set[int] = set()
    for pos_k, i in enumerate(nonblank_front):
        if i in affil_indices or i in corresp_indices:
            continue
        has_later_anchor = any(j > i for j in (affil_indices | corresp_indices))
        if _looks_like_authors_line(raw_paras[i], has_following_affil=has_later_anchor):
            author_indices.add(i)
            # Re-check immediately following unnumbered affiliation lines
            for nxt_i in nonblank_front[pos_k + 1 :]:
                if nxt_i not in corresp_indices and _looks_like_affiliation(raw_paras[nxt_i], after_author_or_affil=True):
                    affil_indices.add(nxt_i)
                elif nxt_i not in corresp_indices:
                    break

    has_front_cluster = bool(author_indices or affil_indices or corresp_indices)
    for i in author_indices:
        front_roles[i] = "AUTHORS"
    for i in affil_indices:
        front_roles[i] = "AFFILIATION"
    for i in corresp_indices:
        front_roles[i] = "CORRESPONDENCE"

    # Confirm Title candidate (first nonblank paragraph) ONLY with explicit style, H1-before-section, or anchored cluster
    if nonblank_front:
        first_i = nonblank_front[0]
        rec0 = raw_paras[first_i]
        t0 = rec0["text"].replace("\ufffc", "").strip()
        w0 = len(re.findall(r"[A-Za-z]+(?:['\u2019\-][A-Za-z]+)*", t0))
        style0 = (rec0["style_name"] or rec0["style_id"] or "").strip().lower()
        is_explicit_title_style = style0 in ("title", "subtitle")
        is_md_h1_before_sec = (
            rec0["part"] == "markdown"
            and rec0["outline_level"] == 0
            and first_sec_idx is not None
            and first_i < first_sec_idx
        )
        next_is_author = len(nonblank_front) >= 2 and nonblank_front[1] in author_indices
        if first_i not in front_roles:
            if is_explicit_title_style or is_md_h1_before_sec or (
                has_front_cluster
                and next_is_author
                and 3 <= w0 <= 40
                and not t0.endswith((".", "?", "!"))
            ):
                front_roles[first_i] = "TITLE"

    # Unlabelled-abstract rescue (Nat Comms submissions without "Abstract" heading)
    rescued_abstract_idx: int | None = None
    if not has_explicit_abstract and first_sec_idx is not None and has_front_cluster:
        for i in reversed(nonblank_front):
            if i in front_roles:
                continue
            txt = raw_paras[i]["text"].replace("\ufffc", "").strip()
            wc = len(re.findall(r"[A-Za-z]+(?:['\u2019\-][A-Za-z]+)*", txt))
            n_sents = len(re.findall(r"[.!?](?:\s|$)", txt))
            if 70 <= wc <= 260 and n_sents >= 3 and FINITE_VERB_HINT_RE.search(txt):
                rescued_abstract_idx = i
                break

    # Step 3: Assign role, section, section_id in document order
    cur_section = "FRONT_MATTER" if (has_front_cluster or first_sec_idx is not None) else "BODY"
    cur_default_role = "PROSE"
    sec_ordinal = 0
    cur_top_slug = "body"
    cur_section_id = "s000/front" if cur_section == "FRONT_MATTER" else "s000/body"

    paragraphs: list[Paragraph] = []
    for idx, rec in enumerate(raw_paras):
        text = rec["text"]
        visible_no_obj = text.replace("\ufffc", "").strip()
        forced = rec.get("forced_role")
        style_low = (rec["style_name"] or rec["style_id"] or "").strip().lower()

        role: str
        section = cur_section
        section_id = cur_section_id

        # Precedence 1: Blank, Code, Equation, Table cell
        if forced == "CODE":
            role = "CODE"
        elif forced == "EQUATION" or (rec["has_math"] and (not visible_no_obj or EQ_NUM_END_RE.fullmatch(visible_no_obj))):
            role = "EQUATION"
        elif not visible_no_obj:
            role = "BLANK"
        elif rec["in_table"] or forced == "TABLE_CELL":
            role = "TABLE_CELL"
        elif forced == "FRONT_LABEL":
            role = "FRONT_LABEL"
            section = "FRONT_MATTER"
        elif idx == rescued_abstract_idx:
            cur_section = "ABSTRACT"
            cur_default_role = "PROSE"
            sec_ordinal += 1
            cur_top_slug = "abstract"
            cur_section_id = f"s{sec_ordinal:03d}/abstract"
            role = "PROSE"
            section = cur_section
            section_id = cur_section_id
        elif idx in front_roles:
            role = front_roles[idx]
            section = "FRONT_MATTER"
            section_id = "s000/front"
        else:
            norm_h = _normalize_heading_lookup(visible_no_obj)
            # Precedence 2: Exact recognized section heading
            if norm_h in SECTION_ALIASES and len(visible_no_obj.split()) <= 8:
                new_sec, new_body_role = SECTION_ALIASES[norm_h]
                cur_section = new_sec
                cur_default_role = new_body_role
                sec_ordinal += 1
                cur_top_slug = _slug(new_sec)
                cur_section_id = f"s{sec_ordinal:03d}/{cur_top_slug}"
                role = "FRONT_LABEL" if new_body_role == "FRONT_LABEL" else "HEADING"
                section = cur_section
                section_id = cur_section_id
            elif INLINE_KEYWORDS_RE.match(visible_no_obj):
                role = "FRONT_LABEL"
                section = "FRONT_MATTER"
            elif INLINE_ABSTRACT_RE.match(visible_no_obj):
                cur_section = "ABSTRACT"
                cur_default_role = "PROSE"
                sec_ordinal += 1
                cur_top_slug = "abstract"
                cur_section_id = f"s{sec_ordinal:03d}/abstract"
                role = "PROSE"
                section = cur_section
                section_id = cur_section_id
            elif rec["first_run_bold"] and RUNIN_BACK_RE.match(visible_no_obj):
                role = "BACK_MATTER"
                low_lead = visible_no_obj[:35].lower()
                if low_lead.startswith("data"):
                    section = "DATA_AVAILABILITY"
                elif low_lead.startswith("code"):
                    section = "CODE_AVAILABILITY"
                elif low_lead.startswith("acknowledg"):
                    section = "ACKNOWLEDGEMENTS"
                elif low_lead.startswith("author"):
                    section = "AUTHOR_CONTRIBUTIONS"
                elif low_lead.startswith(("competing", "conflict", "declaration")):
                    section = "COMPETING_INTERESTS"
                else:
                    section = "BACK_MATTER"
                sec_ordinal += 1
                section_id = f"s{sec_ordinal:03d}/{_slug(section)}"
            # Precedence 3: Caption
            elif CAPTION_STYLE_RE.match(style_low) or (
                cur_section in ("FIGURE_LEGENDS", "TABLES", "FIGURES")
                and (CAPTION_LEAD_RE.match(visible_no_obj) or SUBPANEL_CAPTION_RE.match(visible_no_obj) or cur_default_role == "CAPTION")
            ):
                role = "CAPTION"
            elif CAPTION_LEAD_RE.match(visible_no_obj) and "|" in visible_no_obj[:80]:
                role = "CAPTION"
            # Precedence 4: Styled / outline / bold subheading (excluding Reference entries)
            elif (
                cur_section != "REFERENCES"
                and (
                    HEADING_STYLE_RE.match(style_low)
                    or rec["outline_level"] is not None
                    or (
                        rec["all_bold"]
                        and 2 <= len(visible_no_obj.split()) <= 22
                        and not visible_no_obj.endswith((".", "?", "!"))
                        and cur_section not in ("FIGURE_LEGENDS", "TABLES", "FIGURES")
                    )
                )
            ):
                if cur_section == "FRONT_MATTER" and style_low in ("title", "subtitle"):
                    role = "TITLE"
                    section = "FRONT_MATTER"
                else:
                    sec_ordinal += 1
                    sub_slug = _slug(visible_no_obj)
                    if cur_section == "FRONT_MATTER":
                        cur_section = "BODY"
                        cur_default_role = "PROSE"
                        cur_top_slug = "body"
                    cur_section_id = f"s{sec_ordinal:03d}/{cur_top_slug}/{sub_slug}"
                    role = "HEADING"
                    section = cur_section
                    section_id = cur_section_id
            # Plain-text display equation
            elif PLAIN_EQ_RE.match(visible_no_obj) and len(visible_no_obj.split()) <= 15:
                role = "EQUATION"
            # Precedence 6: Default body role within current section
            else:
                if cur_section == "FRONT_MATTER":
                    # Unmatched prose before first explicit heading if no front cluster -> BODY
                    cur_section = "BODY"
                    cur_default_role = "PROSE"
                    cur_section_id = "s000/body"
                    section = "BODY"
                    section_id = cur_section_id
                if cur_default_role in ("REFERENCE", "BACK_MATTER", "CAPTION"):
                    role = cur_default_role
                elif rec["num_id"] is not None:
                    role = "LIST_ITEM"
                else:
                    role = "PROSE"

        # Step 4: Classify SUP_RAW inlines now that paragraph role is finalized
        final_inlines: list[Inline] = []
        raw_inls: list[Inline] = rec["inlines"]
        for inl in raw_inls:
            if inl.kind == "SUP_RAW":
                cls = _classify_superscript_inline(inl, text, role, raw_inls)
                final_inlines.append(
                    Inline(
                        span=inl.span,
                        kind=cls,
                        value=inl.value,
                        field_id=inl.field_id,
                        node_path=inl.node_path,
                    )
                )
            else:
                final_inlines.append(inl)

        paragraphs.append(
            Paragraph(
                index=rec["index"],
                part=rec["part"],
                node_path=rec["node_path"],
                line=rec["line"],
                text=text,
                style_id=rec["style_id"],
                outline_level=rec["outline_level"],
                role=role,
                section=section,
                section_id=section_id,
                inlines=tuple(final_inlines),
                num_id=rec["num_id"],
                num_level=rec["num_level"],
                style_name=rec["style_name"],
                all_bold=rec["all_bold"],
                first_run_bold=rec["first_run_bold"],
                in_table=rec["in_table"],
                physical_indices=rec["physical_indices"],
                italic_spans=rec["italic_spans"],
                has_math=rec["has_math"],
            )
        )

    doc_tmp = Document(
        paragraphs=tuple(paragraphs),
        source_sha256=source_sha256,
        text_sha256="",
        coverage=tuple(coverage),
        has_revisions=has_revisions,
        numbering=numbering,
    )
    txt_sha = canonical_text_sha256(doc_tmp)
    return Document(
        paragraphs=doc_tmp.paragraphs,
        source_sha256=source_sha256,
        text_sha256=txt_sha,
        coverage=doc_tmp.coverage,
        has_revisions=has_revisions,
        numbering=numbering,
    )


def load_document_structure(
    source: Path | str | bytes,
    *,
    format: str | None = None,
) -> Document:
    """Load DOCX, Markdown, or plain text into a structured Document."""
    fmt = format.lower() if format else None
    if isinstance(source, (bytes, bytearray)):
        raw_bytes = bytes(source)
        src_sha = hashlib.sha256(raw_bytes).hexdigest()
        if fmt is None:
            fmt = "docx" if raw_bytes[:4] == b"PK\x03\x04" else "text"
        if fmt == "docx":
            raw_paras, cov, has_rev, numbering = _extract_docx_raw(raw_bytes)
            return _classify_document(raw_paras, src_sha, cov, has_rev, numbering)
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise InputError(f"INPUT_ERROR: invalid UTF-8 input: {exc}") from exc
        part = "markdown" if fmt in ("md", "markdown") else "text"
        raw_paras = _extract_text_raw(text, part)
        return _classify_document(raw_paras, src_sha, [], False, {})

    p = Path(source)
    if not p.exists():
        raise InputError(f"INPUT_ERROR: file not found: {p}")
    raw_bytes = p.read_bytes()
    src_sha = hashlib.sha256(raw_bytes).hexdigest()
    if fmt is None:
        ext = p.suffix.lower()
        if ext == ".docx":
            fmt = "docx"
        elif ext in (".md", ".markdown"):
            fmt = "markdown"
        else:
            fmt = "text"
    if fmt == "docx":
        raw_paras, cov, has_rev, numbering = _extract_docx_raw(raw_bytes)
        return _classify_document(raw_paras, src_sha, cov, has_rev, numbering)
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        text = raw_bytes.decode("utf-8", errors="replace")
    part = "markdown" if fmt in ("md", "markdown") else "text"
    raw_paras = _extract_text_raw(text, part)
    return _classify_document(raw_paras, src_sha, [], False, {})
