#!/usr/bin/env python3
"""Smoke tests for native tracked changes using 100% synthetic ecological prose."""
import tempfile
from pathlib import Path
from zipfile import ZipFile
from lxml import etree
from docx import Document
from micro_redline import modify, UnsafeEdit

old = "Thus, there is an urgent need for an accurate assessment of carbon sinks in temperate forest ecosystems."
new = "Thus, there is an urgent need to accurately assess carbon sinks in temperate forest ecosystems."
with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    source = t / "original.docx"
    d = Document()
    d.add_paragraph(old)
    d.add_paragraph("A second paragraph is not part of the edit.")
    d.save(source)
    tracked = t / "tracked.docx"
    clean = t / "clean.docx"
    audit = t / "audit.json"
    out = modify(
        source,
        [{"before": old, "after": new, "paragraph_index": 0, "reason": "unpack nominalization to verb"}],
        tracked,
        clean,
        audit,
    )
    assert len(out) == 1
    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with ZipFile(tracked) as z:
        root = etree.fromstring(z.read("word/document.xml"))
        assert root.findall(".//" + W + "ins") and root.findall(".//" + W + "del")
    assert Document(clean).paragraphs[0].text == new
    assert Document(clean).paragraphs[1].text == "A second paragraph is not part of the edit."

    # A second synthetic sentence with quantitative data: any unauthorized number change must be refused.
    quant = "Mean annual uptake flux and basin storage were 24.50 μg m-2 h-1 and 0.62 Tg yr-1, respectively."
    qsource = t / "numbers.docx"
    qd = Document()
    qd.add_paragraph(quant)
    qd.save(qsource)
    try:
        modify(
            qsource,
            [{"before": quant, "after": quant.replace("0.62", "0.63"), "paragraph_index": 0}],
            t / "tracked2.docx",
            t / "clean2.docx",
            t / "log2.json",
        )
    except UnsafeEdit:
        pass
    else:
        raise AssertionError("numeric guard failed")
    print("MICRO TRACK CHANGES: PASS; synthetic sentence, unchanged second paragraph, genuine ins/del, unsafe numeric edit refused")
