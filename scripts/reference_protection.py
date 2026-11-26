#!/usr/bin/env python3
"""V2.2/V3.2 strict scholarly-reference preservation for native DOCX editing.

For normal language polishing, in-text citation displays, complete Word fields,
reference-list paragraphs, bibliography objects and citation plugin structures are
immutable. This is intentionally provider-agnostic: Zotero CSL fields, EndNote
EN.CITE/EN.REFLIST, NoteExpress NE.Ref, Mendeley fields, Word CITATION fields,
linked/bound content controls, and plain author-year/numeric citations.

A PASS is a file-level structural/text check, NOT a live round-trip test through
Zotero/EndNote/NoteExpress. Test plugin updating in the actual Word installation.
"""
from __future__ import annotations
import argparse
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
from zipfile import ZipFile
from lxml import etree
from ooxml_projection import URI, W, NS, own_elements, para_text

HEADINGS={'references','literature cited','bibliography','reference list','works cited','参考文献','参考文献目录'}
# Conservative patterns. False positives block cosmetic edits, never change references.
PAREN_CITE=re.compile(r'\((?=[^()]{0,260}(?:[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ’\x27-]+\s*,?\s*(?:18|19|20)\d{2}[a-z]?\b|et\s+al\.\s*,?\s*(?:18|19|20)\d{2}[a-z]?\b))[^()]{0,260}\)')
NUMERIC_CITE=re.compile(r'(?<!\w)\[(?:\s*\d{1,4}(?:\s*[-–,;]\s*\d{1,4})*\s*)\]')
NARRATIVE_CITE=re.compile(r"\b[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ’\x27\-]+(?:\s+et\s+al\.)?(?:\s+(?:and|&)\s+[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ’\x27\-]+)?\s*\((?:18|19|20)\d{2}[a-z]?\)")
# Inline surname-year numeric style e.g. (Pimm,1984;Ives & Carpenter,2007) in PAREN_CITE.
# Heading style may be Heading N or journal-custom; exact section label is most reliable.

def parse(raw):
    return etree.fromstring(raw,parser=etree.XMLParser(remove_blank_text=False,resolve_entities=False))

def _merge(regions):
    if not regions:return []
    out=[]
    for a,b,reason in sorted(regions,key=lambda x:(x[0],x[1])):
        if b<=a:continue
        if out and a<=out[-1][1]:
            old=out.pop(); labels=set(old[2].split('; '))|set(reason.split('; '));out.append((old[0],max(old[1],b),'; '.join(sorted(labels))))
        else:out.append((a,b,reason))
    return out

def paragraph_regions(p, bibliography=False):
    """Offsets follow visible w:t projection. Field results treated as immutable.

    Special plain-run structures and known superscript numeric citations are
    protected even when a citation-manager integration is not recognized.
    """
    whole=para_text(p)
    if bibliography:
        return [(0,len(whole),'REFERENCE_LIST')] if whole else [],whole
    regs=[];position=0;field=0
    for el in own_elements(p):
        if el.tag==W+'fldChar':
            typ=el.get(W+'fldCharType')
            if typ=='begin':field+=1
            elif typ=='end':field=max(0,field-1)
        if el.tag!=W+'t':continue
        value=el.text or ''; end=position+len(value)
        ancestors=list(el.iterancestors())
        special=any(a.tag in (W+'fldSimple',W+'sdt',W+'hyperlink') for a in ancestors)
        sup=any(a.tag==W+'r' and a.find('./'+W+'rPr/'+W+'vertAlign') is not None and
                a.find('./'+W+'rPr/'+W+'vertAlign').get(W+'val')=='superscript'
                for a in ancestors)
        if (field>0 or special or (sup and value.strip().isdigit())) and value:
            regs.append((position,end,'WORD_FIELD_OR_BIBLIOGRAPHIC_CONTAINER' if not sup else 'SUPERSCRIPT_NUMERIC'))
        position=end
    for pat,label in [(PAREN_CITE,'AUTHOR_YEAR'),(NARRATIVE_CITE,'NARRATIVE'),(NUMERIC_CITE,'NUMERIC')]:
        for m in pat.finditer(whole):regs.append((m.start(),m.end(),label))
    # Detect REF-like bookmarks that hold citation text (using begin/end in same paragraph).
    stacks={}
    pos=0
    for el in own_elements(p):
        if el.tag==W+'bookmarkStart':
            name=el.get(W+'name','');id_=el.get(W+'id')
            if re.search(r'zotero|endnote|mendeley|noteexpress|citation|csl|ne\.ref|en\.cite',name,re.I):
                stacks[id_]=pos
        elif el.tag==W+'bookmarkEnd':
            id_=el.get(W+'id')
            if id_ in stacks:
                regs.append((stacks.pop(id_),pos,'CITATION_BOOKMARK'))
        elif el.tag==W+'t':pos+=len(el.text or '')
    return _merge(regs),whole

