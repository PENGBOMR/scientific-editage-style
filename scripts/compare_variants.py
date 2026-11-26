#!/usr/bin/env python3
"""Report text retention and structural QA across accepted manuscript versions.

Does not rank idiomatic quality, and counts are not independent human edit units.
"""
from __future__ import annotations
import argparse,json,re
from pathlib import Path
from difflib import SequenceMatcher
from document_integrity import audit,get_struct

def tokens(s):return re.findall(r"\w+(?:[’'-]\w+)*|[^\w\s]",s,flags=re.UNICODE)

def compare(source,variants):
  orig=get_struct(source)['paragraphs'];before='\n'.join(orig);res=[]
  for label,path in variants:
    after='\n'.join(get_struct(path)['paragraphs']);A=tokens(before);B=tokens(after)
    sm=SequenceMatcher(None,A,B,autojunk=False)
    matched=sum(i2-i1 for op,i1,i2,j1,j2 in sm.get_opcodes() if op=='equal')
    r=audit(source,path)
    res.append({'name':label,'path':path,'source_tokens':len(A),'target_tokens':len(B),'retained_source_token_fraction':round(matched/max(len(A),1),4),'structural_status':r['status'],'flags':r['flags']})
  return res

def main():
  pa=argparse.ArgumentParser();pa.add_argument('source');pa.add_argument('--variant',action='append',required=True,help='name=path');pa.add_argument('--out',required=True);a=pa.parse_args()
  pairs=[]
  for spec in a.variant:
    if '=' not in spec:pa.error('--variant must be name=path')
    pairs.append(tuple(spec.split('=',1)))
  r=compare(a.source,pairs);Path(a.out).write_text(json.dumps({'comparisons':r},ensure_ascii=False,indent=2),encoding='utf-8')
  print(json.dumps(r,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
