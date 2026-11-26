#!/usr/bin/env python3
"""V3 engineering regression tests; does not claim editorial quality validation."""
from pathlib import Path
import tempfile,json,zipfile
from docx import Document
from lxml import etree
from editorial_gate import gate_one,gate_edits
from ai_style_audit import scan_paragraphs
from document_integrity import audit
from v3_pipeline import run

def e(a,b,category='idiomatic',issue='collocation',reason='Incorrect scientific English collocation was identified'):
 return {'before':a,'after':b,'category':category,'issue':issue,'reason':reason,'confidence':'high'}

def check():
 t=[]
 def assert_case(name,condition):
  assert condition, name;t.append(name)
 # 1: Altered science must be author-approved even if linguistically plausible.
 assert_case('SEMANTIC_CHANGE_QUERY',gate_one(e('predictive force','applicability'))['status']=='QUERY')
 assert_case('CAUSAL_VERB_QUERY',gate_one(e('X was associated with Y','X caused Y'))['status']=='QUERY')
 assert_case('NEGATION_CHANGE_QUERY',gate_one(e('X did not increase','X did increase'))['status']=='QUERY')
 assert_case('NUMBER_CHANGE_QUERY',gate_one(e('0.691','0.692',category='must_fix',issue='format'))['status']=='QUERY')
 # 2: Optional synonym changes cannot be silently auto-applied.
 assert_case('SYNONYM_REJECT',gate_one(e('contains','comprises'))['status']=='QUERY')
 assert_case('OPTIONAL_REJECT',gate_one(e('The study examined X.','The study explored X.',category='optional'))['status']=='REJECT')
 assert_case('UNCHANGED_REJECT',gate_one(e('X remained stable.','X remained stable.'))['status']=='REJECT')
 assert_case('SPECIFIC_ISSUE_REQUIRED',gate_one(e('a conclusion','the conclusion',reason='nice'))['status']=='QUERY')
 # 3: Real micro language correction allowed.
 assert_case('ATOMIC_PREPOSITION_SWAP_ACCEPT',gate_one(e('during 1982 to 2020','from 1982 to 2020',issue='preposition'))['status']=='ACCEPT')
 assert_case('PREPOSITION_ACCEPT',gate_one(e('variations of vegetation CUE','variations in vegetation CUE',issue='preposition'))['status']=='ACCEPT')
 assert_case('MICRO_TOO_LARGE_QUERY',gate_one(e('X was poor','A substantially different paragraph built around a new claim',issue='structure'))['status']=='QUERY')
 # 4: AI-style diagnostics must not classify legitimate en dashes as em dashes.
 flags=scan_paragraphs(['C–N coupling and 0–100 cm soils were investigated.','The results—after adjustment—were stable.'],'STRICT')
 assert_case('EN_DASH_SAFE',len([f for f in flags if f['type']=='em_dash'])==2)
 flags2=scan_paragraphs(['The ecological process plays a critical role.'],'STRICT')
 assert_case('AI_AUDIT_NOT_AUTOMATIC_EDIT',len(flags2)>0)
 # 5: Preserve front matter and equations/figures while editing one real A-class phrase.
 with tempfile.TemporaryDirectory() as td:
  td=Path(td);source=td/'src.docx';doc=Document()
  doc.add_paragraph('A study of forest ecosystem methane uptake')
  doc.add_paragraph('Author A and Author B')
  doc.add_paragraph('Abstract')
  doc.add_paragraph('The evidence described variations of vegetation CUE across regions.')
  doc.add_paragraph('A second paragraph is already appropriate.')
  doc.save(source)
  proposal={'edits':[e('variations of vegetation CUE','variations in vegetation CUE',issue='preposition')]}
  (td/'proposals.json').write_text(json.dumps(proposal),encoding='utf-8')
  r=run(source,td/'proposals.json',td/'output')
  assert_case('V3_PIPELINE_PASS',r['status']=='XML_PASS_RENDER_REQUIRED')
  from zipfile import ZipFile
  with ZipFile(td/'output/manuscript_v3_tracked.docx') as z:
   root=etree.fromstring(z.read('word/document.xml'));n={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
   assert_case('GENUINE_WORD_REVISIONS',bool(root.xpath('.//w:del',namespaces=n)) and bool(root.xpath('.//w:ins',namespaces=n)))
  d=Document(td/'output/manuscript_v3_clean.docx')
  assert_case('CLEAN_AND_FRONT_MATTER_PRESERVED',d.paragraphs[0].text==doc.paragraphs[0].text and 'variations in vegetation CUE' in d.paragraphs[3].text)
  assert_case('INTEGRITY_PASS',audit(source,td/'output/manuscript_v3_clean.docx')['status']=='PASS')
  # Remove title: audit must catch substantive loss even if editing is otherwise good.
  bad=Document();bad.add_paragraph('Abstract');bad.add_paragraph(d.paragraphs[3].text);bad.save(td/'bad.docx')
  assert_case('MISSING_TITLE_BLOCK',audit(source,td/'bad.docx')['status']=='REVIEW')
  # Nothing to modify is a legitimate output.
  (td/'none.json').write_text(json.dumps({'edits':[]}),encoding='utf-8')
  rr=run(source,td/'none.json',td/'nochanges')
  assert_case('NO_CHANGE_IS_SUCCESS',rr['accepted']==0 and (td/'nochanges/manuscript_v3_tracked.docx').read_bytes()==source.read_bytes())
  # 6: V4 Anti-Rule P013 (between X–Y / from X–Y) and P008/P015 (scare / stored pool are) must be REJECTED
  assert_case('P013_RANGE_SYNTAX_REJECT',gate_one(e('from 2000 to 2020','between 2000–2020',issue='preposition'))['status']=='REJECT')
  assert_case('P015_TYPO_SCARE_REJECT',gate_one(e('research on the subsoil is limited','research on the subsoil is scare',issue='idiom'))['status']=='REJECT')
  # 7: V4 Word-boundary redlining must never slice inside words (carried out -> conducted)
  wsrc=td/'word_bound.docx';wdoc=Document()
  wdoc.add_paragraph('We carried out field measurements of soil nitrogen in the study area.')
  wdoc.save(wsrc)
  from micro_redline import modify as mr_modify
  mr_modify(wsrc,[{'before':'We carried out field measurements of soil','after':'We conducted field measurements in soil','paragraph_index':0,'reason':'word boundary test'}],td/'wb_tracked.docx',td/'wb_clean.docx',td/'wb_log.json',mode='FINE')
  with ZipFile(td/'wb_tracked.docx') as z:
   wroot=etree.fromstring(z.read('word/document.xml'));n={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
   dels=[''.join(x.text or '' for x in el.xpath('.//w:delText',namespaces=n)) for el in wroot.xpath('.//w:del',namespaces=n)]
   inss=[''.join(x.text or '' for x in el.xpath('.//w:t',namespaces=n)) for el in wroot.xpath('.//w:ins',namespaces=n)]
   assert_case('WORD_BOUNDARY_NO_MIDWORD_SLICE',dels==['carried out','of'] and inss==['conducted','in'])
 print('V3/V4 regression:',len(t),'passed /',len(t),'total')
if __name__=='__main__':check()
