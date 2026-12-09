#!/usr/bin/env python3
"""Small, dependency-free manuscript text loader used by deterministic QA scripts (V4.2.0).

Supported inputs: .txt, .md, .markdown, .docx.
Legacy API (read_lines, strip_markdown_heading, canonical_heading, iter_sectioned_lines,
split_sections, sentence_chunks, write_json) is 100% preserved for V4.0/V4.1 callers.
V4.2.0 adds load_structured() wrapping scripts/_shared/manuscript_structure.py,
masked_paragraph_text() for run/zone-aware mechanical checkers, and load_profile_config().
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Iterable, List, Tuple
import re
import zipfile
import xml.etree.ElementTree as ET


def ensure_utf8_stdio() -> None:
    """Safely configure stdout/stderr to UTF-8 so Windows GBK consoles never crash on Unicode."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

from _shared import Document, Paragraph, load_document_structure

W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

SECTION_ALIASES = {
    "abstract": "ABSTRACT",
    "摘要": "ABSTRACT",
    "introduction": "INTRODUCTION",
    "前言": "INTRODUCTION",
    "引言": "INTRODUCTION",
    "materials and methods": "METHODS",
    "materials & methods": "METHODS",
    "methods": "METHODS",
    "methodology": "METHODS",
    "材料与方法": "METHODS",
    "方法": "METHODS",
    "results": "RESULTS",
    "结果": "RESULTS",
    "discussion": "DISCUSSION",
    "讨论": "DISCUSSION",
    "conclusion": "CONCLUSION",
    "conclusions": "CONCLUSION",
    "结论": "CONCLUSION",
    "references": "REFERENCES",
    "literature cited": "REFERENCES",
    "bibliography": "REFERENCES",
    "参考文献": "REFERENCES",
    "acknowledgments": "ACKNOWLEDGMENTS",
    "acknowledgements": "ACKNOWLEDGMENTS",
    "致谢": "ACKNOWLEDGMENTS",
}

_URL_RE = re.compile(r"(?i)\b(?:https?://|ftp://|www\.)[^\s<>\"“”]+")
_DOI_RE = re.compile(r"(?i)(?<![\w.])(?:doi:\s*)?10\.[0-9]{4,9}/[^\s<>\"“”]+")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")

KNOWN_AUDIT_PROFILE_KEYS = {
    "sections", "spelling", "dialect", "uk_variant", "citation_style", "citation_placement",
    "journal_profile", "abstract_max_words", "protected_names", "proper_noun_allowlist",
    "site_ids", "abbreviation_ignore", "block_overrides", "compound_preferences",
    "spelling_preferences", "closed_bibliography_scope", "unit_adjective_hyphen",
    "order_zones", "crossref_aliases", "blinded_custom_keys", "allow_no_references",
    "require_all_crossrefs_cited",
}


def _docx_lines(path: Path) -> List[str]:
    with zipfile.ZipFile(path) as zf:
        xml = zf.read("word/document.xml")
    root = ET.fromstring(xml)
    lines: List[str] = []
    for p in root.iter(W_NS + "p"):
        parts = []
        for node in p.iter():
            if node.tag == W_NS + "t" and node.text:
                parts.append(node.text)
            elif node.tag == W_NS + "tab":
                parts.append("\t")
            elif node.tag == W_NS + "br":
                parts.append("\n")
        lines.append("".join(parts).strip())
    return lines


def read_lines(path: str | Path) -> List[str]:
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".docx":
        return _docx_lines(p)
    if suffix in {".txt", ".md", ".markdown"}:
        return p.read_text(encoding="utf-8", errors="replace").splitlines()
    raise ValueError(f"Unsupported input type: {p.suffix}. Use .txt, .md, .markdown, or .docx")


def load_structured(path: str | Path | bytes, *, format: str | None = None) -> Document:
    """Load run-aware, style-inherited, superscript- and zone-classified Document."""
    return load_document_structure(path, format=format)


def paragraph_zone(p: Paragraph) -> str:
    """Normalize Paragraph role/section to canonical Stage 2 zone names."""
    role = (p.role or "").upper()
    sec = (p.section or "").upper()
    if role in ("TITLE", "AUTHORS", "AFFILIATION", "CORRESPONDENCE", "FRONT_LABEL"):
        return "title_page"
    if role == "REFERENCE" or sec == "REFERENCES":
        return "references"
    if sec == "DATA_AVAILABILITY":
        return "data_avail"
    if sec == "CODE_AVAILABILITY":
        return "code_avail"
    if sec == "ACKNOWLEDGEMENTS":
        return "acknowledgements"
    if sec == "AUTHOR_CONTRIBUTIONS":
        return "contributions"
    if sec == "COMPETING_INTERESTS":
        return "competing"
    if sec in ("FIGURE_LEGENDS", "FIGURES") or role == "CAPTION":
        return "legends"
    if sec == "TABLES" or role == "TABLE_CELL":
        return "tables"
    if sec == "SUPPLEMENTARY_INFORMATION":
        return "supplementary"
    if sec in ("BACK_MATTER", "FUNDING", "GRAPHICAL_ABSTRACT"):
        return "back_matter"
    if sec == "ABSTRACT":
        return "abstract"
    if sec == "METHODS":
        return "methods"
    if sec in ("INTRODUCTION", "RESULTS", "RESULTS_AND_DISCUSSION", "DISCUSSION", "CONCLUSIONS", "BODY"):
        return "main"
    return "unknown"


