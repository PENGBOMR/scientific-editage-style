#!/usr/bin/env python3
"""V3.2 integration: protected citation proposals become QUERY, not DOCX edits."""
from pathlib import Path
import json,tempfile
from docx import Document
from v3_pipeline import run

def test():
  with tempfile.TemporaryDirectory() as td:
    path=Path(td);src=path/'source.docx';doc=Document()
    doc.add_paragraph('An original title')
    doc.add_paragraph('The observations were collected during 1982 to 2020 (Smith et al., 2021).')
    doc.add_paragraph('References')
    doc.add_paragraph('Smith, A. 2021. Test paper. Journal A 1:1–2.')
    doc.save(src)
    edits=[
      {'before':'during 1982 to 2020','after':'from 1982 to 2020','paragraph_index':1,'category':'must_fix','issue':'preposition','reason':'Wrong preposition for time range, fix without changing values'},
      {'before':'Smith et al., 2021','after':'Smitt et al., 2021','paragraph_index':1,'category':'must_fix','issue':'terminology','reason':'This is an attempted edit to a protected bibliography citation'},
    ]
    prop=path/'edits.json';prop.write_text(json.dumps({'edits':edits}),encoding='utf-8')
    report=run(src,prop,path/'out')
    assert report['accepted']==1 and report['query']==1,report
    assert report['status']=='XML_PASS_RENDER_REQUIRED'
    assert 'from 1982 to 2020 (Smith et al., 2021)' in '\n'.join(p.text for p in Document(path/'out/manuscript_v3_clean.docx').paragraphs)
    decisions=json.loads((path/'out/gate_decisions.json').read_text())
    assert decisions[1]['status']=='QUERY' and 'citation_manager_or_reference_list_read_only' in decisions[1]['flags']
    assert report['format_protection']=='PASS'
  print('V3.2 CITATION GATE: 4 PASS')
if __name__=='__main__':test()
