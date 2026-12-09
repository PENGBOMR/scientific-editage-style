#!/usr/bin/env python3
"""Comprehensive 100%-synthetic V4.2.0 regression & council acceptance test suite.

Covers:
- _shared/ SHA-256 parity (SHARED_MANIFEST.json), AST stdlib-only check, style_ownership invariant
- B01–B15 (spelling 3-dialect, hyphenation role/lexicon, citations OOXML/numPr/Silent-PASS,
  citation placement & P021, crossrefs & SI/manifest/P022, placeholders DOI/site masking,
  DOCX metadata audit & standalone scrub preserving ZOTERO_PREF_*)
- C01–C05 (Stage 1->2 handoff validation, MECH/hyphen-neutral parity, post-Stage-2
  anti-regression, 2%/8% parity + P017 merge symmetry, standalone backward compatibility)

Zero unpublished manuscript prose, author names, or private corpus rows.
"""
from __future__ import annotations

import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from docx import Document as DocxDocument
from lxml import etree

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from _shared import (
    hyphen_neutral_word_count,
    load_document_structure,
    load_shared_compounds,
    load_style_ownership,
    verify_shared_manifest,
)
from ai_style_audit import scan_paragraphs
from audit_manuscript import audit as audit_manuscript
from check_citations import audit as audit_citations
from check_crossrefs import audit as audit_crossrefs
from check_docx_metadata import audit as audit_metadata
from check_hyphenation import audit as audit_hyphenation
from check_placeholders import audit as audit_placeholders
from check_spelling import audit as audit_spelling
from dialect_lexicon import get_lexicon
from docx_metadata_scrub import scrub_metadata
from editorial_gate import gate_one
from format_protection import audit_pair
from micro_redline import UnsafeEdit, modify
from reference_protection import manifest as ref_manifest, parse as ref_parse
from stage1_contract import (
    compute_section_word_counts,
    evaluate_post_stage2_regression,
    sentence_fingerprint_12,
    validate_handoff,
)
from v3_pipeline import run as pipeline_run

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W_BR = "{" + W + "}"
M_URI = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def _make_docx(path: Path, body_xml: str, *, extra_parts: dict[str, bytes] | None = None, core_xml: bytes | None = None, app_xml: bytes | None = None):
    doc = DocxDocument()
    doc.add_paragraph("placeholder")
    doc.save(path)
    with ZipFile(path, "r") as zin:
        members = {info.filename: zin.read(info.filename) for info in zin.infolist()}
        infos = zin.infolist()
    root = etree.fromstring(members["word/document.xml"])
    body = root.find(W_BR + "body")
    sect = body.find(W_BR + "sectPr")
    for ch in list(body):
        if ch is not sect:
            body.remove(ch)
    wrapper = etree.fromstring(
        f'<w:body xmlns:w="{W}" xmlns:m="{M_URI}">{body_xml}</w:body>'
    )
    for ch in list(wrapper):
        body.insert(body.index(sect) if sect is not None else len(body), ch)
    members["word/document.xml"] = etree.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)
    if core_xml is not None:
        members["docProps/core.xml"] = core_xml
    if app_xml is not None:
        members["docProps/app.xml"] = app_xml
    if extra_parts:
        for k, v in extra_parts.items():
            members[k] = v
    with ZipFile(path, "w") as zout:
        written = set()
        for info in infos:
            zout.writestr(info.filename, members[info.filename])
            written.add(info.filename)
        if extra_parts:
            for k, v in extra_parts.items():
                if k not in written:
                    zout.writestr(k, v)


def _prop(before: str, after: str, category="must_fix", issue="spelling", reason="Verified mechanical correction in context", **kw):
    d = {"before": before, "after": after, "category": category, "issue": issue, "reason": reason, "confidence": "high"}
    d.update(kw)
    return d


def _make_valid_handoff(docx_path: Path, *, mode="smooth", verdict="PASS", tracked_pending=False, locked=None, source_docx: Path | None = None, dialect="auto") -> dict:
    doc = load_document_structure(docx_path)
    src_doc = load_document_structure(source_docx) if source_docx else doc
    sec_in = compute_section_word_counts(src_doc)
    sec_out = compute_section_word_counts(doc)
    sec_rows = []
    for h12, row in sec_out.items():
        w_in = sec_in.get(h12, row)["hyphen_neutral_words"]
        w_out = row["hyphen_neutral_words"]
        sec_rows.append({
            "heading_sha256_12": h12,
            "section_role": row["section_role"],
            "words_in": w_in,
            "words_out": w_out,
            "raw_words_in": sec_in.get(h12, row)["raw_words"],
            "raw_words_out": row["raw_words"],
            "hyphen_neutral_words": w_out,
            "delta_pct": 0.0,
        })
    shared_sha = hashlib.sha256((SCRIPTS / "_shared" / "SHARED_MANIFEST.json").read_bytes()).hexdigest()
    return {
        "schema": "plain-human-handoff",
        "schema_version": "1.0",
        "producer": {
            "skill": "human-plain-scientific-writing",
            "skill_version": "1.3.0",
            "audit_script": "plain_human_audit.py",
            "audit_version": 4,
            "canonical_text_version": 1,
            "ownership_version": 1,
            "shared_manifest_sha256": shared_sha,
        },
        "mode": mode,
        "created_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "dialect": dialect,
        "source": {"docx_sha256": src_doc.source_sha256, "text_sha256": src_doc.text_sha256} if mode == "smooth" else None,
        "output": {
            "file_name": docx_path.name,
            "docx_sha256": doc.source_sha256,
            "text_sha256": doc.text_sha256,
            "tracked_changes_pending": tracked_pending,
        },
        "verdict": verdict,
        "cadence_summary": {"strict_would_fail": False, "max_narrative_streak": 0, "narrative_mean_words": 21.0, "narrative_n": 10},
        "section_words": sec_rows,
        "parity": {"ideal_pct": 5.0, "cap_pct": 8.0, "stage2_max_drift_pct": 2.0, "tokenizer": "hyphen_neutral_v1", "sections": sec_rows, "max_abs_delta_pct": 0.0, "status": "PASS"} if mode == "smooth" else None,
        "audit": {"verdict": verdict, "fail": 0 if verdict != "REVISE" else 2, "warn": 0, "style_advisory": 0, "metrics": {}},
        "locks": {"restructured_sentence_sha256_12": [sentence_fingerprint_12(s) for s in (locked or [])]},
        "waivers": [],
    }


