#!/usr/bin/env python3
"""Compare before/after DOCX package integrity and front-matter preservation.

A safety audit, not a guarantee of Word render correctness. For tracked files,
pass --tracked to evaluate accepted visible text where possible.
"""
from __future__ import annotations
import argparse,json,re,zipfile
from collections import Counter
from pathlib import Path
from lxml import etree
W='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
NS={'w':W[1:-1]}

def get_struct(path,tracked=False):
  with zipfile.ZipFile(path) as z:
    root=etree.fromstring(z.read('word/document.xml'))
    # Resolved view of OOXML (not the raw struck-through text): excludes deletions.
    paragraphs=[]
    for p in root.xpath('.//w:body//w:p',namespaces=NS):
      text=''.join(t.text or '' for t in p.xpath('.//w:t[not(ancestor::w:del) and not(ancestor::w:moveFrom)]',namespaces=NS))
      if text.strip():paragraphs.append(text)
    counts=Counter()
    for part in z.namelist():
      if part.startswith('word/') and part.endswith('.xml') and '/_rels/' not in part:
        try:r=etree.fromstring(z.read(part))
        except etree.XMLSyntaxError:continue
        for tag in ['drawing','pict','object','oMath','oMathPara','fldChar','instrText','hyperlink','bookmarkStart','bookmarkEnd','commentRangeStart','commentRangeEnd','tbl','sectPr']:
          counts[tag]+=len(r.findall('.//'+W+tag))
    # Office Math uses the m: namespace, not w:. Count by local name.
    counts['oMath']=len(root.xpath('.//*[local-name()="oMath"]'))
    counts['oMathPara']=len(root.xpath('.//*[local-name()="oMathPara"]'))
    counts['media_files']=sum(x.startswith('word/media/') for x in z.namelist())
    counts['embedded_files']=sum(x.startswith('word/embeddings/') for x in z.namelist())
    counts['relationship_files']=sum(x.endswith('.rels') for x in z.namelist())
    counts['package_entries']=len(z.namelist())
    counts['body_paragraphs']=len(root.xpath('.//w:body//w:p',namespaces=NS))
    return {'paragraphs':paragraphs,'counts':dict(counts),'files':set(z.namelist())}

def norm(s):return re.sub(r'\s+',' ',s.strip()).casefold()

def audit(src,dst,authorized_front_changes=None):
  a=get_struct(src);b=get_struct(dst);flags=[]
  structural=['drawing','pict','object','oMath','oMathPara','fldChar','instrText','bookmarkStart','bookmarkEnd','tbl','sectPr','media_files','embedded_files','body_paragraphs']
  for k in structural:
    if a['counts'].get(k,0)!=b['counts'].get(k,0):
      flags.append(f'{k} changed: {a["counts"].get(k,0)} → {b["counts"].get(k,0)}')
  # Title, author, affiliation usually precede Abstract; fail the gate if omitted.
  front=[]
  # When Abstract is absent (e.g. a note/fixture), protect only the first heading.
  first=a['paragraphs'][:16]
  abstract_at=next((i for i,p in enumerate(first) if norm(p)=='abstract'),None)
  for p in (first[:abstract_at] if abstract_at is not None else first[:1]):
    if len(norm(p))>=8:front.append(p)
  target=norm(' '.join(b['paragraphs']))
  permitted={norm(k): norm(v) for k,v in (authorized_front_changes or {}).items()}
  for p in front:
    old=norm(p);replacement=permitted.get(old)
    if old not in target and (not replacement or replacement not in target):
      flags.append('front_matter_missing_or_changed: '+p[:110]);
  lost_parts=sorted(a['files']-b['files'])
  if lost_parts:flags.append('lost_package_parts: '+', '.join(lost_parts[:12]))
  return {'status':'REVIEW' if flags else 'PASS','source':str(src),'destination':str(dst),'flags':flags,'source_counts':a['counts'],'destination_counts':b['counts'],'source_front_matter':front[:8]}

def main():
  pa=argparse.ArgumentParser();pa.add_argument('source');pa.add_argument('edited');pa.add_argument('--out',required=True);a=pa.parse_args();r=audit(a.source,a.edited)
  Path(a.out).write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
  print(json.dumps({'status':r['status'],'flags':r['flags'][:8]},ensure_ascii=False));raise SystemExit(0 if r['status']=='PASS' else 2)
if __name__=='__main__':main()
