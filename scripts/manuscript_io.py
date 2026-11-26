#!/usr/bin/env python3
"""Small, dependency-free manuscript text loader used by deterministic QA scripts.

Supported inputs: .txt, .md, .markdown, .docx.
DOCX extraction reads paragraph/table text from word/document.xml only; it does not
attempt to reproduce layout or tracked-change semantics.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, List, Tuple
import re
import zipfile
import xml.etree.ElementTree as ET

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


def _docx_lines(path: Path) -> List[str]:
    with zipfile.ZipFile(path) as zf:
        xml = zf.read("word/document.xml")
    root = ET.fromstring(xml)
    lines: List[str] = []
    # Preserve paragraph granularity. Text in tables is also represented as paragraphs.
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


def strip_markdown_heading(line: str) -> str:
    return re.sub(r"^\s{0,3}#{1,6}\s+", "", line).strip()


def canonical_heading(line: str) -> str | None:
    s = strip_markdown_heading(line)
    s = re.sub(r"^\s*\d+(?:\.\d+)*[.)]?\s*", "", s).strip().lower()
    s = re.sub(r"\s+", " ", s)
    # Exact first, then common prefixes for numbered/compound headings.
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
    import json
    rendered = json.dumps(data, ensure_ascii=False, indent=2)
    if path:
        Path(path).write_text(rendered + "\n", encoding="utf-8")
    return rendered