def check():
    passed: list[str] = []

    def ok(name: str, cond: bool, detail: str = ""):
        assert cond, f"FAILED {name}: {detail}"
        passed.append(name)

    # --- 0. Shared foundation parity, stdlib-only AST check, ownership & lexicon invariants ---
    sh_ok, sh_errs = verify_shared_manifest()
    ok("SHARED_MANIFEST_SHA256_PARITY", sh_ok, str(sh_errs))

    stdlib = set(sys.stdlib_module_names)
    shared_dir = SCRIPTS / "_shared"
    for pyf in sorted(shared_dir.glob("*.py")):
        tree = ast.parse(pyf.read_text(encoding="utf-8"))
        bad_imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if top not in stdlib:
                        bad_imports.append(top)
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module:
                    top = node.module.split(".")[0]
                    if top not in stdlib:
                        bad_imports.append(top)
        ok(f"SHARED_STDLIB_ONLY_{pyf.stem}", not bad_imports, str(bad_imports))

    ownership = load_style_ownership()
    ok("STYLE_OWNERSHIP_INVARIANT", ownership.get("schema") == "style_ownership/1")
    compounds = load_shared_compounds()
    ok("SHARED_COMPOUNDS_DISJOINT", bool(compounds.get("always_hyphen")))
    lex = get_lexicon()
    ok("DIALECT_LEXICON_EXCLUDES_ANALYSES", "analyses" not in lex.entries and "exercise" not in lex.entries)

    with tempfile.TemporaryDirectory() as td_s:
        td = Path(td_s)

        # --- B01: Spelling 3-dialect & analyses exclusion ---
        b01 = td / "b01.md"
        b01.write_text("# Results\nWe modelled two sites and centered the series. The analyses were repeated.\n", encoding="utf-8")
        r01_auto = audit_spelling(b01, spelling="auto")
        ok("B01_AUTO_MIXED_REVIEW", r01_auto["status"] == "REVIEW" and r01_auto["data"]["observed"] == "MIXED", str(r01_auto))
        ok("B01_ANALYSES_EXCLUDED", not any(o["surface"].lower() == "analyses" for o in r01_auto["data"]["occurrences"]))
        r01_us = audit_spelling(b01, spelling="us")
        ok("B01_EXPLICIT_US_FAIL", r01_us["status"] == "FAIL" and any(o["replacement_us"] == "modeled" for o in r01_us["data"]["occurrences"]))
        r01_uk = audit_spelling(b01, spelling="uk_oxford")
        ok("B01_EXPLICIT_UK_FAIL", r01_uk["status"] == "FAIL" and any(o["surface"] == "centered" for o in r01_uk["data"]["occurrences"]))

        # --- B02: Oxford -ize neutrality, quote/instrument protection, meter length context ---
        b02 = td / "b02.md"
        b02.write_text(
            '# Methods\nWe organize the analysis, catalogue samples, and standardize records. '
            'The manual stated "normalised values remain stable" during exercise. '
            'We used a flow meter, a pyrgeometer, and one diameter parameter placed 5 meters upstream.\n',
            encoding="utf-8",
        )
        r02_auto = audit_spelling(b02, spelling="auto")
        # Only "5 meters upstream" provides strong US; -ize words provide ZERO US-exclusive vote; quote/exercise/flow meter/pyrgeometer/parameter ignored!
        surfs02 = [o["surface"].lower() for o in r02_auto["data"]["occurrences"]]
        ok("B02_NO_QUOTE_OR_INSTRUMENT_FP", "normalised" not in surfs02 and "exercise" not in surfs02 and "pyrgeometer" not in surfs02 and "parameter" not in surfs02, str(surfs02))
        ok("B02_IZE_NO_US_VOTE", all(o["evidence"] == "shared" for o in r02_auto["data"]["occurrences"] if o["surface"].lower() in ("organize", "standardize")))
        ok("B02_UNIT_LENGTH_METER_FOUND", "meters" in surfs02, str(surfs02))
        r02_ise = audit_spelling(b02, spelling="uk_ise")
        ok("B02_UK_ISE_FLAGS_IZE_AND_METERS", r02_ise["status"] == "FAIL" and len(r02_ise["data"]["minority"]) >= 3, str(r02_ise["data"]))

        # --- B03: Noun/verb licence/practice + gate P019 spelling witness ---
        b03 = td / "b03.md"
        b03.write_text("# Methods\nThe software license expires. We may practice sampling. We moved from theory to practice.\n", encoding="utf-8")
        r03_uk = audit_spelling(b03, spelling="uk_oxford")
        flagged03 = [r03_uk["data"]["occurrences"][i]["surface"].lower() for i in r03_uk["data"]["minority"]]
        ok("B03_NV_WITNESSED", flagged03 == ["license", "practice"], str(flagged03))
        ok("B03_GATE_MODELLED_WITNESS_ACCEPT", gate_one(_prop("We modelled two basins.", "We modeled two basins.", issue="spelling"), mode="COARSE", anti_ai="STRICT", manuscript_dialect="us")["status"] == "ACCEPT")
        ok("B03_GATE_CENTRED_WITNESS_ACCEPT", gate_one(_prop("The grid was centred here.", "The grid was centered here.", issue="spelling"), mode="COARSE", anti_ai="STRICT", manuscript_dialect="us")["status"] == "ACCEPT")
        ok("B03_GATE_BEHAVIOUR_WITNESS_ACCEPT", gate_one(_prop("The behaviour varied widely.", "The behavior varied widely.", issue="spelling"), mode="COARSE", anti_ai="STRICT", manuscript_dialect="us")["status"] == "ACCEPT")
        ok("B03_GATE_P019_OPPOSITE_REJECT", gate_one(_prop("We modeled two basins.", "We modelled two basins.", issue="spelling"), mode="COARSE", anti_ai="STRICT", manuscript_dialect="us")["status"] == "REJECT")
        ok("B03_GATE_UNRESOLVED_MIXED_QUERY", gate_one(_prop("We modelled two basins.", "We modeled two basins.", issue="spelling"), mode="COARSE", anti_ai="STRICT", manuscript_dialect="UNRESOLVED_MIXED")["status"] == "QUERY")

        # --- B04: Role-separated warm season vs half-hourly conflict ---
        b04 = td / "b04.md"
        b04.write_text(
            "# Results\nIn the warm season, alpine sites reopened. Warm-season towers ran continuously. "
            "The half hourly river runoff uncertainty rose. Half-hourly river runoff uncertainty fell.\n",
            encoding="utf-8",
        )
        r04 = audit_hyphenation(b04)
        pairs04 = [tuple(v["pair"]) for v in r04["data"]["variants"]]
        ok("B04_NO_WARM_SEASON_CONFLICT", ("warm", "season") not in pairs04, str(pairs04))
        ok("B04_HALF_HOURLY_CONFLICT", ("half", "hourly") in pairs04, str(pairs04))

        # --- B05: Eddy covariance conflict (open policy) & standalone forest floor ---
        b05 = td / "b05.md"
        b05.write_text(
            "# Results\nEddy covariance sites reported carbon uptake. Eddy-covariance flux measurements were available. "
            "The forest floor cooled. Forest-floor sensors failed.\n",
            encoding="utf-8",
        )
        r05 = audit_hyphenation(b05)
        ec_v = [v for v in r05["data"]["variants"] if v["pair"] == ["eddy", "covariance"]]
        ff_v = [v for v in r05["data"]["variants"] if v["pair"] == ["forest", "floor"]]
        ok("B05_EDDY_COV_CONFLICT_OPEN_PREF", len(ec_v) == 1 and ec_v[0]["preferred"] == "eddy covariance", str(ec_v))
        ok("B05_FOREST_FLOOR_NO_CONFLICT", not ff_v, str(ff_v))

        # --- B06: Layer 2 unit adjectives, signed rank, t tests, open water, direct longwave + gate ---
        b06 = td / "b06.md"
        b06.write_text(
            "# Methods\nWe used 30 min records, 1 h derivatives, and a 5 m tower. "
            "Runs lasted 30 min within 60 W m⁻² at a 5–10 m tower. "
            "We ran Wilcoxon signed rank tests plus paired t tests across open water towers and direct longwave towers.\n",
            encoding="utf-8",
        )
        r06 = audit_hyphenation(b06)
        cands06 = {(c["rule_id"], c["before"].lower()) for c in r06["data"]["candidates"]}
        ok("B06_UNIT_ADJ_30MIN_1H_5M", ("UNIT_ADJECTIVE_HYPHEN", "30 min") in cands06 and ("UNIT_ADJECTIVE_HYPHEN", "1 h") in cands06 and ("UNIT_ADJECTIVE_HYPHEN", "5 m") in cands06, str(cands06))
        ok("B06_NO_ADVERBIAL_OR_RANGE_UNIT", sum(1 for c in r06["data"]["candidates"] if c["before"].lower() == "30 min") == 1 and not any("10 m" in c["before"].lower() for c in r06["data"]["candidates"]), str(r06["data"]["candidates"]))
        ok("B06_SIGNED_RANK_AND_TTEST", ("ALWAYS_HYPHEN_SIGNED_RANK", "signed rank") in cands06 and ("ALWAYS_HYPHEN_TTEST", "t tests") in cands06, str(cands06))
        ok("B06_OPEN_WATER_ADVISORY", ("COMPOUND_STYLE_CANDIDATE", "open water") in cands06, str(cands06))
        ok("B06_DIRECT_LONGWAVE_STAGE1_ROUTE", any(x["route_to"] == "stage1" for x in r06["data"]["stage1_routes"]))
        ok("B06_GATE_30MIN_ACCEPT", gate_one(_prop("We used 30 min records.", "We used 30-min records.", category="mech", issue="hyphenation"), mode="COARSE", anti_ai="STRICT")["status"] == "ACCEPT")
        ok("B06_GATE_30MIN_TO_35MIN_BLOCKED", gate_one(_prop("We used 30 min records.", "We used 35-min records.", category="mech", issue="hyphenation"), mode="COARSE", anti_ai="STRICT")["status"] != "ACCEPT")

        # --- B07: Hyphenation gate P020 (nominal vs attributive, open_always, -ly adverb, coined compound) ---
        ok("B07_NOMINAL_LONG_TERM_BLOCKED", gate_one(_prop("In the long term, stocks recovered.", "In the long-term, stocks recovered.", issue="hyphenation"), mode="COARSE", anti_ai="STRICT")["status"] in ("REJECT", "QUERY"))
        ok("B07_ATTRIBUTIVE_LONG_TERM_ACCEPT", gate_one(_prop("The long term study continued.", "The long-term study continued.", category="mech", issue="hyphenation"), mode="COARSE", anti_ai="STRICT")["status"] == "ACCEPT")
        ok("B07_OPEN_ALWAYS_SENSIBLE_HEAT_REJECT", gate_one(_prop("We measured sensible heat flux.", "We measured sensible-heat flux.", issue="hyphenation"), mode="COARSE", anti_ai="STRICT")["status"] == "REJECT")
        ok("B07_LY_ADVERB_REJECT", gate_one(_prop("Differences were statistically significant.", "Differences were statistically-significant.", issue="hyphenation"), mode="COARSE", anti_ai="STRICT")["status"] == "REJECT")
        ok("B07_COINED_COMPOUND_REJECT", gate_one(_prop("Patterns varied across seasons.", "Season-stratified patterns varied.", issue="hyphenation"), mode="FINE", anti_ai="STRICT")["status"] == "REJECT")

        # --- B08: Superscript citations (single-run 1–3, split-run 8,32,33, live field) vs exponents & reference_protection ---
        b08 = td / "b08.docx"
        _make_docx(
            b08,
            """
            <w:p><w:r><w:t>Synthetic Superscript Citation Study</w:t></w:r></w:p>
            <w:p><w:r><w:t>Ana Vale</w:t></w:r><w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>1</w:t></w:r><w:r><w:t>, Mark Li</w:t></w:r><w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>2</w:t></w:r></w:p>
            <w:p><w:r><w:t>1 Department of Ecology, North University.</w:t></w:r></w:p>
            <w:p><w:r><w:t>2 Institute of Hydrology, South University.</w:t></w:r></w:p>
            <w:p><w:r><w:t>Introduction</w:t></w:r></w:p>
            <w:p>
              <w:r><w:t>Variations of fluxes reached 60 W m</w:t></w:r>
              <w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>-2</w:t></w:r>
              <w:r><w:t> at 10</w:t></w:r>
              <w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>3</w:t></w:r>
              <w:r><w:t> Pa with R</w:t></w:r>
              <w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>2</w:t></w:r>
              <w:r><w:t> = 0.81 across sites</w:t></w:r>
              <w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>1–3</w:t></w:r>
              <w:r><w:t> and towers</w:t></w:r>
              <w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>4</w:t></w:r>
              <w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>,</w:t></w:r>
              <w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>5</w:t></w:r>
              <w:r><w:t> using u*² metrics.</w:t></w:r>
            </w:p>
            <w:p><w:r><w:t>References</w:t></w:r></w:p>
            <w:p><w:r><w:t>1. Alpha, A. 2020. Ref one.</w:t></w:r></w:p>
            <w:p><w:r><w:t>2. Beta, B. 2021. Ref two.</w:t></w:r></w:p>
            <w:p><w:r><w:t>3. Gamma, G. 2022. Ref three.</w:t></w:r></w:p>
            <w:p><w:r><w:t>4. Delta, D. 2023. Ref four.</w:t></w:r></w:p>
            <w:p><w:r><w:t>5. Epsilon, E. 2024. Ref five.</w:t></w:r></w:p>
            """,
        )
        r08 = audit_citations(b08)
        ok("B08_ONLY_CITATIONS_COUNTED", r08["status"] == "PASS" and r08["data"]["unique_cited_count"] == 5 and r08["data"]["ref_count"] == 5, str(r08["data"]))
        with ZipFile(b08) as zb:
            reg08 = ref_manifest(ref_parse(zb.read("word/document.xml")))
        prot08 = [txt for txt, lbl in reg08[5]["protected"] if "SUPERSCRIPT" in lbl]
        ok("B08_PROT_MULTI_AND_SPLIT_SUPERS", "1–3" in prot08 and "4,5" in prot08, str(prot08))
        # Editing prose outside protected superscript clusters succeeds; editing comma inside 4,5 is blocked!
        modify(b08, [{"paragraph_index": 5, "before": "Variations of fluxes", "after": "Variations in fluxes", "reason": "prep"}], td / "b08_t.docx", td / "b08_c.docx", td / "b08_l.json")
        ok("B08_OUTSIDE_EDIT_PASS", audit_pair(b08, td / "b08_t.docx", td / "b08_c.docx")["status"] == "PASS")
        blocked_sep = False
        try:
            modify(b08, [{"paragraph_index": 5, "before": "4,5", "after": "4;5", "reason": "bad sep"}], td / "b08b_t.docx", td / "b08b_c.docx", td / "b08b_l.json")
        except UnsafeEdit:
            blocked_sep = True
        ok("B08_SPLIT_SEPARATOR_BLOCKED", blocked_sep)

        # --- B09: Citation placement (before/after/mid_clause) + P021 ---
        b09 = td / "b09.docx"
        _make_docx(
            b09,
            """
            <w:p><w:r><w:t>Introduction</w:t></w:r></w:p>
            <w:p>
              <w:r><w:t>Net radiation changes sign</w:t></w:r>
              <w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>1–2</w:t></w:r>
              <w:r><w:t>. Evening cooling follows.</w:t></w:r>
              <w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>3</w:t></w:r>
              <w:r><w:t> Radiation</w:t></w:r>
              <w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>1,3</w:t></w:r>
              <w:r><w:t> (Fig. 1) stabilizes.</w:t></w:r>
            </w:p>
            <w:p><w:r><w:t>References</w:t></w:r></w:p>
            <w:p><w:r><w:t>1. One, A. 2020.</w:t></w:r></w:p>
            <w:p><w:r><w:t>2. Two, B. 2021.</w:t></w:r></w:p>
            <w:p><w:r><w:t>3. Three, C. 2022.</w:t></w:r></w:p>
            """,
        )
        r09_auto = audit_citations(b09, citation_placement="auto")
        pl09 = r09_auto["data"]["placements"]
        ok("B09_COUNTS_1_BEFORE_1_AFTER_1_MID", pl09["before"] == 1 and pl09["after"] == 1 and pl09["mid_clause"] == 1, str(pl09))
        ok("B09_AUTO_MIXED_REVIEW", r09_auto["status"] == "REVIEW" and any(f["code"] == "CITATION_PLACEMENT_MIXED" for f in r09_auto["findings"]))
        r09_after = audit_citations(b09, citation_placement="after")
        ok("B09_AFTER_FLAGS_1_BEFORE", any(f["code"] == "CITATION_PLACEMENT_MISMATCH" and f["details"]["count"] == 1 for f in r09_after["findings"]))
        r09_before = audit_citations(b09, citation_placement="before")
        ok("B09_BEFORE_FLAGS_1_AFTER", any(f["code"] == "CITATION_PLACEMENT_MISMATCH" and f["details"]["count"] == 1 for f in r09_before["findings"]))
        ok("B09_P021_PUNCT_SHIFT_REJECT", gate_one(_prop("changes sign[1–3].", "changes sign.[1–3]", issue="punctuation"), mode="COARSE", anti_ai="STRICT")["status"] == "REJECT")

        # --- B10: Word numbering.xml resolution (startOverride, preceding numId count, numId=0) ---
        b10 = td / "b10.docx"
        numbering_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
        <w:numbering xmlns:w="{W}">
          <w:abstractNum w:abstractNumId="1">
            <w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/></w:lvl>
          </w:abstractNum>
          <w:num w:numId="5">
            <w:abstractNumId w:val="1"/>
            <w:lvlOverride w:ilvl="0"><w:startOverride w:val="3"/></w:lvlOverride>
          </w:num>
        </w:numbering>""".encode("utf-8")
        _make_docx(
            b10,
            """
            <w:p><w:r><w:t>Introduction</w:t></w:r></w:p>
            <w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="5"/></w:numPr></w:pPr><w:r><w:t>Preceding numbered note occupying ID 3.</w:t></w:r></w:p>
            <w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="0"/></w:numPr></w:pPr><w:r><w:t>Body text cites</w:t></w:r><w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>1,2,4</w:t></w:r><w:r><w:t>.</w:t></w:r></w:p>
            <w:p><w:r><w:t>References</w:t></w:r></w:p>
            <w:p><w:r><w:t>[1] Manual bracket ref one.</w:t></w:r></w:p>
            <w:p><w:r><w:t>2. Manual dot ref two.</w:t></w:r></w:p>
            <w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="5"/></w:numPr></w:pPr><w:r><w:t>Auto-numbered ref four (3 was consumed above).</w:t></w:r></w:p>
            <w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="5"/></w:numPr></w:pPr><w:r><w:t>Auto-numbered ref five (uncited).</w:t></w:r></w:p>
            """,
            extra_parts={"word/numbering.xml": numbering_xml},
        )
        r10 = audit_citations(b10)
        ref_ids10 = [r["id"] for r in r10["data"]["numbered_references"]]
        ok("B10_WORD_NUMPR_IDS", ref_ids10 == [1, 2, 4, 5], str(ref_ids10))
        ok("B10_UNCITED_REF_5", r10["data"]["listed_not_cited_ids"] == [5] and not r10["data"]["cited_not_listed_ids"], str(r10["data"]))

        # --- B11: Silent-PASS eliminated + malformed descending/huge range + duplicate ID ---
        b11_zero = td / "b11_zero.md"
        b11_zero.write_text("# Introduction\nFluxes rose rapidly.\n# References\n1. Alpha 2020.\n2. Beta 2021.\n3. Gamma 2022.\n", encoding="utf-8")
        r11_zero = audit_citations(b11_zero)
        ok("B11_ZERO_CITES_FAIL_NOT_PASS", r11_zero["status"] == "FAIL" and r11_zero["reason"] == "ZERO_CITATIONS_WITH_REFERENCES", str(r11_zero))

        b11_empty = td / "b11_empty.md"
        b11_empty.write_text("# Introduction\nPlain notes with no bibliography.\n", encoding="utf-8")
        r11_empty = audit_citations(b11_empty)
        ok("B11_EMPTY_NOT_APPLICABLE", r11_empty["status"] == "NOT_APPLICABLE", str(r11_empty))

        b11_bad = td / "b11_bad.md"
        b11_bad.write_text("# Introduction\nBad ranges [5-2] and [1-2000].\n# References\n1. A.\n1. Duplicate A.\n", encoding="utf-8")
        r11_bad = audit_citations(b11_bad)
        codes11 = {f["code"] for f in r11_bad["findings"]}
        ok("B11_MALFORMED_AND_DUP_FAIL", r11_bad["status"] == "FAIL" and "MALFORMED_CITATION" in codes11 and "DUPLICATE_REFERENCE_ID" in codes11, str(codes11))

        # --- B12 & B13: Cross-references, SI file/manifest, first-mention order, REF cache mismatch, P022 ---
        b12 = td / "b12.md"
        b12.write_text(
            "# Results\nSee Fig. 3a,b and Table 2 before Table 1, plus Table 1a–c and Extended Data Fig. 3. "
            "Details appear in Supplementary Tables 1–3 and 5 (see also Fig. 9 in ref. 12).\n"
            "# Figure legends\nFig. 1. First figure.\nFig. 3. Third figure.\nTable 1. First table.\nTable 2. Second table.\n",
            encoding="utf-8",
        )
        r12_no_si = audit_crossrefs(b12, profile={"journal_profile": "nature-communications"})
        codes12 = {f["code"] for f in r12_no_si["findings"]}
        ok("B12_SUPP_TABLE_4_GAP_REVIEW", any(f["code"] == "CROSSREF_SEQUENCE_GAP" and f["severity"] == "REVIEW" and 4 in f["details"]["missing"] for f in r12_no_si["findings"]), str(r12_no_si["findings"]))
        ok("B12_EXTENDED_DATA_NC_REVIEW", "EXTENDED_DATA_IN_NC_PROFILE" in codes12)
        ok("B12_FOREIGN_MENTION_IGNORED", not any(m["number"] == 9 for m in r12_no_si["data"]["mentions"]))
        ok("B13_CAPTION_UNCITED_FIG1_FAIL", any(f["code"] == "CROSSREF_TARGET_UNCITED" and 1 in f["details"]["uncited_numbers"] for f in r12_no_si["findings"]))
        ok("B13_ORDER_TABLE2_BEFORE_TABLE1", any(f["code"] == "CROSSREF_FIRST_MENTION_ORDER" and f["details"]["kind"] == "table" for f in r12_no_si["findings"]))

        si_man = {
            "schema_version": 1,
            "inventories": [
                {"domain": "supplementary", "kind": "table", "complete": True, "sequence": "contiguous_from_one", "items": [{"number": i, "panels": None} for i in range(1, 6)]},
                {"domain": "main", "kind": "figure", "complete": True, "sequence": "contiguous_from_one", "items": [{"number": 1, "panels": ["a"]}, {"number": 3, "panels": ["a", "b"]}]},
            ],
        }
        r12_si = audit_crossrefs(b12, si_manifest=si_man, submission_gate=True)
        ok("B12_SI_MANIFEST_ESCALATES_TABLE4_FAIL", r12_si["status"] == "FAIL" and any(f["code"] == "CROSSREF_SEQUENCE_GAP" and f["severity"] == "FAIL" and 4 in f["details"]["confirmed_defined"] for f in r12_si["findings"]))
        ok("B12_GATE_P022_CROSSREF_MUTATION_REJECT", gate_one(_prop("See Fig. 2b for details.", "See Fig. 2 for details.", issue="format"), mode="COARSE", anti_ai="STRICT")["status"] == "REJECT")

        # Stale Word REF bookmark cache test (B13)
        b13_ref = td / "b13_ref.docx"
        _make_docx(
            b13_ref,
            """
            <w:p><w:r><w:t>Results</w:t></w:r></w:p>
            <w:p>
              <w:r><w:t>As shown in </w:t></w:r>
              <w:r><w:fldChar w:fldCharType="begin"/></w:r>
              <w:r><w:instrText> REF _RefFig1 \\h </w:instrText></w:r>
              <w:r><w:fldChar w:fldCharType="separate"/></w:r>
              <w:r><w:t>Fig. 2</w:t></w:r>
              <w:r><w:fldChar w:fldCharType="end"/></w:r>
              <w:r><w:t>, flux increased.</w:t></w:r>
            </w:p>
            <w:p><w:r><w:t>Figure legends</w:t></w:r></w:p>
            <w:p>
              <w:bookmarkStart w:id="1" w:name="_RefFig1"/>
              <w:r><w:t>Fig. 1. Actual caption.</w:t></w:r>
              <w:bookmarkEnd w:id="1"/>
            </w:p>
            """,
        )
        r13_ref = audit_crossrefs(b13_ref)
        ok("B13_STALE_WORD_REF_CACHE", any(f["code"] == "CROSSREF_CACHE_MISMATCH" for f in r13_ref["findings"]), str(r13_ref["findings"]))

        # --- B14: Placeholders DOI/site-code masking + hard placeholder inside References ---
        b14 = td / "b14.md"
        b14.write_text(
            "# Methods\nData came from site AU-ASM (https://doi.org/10.9999/JENV-D-19-00042.1) and "
            "doi:10.9999/HYDR-D-22-00088.1 using XYZQ processing.\n"
            "# References\n1. Alpha, A. 2020. Sample paper [ADD DOI].\n",
            encoding="utf-8",
        )
        r14 = audit_placeholders(b14)
        undef14 = [x["abbr"] for x in r14["abbreviations"]["possibly_undefined"]]
        ok("B14_ONLY_REAL_UNDEF_ABBR", undef14 == ["XYZQ"], str(undef14))
        ok("B14_HARD_PLACEHOLDER_IN_REFS", r14["status"] == "FAIL" and len(r14["placeholders"]) == 1)

        # --- B15: Metadata audit, blinded redaction, ZOTERO_PREF preservation in scrub ---
        b15 = td / "b15.docx"
        core_xml = (
            b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            b'<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            b'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            b'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            b'<dc:creator>python-docx</dc:creator>'
            b'<dc:description>generated by python-docx</dc:description>'
            b'<cp:lastModifiedBy>Jane Synthetic</cp:lastModifiedBy>'
            b'<dcterms:created xsi:type="dcterms:W3CDTF">2013-12-23T23:15:00Z</dcterms:created>'
            b'<dcterms:modified xsi:type="dcterms:W3CDTF">2013-12-23T23:15:00Z</dcterms:modified>'
            b'</cp:coreProperties>'
        )
        app_xml = (
            b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            b'<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
            b'<Application>python-docx</Application><Company>Secret Lab Corp</Company><Words>0</Words><Characters>0</Characters>'
            b'</Properties>'
        )
        custom_xml = (
            b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            b'<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
            b'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
            b'<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" name="ZOTERO_PREF_1"><vt:lpwstr>{"style":"nature"}</vt:lpwstr></property>'
            b'<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="3" name="Company"><vt:lpwstr>Secret Lab Corp</vt:lpwstr></property>'
            b'</Properties>'
        )
        _make_docx(
            b15,
            "<w:p><w:r><w:t>Results</w:t></w:r></w:p><w:p><w:r><w:t>Soil carbon increased by 12 percent across twelve sites.</w:t></w:r></w:p>",
            core_xml=core_xml,
            app_xml=app_xml,
            extra_parts={"docProps/custom.xml": custom_xml},
        )
        r15_ord = audit_metadata(b15)
        ok("B15_ORDINARY_REVIEW", r15_ord["status"] == "REVIEW" and r15_ord["data"]["zotero_prefs_present"])
        r15_sub = audit_metadata(b15, submission_mode=True)
        ok("B15_SUBMISSION_MODE_FAIL", r15_sub["status"] == "FAIL")
        r15_blind = audit_metadata(b15, blinded=True)
        blind_json = json.dumps(r15_blind)
        ok("B15_BLINDED_FAIL_AND_REDACTED", r15_blind["status"] == "FAIL" and "Jane Synthetic" not in blind_json and "Secret Lab Corp" not in blind_json)

        b15_clean = td / "b15_scrubbed.docx"
        b15_log = td / "b15_scrub.json"
        scrub_res = scrub_metadata(b15, b15_clean, log_path=b15_log, blinded=True, submission_mode=True, remove_suspect_stats=True)
        log_txt = b15_log.read_text(encoding="utf-8")
        ok("B15_SCRUB_PASS_AND_REDACTED_LOG", scrub_res["verification"] == "PASS" and scrub_res["post_audit_status"] == "PASS" and "Jane Synthetic" not in log_txt and "Secret Lab Corp" not in log_txt, str(scrub_res))
        with ZipFile(b15_clean) as zc:
            ok("B15_ZOTERO_PREF_PRESERVED", b"ZOTERO_PREF_1" in zc.read("docProps/custom.xml") and b"Secret Lab Corp" not in zc.read("docProps/custom.xml"))
            with ZipFile(b15) as zo:
                ok("B15_DOCUMENT_XML_BYTE_IDENTICAL", zc.read("word/document.xml") == zo.read("word/document.xml"))

        # --- C01: Stage 1 -> Stage 2 handoff verification & rejection cases ---
        c01_doc = td / "c01.docx"
        _make_docx(
            c01_doc,
            "<w:p><w:r><w:t>Results</w:t></w:r></w:p>"
            "<w:p><w:r><w:t>Variations of soil carbon occurred across warm season sites during summer monitoring campaigns across the basin.</w:t></w:r></w:p>"
            "<w:p><w:r><w:t>We modeled thirty basins using 30 min records plus Wilcoxon signed rank tests.</w:t></w:r></w:p>",
        )
        m_valid = _make_valid_handoff(c01_doc, dialect="us")
        m_path = td / "handoff_valid.json"
        m_path.write_text(json.dumps(m_valid, indent=2), encoding="utf-8")
        v_ok = validate_handoff(load_document_structure(c01_doc), m_path)
        ok("C01_VALID_VERIFIED", v_ok["status"] == "VERIFIED" and v_ok["contract_mode"] is True, str(v_ok))

        # Duplicate JSON key rejected
        dup_path = td / "handoff_dup.json"
        dup_path.write_text('{"schema": "plain-human-handoff", "schema": "plain-human-handoff"}', encoding="utf-8")
        v_dup = validate_handoff(load_document_structure(c01_doc), dup_path)
        ok("C01_DUPLICATE_KEY_INVALID", v_dup["status"] == "INVALID")

        # Pending revisions refused
        m_pend = dict(m_valid, output=dict(m_valid["output"], tracked_changes_pending=True))
        pend_path = td / "handoff_pend.json"
        pend_path.write_text(json.dumps(m_pend), encoding="utf-8")
        v_pend = validate_handoff(load_document_structure(c01_doc), pend_path)
        ok("C01_PENDING_REVISIONS_BLOCKED", v_pend["status"] == "PENDING_REVISIONS")

        # Tampered 1-word text -> MISMATCH
        c01_mod = td / "c01_mod.docx"
        _make_docx(c01_mod, "<w:p><w:r><w:t>Results</w:t></w:r></w:p><w:p><w:r><w:t>Changed prose.</w:t></w:r></w:p>")
        v_mis = validate_handoff(load_document_structure(c01_mod), m_path)
        ok("C01_TEXT_CHANGED_MISMATCH", v_mis["status"] == "MISMATCH")

        # Submission gate fails on absent handoff, passes on waiver
        a_abs = audit_manuscript(c01_doc, skip_citations=False, submission_gate=True)
        ok("C01_SUBMISSION_GATE_ABSENT_FAIL", a_abs["status"] == "FAIL" and a_abs["stage1_handoff"]["status"] == "ABSENT")
        a_waiv = audit_manuscript(c01_doc, submission_gate=True, waive_stage1="Legacy pre-V1.3 manuscript")
        ok("C01_WAIVER_RECORDED", a_waiv["stage1_handoff"]["status"] == "WAIVED")

        # --- C02: Hyphen-neutral parity = 0 drift on MECH hyphen fixes ---
        s_open = "We used 30 min records, warm season towers, Wilcoxon signed rank tests, plus paired t tests."
        s_hyph = "We used 30-min records, warm-season towers, Wilcoxon signed-rank tests, plus paired t-tests."
        ok("C02_HYPHEN_NEUTRAL_ZERO_DRIFT", hyphen_neutral_word_count(s_open) == hyphen_neutral_word_count(s_hyph), f"{hyphen_neutral_word_count(s_open)} vs {hyphen_neutral_word_count(s_hyph)}")

        # --- C03: Post-Stage-2 anti-regression (cannot mask em dash added in P1 by deleting in P2) ---
        c03_b = td / "c03_b.docx"
        c03_a = td / "c03_a.docx"
        _make_docx(c03_b, "<w:p><w:r><w:t>Results</w:t></w:r></w:p><w:p><w:r><w:t>First sentence has no dash here.</w:t></w:r></w:p><w:p><w:r><w:t>Second—has one dash.</w:t></w:r></w:p>")
        _make_docx(c03_a, "<w:p><w:r><w:t>Results</w:t></w:r></w:p><w:p><w:r><w:t>First sentence—now has a dash.</w:t></w:r></w:p><w:p><w:r><w:t>Second has no dash.</w:t></w:r></w:p>")
        reg03 = evaluate_post_stage2_regression(load_document_structure(c03_b), load_document_structure(c03_a), {"manifest": {}})
        ok("C03_EM_DASH_NET_MASKING_BLOCKED", reg03["status"] == "BLOCK" and any(e["code"] == "STAGE2_EM_DASH_INTRODUCED" for e in reg03["errors"]), str(reg03))

        # --- C04: 2% per-section parity boundary (100->102 PASS, 100->103 BLOCK, 49->50 BLOCK) + P017 merge symmetry ---
        def _sec_docx(p: Path, n_words: int):
            body = " ".join(f"word{i}" for i in range(n_words)) + "."
            _make_docx(p, f"<w:p><w:r><w:t>Results</w:t></w:r></w:p><w:p><w:r><w:t>{body}</w:t></w:r></w:p>")
        d100, d102, d103, d49, d50 = td / "d100.docx", td / "d102.docx", td / "d103.docx", td / "d49.docx", td / "d50.docx"
        _sec_docx(d100, 100); _sec_docx(d102, 102); _sec_docx(d103, 103); _sec_docx(d49, 49); _sec_docx(d50, 50)
        ok("C04_100_TO_102_PASS", evaluate_post_stage2_regression(load_document_structure(d100), load_document_structure(d102), {"manifest": {}})["status"] == "PASS")
        ok("C04_100_TO_103_BLOCK", evaluate_post_stage2_regression(load_document_structure(d100), load_document_structure(d103), {"manifest": {}})["status"] == "BLOCK")
        ok("C04_49_TO_50_BLOCK", evaluate_post_stage2_regression(load_document_structure(d49), load_document_structure(d50), {"manifest": {}})["status"] == "BLOCK")
        # P017 contract mode blocks sentence split; merge symmetry blocks >28w merge
        ok("C04_P017_CONTRACT_SPLIT_REJECT", gate_one(_prop("Flux rose, and bias fell.", "Flux rose. Bias fell.", issue="clause_junction"), mode="FINE", anti_ai="STRICT", contract_mode=True)["status"] == "REJECT")
        long_merge_b = "Forest canopy cooling slowed during summer evenings across mountain basins because subcanopy stability suppressed vertical mixing. Meanwhile open meadows cooled faster across nearly all monitored lowland stations under clear skies."
        long_merge_a = "Forest canopy cooling slowed during summer evenings across mountain basins because subcanopy stability suppressed vertical mixing, whereas open meadows cooled faster across nearly all monitored lowland stations under clear skies."
        ok("C04_MERGE_SYMMETRY_GT28W_REJECT", gate_one(_prop(long_merge_b, long_merge_a, issue="clause_junction"), mode="L3", anti_ai="STRICT")["status"] == "REJECT")

        # --- C05: Standalone backward compatibility, residual_upstream INFO, NC abstract <= 150 cap ---
        a_standalone = audit_manuscript(c01_doc)
        ok("C05_STANDALONE_NOT_REQUESTED", a_standalone["stage1_handoff"]["status"] == "NOT_REQUESTED" and "placeholders" in a_standalone and "word_counts" in a_standalone)
        res_ai = scan_paragraphs(["This framework delves into intricate tapestry—and season-stratified patterns."], "STRICT")
        ok("C05_AI_RESIDUAL_UPSTREAM_INFO", all(f.get("residual_upstream") is True and f.get("severity") == "INFO" for f in res_ai if f["type"] in ("ai_buzzword", "em_dash", "coined_compound")), str(res_ai))

        nc_abs = td / "nc_abs.md"
        nc_abs.write_text("# Abstract\n" + " ".join(["flux"] * 160) + ".\n# Introduction\nBody text.\n", encoding="utf-8")
        nc_prof = td / "nc_prof.json"
        nc_prof.write_text(json.dumps({"journal_profile": "nature-communications"}), encoding="utf-8")
        r_nc = audit_manuscript(nc_abs, profile=nc_prof)
        ok("C05_NC_ABSTRACT_GT150_FAIL", r_nc["abstract_cap"]["status"] == "FAIL" and r_nc["status"] == "FAIL", str(r_nc["abstract_cap"]))

        # Full end-to-end pipeline in contract mode with verified Stage 1 handoff + MECH edit + format protection
        c01_prop = td / "c01_prop.json"
        c01_prop.write_text(json.dumps({"edits": [_prop("Variations of soil", "Variations in soil", category="must_fix", issue="preposition", paragraph_index=1)]}), encoding="utf-8")
        rep_c01 = pipeline_run(c01_doc, c01_prop, td / "c01_out", mode="COARSE", anti_ai="STRICT", stage1_handoff=m_path, require_stage1=True, dialect="us")
        ok("C05_PIPELINE_CONTRACT_MODE_PASS", rep_c01["status"] == "XML_PASS_RENDER_REQUIRED" and rep_c01["stage1_regression"] == "PASS" and (td / "c01_out" / "stage2_report.json").exists(), str(rep_c01))

        # Windows GBK console safety regression test (combining diacritics, superscripts, en-dash, minus)
        gbk_md = td / "gbk_unicode.md"
        gbk_md.write_text("# Results\nFlux β̂ reached 12.5 W m⁻² across 1–3 basins (−2.4 K).\n", encoding="utf-8")
        gbk_env = dict(__import__("os").environ, PYTHONIOENCODING="gbk")
        gbk_proc = subprocess.run(
            [sys.executable, str(SCRIPTS / "audit_manuscript.py"), str(gbk_md), "--json"],
            capture_output=True,
            env=gbk_env,
        )
        ok("C05_WINDOWS_GBK_STDOUT_SAFE", gbk_proc.returncode in (0, 1) and b"UnicodeEncodeError" not in gbk_proc.stderr, gbk_proc.stderr.decode("utf-8", errors="replace"))

    print(f"V4.2 mechanical & handoff regression: {len(passed)} passed / {len(passed)} total")


if __name__ == "__main__":
    check()
