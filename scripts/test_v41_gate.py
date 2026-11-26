#!/usr/bin/env python3
"""V4.1 synthetic regression tests for OOXML projection, word-scale gate, diagnostics, and pipeline.

100% synthetic fixtures (zero corpus sentences, zero personal names).
Covers all V4.1 bug fixes and every Claude/Gemini joint GO condition.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from docx import Document
from lxml import etree

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

from ai_style_audit import diff_findings, paragraphs as audit_paragraphs, scan_paragraphs
from editorial_gate import gate_one
from format_protection import audit_pair
from micro_redline import UnsafeEdit, modify
from ooxml_projection import URI as W, W as W_BR, NS, para_text
from reference_protection import manifest as ref_manifest, parse as ref_parse
from v3_pipeline import run as pipeline_run
from word_scale_policy import is_invisible_only_diff, tokenize_with_offsets, word_level_opcodes

M_URI = "http://schemas.openxmlformats.org/officeDocument/2006/math"
WP_URI = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
A_URI = "http://schemas.openxmlformats.org/drawingml/2006/main"
WPS_URI = "http://schemas.microsoft.com/office/word/2010/wordprocessingShape"


def e(before, after, category="idiomatic", issue="collocation", reason="Concrete scientific English issue verified in context", **kw):
    d = {"before": before, "after": after, "category": category, "issue": issue, "reason": reason, "confidence": "high"}
    d.update(kw)
    return d


def _save_xml_docx(path: Path, body_xml: str):
    """Create a valid minimal DOCX and replace its w:body content with custom OOXML."""
    doc = Document()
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
        f'<w:body xmlns:w="{W}" xmlns:m="{M_URI}" xmlns:wp="{WP_URI}" xmlns:a="{A_URI}" xmlns:wps="{WPS_URI}" '
        f'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">{body_xml}</w:body>'
    )
    for ch in list(wrapper):
        body.insert(body.index(sect) if sect is not None else len(body), ch)
    members["word/document.xml"] = etree.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)
    with ZipFile(path, "w") as zout:
        for info in infos:
            zout.writestr(info, members[info.filename])


def check():
    passed = []

    def ok(name: str, cond: bool):
        assert cond, f"FAILED: {name}"
        passed.append(name)

    # --- 1. Tokenizer Unicode losslessness (Greek, superscript, CJK, underscores) ---
    for sample in ("5 µm vs 5 μm", "rate in m² s⁻¹", "var_name_1", "中文测试 text 3.5±0.2"):
        toks = tokenize_with_offsets(sample)
        ok(f"TOKENIZER_LOSSLESS_{len(passed)}", "".join(t[0] for t in toks) == sample)
    ops_mu = word_level_opcodes("5 µm", "5 μm")
    ok("UNICODE_MU_DIFF_DETECTED", any(op[0] != "equal" for op in ops_mu))
    ops_sup = word_level_opcodes("area in m2", "area in m²")
    ok("UNICODE_SUP2_DIFF_DETECTED", any(op[0] != "equal" for op in ops_sup))
    ok("INVISIBLE_NBSP_DETECTED", is_invisible_only_diff("10\u00a0mg", "10 mg"))
    ok("INVISIBLE_CURLY_QUOTE_DETECTED", is_invisible_only_diff("river\u2019s flow", "river's flow"))

    # --- 2. Editorial Gate V4.1 checks ---
    # 2a. Directional pairs: simplify allowed in FINE, inflate blocked in STRICT / QUERY in STANDARD
    ok("DIR_SIMPLIFY_FINE_ACCEPT", gate_one(e("we utilized a model", "we used a model", issue="collocation"), mode="FINE", anti_ai="STRICT")["status"] == "ACCEPT")
    ok("DIR_INFLATE_STRICT_REJECT", gate_one(e("we used a model", "we utilized a model", issue="collocation"), mode="FINE", anti_ai="STRICT")["status"] == "REJECT")
    ok("DIR_INFLATE_STANDARD_QUERY", gate_one(e("we used a model", "we utilized a model", issue="collocation"), mode="FINE", anti_ai="STANDARD")["status"] == "QUERY")
    ok("AI_BUZZWORD_STRICT_REJECT", gate_one(e("this study examines soil", "this study delves into soil", issue="collocation"), mode="FINE", anti_ai="STRICT")["status"] == "REJECT")
    ok("AI_BUZZWORD_STANDARD_QUERY", gate_one(e("this study examines soil", "this study delves into soil", issue="collocation"), mode="FINE", anti_ai="STANDARD")["status"] == "QUERY")

    # 2b. Sense-guarded words allowed in technical domain context, QUERY when unguarded
    ok("SENSE_GUARD_DELINEATE_ALLOW", gate_one(e("we mapped watershed boundaries clearly", "we delineated watershed boundaries clearly", issue="collocation"), mode="FINE", anti_ai="STRICT")["status"] == "ACCEPT")
    ok("SENSE_GUARD_DELINEATE_UNGUARDED_QUERY", gate_one(e("we described key patterns clearly", "we delineated key patterns clearly", issue="collocation"), mode="FINE", anti_ai="STRICT")["status"] == "QUERY")

    # 2c. Bidirectional claim ladder (upward STRICT REJECT / STANDARD QUERY; downward QUERY)
    ok("CLAIM_UP_STANDARD_QUERY", gate_one(e("X was associated with Y", "X caused Y"), mode="COARSE", anti_ai="STANDARD")["status"] == "QUERY")
    ok("CLAIM_UP_STRICT_REJECT", gate_one(e("X was associated with Y", "X caused Y"), mode="COARSE", anti_ai="STRICT")["status"] == "REJECT")
    ok("CLAIM_DOWN_WEAKENING_QUERY", gate_one(e("Our observations showed an increase", "Our observations suggested an increase"), mode="FINE", anti_ai="STRICT")["status"] == "QUERY")

    # 2d. Counter-based duplicate negation drop & word-order permutation
    ok("DUPLICATE_NEGATION_DROP_QUERY", gate_one(e("flux did not rise and did not fall", "flux did not rise and did fall", issue="syntax"), mode="FINE", anti_ai="STRICT")["status"] == "QUERY")
    ok("WORD_ORDER_SWAP_QUERY", gate_one(e("rates were higher in alpine soils than in lowland soils", "rates were higher in lowland soils than in alpine soils", issue="syntax"), mode="FINE", anti_ai="STRICT")["status"] == "QUERY")

    # 2e. Fixed regexes & operator protection & P001/P002/P006/P007/P009/P013
    ok("STAT_OP_CHANGE_QUERY", gate_one(e("differences were clear (p < 0.05)", "differences were clear (p ≤ 0.05)", issue="format"), mode="COARSE", anti_ai="STRICT")["status"] == "QUERY")
    ok("P001_SIGNIFICANTLY_STRICT_REJECT", gate_one(e("values differed strongly across zones", "values differed significantly across zones", issue="collocation"), mode="FINE", anti_ai="STRICT")["status"] == "REJECT")
    ok("P002_FUTURE_WILL_QUERY", gate_one(e("we define the index here", "we will define the index here", issue="tense"), mode="COARSE", anti_ai="STRICT")["status"] == "QUERY")
    ok("P006_PM_REMOVED_QUERY", gate_one(e("mean was 4.2 ± 0.3 g", "mean was 4.2 0.3 g", issue="format"), mode="COARSE", anti_ai="STRICT")["status"] == "QUERY")
    ok("P007_INFO_TO_MECH_QUERY", gate_one(e("this provides information on runoff", "this provides mechanism on runoff", issue="terminology"), mode="FINE", anti_ai="STRICT")["status"] == "QUERY")
    ok("P009_METRIC_CLASS_QUERY", gate_one(e("soil carbon concentration varied widely", "soil carbon stock varied widely", issue="terminology"), mode="FINE", anti_ai="STRICT")["status"] == "QUERY")
    ok("P013_BETWEEN_TO_REJECT", gate_one(e("ranging from 10 to 20 cm", "ranging between 10 to 20 cm", issue="preposition"), mode="COARSE", anti_ai="STRICT")["status"] == "REJECT")
    ok("P013_FROM_AND_REJECT", gate_one(e("measured from 2000 to 2020", "measured from 2000 and 2020", issue="preposition"), mode="COARSE", anti_ai="STRICT")["status"] == "REJECT")
    ok("MARKEDLY_NOT_PENALIZED", gate_one(e("values differed strongly across sites", "values differed markedly across sites", issue="collocation"), mode="FINE", anti_ai="STRICT")["status"] == "ACCEPT")

    # 2f. Anti-AI / bloat / code / em-dash / stacked-hedge injection in STRICT
    ok("EM_DASH_INJECT_REJECT", gate_one(e("soil water, unlike air, warms slowly", "soil water—unlike air—warms slowly", issue="punctuation"), mode="FINE", anti_ai="STRICT")["status"] == "REJECT")
    ok("STACKED_HEDGE_INJECT_REJECT", gate_one(e("warming may alter soil pH", "warming may potentially alter soil pH", issue="hedge"), mode="FINE", anti_ai="STRICT")["status"] == "REJECT")
    ok("CODE_TOKEN_INJECT_REJECT", gate_one(e("the baseline model performed well", "the model_v2 performed well", issue="terminology"), mode="FINE", anti_ai="STRICT")["status"] == "REJECT")
    ok("COINED_COMPOUND_INJECT_REJECT", gate_one(e("patterns across seasons varied", "season-stratified patterns varied", issue="hyphenation"), mode="FINE", anti_ai="STRICT")["status"] == "REJECT")

    # 2g. New issues & mechanical issue-vs-diff cross-check & section awareness
    ok("SPELLING_ISSUE_ACCEPT", gate_one(e("soil carbon mineralisation was measured", "soil carbon mineralization was measured", issue="spelling", category="must_fix"), mode="COARSE", anti_ai="STRICT")["status"] == "ACCEPT")
    ok("IRREGULAR_AGREEMENT_ACCEPT", gate_one(e("the field datum is archived", "the field data are archived", issue="agreement", category="must_fix"), mode="COARSE", anti_ai="STRICT")["status"] == "ACCEPT")
    ok("ISSUE_DIFF_MISMATCH_QUERY", gate_one(e("we studied forest soils", "we sampled forest soils", issue="article", category="must_fix"), mode="COARSE", anti_ai="STRICT")["status"] == "QUERY")
    ok("SECTION_RESULTS_HEDGE_QUERY", gate_one(e("runoff declined across basins", "runoff likely declined across basins", issue="hedge", section="results"), mode="FINE", anti_ai="STRICT")["status"] == "QUERY")
    ok("FIG_POINTER_PAST_QUERY", gate_one(e("Figure 2 shows mean export", "Figure 2 showed mean export", issue="tense"), mode="COARSE", anti_ai="STRICT")["status"] == "QUERY")

    # 2h. Context-dilution resistance via local_window_similarity
    long_prefix = "Across temperate mountain catchments sampled continuously during summer field campaigns across twelve watersheds "
    ok(
        "LOCAL_SIM_BLOCKS_DILUTION",
        gate_one(
            e(
                long_prefix + "the basic approach was very crude and messy.",
                long_prefix + "a refined workflow improved clear clarity here.",
                issue="clarity",
            ),
            mode="COARSE",
            anti_ai="STRICT",
        )["status"]
        == "QUERY",
    )

    # --- 3. OOXML Projection & Redlining (All 5 Claude GO Conditions + FINE CLI cap) ---
    with tempfile.TemporaryDirectory() as td_s:
        td = Path(td_s)

        # GO Condition 1 & 5: Textbox paragraph excluded from outer paragraph, intact in its own paragraph,
        # AND citation offset alignment holds when a textbox precedes a citation in the same outer paragraph!
        txbx_docx = td / "txbx_cite.docx"
        _save_xml_docx(
            txbx_docx,
            """
            <w:p>
              <w:r><w:t xml:space="preserve">Variations of runoff </w:t></w:r>
              <w:r>
                <w:drawing>
                  <wp:inline>
                    <a:graphic><a:graphicData>
                      <wps:wsp><wps:txbx><w:txbxContent>
                        <w:p><w:r><w:t>Box label text</w:t></w:r></w:p>
                      </w:txbxContent></wps:txbx></wps:wsp>
                    </a:graphicData></a:graphic>
                  </wp:inline>
                </w:drawing>
              </w:r>
              <w:r><w:t xml:space="preserve">were reported by </w:t></w:r>
              <w:r><w:fldChar w:fldCharType="begin"/></w:r>
              <w:r><w:instrText> ADDIN ZOTERO_ITEM </w:instrText></w:r>
              <w:r><w:fldChar w:fldCharType="separate"/></w:r>
              <w:r><w:t>(Smith et al., 2021)</w:t></w:r>
              <w:r><w:fldChar w:fldCharType="end"/></w:r>
              <w:r><w:t>.</w:t></w:r>
            </w:p>
            """,
        )
        with ZipFile(txbx_docx) as z:
            root = ref_parse(z.read("word/document.xml"))
        paras = root.xpath(".//w:body//w:p", namespaces=NS)
        ok("GO1_OUTER_EXCLUDES_TXBX", "Box label text" not in para_text(paras[0]) and "Variations of runoff" in para_text(paras[0]))
        ok("GO1_INNER_TXBX_INTACT", para_text(paras[1]) == "Box label text")
        reg = ref_manifest(root)
        ok("GO5_CITE_OFFSET_ALIGNED", any("(Smith et al., 2021)" in txt for txt, _ in reg[0]["protected"]))

        # Verify editing ordinary prose before the textbox + field succeeds AND passes format_protection,
        # while editing the complex field result run is blocked (GO Condition 2 & 5)!
        modify(
            txbx_docx,
            [{"paragraph_index": 0, "before": "Variations of runoff", "after": "Variations in runoff", "reason": "preposition"}],
            td / "txbx_t.docx",
            td / "txbx_c.docx",
            td / "txbx_log.json",
            mode="COARSE",
        )
        ok("GO5_SAFE_PROSE_NEAR_TXBX_PASS", audit_pair(txbx_docx, td / "txbx_t.docx", td / "txbx_c.docx")["status"] == "PASS")

        blocked_fld = False
        try:
            modify(
                txbx_docx,
                [{"paragraph_index": 0, "before": "(Smith et al., 2021)", "after": "(Smith et al., 2022)", "reason": "bad field edit"}],
                td / "fld_t.docx",
                td / "fld_c.docx",
                td / "fld_log.json",
                mode="COARSE",
            )
        except UnsafeEdit:
            blocked_fld = True
        ok("GO2_COMPLEX_FIELD_RESULT_BLOCKED", blocked_fld)

        # GO Condition 3: Plain runs adjacent to w:hyperlink and m:oMath CAN be edited cleanly!
        cont_docx = td / "containers.docx"
        _save_xml_docx(
            cont_docx,
            """
            <w:p>
              <w:r><w:t xml:space="preserve">Variations of flux near </w:t></w:r>
              <w:hyperlink><w:r><w:t>https://example.org</w:t></w:r></w:hyperlink>
              <w:r><w:t xml:space="preserve"> satisfy </w:t></w:r>
              <m:oMath><m:r><m:t>y=ax+b</m:t></m:r></m:oMath>
              <w:r><w:t xml:space="preserve"> in all sites.</w:t></w:r>
            </w:p>
            """,
        )
        modify(
            cont_docx,
            [{"paragraph_index": 0, "before": "Variations of flux", "after": "Variations in flux", "reason": "preposition"}],
            td / "cont_t.docx",
            td / "cont_c.docx",
            td / "cont_log.json",
            mode="COARSE",
        )
        ok("GO3_ADJACENT_HYPERLINK_OMATH_EDIT_PASS", audit_pair(cont_docx, td / "cont_t.docx", td / "cont_c.docx")["status"] == "PASS")

        # Pure insertion right at zero-length m:oMath boundary must be blocked
        blocked_math_ins = False
        try:
            modify(
                cont_docx,
                [{"paragraph_index": 0, "before": " satisfy  in all", "after": " satisfy X in all", "reason": "insert at math boundary"}],
                td / "mi_t.docx",
                td / "mi_c.docx",
                td / "mi_log.json",
                mode="COARSE",
            )
        except UnsafeEdit:
            blocked_math_ins = True
        ok("ZERO_LEN_OMATH_INSERT_BLOCKED", blocked_math_ins)

        # GO Condition 4: Pure insertion right after superscript run does NOT inherit vertAlign
        sup_docx = td / "sup.docx"
        _save_xml_docx(
            sup_docx,
            """
            <w:p>
              <w:r><w:t>Flux reached 12 g m</w:t></w:r>
              <w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>-2</w:t></w:r>
              <w:r><w:t> in winter months.</w:t></w:r>
            </w:p>
            """,
        )
        modify(
            sup_docx,
            [{"paragraph_index": 0, "before": "m-2 in winter", "after": "m-2, in winter", "reason": "insert comma after unit"}],
            td / "sup_t.docx",
            td / "sup_c.docx",
            td / "sup_log.json",
            mode="COARSE",
        )
        with ZipFile(td / "sup_t.docx") as z:
            sroot = etree.fromstring(z.read("word/document.xml"))
        ins_runs = sroot.xpath(".//w:ins/w:r", namespaces=NS)
        ok("GO4_SUPERSCRIPT_NO_BLEED", len(ins_runs) == 1 and ins_runs[0].find(".//w:vertAlign", namespaces=NS) is None)
        ok("GO4_SUPERSCRIPT_FORMAT_PASS", audit_pair(sup_docx, td / "sup_t.docx", td / "sup_c.docx")["status"] == "PASS")

        # FINE CLI must enforce atomic word-span cap (no allow_major bypass!)
        fine_src = td / "fine_cli.docx"
        fdoc = Document()
        fdoc.add_paragraph("Simple experimental measurements were collected across twelve small catchments during summer.")
        fdoc.save(fine_src)
        wide_json = td / "wide.json"
        wide_json.write_text(
            json.dumps({
                "edits": [{
                    "paragraph_index": 0,
                    "before": "Simple experimental measurements were collected across twelve small catchments during summer.",
                    "after": "Completely different rewritten text replacing almost every single word in this long sentence here.",
                    "reason": "over-wide rewrite test",
                }]
            }),
            encoding="utf-8",
        )
        cli_proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS / "micro_redline.py"),
                str(fine_src),
                str(wide_json),
                "--tracked", str(td / "fc_t.docx"),
                "--clean", str(td / "fc_c.docx"),
                "--log", str(td / "fc_log.json"),
                "--mode", "FINE",
            ],
            capture_output=True,
            text=True,
        )
        ok("FINE_CLI_ENFORCES_WORD_CAP", cli_proc.returncode == 2)

        # Curly-quote normalized lookup preserves original curly quote with zero ghost diff
        cq_src = td / "curly.docx"
        cdoc = Document()
        cdoc.add_paragraph("The region\u2019s variations of runoff were large.")
        cdoc.save(cq_src)
        modify(
            cq_src,
            [{"paragraph_index": 0, "before": "region's variations of runoff", "after": "region's variations in runoff", "reason": "preposition"}],
            td / "cq_t.docx",
            td / "cq_c.docx",
            td / "cq_log.json",
            mode="COARSE",
        )
        c_out = Document(td / "cq_c.docx").paragraphs[0].text
        ok("CURLY_QUOTE_PRESERVED_NO_GHOST", "\u2019" in c_out and "variations in runoff" in c_out)

        # --- 4. ai_style_audit V4.1 checks ---
        ref_doc = td / "ref_stop.docx"
        rdoc = Document()
        rdoc.add_paragraph("Landscape of temperate forests plays a critical role. In conclusion, rates were stable.")
        rdoc.add_paragraph("References")
        rdoc.add_paragraph("Author, A. 2020. Delving into tapestry—a pivotal study.")
        rdoc.save(ref_doc)
        ap = audit_paragraphs(ref_doc)
        af = scan_paragraphs(ap, "STRICT")
        ok("AUDIT_STOPS_AT_REFERENCES", len(ap) == 1 and not any(f["type"] == "em_dash" for f in af))
        ok("AUDIT_NO_LANDSCAPE_IN_CONCLUSION_FP", not any("landscape of" in f.get("excerpt", "").lower() and f["type"] == "generic_research_hype" for f in af))
        ok("AUDIT_UNVERIFIED_SIG", any(f["type"] == "unverified_significantly" for f in scan_paragraphs(["Yields differed significantly across regions."], "STRICT")))
        ok("AUDIT_VERIFIED_SIG_OK", not any(f["type"] == "unverified_significantly" for f in scan_paragraphs(["Yields differed significantly across regions (ANOVA, p < 0.01)."], "STRICT")))

        # --- 5. v3_pipeline V4.1 checks: density cap, delta regression, and --on-unsafe query (exit 3) ---
        pipe_src = td / "pipe.docx"
        pdoc = Document()
        pdoc.add_paragraph("Title of Synthetic Ecology Study")
        pdoc.add_paragraph("Methods")
        pdoc.add_paragraph("Variations of soil carbon occurred across dry basins during summer.")
        pdoc.save(pipe_src)
        # 5a. Three individually ACCEPT-passing single-word edits in a 10-word sentence (3/10 = 0.30 > COARSE 0.25 cap):
        #     _enforce_sentence_density must demote the 2 'idiomatic' edits to QUERY and keep the 1 'must_fix'!
        dense_prop = td / "dense.json"
        dense_prop.write_text(
            json.dumps({
                "edits": [
                    e("Variations of soil", "Variations in soil", category="must_fix", issue="preposition", paragraph_index=2),
                    e("carbon occurred across", "carbon happened across", category="idiomatic", issue="collocation", paragraph_index=2),
                    e("dry basins during summer.", "arid basins during summer.", category="idiomatic", issue="collocation", paragraph_index=2),
                ]
            }),
            encoding="utf-8",
        )
        rep = pipeline_run(pipe_src, dense_prop, td / "pipe_out", mode="COARSE", anti_ai="STRICT")
        ok("PIPELINE_DELTA_WRITTEN", (td / "pipe_out" / "ai_style_delta.json").exists())
        ok("PIPELINE_DENSITY_DEMOTES_IDIOMATIC", len(rep["sentence_density"]["sentences_exceeding_cap"]) == 1 and rep["applied"] == 1)

        # 5a-2. Verify ambiguous source span is demoted cleanly to QUERY rather than crashing batch
        amb_src = td / "amb.docx"
        adoc = Document()
        adoc.add_paragraph("Variations of soil carbon occurred here.")
        adoc.add_paragraph("Variations of soil carbon occurred here.")
        adoc.save(amb_src)
        amb_prop = td / "amb.json"
        amb_prop.write_text(
            json.dumps({"edits": [e("Variations of soil carbon", "Variations in soil carbon", category="must_fix", issue="preposition")]}),
            encoding="utf-8",
        )
        amb_rep = pipeline_run(amb_src, amb_prop, td / "amb_out", mode="COARSE", anti_ai="STRICT")
        ok("PIPELINE_AMBIGUOUS_DEMOTED_NOT_CRASHED", amb_rep["accepted"] == 0 and amb_rep["query"] == 1)

        # 5b. --on-unsafe query isolates unsafe edit (superscript end insertion) and returns exit code 3 + XML_PASS_PARTIAL
        part_src = td / "partial.docx"
        _save_xml_docx(
            part_src,
            """
            <w:p><w:r><w:t>Variations of runoff occurred in winter.</w:t></w:r></w:p>
            <w:p><w:r><w:t>Unit was g m</w:t></w:r><w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>-2</w:t></w:r></w:p>
            """,
        )
        part_prop = td / "part_prop.json"
        part_prop.write_text(
            json.dumps({
                "edits": [
                    e("Variations of runoff", "Variations in runoff", category="must_fix", issue="preposition", paragraph_index=0),
                    e("Unit was g m-2", "Unit was g m-2.", category="must_fix", issue="punctuation", paragraph_index=1),
                ]
            }),
            encoding="utf-8",
        )
        part_proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS / "v3_pipeline.py"),
                str(part_src),
                str(part_prop),
                "--out-dir", str(td / "part_out"),
                "--mode", "COARSE",
                "--on-unsafe", "query",
            ],
            capture_output=True,
            text=True,
        )
        ok("PIPELINE_ON_UNSAFE_QUERY_EXIT_3", part_proc.returncode == 3)
        part_gate = json.loads((td / "part_out" / "delivery_gate.json").read_text(encoding="utf-8"))
        ok("PIPELINE_ON_UNSAFE_PARTIAL_STATUS", part_gate["status"] == "XML_PASS_PARTIAL" and part_gate["applied"] == 1 and part_gate["skipped_unsafe"] == 1)

    print(f"V4.1 regression: {len(passed)} passed / {len(passed)} total")


if __name__ == "__main__":
    check()