def masked_paragraph_text(p: Paragraph, *, mask_quotes: bool = False) -> str:
    """Return paragraph text with protected spans replaced by spaces of IDENTICAL length.

    Preserving exact character lengths keeps every regex match offset directly aligned
    with p.text! Replaces SUP_CITE, SUP_AFFIL, FIELD_CITE, FIELD_BIB, MATH, URLs, DOIs,
    and emails (plus optional balanced quotations) with space padding of equal length.
    """
    chars = list(p.text)
    n = len(chars)

    def _blank(s: int, e: int):
        for i in range(max(0, s), min(n, e)):
            chars[i] = " "

    for inl in p.inlines:
        if inl.kind in ("SUP_CITE", "SUP_AFFIL", "SUP_FOOTMARK", "FIELD_CITE", "FIELD_BIB", "MATH"):
            _blank(inl.span.start, inl.span.end)

    cur = "".join(chars)
    for rx in (_URL_RE, _DOI_RE, _EMAIL_RE):
        for m in rx.finditer(cur):
            _blank(m.start(), m.end())

    if mask_quotes:
        cur = "".join(chars)
        for qpat in (r'“[^”]{1,400}”', r'"[^"\n]{1,400}"', r"(?<!\w)'[^'\n]{1,400}'(?!\w)"):
            for m in re.finditer(qpat, cur):
                _blank(m.start(), m.end())

    return "".join(chars)


def load_profile_config(profile_path: Path | str | None) -> dict:
    """Parse optional machine-readable JSON blocks from a Project Profile markdown or JSON file."""
    if not profile_path:
        return {}
    p = Path(profile_path)
    if not p.exists():
        raise ValueError(f"Project Profile not found: {p}")
    txt = p.read_text(encoding="utf-8", errors="replace")
    if p.suffix.lower() == ".json":
        cfg = json.loads(txt)
        return cfg if isinstance(cfg, dict) else {}

    cfg: dict = {}
    # Extract any JSON fenced blocks under Machine-readable limits or Machine-readable audit config
    for m in re.finditer(r"##\s+Machine-readable[^\n]*\n+```json\s*(\{.*?\})\s*```", txt, re.S | re.I):
        block = json.loads(m.group(1))
        if isinstance(block, dict):
            cfg.update(block)
    # Also detect journal name hint if mentioned in markdown
    if "journal_profile" not in cfg:
        m_j = re.search(r"(?im)^\s*(?:-\s*)?(?:\*\*)?target\s+journal(?:\*\*)?\s*[:：]\s*(.+)$", txt)
        if m_j and "nature communications" in m_j.group(1).lower():
            cfg["journal_profile"] = "nature-communications"
    return cfg


def strip_markdown_heading(line: str) -> str:
    return re.sub(r"^\s{0,3}#{1,6}\s+", "", line).strip()


def canonical_heading(line: str) -> str | None:
    s = strip_markdown_heading(line)
    s = re.sub(r"^\s*\d+(?:\.\d+)*[.)]?\s*", "", s).strip().lower()
    s = re.sub(r"\s+", " ", s)
    if s in SECTION_ALIASES:
        return SECTION_ALIASES[s]
    for alias, canon in SECTION_ALIASES.items():
        if s.startswith(alias + " ") and canon != "REFERENCES":
            return canon
    return None


def iter_sectioned_lines(lines: Iterable[str]) -> Iterable[Tuple[int, str, str]]:
    section = "FRONT_MATTER"
    for lineno, line in enumerate(lines, 1):
        h = canonical_heading(line)
        if h:
            section = h
        yield lineno, section, line


def split_sections(lines: List[str]) -> dict[str, List[Tuple[int, str]]]:
    out: dict[str, List[Tuple[int, str]]] = {}
    for lineno, section, line in iter_sectioned_lines(lines):
        out.setdefault(section, []).append((lineno, line))
    return out


def sentence_chunks(text: str) -> List[str]:
    """Reasonable sentence segmentation for audit context, not linguistic parsing."""
    text = re.sub(r"\s+", " ", text.strip())
    if not text:
        return []
    return [s.strip() for s in re.split(r"(?<=[.!?。！？])\s+", text) if s.strip()]


def write_json(data, path: str | Path | None = None) -> str:
    rendered = json.dumps(data, ensure_ascii=False, indent=2)
    if path:
        Path(path).write_text(rendered + "\n", encoding="utf-8")
    return rendered