def manifest(root):
    paras=root.xpath('.//w:body//w:p',namespaces=NS)
    refs_on=False;out=[]
    for i,p in enumerate(paras):
        visible=para_text(p)
        if visible.strip().lower().rstrip(':：').strip() in HEADINGS:refs_on=True
        regions,text=paragraph_regions(p,refs_on)
        if refs_on:regions=[(0,len(text),'BIBLIOGRAPHY_SECTION')] if text else []
        out.append({'i':i,'text':text,'refs':refs_on,'regions':regions,'protected':[(text[a:b],label) for a,b,label in regions]})
    return out

def assert_safe_edit(registry,paragraph_index,offset,before,after):
    """Gate all requested textual changes, including edits entirely within plain citations."""
    row=registry[paragraph_index]
    if row['refs']:
        raise ValueError(f'Paragraph {paragraph_index}: reference list is immutable during language polishing')
    for op,a,b,c,d in SequenceMatcher(None,before,after,autojunk=False).get_opcodes():
        if op=='equal':continue
        left,right=offset+a,offset+b
        for rs,re,kind in row['regions']:
            overlaps=(left<re and right>rs) if left<right else (rs<=left<=re)
            if overlaps:
                raise ValueError(f'Paragraph {paragraph_index}: edit touches protected {kind} span ({rs}:{re})')

def audit(source,target):
    """Compare protected visible content in source and accepted-view target.

    Reject whole bibliography changes, citation result changes, and disappearance
    of citation spans, even when all non-text field instruction nodes survive.
    """
    with ZipFile(source) as zs,ZipFile(target) as zt:
        a=manifest(parse(zs.read('word/document.xml')))
        b=manifest(parse(zt.read('word/document.xml')))
    errors=[]
    if len(a)!=len(b):
        errors.append({'type':'REFERENCE_PARAGRAPH_COUNT_CHANGED','from':len(a),'to':len(b)})
    for src,dst in zip(a,b):
        i=src['i']
        # True bibliography entries and heading must be exact, not normalized.
        if src['refs']!=dst['refs']:
            errors.append({'type':'REFERENCE_SECTION_BOUNDARY_CHANGED','paragraph_index':i})
        if src['refs'] and src['text']!=dst['text']:
            errors.append({'type':'BIBLIOGRAPHY_TEXT_CHANGED','paragraph_index':i})
        if not src['refs']:
            # Intra-paragraph citations: unchanged sequence and normalized text. The
            # absolute offsets may shift if legitimate neighbouring prose was edited.
            if src['protected']!=dst['protected']:
                errors.append({'type':'CITATION_OR_FIELD_RESULT_CHANGED','paragraph_index':i,
                               'before':src['protected'][:10],'after':dst['protected'][:10]})
    return {'status':'PASS' if not errors else 'BLOCK','errors':errors[:30],
            'protected_paragraphs':sum(x['refs'] for x in a),
            'paragraphs_with_inline_references':sum(bool(x['protected']) and not x['refs'] for x in a),
            'limitation':'OOXML-level validation; refresh/editability in each vendor plugin requires an actual Word + plugin round-trip test.'}

def audit_view(source,target,view='clean'):
    if view=='clean':return audit(source,target)
    if view!='tracked':raise ValueError(view)
    # The source cannot have revisions. Compare with tracked accepted projection.
    from copy import deepcopy
    with ZipFile(source) as zs,ZipFile(target) as zt:
        a=manifest(parse(zs.read('word/document.xml')))
        rt=parse(zt.read('word/document.xml'))
    for el in list(rt.iter(W+'del')):
        parent=el.getparent()
        if parent is not None:parent.remove(el)
    for el in list(rt.iter(W+'ins')):
        parent=el.getparent()
        if parent is None:continue
        ix=parent.index(el)
        for child in list(el):parent.insert(ix,deepcopy(child));ix+=1
        parent.remove(el)
    b=manifest(rt)
    errors=[]
    if len(a)!=len(b):errors.append({'type':'PARAGRAPH_COUNT_CHANGED'})
    for src,dst in zip(a,b):
        i=src['i']
        if src['refs']!=dst['refs'] or (src['refs'] and src['text']!=dst['text']):
            errors.append({'type':'BIBLIOGRAPHY_CHANGED','paragraph_index':i})
        elif not src['refs'] and src['protected']!=dst['protected']:
            errors.append({'type':'CITATION_OR_FIELD_RESULT_CHANGED','paragraph_index':i})
    return {'status':'PASS' if not errors else 'BLOCK','errors':errors[:30],
            'protected_paragraphs':sum(x['refs'] for x in a),
            'paragraphs_with_inline_references':sum(bool(x['protected']) and not x['refs'] for x in a),
            'limitation':'OOXML-level validation does not replace live citation-manager refresh.'}

def main():
    ap=argparse.ArgumentParser(description='Audit citation display + Word bibliographic-field integrity')
    ap.add_argument('source');ap.add_argument('edited');ap.add_argument('--tracked',action='store_true');ap.add_argument('--out')
    args=ap.parse_args();res=audit_view(args.source,args.edited,'tracked' if args.tracked else 'clean')
    if args.out:Path(args.out).write_text(json.dumps(res,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(res,indent=2,ensure_ascii=False))
    raise SystemExit(0 if res['status']=='PASS' else 2)
if __name__=='__main__':main()
