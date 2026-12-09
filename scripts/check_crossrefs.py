#!/usr/bin/env python3
"""Deterministic Figure / Table / Supplementary cross-reference completeness checker (V4.2.0).

Supports:
- Singular/plural/ranges/subpanels: Fig. 1a, Figs. 1–3, Fig. 2a–c, Fig. 3a,b,
  Table 1, Supplementary Tables 1–3 and 5–7, Supplementary Figs. 1–6,
  Supplementary Notes 1–2, Extended Data Fig. 3, and optional profile aliases (Table S4).
- Post-References Nature Portfolio layout (legends & tables zones after References).
- Excludes References zone and foreign mentions ('Fig. 3 in ref. 12', 'Table 2 of Smith et al.').
- Optional --si-file <si.docx> (extracts Supplementary captions from SI DOCX) and
  optional --si-manifest <manifest.json> (closed JSON inventory schema).
- Detects:
  - CROSSREF_SEQUENCE_GAP (REVIEW; escalates to FAIL when --si-file or --si-manifest
    confirms the missing item exists in SI!)
  - CROSSREF_TARGET_UNCITED (FAIL when caption or complete SI item is never cited in body)
  - CROSSREF_UNDEFINED_TARGET (FAIL when legends/complete inventory exists and cited item lacks caption)
  - CROSSREF_PANEL_UNDEFINED (FAIL when declared complete panel inventory lacks cited panel)
  - CROSSREF_DUPLICATE_DEFINITION (FAIL)
  - CROSSREF_FIRST_MENTION_ORDER (REVIEW; FAIL for main items at --submission-gate)
  - CROSSREF_LABEL_MIXING (REVIEW, e.g. 'Fig. S3' vs 'Supplementary Fig. 3')
  - EXTENDED_DATA_IN_NC_PROFILE (REVIEW under nature-communications profile)
  - CROSSREF_CACHE_MISMATCH (REVIEW/FAIL when Word REF field display disagrees with caption bookmark)
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from _shared import Document, Paragraph
from manuscript_io import ensure_utf8_stdio, load_profile_config, load_structured, masked_paragraph_text, paragraph_zone

W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

LABEL_RE = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(?:(?P<domain>Supplementary|Extended[ \t]+Data)[ \t]+)?"
    r"(?P<kind>Figs?\.|Figures?|Tables?|Notes?|Data|Movies?|Videos?)"
    r"[ \t\u00a0\u202f]+(?=(?:S)?[1-9])",
    re.I,
)
ITEM_RE = re.compile(r"(?P<s>S)?(?P<num>[1-9][0-9]{0,4})(?P<panel>[a-z])?(?![A-Za-z0-9_])")
PANEL_CONT_RE = re.compile(r"[ \t]*(?P<sep>[–\-]|to|,)[ \t]*(?P<p>[a-z])(?![A-Za-z0-9_])")
ITEM_SEP_RE = re.compile(r"[ \t]*(?P<sep>,[ \t]*and|,|&|\band\b|[–\-]|to)[ \t]*(?=(?:S)?[1-9])", re.I)
FOREIGN_RE = re.compile(r"[ \t]*(?:in|of|from)[ \t]+(?:refs?\.|Refs?\.|[A-Z][a-z]+[ \t]+et[ \t]+al\.)", re.I)

CAPTION_DEF_RE = re.compile(
    r"^[ \t]*(?:(?P<domain>Supplementary|Extended[ \t]+Data)[ \t]+)?"
    r"(?P<kind>Figs?\.|Figures?|Tables?|Notes?|Data|Movies?|Videos?)"
    r"[ \t\u00a0\u202f]+(?P<s>S)?(?P<num>[1-9][0-9]{0,4})"
    r"(?=[ \t]*(?:[|.:—–\t]|$))",
    re.I,
)

MAX_EXPANSION = 1000
VALID_KINDS_BY_DOMAIN = {
    "main": {"figure", "table"},
    "extended": {"figure", "table"},
    "supplementary": {"figure", "table", "note", "data", "movie", "video"},
}


def _norm_domain(raw: str | None, has_s: bool, allow_s_alias: bool) -> str | None:
    if raw:
        low = re.sub(r"\s+", " ", raw.strip().lower())
        if low == "supplementary":
            return "supplementary"
        if low == "extended data":
            return "extended"
    if has_s:
        return "supplementary" if allow_s_alias else None
    return "main"


def _norm_kind(raw: str) -> str:
    k = raw.strip().lower().rstrip(".")
    if k in ("fig", "figs", "figure", "figures"):
        return "figure"
    if k in ("table", "tables"):
        return "table"
    if k in ("note", "notes"):
        return "note"
    if k == "data":
        return "data"
    if k in ("movie", "movies"):
        return "movie"
    if k in ("video", "videos"):
        return "video"
    return k


def _loc(p: Paragraph, s: int, e: int) -> dict:
    return {
        "part": p.part,
        "paragraph_index": p.index,
        "line": p.line,
        "section_id": p.section_id,
        "start": s,
        "end": e,
    }


def _parse_mentions_in_text(text: str, p: Paragraph, *, allow_s_alias: bool = True) -> tuple[list[dict], list[dict]]:
    """Parse cross-reference mentions from one masked paragraph.

    Returns (mentions, label_style_records).
    """
    mentions: list[dict] = []
    style_recs: list[dict] = []

    for m in LABEL_RE.finditer(text):
        raw_dom = m.group("domain")
        raw_kind = m.group("kind")
        kind = _norm_kind(raw_kind)
        pos = m.end()
        items: list[tuple[str, int, str | None]] = []
        prev_num: int | None = None
        pending_range = False
        used_s = False

        while True:
            im = ITEM_RE.match(text, pos)
            if not im:
                break
            has_s = bool(im.group("s"))
            used_s = used_s or has_s
            dom = _norm_domain(raw_dom, has_s, allow_s_alias)
            if dom is None or kind not in VALID_KINDS_BY_DOMAIN.get(dom, set()):
                break
            num = int(im.group("num"))
            panel = im.group("panel")
            pos = im.end()

            if pending_range and prev_num is not None:
                if num > prev_num and (num - prev_num) <= MAX_EXPANSION:
                    for v in range(prev_num + 1, num + 1):
                        items.append((dom, v, panel if v == num else None))
                else:
                    # Descending or huge range -> stop without expanding bogus range
                    break
                pending_range = False
            else:
                items.append((dom, num, panel))
            prev_num = num

            # Parse subpanel continuations ONLY when a panel letter was explicitly attached (e.g. Fig. 3a,b or Fig. 1a–c)
            if panel is not None:
                cur_panel = panel
                while True:
                    pm = PANEL_CONT_RE.match(text, pos)
                    if not pm:
                        break
                    # Check boundary after bare panel letter (must be delimiter, separator, or end — not "a clear...")
                    after_p = text[pm.end():]
                    if after_p and not re.match(r"^(?:[.,;:!?)\]\s]|$)", after_p):
                        break
                    # Guard against "Fig. 3a, a signal..." where 'a' is followed by space+word (article!)
                    if pm.group("p") == "a" and re.match(r"^[ \t]+[a-z]{2,}", after_p):
                        break
                    sep_p = pm.group("sep")
                    nxt_p = pm.group("p")
                    if sep_p in ("–", "-", "to") and ord(nxt_p) > ord(cur_panel):
                        for code in range(ord(cur_panel) + 1, ord(nxt_p) + 1):
                            items.append((dom, num, chr(code)))
                    else:
                        items.append((dom, num, nxt_p))
                    cur_panel = nxt_p
                    pos = pm.end()

            sm = ITEM_SEP_RE.match(text, pos)
            if not sm:
                break
            sep_s = sm.group("sep").strip().lower()
            pending_range = sep_s in ("–", "-", "to")
            pos = sm.end()

        if not items:
            continue
        # Exclude foreign mentions ("Fig. 3 in ref. 12", "Table 2 of Smith et al.")
        if FOREIGN_RE.match(text[pos: pos + 45]):
            continue

        # Record label scheme for mixing diagnostics
        if items[0][0] == "supplementary":
            scheme = "S_prefix" if (used_s and not raw_dom) else "Supplementary_word"
            style_recs.append({"family": f"supp_{kind}", "scheme": scheme, "loc": _loc(p, m.start(), pos), "raw": text[m.start():pos]})
        elif items[0][0] == "main" and kind == "figure":
            scheme = "Figure_full" if raw_kind.lower().startswith("figure") else "Fig_abbrev"
            style_recs.append({"family": "main_figure", "scheme": scheme, "loc": _loc(p, m.start(), pos), "raw": text[m.start():pos]})

        for dom, num, panel in items:
            mentions.append({
                "loc": _loc(p, m.start(), pos),
                "domain": dom,
                "kind": kind,
                "number": num,
                "panel": panel,
                "raw": text[m.start():pos],
            })

    return mentions, style_recs


def _extract_caption_definitions(doc: Document, *, default_domain: str | None = None, allow_s_alias: bool = True) -> tuple[list[dict], bool]:
    """Extract figure/table/supplementary definitions from captions/legends/tables.

    Returns (definitions, legends_zone_present).
    """
    defs: list[dict] = []
    legends_present = False
    seen_table_keys: set[tuple[str, str, int]] = set()

    for p in doc.paragraphs:
        zone = paragraph_zone(p)
        role = (p.role or "").upper()
        style = (p.style_id or p.style_name or "").lower()
        is_caption_ctx = (
            zone in ("legends", "tables")
            or role in ("CAPTION", "HEADING")
            or "caption" in style
            or default_domain == "supplementary"
        )
        if zone in ("legends", "tables") or role == "CAPTION":
            legends_present = True
        if not is_caption_ctx or not p.text.strip():
            continue
        if role == "TABLE_CELL" and default_domain != "supplementary":
            continue

        txt = p.text.strip()
        m = CAPTION_DEF_RE.match(txt)
        if not m:
            continue
        dom = _norm_domain(m.group("domain"), bool(m.group("s")), allow_s_alias)
        if dom is None:
            continue
        if default_domain == "supplementary" and dom == "main" and m.group("domain") is None:
            # Inside an SI file, bare "Figure 1" / "Table 1" is supplementary only if explicitly Supplementary/S
            continue
        kind = _norm_kind(m.group("kind"))
        if kind not in VALID_KINDS_BY_DOMAIN.get(dom, set()):
            continue
        num = int(m.group("num"))
        # Note: in Nature layout, a figure may appear once in "Figure legends" AND again as caption under the figure in "Figures"
        # Distinguish true duplicate captions inside the same section from legend + figure-section echo!
        defs.append({
            "loc": _loc(p, m.start(), m.end()),
            "section": p.section,
            "domain": dom,
            "kind": kind,
            "number": num,
            "panels": None,
            "source": "si_file" if default_domain == "supplementary" else "caption",
        })
        seen_table_keys.add((dom, kind, num))

    return defs, legends_present


def _check_docx_ref_bookmarks(docx_path: Path | None) -> list[dict]:
    """Check native Word REF fields referencing caption bookmarks for stale cached numbers."""
    if not docx_path or docx_path.suffix.lower() != ".docx" or not docx_path.exists():
        return []
    mismatches: list[dict] = []
    try:
        with ZipFile(docx_path, "r") as zf:
            if "word/document.xml" not in zf.namelist():
                return []
            root = ET.fromstring(zf.read("word/document.xml"))
    except Exception:
        return []

    # 1. Collect caption bookmarks -> target text/number
    bm_text: dict[str, str] = {}
    for p in root.iter(W_NS + "p"):
        active: dict[str, str] = {}
        buf: dict[str, list[str]] = {}
        for el in p.iter():
            if el.tag == W_NS + "bookmarkStart":
                bid = el.get(W_NS + "id")
                bname = el.get(W_NS + "name") or ""
                if bid and bname and not bname.startswith("_GoBack"):
                    active[bid] = bname
                    buf[bid] = []
            elif el.tag == W_NS + "bookmarkEnd":
                bid = el.get(W_NS + "id")
                if bid in active:
                    bname = active.pop(bid)
                    bm_text[bname] = "".join(buf.pop(bid, [])).strip()
            elif el.tag == W_NS + "t" and el.text:
                for bid in active:
                    buf[bid].append(el.text)

    # 2. Scan complex REF fields and fldSimple REF fields
    p_idx = 0
    for p in root.iter(W_NS + "p"):
        p_idx += 1
        state = "OUT"
        instr_parts: list[str] = []
        res_parts: list[str] = []
        for el in p.iter():
            if el.tag == W_NS + "fldSimple":
                instr = el.get(W_NS + "instr") or ""
                m_ref = re.match(r"^\s*REF\s+([A-Za-z0-9_]+)\b", instr, re.I)
                if m_ref:
                    bname = m_ref.group(1)
                    disp = "".join(t.text or "" for t in el.iter(W_NS + "t")).strip()
                    if bname in bm_text and disp:
                        bm_nums = re.findall(r"\d+", bm_text[bname])
                        disp_nums = re.findall(r"\d+", disp)
                        if bm_nums and disp_nums and bm_nums[0] != disp_nums[0]:
                            mismatches.append({
                                "paragraph_index": p_idx,
                                "bookmark": bname,
                                "displayed": disp,
                                "bookmark_target": bm_text[bname][:60],
                            })
            elif el.tag == W_NS + "fldChar":
                ft = el.get(W_NS + "fldCharType")
                if ft == "begin":
                    state = "INSTR"
                    instr_parts, res_parts = [], []
                elif ft == "separate" and state == "INSTR":
                    state = "RESULT"
                elif ft == "end":
                    if state == "RESULT":
                        instr = "".join(instr_parts)
                        disp = "".join(res_parts).strip()
                        m_ref = re.match(r"^\s*REF\s+([A-Za-z0-9_]+)\b", instr, re.I)
                        if m_ref and disp:
                            bname = m_ref.group(1)
                            if bname in bm_text:
                                bm_nums = re.findall(r"\d+", bm_text[bname])
                                disp_nums = re.findall(r"\d+", disp)
                                if bm_nums and disp_nums and bm_nums[0] != disp_nums[0]:
                                    mismatches.append({
                                        "paragraph_index": p_idx,
                                        "bookmark": bname,
                                        "displayed": disp,
                                        "bookmark_target": bm_text[bname][:60],
                                    })
                    state = "OUT"
            elif el.tag == W_NS + "instrText" and state == "INSTR" and el.text:
                instr_parts.append(el.text)
            elif el.tag == W_NS + "t" and state == "RESULT" and el.text:
                res_parts.append(el.text)

    return mismatches


def _load_si_manifest(si_manifest: dict | str | Path | None) -> list[dict]:
    if si_manifest is None:
        return []
    raw = json.loads(Path(si_manifest).read_text(encoding="utf-8")) if isinstance(si_manifest, (str, Path)) else si_manifest
    if not isinstance(raw, dict) or raw.get("schema_version") != 1 or not isinstance(raw.get("inventories"), list):
        raise ValueError("Invalid --si-manifest schema: expected schema_version=1 and inventories list")
    seen_dk: set[tuple[str, str]] = set()
    invs = []
    for inv in raw["inventories"]:
        dk = (inv["domain"], inv["kind"])
        if dk in seen_dk:
            raise ValueError(f"Duplicate inventory in --si-manifest: {dk}")
        seen_dk.add(dk)
        nums = [it["number"] for it in inv.get("items", [])]
        if len(nums) != len(set(nums)):
            raise ValueError(f"Duplicate item numbers in --si-manifest inventory {dk}")
        invs.append(inv)
    return invs


def audit_document(
    doc: Document,
    *,
    si_file: str | Path | None = None,
    si_manifest: dict | str | Path | None = None,
    profile: dict | None = None,
    submission_gate: bool = False,
    docx_path: Path | None = None,
) -> dict:
    cfg = profile or {}
    allow_s_alias = bool(cfg.get("crossref_aliases", True))
    journal_prof = str(cfg.get("journal_profile") or "").strip().lower()

    # 1. Parse body mentions (excluding references, captions/legends, title page, headings)
    mentions: list[dict] = []
    style_recs: list[dict] = []
    for p in doc.paragraphs:
        zone = paragraph_zone(p)
        role = (p.role or "").upper()
        if zone in ("references", "title_page", "legends", "tables") or role in ("REFERENCE", "CAPTION", "HEADING", "TITLE", "AUTHORS", "AFFILIATION", "CORRESPONDENCE", "FRONT_LABEL", "BLANK"):
            continue
        if not p.text.strip():
            continue
        masked = masked_paragraph_text(p)
        m_list, s_list = _parse_mentions_in_text(masked, p, allow_s_alias=allow_s_alias)
        mentions.extend(m_list)
        style_recs.extend(s_list)

    # 2. Extract manuscript caption definitions
    man_defs, legends_present = _extract_caption_definitions(doc, allow_s_alias=allow_s_alias)

    # 3. Optional SI file definitions & manifest inventories
    si_defs: list[dict] = []
    if si_file:
        si_doc = load_structured(si_file)
        si_defs, _ = _extract_caption_definitions(si_doc, default_domain="supplementary", allow_s_alias=allow_s_alias)

    manifest_invs = _load_si_manifest(si_manifest)

    # Build canonical definitions map by (domain, kind) -> number -> list[def_rec]
    defs_by_dk: dict[tuple[str, str], dict[int, list[dict]]] = defaultdict(lambda: defaultdict(list))
    complete_dk: dict[tuple[str, str], bool] = {}
    sparse_dk: set[tuple[str, str]] = set()
    panels_by_item: dict[tuple[str, str, int], set[str] | None] = {}

    for d in man_defs:
        dk = (d["domain"], d["kind"])
        defs_by_dk[dk][d["number"]].append(d)
        complete_dk[dk] = True

    for d in si_defs:
        dk = (d["domain"], d["kind"])
        defs_by_dk[dk][d["number"]].append(d)
        complete_dk[dk] = True

    for inv in manifest_invs:
        dk = (inv["domain"], inv["kind"])
        if inv.get("sequence") == "explicit":
            sparse_dk.add(dk)
        complete_dk[dk] = bool(inv.get("complete", False))
        for it in inv.get("items", []):
            num = int(it["number"])
            defs_by_dk[dk][num].append({
                "loc": None,
                "section": "SI_MANIFEST",
                "domain": dk[0],
                "kind": dk[1],
                "number": num,
                "panels": it.get("panels"),
                "source": "si_manifest",
            })
            if it.get("panels") is not None:
                panels_by_item[(dk[0], dk[1], num)] = set(it["panels"])

    findings: list[dict] = []
    gaps_out: list[dict] = []

    # 4. Duplicate definitions within the SAME section (allowing legend + figure-section echo in Nature layout)
    for dk, num_map in sorted(defs_by_dk.items()):
        for num, dlist in sorted(num_map.items()):
            by_sec: dict[str, list[dict]] = defaultdict(list)
            for d in dlist:
                if d["source"] == "caption":
                    by_sec[d["section"]].append(d)
            for sec, recs in by_sec.items():
                if len(recs) > 1:
                    findings.append({
                        "code": "CROSSREF_DUPLICATE_DEFINITION",
                        "severity": "FAIL",
                        "loc": recs[1]["loc"],
                        "related": [recs[0]["loc"]],
                        "message": f"Duplicate caption definition for {dk[0]} {dk[1]} {num} in section {sec}.",
                        "details": {"domain": dk[0], "kind": dk[1], "number": num, "count": len(recs)},
                    })

    # Group body mentions by (domain, kind)
    mentions_by_dk: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for m in mentions:
        mentions_by_dk[(m["domain"], m["kind"])].append(m)

    all_dks = sorted(set(mentions_by_dk.keys()) | set(defs_by_dk.keys()))

    for dk in all_dks:
        dom, kind = dk
        m_list = mentions_by_dk.get(dk, [])
        d_map = defs_by_dk.get(dk, {})
        mentioned_nums = {m["number"] for m in m_list}
        defined_nums = set(d_map.keys())
        is_complete = complete_dk.get(dk, False)

        # 5a. Extended Data under nature-communications profile
        if dom == "extended" and journal_prof == "nature-communications" and (m_list or d_map):
            findings.append({
                "code": "EXTENDED_DATA_IN_NC_PROFILE",
                "severity": "REVIEW",
                "loc": m_list[0]["loc"] if m_list else None,
                "related": [m["loc"] for m in m_list[1:10]],
                "message": "Nature Communications uses Supplementary Information rather than Extended Data items.",
                "details": {"domain": dom, "kind": kind, "mentioned": sorted(mentioned_nums)},
            })

        # 5b. Sequence gaps in 1..max(mentioned)
        if mentioned_nums and dk not in sparse_dk:
            max_n = max(mentioned_nums)
            missing = sorted(set(range(1, max_n + 1)) - mentioned_nums)
            if missing:
                # Collapse into intervals [a, b]
                intervals: list[list[int]] = []
                for x in missing:
                    if not intervals or x > intervals[-1][1] + 1:
                        intervals.append([x, x])
                    else:
                        intervals[-1][1] = x
                gaps_out.append({"domain": dom, "kind": kind, "intervals": intervals})
                confirmed_in_si = [x for x in missing if x in defined_nums]
                sev = "FAIL" if confirmed_in_si else "REVIEW"
                findings.append({
                    "code": "CROSSREF_SEQUENCE_GAP",
                    "severity": sev,
                    "loc": None,
                    "related": [],
                    "message": (
                        f"Missing {dom} {kind} citation(s) in 1..{max_n}: {missing}"
                        + (f" (CONFIRMED present in SI/captions: {confirmed_in_si} — uncited in main text!)" if confirmed_in_si else " (no SI inventory provided; verify if omitted)")
                    ),
                    "details": {
                        "domain": dom,
                        "kind": kind,
                        "missing": missing,
                        "intervals": intervals,
                        "confirmed_defined": confirmed_in_si,
                    },
                })

        # 5c. Defined items never cited in body
        uncited_defs = sorted(defined_nums - mentioned_nums)
        if uncited_defs:
            # Avoid double-reporting as FAIL only if already reported? Keep explicit CROSSREF_TARGET_UNCITED for testability!
            first_loc = d_map[uncited_defs[0]][0]["loc"]
            sev = "FAIL" if (is_complete or submission_gate or any(d["source"] in ("caption", "si_file") for n in uncited_defs for d in d_map[n])) else "REVIEW"
            findings.append({
                "code": "CROSSREF_TARGET_UNCITED",
                "severity": sev,
                "loc": first_loc,
                "related": [d_map[n][0]["loc"] for n in uncited_defs[1:10] if d_map[n][0]["loc"]],
                "message": f"Defined {dom} {kind} item(s) never cited in main body: {uncited_defs}.",
                "details": {"domain": dom, "kind": kind, "uncited_numbers": uncited_defs, "inventory_complete": is_complete},
            })

        # 5d. Cited items without definition (when legends/complete inventory exists for this domain/kind)
        if is_complete and defined_nums:
            undef = sorted(mentioned_nums - defined_nums)
            if undef:
                first_m = next(m for m in m_list if m["number"] == undef[0])
                findings.append({
                    "code": "CROSSREF_UNDEFINED_TARGET",
                    "severity": "FAIL",
                    "loc": first_m["loc"],
                    "related": [],
                    "message": f"Body cites {dom} {kind} {undef} with no matching caption/inventory definition.",
                    "details": {"domain": dom, "kind": kind, "undefined_numbers": undef, "inventory_complete": True},
                })

        # 5e. Panel validation against declared complete panel inventories
        for m in m_list:
            if m["panel"] is None:
                continue
            pkey = (dom, kind, m["number"])
            if pkey in panels_by_item and panels_by_item[pkey] is not None:
                if m["panel"] not in panels_by_item[pkey]:
                    findings.append({
                        "code": "CROSSREF_PANEL_UNDEFINED",
                        "severity": "FAIL",
                        "loc": m["loc"],
                        "related": [],
                        "message": f"Cited panel '{m['panel']}' on {dom} {kind} {m['number']} is absent from declared panel inventory {sorted(panels_by_item[pkey])}.",
                        "details": {"domain": dom, "kind": kind, "number": m["number"], "panel": m["panel"], "declared_panels": sorted(panels_by_item[pkey])},
                    })

        # 5f. First-mention order check
        seen_order: list[int] = []
        seen_set: set[int] = set()
        order_bad: list[dict] = []
        max_seen = 0
        for m in m_list:
            n = m["number"]
            if n in seen_set:
                continue
            seen_set.add(n)
            seen_order.append(n)
            if n < max_seen:
                order_bad.append({"number": n, "preceding_max": max_seen, "loc": m["loc"]})
            if n > max_seen:
                max_seen = n
        if order_bad:
            sev = "FAIL" if (submission_gate and dom == "main") else "REVIEW"
            findings.append({
                "code": "CROSSREF_FIRST_MENTION_ORDER",
                "severity": sev,
                "loc": order_bad[0]["loc"],
                "related": [x["loc"] for x in order_bad[1:10]],
                "message": f"Out-of-order first mention for {dom} {kind}: first-mention sequence {seen_order[:15]}.",
                "details": {"domain": dom, "kind": kind, "first_mention_order": seen_order, "violations": order_bad[:10]},
            })

    # 6. Label-scheme mixing (e.g. Fig. S3 vs Supplementary Fig. 3; Figure vs Fig. in running text)
    schemes_by_fam: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for sr in style_recs:
        schemes_by_fam[sr["family"]][sr["scheme"]].append(sr)
    for fam, smap in sorted(schemes_by_fam.items()):
        if len(smap) > 1:
            counts = {k: len(v) for k, v in smap.items()}
            first_rec = next(iter(smap.values()))[0]
            findings.append({
                "code": "CROSSREF_LABEL_MIXING",
                "severity": "REVIEW",
                "loc": first_rec["loc"],
                "related": [],
                "message": f"Mixed cross-reference label style in '{fam}': {counts}.",
                "details": {"family": fam, "counts": counts},
            })

    # 7. Native Word REF bookmark cache mismatch
    ref_mismatches = _check_docx_ref_bookmarks(docx_path)
    for rm in ref_mismatches:
        findings.append({
            "code": "CROSSREF_CACHE_MISMATCH",
            "severity": "FAIL" if submission_gate else "REVIEW",
            "loc": {"part": "word/document.xml", "paragraph_index": rm["paragraph_index"], "line": None, "section_id": "", "start": 0, "end": 0},
            "related": [],
            "message": f"Stale Word REF field cache for bookmark '{rm['bookmark']}': displays '{rm['displayed']}' vs target '{rm['bookmark_target']}'.",
            "details": rm,
        })

    if not legends_present and not si_defs and not manifest_invs:
        findings.append({
            "code": "CROSSREF_NO_LEGENDS_ZONE",
            "severity": "INFO",
            "loc": None,
            "related": [],
            "message": "No figure/table legends zone or SI inventory detected; definition completeness checks skipped.",
            "details": {},
        })

    flat_defs = [
        {"loc": d["loc"], "domain": d["domain"], "kind": d["kind"], "number": d["number"], "panels": d["panels"]}
        for d_map in defs_by_dk.values()
        for dlist in d_map.values()
        for d in dlist[:1]
    ]
    cov_inv = [{"domain": dk[0], "kind": dk[1], "complete": complete_dk.get(dk, False)} for dk in all_dks]

    status = "FAIL" if any(f["severity"] == "FAIL" for f in findings) else ("REVIEW" if any(f["severity"] == "REVIEW" for f in findings) else "PASS")
    return {
        "schema_version": 1,
        "status": status,
        "findings": findings,
        "coverage": [f"mentions={len(mentions)}", f"definitions={len(flat_defs)}", f"si_file={bool(si_file)}", f"si_manifest={bool(si_manifest)}"],
        "data": {
            "mentions": mentions,
            "definitions": flat_defs,
            "coverage_by_inventory": cov_inv,
            "gaps": gaps_out,
        },
    }


def audit(
    path: str | Path,
    *,
    si_file: str | Path | None = None,
    si_manifest: dict | str | Path | None = None,
    profile: dict | Path | None = None,
    submission_gate: bool = False,
) -> dict:
    p = Path(path)
    doc = load_structured(p)
    cfg = load_profile_config(profile) if isinstance(profile, (str, Path)) else (profile or {})
    res = audit_document(
        doc,
        si_file=si_file,
        si_manifest=si_manifest,
        profile=cfg,
        submission_gate=submission_gate,
        docx_path=p if p.suffix.lower() == ".docx" else None,
    )
    res["file"] = str(p)
    return res


def main():
    ensure_utf8_stdio()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file", type=Path)
    ap.add_argument("--si-file", type=Path, default=None, help="Optional Supplementary Information DOCX to cross-check")
    ap.add_argument("--si-manifest", type=Path, default=None, help="Optional closed-schema SI inventory JSON")
    ap.add_argument("--profile", type=Path, default=None)
    ap.add_argument("--submission-gate", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    res = audit(
        args.file,
        si_file=args.si_file,
        si_manifest=args.si_manifest,
        profile=args.profile,
        submission_gate=args.submission_gate,
    )
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"Cross-reference audit: {res['status']} — {args.file}")
        for f in res["findings"]:
            print(f"[{f['severity']}] {f['code']}: {f['message']}")
    raise SystemExit(1 if res["status"] == "FAIL" else 0)


if __name__ == "__main__":
    main()
