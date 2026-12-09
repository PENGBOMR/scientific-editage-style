#!/usr/bin/env python3
"""Deterministic citation <-> reference-list integrity checker (V4.2.0).

V4.2.0 rewrite (100% backward compatible with V4.1 legacy author-year keys):
- Eliminates the V4.1 Silent-PASS bug! Hard invariant:
    N_refs > 0 and citations == 0 -> FAIL (CITATION_PARSE_FAILURE)
    N_refs == 0 and citations == 0 -> NOT_APPLICABLE (never bogus PASS!)
- Supports superscript_numeric (static & field-backed via _shared OOXML run projection),
  bracket_numeric ([1], [1-3]), author_year (parenthetical & narrative), and Word
  automatic reference numbering (word/numbering.xml with numId, startOverride,
  lvlOverride/lvl, pStyle inheritance, omitted w:start=0, numId=0 suppression, and
  document-order counter progression).
- Evaluates numeric citation placement via check_citation_style.py (--citation-placement
  auto|before|after, default 'auto', report & Author Query only, never auto-fixes).
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from _shared import Document, Paragraph
from check_citation_style import classify_placement, evaluate_placement
from manuscript_io import ensure_utf8_stdio, load_profile_config, load_structured, paragraph_zone, read_lines, split_sections

W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
YEAR = r"(?:19|20)\d{2}[a-z]?"
NARRATIVE_RE = re.compile(rf"\b([A-Z][A-Za-z'’\-]+)(?:\s+et\s+al\.|\s+(?:and|&)\s+[A-Z][A-Za-z'’\-]+)?\s*\(({YEAR})\)")
PAREN_BLOCK_RE = re.compile(r"\(([^()]*?(?:19|20)\d{2}[a-z]?[^()]*)\)")
PAREN_ITEM_RE = re.compile(rf"(?:^|[;,]\s*)([A-Z][A-Za-z'’\-]+)(?:\s+et\s+al\.|\s+(?:and|&)\s+[A-Z][A-Za-z'’\-]+)?\s*,?\s*({YEAR})")
REF_AUTHOR_YEAR_RE = re.compile(rf"^\s*([A-Z][A-Za-z'’\-]+)\b.{{0,220}}?\b({YEAR})\b")

MANUAL_NUM_REF_RE = re.compile(r"^[ \t\u00a0\u202f]*(?:([1-9][0-9]{0,4})[.)]|\[([1-9][0-9]{0,4})\])[ \t\u00a0\u202f]+(?=\S)")
BRACKET_CITE_RE = re.compile(r"(?<!\w)\[([1-9][0-9]{0,4}(?:[ \t]*[,;\-\u2013\u2014][ \t]*[1-9][0-9]{0,4})*)\](?!\s*\()")
SUP_UNICODE_CHARS = set("\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079\u207a\u207b")
SUP_UNICODE_TRANS = str.maketrans({
    "\u2070": "0", "\u00b9": "1", "\u00b2": "2", "\u00b3": "3", "\u2074": "4",
    "\u2075": "5", "\u2076": "6", "\u2077": "7", "\u2078": "8", "\u2079": "9",
    "\u207a": "+", "\u207b": "-", "\u2212": "-",
})
MATH_EXP_PREV_RE = re.compile(r"(?:[*′'^°]|(?:^|[\s(\[/])(?:[A-Za-z]\*?|[0-9]+))$")


MAX_CLUSTER_EXPANSION = 1000
MAX_REF_ID = 99999

def norm_author(s: str) -> str:
    return s.lower().replace("’", "'").strip()


def extract_citations(lines):
    """Legacy author-year extractor retained for backward compatibility."""
    found = []
    for lineno, line in enumerate(lines, 1):
        for m in NARRATIVE_RE.finditer(line):
            found.append({"author": norm_author(m.group(1)), "author_display": m.group(1), "year": m.group(2), "line": lineno, "context": line.strip(), "form": "narrative"})
        for block in PAREN_BLOCK_RE.finditer(line):
            content = block.group(1)
            for m in PAREN_ITEM_RE.finditer(content):
                found.append({"author": norm_author(m.group(1)), "author_display": m.group(1), "year": m.group(2), "line": lineno, "context": line.strip(), "form": "parenthetical"})
    uniq = {}
    for x in found:
        uniq[(x["author"], x["year"], x["line"], x["form"])] = x
    return list(uniq.values())


def extract_references(reference_rows):
    """Legacy author-year reference extractor retained for backward compatibility."""
    refs = []
    entries = []
    current = ""
    current_line = None
    for lineno, line in reference_rows:
        s = line.strip()
        if not s:
            continue
        if re.match(r"^#{1,6}\s", s) or s.lower() in {"references", "literature cited", "bibliography", "参考文献"}:
            continue
        starts = bool(re.match(r"^[A-Z][A-Za-z'’\-]+(?:,|\s+[A-Z]\.)", s))
        if starts and current:
            entries.append((current_line, current))
            current, current_line = s, lineno
        else:
            if current:
                current += " " + s
            else:
                current, current_line = s, lineno
    if current:
        entries.append((current_line, current))

    for lineno, entry in entries:
        m = REF_AUTHOR_YEAR_RE.search(entry)
        if m:
            refs.append({"author": norm_author(m.group(1)), "author_display": m.group(1), "year": m.group(2), "line": lineno, "entry": entry})
    return refs


def _expand_numeric_cluster(raw: str) -> tuple[list[int] | None, str | None]:
    """Parse numeric citation cluster (e.g. '1–3', '8,32,33', '1, 4-6') into ordered IDs.

    Returns (ids, error_reason). Rejects descending ranges, intra-cluster duplicates,
    IDs outside 1..99999, and expansions > 1000.
    """
    cleaned = raw.strip().lstrip("([").rstrip(")].,;").strip()
    if not cleaned:
        return None, "empty_cluster"
    ids: list[int] = []
    seen: set[int] = set()
    parts = [p.strip() for p in re.split(r"[,;]", cleaned) if p.strip()]
    if not parts:
        return None, "empty_parts"
    for part in parts:
        # Range?
        m_rng = re.fullmatch(r"(\d+)\s*[\-\u2013\u2014]\s*(\d+)", part)
        if m_rng:
            a, b = int(m_rng.group(1)), int(m_rng.group(2))
            if a < 1 or b < 1 or a > MAX_REF_ID or b > MAX_REF_ID:
                return None, f"id_out_of_bounds:{part}"
            if b <= a:
                return None, f"descending_or_degenerate_range:{part}"
            if (b - a + 1) > MAX_CLUSTER_EXPANSION or (len(ids) + (b - a + 1)) > MAX_CLUSTER_EXPANSION:
                return None, f"range_exceeds_max_expansion:{part}"
            for v in range(a, b + 1):
                if v in seen:
                    return None, f"duplicate_id_in_cluster:{v}"
                seen.add(v)
                ids.append(v)
        elif re.fullmatch(r"\d+", part):
            v = int(part)
            if v < 1 or v > MAX_REF_ID:
                return None, f"id_out_of_bounds:{part}"
            if v in seen:
                return None, f"duplicate_id_in_cluster:{v}"
            if len(ids) + 1 > MAX_CLUSTER_EXPANSION:
                return None, "cluster_exceeds_max_expansion"
            seen.add(v)
            ids.append(v)
        else:
            return None, f"malformed_token:{part}"
    return ids, None


def _resolve_docx_numbering_detailed(docx_path: Path | None) -> tuple[dict, dict, list[str]]:
    """Read word/numbering.xml + word/styles.xml for full OOXML level-0 list resolution.

    Supports:
    - abstractNum -> lvl (omitted w:start treated as 0 per OOXML spec!)
    - lvlOverride/startOverride AND lvlOverride/lvl
    - style-inherited numbering via w:pStyle -> w:numPr and w:lvl/w:pStyle
    - numId=0 suppression
    Returns (num_defs, style_num_map, warnings).
    """
    if not docx_path or docx_path.suffix.lower() != ".docx" or not docx_path.exists():
        return {}, {}, []
    warnings: list[str] = []
    num_defs: dict[int, dict] = {}
    style_num_map: dict[str, tuple[int, int]] = {}
    abstracts: dict[int, dict[int, dict]] = {}

    try:
        with ZipFile(docx_path, "r") as zf:
            names = set(zf.namelist())
            if "word/numbering.xml" in names:
                nroot = ET.fromstring(zf.read("word/numbering.xml"))
                for ch in nroot:
                    if ch.tag == W_NS + "abstractNum":
                        aid_s = ch.get(W_NS + "abstractNumId")
                        if not (aid_s and aid_s.isdigit()):
                            continue
                        aid = int(aid_s)
                        lvls: dict[int, dict] = {}
                        for sub in ch:
                            if sub.tag == W_NS + "lvl":
                                ilvl_s = sub.get(W_NS + "ilvl")
                                if not (ilvl_s and ilvl_s.isdigit()):
                                    continue
                                ilvl = int(ilvl_s)
                                start_el = sub.find(W_NS + "start")
                                fmt_el = sub.find(W_NS + "numFmt")
                                txt_el = sub.find(W_NS + "lvlText")
                                ps_el = sub.find(W_NS + "pStyle")
                                restart_el = sub.find(W_NS + "lvlRestart")
                                # Per OOXML spec: omitted w:start defaults to 0!
                                if start_el is not None and (start_el.get(W_NS + "val") or "").lstrip("-").isdigit():
                                    start_val = int(start_el.get(W_NS + "val"))
                                else:
                                    start_val = 0
                                lvls[ilvl] = {
                                    "start": start_val,
                                    "numFmt": fmt_el.get(W_NS + "val") if fmt_el is not None else "decimal",
                                    "lvlText": txt_el.get(W_NS + "val") if txt_el is not None else "%1.",
                                    "pStyle": ps_el.get(W_NS + "val") if ps_el is not None else None,
                                    "lvlRestart": restart_el.get(W_NS + "val") if restart_el is not None else None,
                                }
                        abstracts[aid] = lvls
                    elif ch.tag == W_NS + "num":
                        nid_s = ch.get(W_NS + "numId")
                        if not (nid_s and nid_s.isdigit()):
                            continue
                        nid = int(nid_s)
                        aid_el = ch.find(W_NS + "abstractNumId")
                        aid_v = aid_el.get(W_NS + "val") if aid_el is not None else None
                        aid = int(aid_v) if (aid_v and aid_v.isdigit()) else None
                        base_lvls = {k: dict(v) for k, v in abstracts.get(aid, {}).items()}
                        for sub in ch:
                            if sub.tag == W_NS + "lvlOverride":
                                ilvl_s = sub.get(W_NS + "ilvl")
                                if not (ilvl_s and ilvl_s.isdigit()):
                                    continue
                                ilvl = int(ilvl_s)
                                cur = base_lvls.setdefault(ilvl, {"start": 0, "numFmt": "decimal", "lvlText": "%1.", "pStyle": None, "lvlRestart": None})
                                so_el = sub.find(W_NS + "startOverride")
                                if so_el is not None and (so_el.get(W_NS + "val") or "").lstrip("-").isdigit():
                                    cur["start"] = int(so_el.get(W_NS + "val"))
                                ov_lvl = sub.find(W_NS + "lvl")
                                if ov_lvl is not None:
                                    s_el = ov_lvl.find(W_NS + "start")
                                    f_el = ov_lvl.find(W_NS + "numFmt")
                                    t_el = ov_lvl.find(W_NS + "lvlText")
                                    if s_el is not None and (s_el.get(W_NS + "val") or "").lstrip("-").isdigit():
                                        cur["start"] = int(s_el.get(W_NS + "val"))
                                    if f_el is not None and f_el.get(W_NS + "val"):
                                        cur["numFmt"] = f_el.get(W_NS + "val")
                                    if t_el is not None and t_el.get(W_NS + "val"):
                                        cur["lvlText"] = t_el.get(W_NS + "val")
                        num_defs[nid] = base_lvls
                        # Register w:lvl/w:pStyle reverse mapping
                        for ilvl, linfo in base_lvls.items():
                            if linfo.get("pStyle"):
                                style_num_map.setdefault(linfo["pStyle"], (nid, ilvl))

            if "word/styles.xml" in names:
                sroot = ET.fromstring(zf.read("word/styles.xml"))
                for st in sroot.findall(W_NS + "style"):
                    sid = st.get(W_NS + "styleId")
                    if not sid:
                        continue
                    npr = st.find(f"{W_NS}pPr/{W_NS}numPr")
                    if npr is not None:
                        nid_el = npr.find(W_NS + "numId")
                        ilvl_el = npr.find(W_NS + "ilvl")
                        if nid_el is not None and (nid_el.get(W_NS + "val") or "").isdigit():
                            nid = int(nid_el.get(W_NS + "val"))
                            ilvl = int(ilvl_el.get(W_NS + "val")) if (ilvl_el is not None and (ilvl_el.get(W_NS + "val") or "").isdigit()) else 0
                            style_num_map[sid] = (nid, ilvl)
    except Exception as exc:
        warnings.append(f"numbering_parse_error:{exc}")

    return num_defs, style_num_map, warnings


def _loc(p: Paragraph, s: int, e: int) -> dict:
    return {
        "part": p.part,
        "paragraph_index": p.index,
        "line": p.line,
        "section_id": p.section_id,
        "start": s,
        "end": e,
    }


def _parse_word_list_counters(doc: Document, num_defs: dict, style_num_map: dict) -> tuple[dict[int, int], list[str]]:
    """Compute effective level-0 decimal list number per paragraph index in document order."""
    counters: dict[int, int] = {}
    para_list_id: dict[int, int] = {}
    unsupported: list[str] = []
    supported_lvl_texts = {"%1", "%1.", "%1)", "(%1)", "[%1]"}

    for p in doc.paragraphs:
        if not p.text.strip():
            continue
        nid = p.num_id
        ilvl = p.num_level
        # numId == 0 explicitly suppresses list numbering
        if nid == 0:
            continue
        if nid is None and p.style_id and p.style_id in style_num_map:
            snid, silvl = style_num_map[p.style_id]
            if snid != 0:
                nid, ilvl = snid, silvl
        if nid is None or nid == 0:
            continue
        lvl = ilvl if ilvl is not None else 0
        if lvl != 0:
            unsupported.append(f"para_{p.index}:multilevel_ilvl_{lvl}")
            continue
        linfo = (num_defs.get(nid) or {}).get(0)
        if linfo is None:
            # Fallback to doc.numbering if available
            nrec = (doc.numbering.get("num") or {}).get(nid)
            if nrec:
                aid = nrec.get("abstractNumId")
                alvl = ((doc.numbering.get("abstract") or {}).get(aid) or {}).get(0) or {}
                start_v = (nrec.get("startOverrides") or {}).get(0, alvl.get("start", 1))
                linfo = {"start": start_v, "numFmt": alvl.get("numFmt", "decimal"), "lvlText": alvl.get("lvlText", "%1."), "lvlRestart": None}
            else:
                unsupported.append(f"para_{p.index}:unknown_numId_{nid}")
                continue
        if linfo.get("numFmt") != "decimal":
            continue
        if linfo.get("lvlText") not in supported_lvl_texts:
            unsupported.append(f"para_{p.index}:unsupported_lvlText_{linfo.get('lvlText')}")
            continue
        if linfo.get("lvlRestart") is not None:
            unsupported.append(f"para_{p.index}:unsupported_lvlRestart")
            continue
        if nid not in counters:
            counters[nid] = int(linfo["start"])
        else:
            counters[nid] += 1
        para_list_id[p.index] = counters[nid]
    return para_list_id, unsupported


def audit_document(
    doc: Document,
    *,
    citation_style: str = "auto",
    citation_placement: str = "auto",
    profile: dict | None = None,
    submission_gate: bool = False,
    docx_path: Path | None = None,
    raw_ref_lines: list[tuple[int, str]] | None = None,
) -> dict:
    cfg = profile or {}
    req_style = (citation_style or cfg.get("citation_style") or "auto").strip().lower()
    req_place = (citation_placement or cfg.get("citation_placement") or "auto").strip().lower()

    # Validate suffixed style vs explicit placement contradiction
    implied_place = None
    if req_style == "superscript_before_punct":
        implied_place = "before"
    elif req_style == "superscript_after_punct":
        implied_place = "after"
    if implied_place and req_place not in ("auto", "unspecified", implied_place):
        raise ValueError(f"Contradictory citation_style='{req_style}' and citation_placement='{req_place}'")
    effective_place = implied_place or req_place

    num_defs, style_num_map, num_warnings = _resolve_docx_numbering_detailed(docx_path)
    para_list_id, num_unsupported = (
        _parse_word_list_counters(doc, num_defs, style_num_map)
        if docx_path is not None
        else ({}, [])
    )

    findings: list[dict] = []
    coverage: list[str] = []
    if num_warnings:
        coverage.extend(num_warnings)

    # --- 1. Extract References ---
    ref_paras = [p for p in doc.paragraphs if p.role == "REFERENCE" and p.text.strip()]
    has_ref_heading = any(p.section == "REFERENCES" for p in doc.paragraphs)
    numbered_references: list[dict] = []
    duplicate_ref_ids: list[int] = []
    unresolved_ref_labels: list[dict] = []
    seen_ref_ids: set[int] = set()
    ref_inventory_complete = True

    author_year_ref_rows: list[tuple[int, str]] = []
    raw_ref_lines_override: list[tuple[int, str]] | None = raw_ref_lines
    # For non-DOCX (Markdown/TXT), scan raw_ref_lines directly for manual numeric labels (1. / [1])
    # since Markdown parsers may strip leading '1. ' markers into list items.
    if docx_path is None and raw_ref_lines_override:
        for lineno, rline in raw_ref_lines_override:
            s = rline.strip()
            if not s or re.match(r"^#{1,6}\s", s) or s.lower() in {"references", "literature cited", "bibliography", "参考文献"}:
                continue
            m_man = MANUAL_NUM_REF_RE.match(s)
            if m_man:
                rid = int(m_man.group(1) or m_man.group(2))
                if rid in seen_ref_ids:
                    duplicate_ref_ids.append(rid)
                seen_ref_ids.add(rid)
                numbered_references.append({"id": rid, "loc": {"part": "text", "paragraph_index": lineno, "line": lineno, "section_id": "references", "start": 0, "end": len(s)}, "source": "manual"})
    else:
        for p in ref_paras:
            txt = p.text.strip()
            for sub_idx, sub_ln in enumerate(txt.splitlines()):
                if sub_ln.strip():
                    author_year_ref_rows.append(((p.line or p.index) + sub_idx, sub_ln.strip()))
            m_man = MANUAL_NUM_REF_RE.match(txt)
            auto_id = para_list_id.get(p.index)
            has_bib_field = any(inl.kind == "FIELD_BIB" for inl in p.inlines)

            if m_man and auto_id is not None:
                man_id = int(m_man.group(1) or m_man.group(2))
                if man_id != auto_id:
                    ref_inventory_complete = False
                    unresolved_ref_labels.append({"loc": _loc(p, 0, len(txt)), "reason": f"conflicting_manual_{man_id}_vs_word_list_{auto_id}"})
                    continue
                rid = man_id
                src = "field" if has_bib_field else "manual"
            elif m_man:
                rid = int(m_man.group(1) or m_man.group(2))
                src = "field" if has_bib_field else "manual"
            elif auto_id is not None:
                rid = auto_id
                src = "field" if has_bib_field else "word_list"
            else:
                rid = None
                src = "unnumbered"

            if rid is not None:
                if rid in seen_ref_ids:
                    duplicate_ref_ids.append(rid)
                seen_ref_ids.add(rid)
                numbered_references.append({"id": rid, "loc": _loc(p, 0, len(txt)), "source": src})
            else:
                unresolved_ref_labels.append({"loc": _loc(p, 0, len(txt)), "reason": "no_numeric_label"})

    author_year_refs = extract_references(raw_ref_lines_override if raw_ref_lines_override else author_year_ref_rows)
    n_refs_numeric = len(numbered_references)
    n_refs_ay = len(author_year_refs)
    n_refs_total = max(n_refs_numeric, n_refs_ay, len(ref_paras))

    # --- 2. Extract In-Text Citations (body, methods, legends, tables, data/code avail) ---
    sup_events: list[dict] = []
    bracket_events: list[dict] = []
    ay_events: list[dict] = []
    malformed_events: list[dict] = []
    live_field_count = 0
    static_superscript_count = 0
    non_ref_lines_for_ay: list[tuple[int, str]] = []

    for p in doc.paragraphs:
        zone = paragraph_zone(p)
        if zone in ("references", "title_page") or p.role in ("REFERENCE", "TITLE", "AUTHORS", "AFFILIATION", "CORRESPONDENCE", "FRONT_LABEL", "BLANK"):
            continue
        txt = p.text
        if not txt.strip():
            continue
        non_ref_lines_for_ay.append((p.line or p.index, txt))

        # 2a. Structured superscript & field citations from _shared projection
        field_spans: list[tuple[int, int]] = []
        for inl in p.inlines:
            if inl.kind == "FIELD_CITE":
                live_field_count += 1
                field_spans.append((inl.span.start, inl.span.end))
                val = inl.value.strip()
                # Check if field result is numeric (superscript or bracketed)
                ids_num, err_num = _expand_numeric_cluster(val)
                if ids_num is not None:
                    pl = classify_placement(txt, inl.span.start, inl.span.end)
                    sup_events.append({
                        "loc": _loc(p, inl.span.start, inl.span.end),
                        "zone": zone,
                        "raw": inl.value,
                        "ids": ids_num,
                        "placement": pl,
                        "source": "field_superscript",
                        "context": txt[max(0, inl.span.start - 30): min(len(txt), inl.span.end + 30)].strip(),
                    })
                else:
                    # Author-year inside citation field
                    for m in PAREN_ITEM_RE.finditer(val.strip("()")):
                        ay_events.append({
                            "author": norm_author(m.group(1)),
                            "author_display": m.group(1),
                            "year": m.group(2),
                            "line": p.line or p.index,
                            "context": txt.strip(),
                            "form": "field",
                        })

        for inl in p.inlines:
            if inl.kind == "SUP_CITE":
                # Skip if already covered by a FIELD_CITE span
                if any(fs <= inl.span.start and inl.span.end <= fe for fs, fe in field_spans):
                    continue
                raw_val = inl.value
                # Guard Unicode math exponents like u*² (preceded by *, ′, or single math var)
                if any(ch in SUP_UNICODE_CHARS for ch in raw_val):
                    prev_ctx = txt[:inl.span.start]
                    if MATH_EXP_PREV_RE.search(prev_ctx):
                        continue
                    raw_val = raw_val.translate(SUP_UNICODE_TRANS)
                    if raw_val.lstrip().startswith(("-", "+")):
                        continue
                ids, err = _expand_numeric_cluster(raw_val)
                pl = classify_placement(txt, inl.span.start, inl.span.end)
                if ids is None:
                    malformed_events.append({
                        "loc": _loc(p, inl.span.start, inl.span.end),
                        "raw": inl.value,
                        "reason": err,
                    })
                    continue
                static_superscript_count += 1
                sup_events.append({
                    "loc": _loc(p, inl.span.start, inl.span.end),
                    "zone": zone,
                    "raw": inl.value,
                    "ids": ids,
                    "placement": pl,
                    "source": "superscript",
                    "context": txt[max(0, inl.span.start - 30): min(len(txt), inl.span.end + 30)].strip(),
                })

        # 2b. Bracketed numeric citations [1], [1-3] (outside citation fields & Markdown links)
        for m in BRACKET_CITE_RE.finditer(txt):
            if any(fs <= m.start() and m.end() <= fe for fs, fe in field_spans):
                continue
            ids, err = _expand_numeric_cluster(m.group(1))
            if ids is None:
                malformed_events.append({"loc": _loc(p, m.start(), m.end()), "raw": m.group(0), "reason": err})
                continue
            bracket_events.append({
                "loc": _loc(p, m.start(), m.end()),
                "zone": zone,
                "raw": m.group(0),
                "ids": ids,
                "placement": classify_placement(txt, m.start(), m.end()),
                "source": "bracket",
                "context": txt[max(0, m.start() - 30): min(len(txt), m.end() + 30)].strip(),
            })

        # 2c. Plain author-year citations
        for m in NARRATIVE_RE.finditer(txt):
            ay_events.append({"author": norm_author(m.group(1)), "author_display": m.group(1), "year": m.group(2), "line": p.line or p.index, "context": txt.strip(), "form": "narrative"})
        for block in PAREN_BLOCK_RE.finditer(txt):
            for m in PAREN_ITEM_RE.finditer(block.group(1)):
                ay_events.append({"author": norm_author(m.group(1)), "author_display": m.group(1), "year": m.group(2), "line": p.line or p.index, "context": txt.strip(), "form": "parenthetical"})

    # Deduplicate author-year hits
    ay_uniq = {}
    for x in ay_events:
        ay_uniq[(x["author"], x["year"], x["line"], x["form"])] = x
    ay_citations = list(ay_uniq.values())

    # --- 3. Style detection ---
    style_counts = {
        "superscript_numeric": len(sup_events),
        "bracket_numeric": len(bracket_events),
        "author_year": len(ay_citations) if (n_refs_ay > 0 or not numbered_references) else 0,
    }
    # Don't let incidental parenthetical years in a numeric paper masquerade as author_year when refs are numeric!
    if n_refs_numeric > 0 and (len(sup_events) > 0 or len(bracket_events) > 0):
        style_counts["author_year"] = 0

    nonzero_styles = sorted([(k, v) for k, v in style_counts.items() if v > 0], key=lambda x: x[1], reverse=True)
    if req_style in ("nature_superscript", "superscript_before_punct", "superscript_after_punct", "nature"):
        style_observed = "superscript_numeric"
    elif req_style in ("bracketed_numeric", "bracket"):
        style_observed = "bracket_numeric"
    elif req_style == "author_year":
        style_observed = "author_year"
    else:
        if not nonzero_styles:
            style_observed = "UNDETERMINED"
        elif len(nonzero_styles) >= 2 and nonzero_styles[1][1] >= max(3, int(0.2 * nonzero_styles[0][1])):
            style_observed = "MIXED_STYLE"
        else:
            style_observed = nonzero_styles[0][0]

    total_numeric_events = len(sup_events) + len(bracket_events)
    total_cites_detected = total_numeric_events if (n_refs_numeric > 0 or style_observed in ("superscript_numeric", "bracket_numeric")) else (len(ay_citations) + total_numeric_events)

    # --- 4. Hard Invariants (Eliminating Silent-PASS!) ---
    if n_refs_total == 0 and not has_ref_heading and total_cites_detected == 0:
        coverage.append("references=0;citations=0")
        return {
            "schema_version": 1,
            "status": "NOT_APPLICABLE",
            "reason": "No References section and no citations detected",
            "findings": [],
            "coverage": coverage,
            "citations": [],
            "references": [],
            "cited_not_listed": [],
            "listed_not_cited": [],
            "author_year_mismatches": [],
            "placement_audit": evaluate_placement(doc, [], target=effective_place),
            "data": {
                "style_requested": req_style,
                "style_observed": "UNDETERMINED",
                "placement_target": effective_place,
                "placements": {"before": 0, "after": 0, "mid_clause": 0, "unresolved": 0},
                "numeric_citations": [],
                "numbered_references": [],
                "cited_not_listed_ids": [],
                "listed_not_cited_ids": [],
                "out_of_range_ids": [],
                "reference_inventory_complete": True,
                "citation_scope_complete": True,
                "citation_encoding": "none",
                "cited_count": 0,
                "ref_count": 0,
            },
            "limitations": ["No references or citations detected; NOT_APPLICABLE (never silent PASS)."],
        }

    if (n_refs_total > 0 or has_ref_heading) and total_cites_detected == 0 and not malformed_events:
        coverage.append(f"ref_count={n_refs_total};cited_count=0")
        findings.append({
            "code": "CITATION_PARSE_FAILURE",
            "severity": "FAIL",
            "loc": None,
            "related": [],
            "message": f"References section has {n_refs_total} entry/entries but 0 in-text citations were detected (ZERO_CITATIONS_WITH_REFERENCES). Silent PASS is forbidden.",
            "details": {"ref_count": n_refs_total, "cited_count": 0, "reason": "ZERO_CITATIONS_WITH_REFERENCES"},
        })
        return {
            "schema_version": 1,
            "status": "FAIL",
            "reason": "ZERO_CITATIONS_WITH_REFERENCES",
            "findings": findings,
            "coverage": coverage,
            "citations": [],
            "references": author_year_refs,
            "cited_not_listed": [],
            "listed_not_cited": author_year_refs,
            "author_year_mismatches": [],
            "placement_audit": evaluate_placement(doc, [], target=effective_place),
            "data": {
                "style_requested": req_style,
                "style_observed": "UNDETERMINED",
                "placement_target": effective_place,
                "placements": {"before": 0, "after": 0, "mid_clause": 0, "unresolved": 0},
                "numeric_citations": [],
                "numbered_references": numbered_references,
                "cited_not_listed_ids": [],
                "listed_not_cited_ids": sorted(seen_ref_ids),
                "out_of_range_ids": [],
                "reference_inventory_complete": ref_inventory_complete and n_refs_numeric == len(ref_paras),
                "citation_scope_complete": False,
                "citation_encoding": "none",
                "cited_count": 0,
                "ref_count": n_refs_total,
            },
            "limitations": ["Zero citations parsed against non-empty References; check citation style or flattening."],
        }

    if not has_ref_heading and n_refs_total == 0 and total_cites_detected > 0:
        sev = "FAIL" if submission_gate else "REVIEW"
        findings.append({
            "code": "MISSING_REFERENCES_SECTION",
            "severity": sev,
            "loc": None,
            "related": [],
            "message": f"Detected {total_cites_detected} in-text citation(s) but no References section.",
            "details": {"cited_count": total_cites_detected, "ref_count": 0},
        })
        return {
            "schema_version": 1,
            "status": "FAIL" if submission_gate else "BLOCKED",
            "reason": "No References section detected",
            "findings": findings,
            "coverage": [f"cited_count={total_cites_detected};ref_count=0"],
            "citations": ay_citations,
            "references": [],
            "cited_not_listed": ay_citations,
            "listed_not_cited": [],
            "author_year_mismatches": [],
            "placement_audit": evaluate_placement(doc, sup_events, target=effective_place, live_field_count=live_field_count, static_superscript_count=static_superscript_count),
            "data": {
                "style_requested": req_style,
                "style_observed": style_observed,
                "placement_target": effective_place,
                "placements": {"before": 0, "after": 0, "mid_clause": 0, "unresolved": 0},
                "numeric_citations": sup_events + bracket_events,
                "numbered_references": [],
                "cited_not_listed_ids": sorted({i for e in (sup_events + bracket_events) for i in e["ids"]}),
                "listed_not_cited_ids": [],
                "out_of_range_ids": [],
                "reference_inventory_complete": False,
                "citation_scope_complete": True,
                "citation_encoding": "static_superscript" if static_superscript_count else ("live_field" if live_field_count else "plain"),
                "cited_count": total_cites_detected,
                "ref_count": 0,
            },
            "limitations": ["No References section detected."],
        }

    # --- 5. Malformed clusters & duplicate reference labels ---
    for me in malformed_events:
        findings.append({
            "code": "MALFORMED_CITATION",
            "severity": "FAIL",
            "loc": me["loc"],
            "related": [],
            "message": f"Malformed numeric citation '{me['raw']}' ({me['reason']}).",
            "details": me,
        })
    if duplicate_ref_ids:
        findings.append({
            "code": "DUPLICATE_REFERENCE_ID",
            "severity": "FAIL",
            "loc": None,
            "related": [],
            "message": f"Duplicate reference number(s) in References: {sorted(set(duplicate_ref_ids))}.",
            "details": {"duplicate_ids": sorted(set(duplicate_ref_ids))},
        })
    if num_unsupported:
        ref_inventory_complete = False
        findings.append({
            "code": "NUMBERING_UNSUPPORTED_FEATURE",
            "severity": "REVIEW",
            "loc": None,
            "related": [],
            "message": f"Unsupported Word numbering feature(s) encountered: {num_unsupported[:5]}",
            "details": {"items": num_unsupported[:10]},
        })

    # --- 6. Branch: Numeric vs Author-Year reconciliation ---
    is_numeric_mode = (
        style_observed in ("superscript_numeric", "bracket_numeric")
        or (n_refs_numeric > 0 and total_numeric_events > 0)
    )

    cited_not_listed_ay: list[dict] = []
    listed_not_cited_ay: list[dict] = []
    ay_mismatches: list[dict] = []
    cited_not_listed_ids: list[int] = []
    listed_not_cited_ids: list[int] = []
    out_of_range_ids: list[int] = []
    order_violations: list[dict] = []
    numeric_events = sup_events if style_observed == "superscript_numeric" else (bracket_events if style_observed == "bracket_numeric" else (sup_events + bracket_events))

    placement_audit = evaluate_placement(
        doc,
        sup_events,
        target=effective_place,
        live_field_count=live_field_count,
        static_superscript_count=static_superscript_count,
    )

    if is_numeric_mode:
        # If reference entries lacked explicit numeric labels (e.g. unnumbered plain lines),
        # fall back to 1..len(ref_paras) ONLY if numbered_references is empty, marking inventory incomplete.
        if numbered_references:
            listed_ids = {r["id"] for r in numbered_references}
            max_listed = max(listed_ids)
        else:
            listed_ids = set(range(1, len(ref_paras) + 1))
            max_listed = len(ref_paras)
            ref_inventory_complete = False
            findings.append({
                "code": "REFERENCE_LABEL_UNRESOLVED",
                "severity": "REVIEW",
                "loc": None,
                "related": [],
                "message": f"References entries ({len(ref_paras)}) had no explicit numeric/numPr labels; inferred 1..{len(ref_paras)} provisionally.",
                "details": {"inferred_count": len(ref_paras)},
            })

        # Filter unbacked superscript math/year outliers only if clearly non-citation; keep all confirmed clusters
        cited_ids_set = {i for ev in numeric_events for i in ev["ids"]}
        cited_not_listed_ids = sorted(cited_ids_set - listed_ids)
        listed_not_cited_ids = sorted(listed_ids - cited_ids_set)
        out_of_range_ids = sorted(i for i in cited_ids_set if i < 1 or i > max_listed)

        if cited_not_listed_ids:
            findings.append({
                "code": "CITATION_NOT_LISTED",
                "severity": "FAIL",
                "loc": None,
                "related": [],
                "message": f"Cited reference ID(s) missing from References: {cited_not_listed_ids[:20]}.",
                "details": {"ids": cited_not_listed_ids},
            })
        if out_of_range_ids:
            findings.append({
                "code": "CITATION_OUT_OF_RANGE",
                "severity": "FAIL",
                "loc": None,
                "related": [],
                "message": f"Cited reference ID(s) out of range (1..{max_listed}): {out_of_range_ids[:20]}.",
                "details": {"ids": out_of_range_ids, "max_ref": max_listed},
            })
        if listed_not_cited_ids:
            uncited_sev = "FAIL" if (submission_gate or cfg.get("closed_bibliography_scope")) else "REVIEW"
            findings.append({
                "code": "REFERENCE_UNCITED",
                "severity": uncited_sev,
                "loc": None,
                "related": [],
                "message": f"{len(listed_not_cited_ids)} reference(s) listed but never cited in body: {listed_not_cited_ids[:20]}.",
                "details": {"ids": listed_not_cited_ids},
            })

        # First-appearance order check across configurable order_zones (default Nat Comms: main, tables, legends, methods)
        order_zones = list(cfg.get("order_zones") or ["abstract", "main", "tables", "legends", "methods"])
        zone_rank = {z: idx for idx, z in enumerate(order_zones)}
        ordered_evs = sorted(
            [e for e in numeric_events if e["zone"] in zone_rank],
            key=lambda e: (zone_rank[e["zone"]], e["loc"]["paragraph_index"], e["loc"]["start"]),
        )
        max_seen = 0
        seen_order: set[int] = set()
        for ev in ordered_evs:
            for cid in ev["ids"]:
                if cid in seen_order:
                    continue
                seen_order.add(cid)
                if cid != max_seen + 1:
                    order_violations.append({"id": cid, "expected": max_seen + 1, "loc": ev["loc"], "zone": ev["zone"]})
                if cid > max_seen:
                    max_seen = cid
        if order_violations:
            findings.append({
                "code": "CITATION_FIRST_MENTION_ORDER",
                "severity": "REVIEW",
                "loc": order_violations[0]["loc"],
                "related": [v["loc"] for v in order_violations[1:10]],
                "message": f"{len(order_violations)} numeric citation first-appearance order jump(s) (first: ref {order_violations[0]['id']}, expected {order_violations[0]['expected']}).",
                "details": {"count": len(order_violations), "examples": order_violations[:10]},
            })

        # Merge placement audit findings
        findings.extend(placement_audit["findings"])
        coverage.append(
            f"style={style_observed};cited_clusters={len(numeric_events)};unique_cited={len(cited_ids_set)};"
            f"ref_count={len(listed_ids)};missing_refs={len(listed_not_cited_ids)};out_of_range={len(out_of_range_ids)};"
            f"encoding={placement_audit['data']['citation_encoding']}"
        )
    else:
        # Author-year reconciliation (preserves exact legacy T16 semantics!)
        ckeys = {(x["author"], x["year"]) for x in ay_citations}
        rkeys = {(x["author"], x["year"]) for x in author_year_refs}
        cited_not_listed_ay = [x for x in ay_citations if (x["author"], x["year"]) not in rkeys]
        listed_not_cited_ay = [x for x in author_year_refs if (x["author"], x["year"]) not in ckeys]
        years_by_c: dict[str, set[str]] = {}
        years_by_r: dict[str, set[str]] = {}
        for a, y in ckeys:
            years_by_c.setdefault(a, set()).add(y)
        for a, y in rkeys:
            years_by_r.setdefault(a, set()).add(y)
        for a in sorted(set(years_by_c) & set(years_by_r)):
            if years_by_c[a].isdisjoint(years_by_r[a]):
                ay_mismatches.append({"author": a, "cited_years": sorted(years_by_c[a]), "reference_years": sorted(years_by_r[a])})
        if cited_not_listed_ay or listed_not_cited_ay or ay_mismatches:
            findings.append({
                "code": "AUTHOR_YEAR_MISMATCH",
                "severity": "FAIL",
                "loc": None,
                "related": [],
                "message": (
                    f"Author-year mismatch: cited_not_listed={len(cited_not_listed_ay)}, "
                    f"listed_not_cited={len(listed_not_cited_ay)}, year_mismatches={len(ay_mismatches)}."
                ),
                "details": {
                    "cited_not_listed": len(cited_not_listed_ay),
                    "listed_not_cited": len(listed_not_cited_ay),
                    "year_mismatches": len(ay_mismatches),
                },
            })
        coverage.append(f"style=author_year;cited_count={len(ay_citations)};ref_count={len(author_year_refs)}")

    if any(f["severity"] == "FAIL" for f in findings):
        status = "FAIL"
    elif any(f["severity"] == "REVIEW" for f in findings):
        status = "REVIEW"
    else:
        status = "PASS"

    return {
        "schema_version": 1,
        "status": status,
        "findings": findings,
        "coverage": coverage,
        # Legacy V4.1 keys preserved for backward compatibility
        "citations": ay_citations,
        "references": author_year_refs,
        "cited_not_listed": cited_not_listed_ay,
        "listed_not_cited": listed_not_cited_ay,
        "author_year_mismatches": ay_mismatches,
        # V4.2 additive structured payload
        "placement_audit": placement_audit,
        "author_queries": placement_audit["author_queries"],
        "data": {
            "style_requested": req_style,
            "style_observed": style_observed,
            "placement_target": effective_place,
            "placements": placement_audit["data"]["placements"],
            "numeric_citations": numeric_events,
            "numbered_references": numbered_references,
            "cited_not_listed_ids": cited_not_listed_ids,
            "listed_not_cited_ids": listed_not_cited_ids,
            "out_of_range_ids": out_of_range_ids,
            "first_mention_order_violations": order_violations,
            "reference_inventory_complete": ref_inventory_complete,
            "citation_scope_complete": True,
            "citation_encoding": placement_audit["data"]["citation_encoding"] if is_numeric_mode else ("live_field" if live_field_count else "author_year"),
            "cited_count": len(numeric_events) if is_numeric_mode else len(ay_citations),
            "unique_cited_count": len({i for e in numeric_events for i in e["ids"]}) if is_numeric_mode else len({(x["author"], x["year"]) for x in ay_citations}),
            "ref_count": len(numbered_references) if is_numeric_mode else len(author_year_refs),
        },
        "limitations": [
            "Deterministic OOXML/text citation check; externally supplied figures/boxes and complex corporate authors require manual verification.",
        ],
    }


def audit(
    path: str | Path,
    *,
    citation_style: str = "auto",
    citation_placement: str = "auto",
    profile: dict | Path | None = None,
    submission_gate: bool = False,
) -> dict:
    p = Path(path)
    doc = load_structured(p)
    cfg = load_profile_config(profile) if isinstance(profile, (str, Path)) else (profile or {})
    # Pass raw_ref_lines for Markdown/TXT so single-newline author-year refs stay separated
    raw_refs = split_sections(read_lines(p)).get("REFERENCES", []) if p.suffix.lower() != ".docx" else None
    res = audit_document(
        doc,
        citation_style=citation_style,
        citation_placement=citation_placement,
        profile=cfg,
        submission_gate=submission_gate,
        docx_path=p if p.suffix.lower() == ".docx" else None,
        raw_ref_lines=raw_refs,
    )
    res["file"] = str(p)
    return res


def main():
    ensure_utf8_stdio()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file", type=Path)
    ap.add_argument("--citation-style", choices=("auto", "nature_superscript", "superscript_before_punct", "superscript_after_punct", "bracketed_numeric", "author_year"), default="auto")
    ap.add_argument("--citation-placement", choices=("auto", "before", "after"), default="auto")
    ap.add_argument("--profile", type=Path, default=None)
    ap.add_argument("--submission-gate", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    try:
        result = audit(
            args.file,
            citation_style=args.citation_style,
            citation_placement=args.citation_placement,
            profile=args.profile,
            submission_gate=args.submission_gate,
        )
    except ValueError as exc:
        print(f"CITATION_CONFIG_ERROR: {exc}")
        raise SystemExit(2)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        d = result["data"]
        print(f"Citation audit: {result['status']} — {args.file}")
        print(f"Style: {d['style_observed']} | Cited: {d['cited_count']} (unique={d['unique_cited_count']}) | Refs: {d['ref_count']} | Encoding: {d['citation_encoding']}")
        for f in result["findings"]:
            print(f"[{f['severity']}] {f['code']}: {f['message']}")
    raise SystemExit(0 if result["status"] in ("PASS", "REVIEW", "NOT_APPLICABLE") else 1)


if __name__ == "__main__":
    main()
