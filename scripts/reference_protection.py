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
SUP_NUMERIC_CLUSTER_RE=re.compile(r'^[ \t\u00a0\u202f]*[1-9][0-9]*(?:[ \t\u00a0\u202f]*[,;\-\u2010\u2011\u2013\u2014][ \t\u00a0\u202f]*[1-9][0-9]*)*[+*†‡ \t\u00a0\u202f]*$')
UNIT_EXP_PREV_RE=re.compile(r'(?:^|[\s(\[/])(?:m|s|K|W|J|g|kg|mol|Pa|kPa|hPa|MPa|h|hr|d|yr|ha|L|mL|cm|mm|km|Hz|kHz|kB|R|r|x|y|10)$')
# Inline surname-year numeric style e.g. (Pimm,1984;Ives & Carpenter,2007) in PAREN_CITE.
# Heading style may be Heading N or journal-custom; exact section label is most reliable.

def parse(raw):
    return etree.fromstring(raw,parser=etree.XMLParser(remove_blank_text=False,resolve_entities=False))

def _resolve_superscript_styles(styles_root):
    """Return styleIds whose resolved w:vertAlign is 'superscript' (cycle-safe)."""
    if styles_root is None:
        return set()
    parent_map={}
    direct_va={}
    for st in styles_root.findall('.//'+W+'style'):
        sid=st.get(W+'styleId')
        if not sid:
            continue
        based=st.find(W+'basedOn')
        if based is not None and based.get(W+'val'):
            parent_map[sid]=based.get(W+'val')
        va=st.find('./'+W+'rPr/'+W+'vertAlign')
        if va is not None and va.get(W+'val'):
            direct_va[sid]=va.get(W+'val').lower()
    sup_ids=set()
    for sid in set(parent_map)|set(direct_va):
        cur=sid; seen=set(); resolved=None
        while cur and cur not in seen:
            seen.add(cur)
            if cur in direct_va:
                resolved=direct_va[cur]; break
            cur=parent_map.get(cur)
        if resolved=='superscript':
            sup_ids.add(sid)
    return sup_ids

def _run_is_superscript(run, sup_styles=None):
    rpr=run.find(W+'rPr')
    if rpr is not None:
        va=rpr.find(W+'vertAlign')
        if va is not None and va.get(W+'val'):
            return va.get(W+'val').lower()=='superscript'
        if sup_styles:
            rs=rpr.find(W+'rStyle')
            if rs is not None and rs.get(W+'val') in sup_styles:
                return True
    return False

def _merge(regions):
    if not regions:return []
    out=[]
    for a,b,reason in sorted(regions,key=lambda x:(x[0],x[1])):
        if b<=a:continue
        if out and a<=out[-1][1]:
            old=out.pop(); labels=set(old[2].split('; '))|set(reason.split('; '));out.append((old[0],max(old[1],b),'; '.join(sorted(labels))))
        else:out.append((a,b,reason))
    return out

def paragraph_regions(p, bibliography=False, sup_styles=None):
    """Offsets follow visible w:t projection. Field results treated as immutable.

    Special plain-run structures and single- or multi-run superscript numeric
    citation clusters (e.g. '1–3', '8,32,33') are protected even when a
    citation-manager integration is not recognized.
    """
    whole=para_text(p)
    if bibliography:
        return [(0,len(whole),'REFERENCE_LIST')] if whole else [],whole
    regs=[];position=0;field=0
    sup_start=None;sup_end=None;sup_buf=[]
    def _flush_sup():
        nonlocal sup_start,sup_end,sup_buf
        if sup_start is not None and sup_buf:
            s=''.join(sup_buf)
            if s.strip() and SUP_NUMERIC_CLUSTER_RE.fullmatch(s):
                # Exclude unit/math exponents like m^2, R^2, 10^3 (single short int after unit/10/R)
                is_single_exp=(s.strip().isdigit() and len(s.strip())<=2 and bool(UNIT_EXP_PREV_RE.search(whole[:sup_start])))
                if not is_single_exp:
                    regs.append((sup_start,sup_end,'SUPERSCRIPT_NUMERIC'))
        sup_start=None;sup_end=None;sup_buf=[]
    for el in own_elements(p):
        if el.tag==W+'fldChar':
            _flush_sup()
            typ=el.get(W+'fldCharType')
            if typ=='begin':field+=1
            elif typ=='end':field=max(0,field-1)
            continue
        if el.tag in (W+'br',W+'tab',W+'cr'):
            _flush_sup()
            continue
        if el.tag!=W+'t':continue
        value=el.text or ''; end=position+len(value)
        ancestors=list(el.iterancestors())
        special=any(a.tag in (W+'fldSimple',W+'sdt',W+'hyperlink') for a in ancestors)
        run=next((a for a in ancestors if a.tag==W+'r'),None)
        sup=(run is not None and _run_is_superscript(run,sup_styles))
        if (field>0 or special) and value:
            _flush_sup()
            regs.append((position,end,'WORD_FIELD_OR_BIBLIOGRAPHIC_CONTAINER'))
        elif sup and value:
            if sup_start is None:
                sup_start=position
            sup_end=end
            sup_buf.append(value)
        else:
            _flush_sup()
        position=end
    _flush_sup()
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

def manifest(root, styles_root=None):
    sup_styles=_resolve_superscript_styles(styles_root)
    paras=root.xpath('.//w:body//w:p',namespaces=NS)
    refs_on=False;out=[]
    for i,p in enumerate(paras):
        visible=para_text(p)
        if visible.strip().lower().rstrip(':：').strip() in HEADINGS:refs_on=True
        regions,text=paragraph_regions(p,refs_on,sup_styles=sup_styles)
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

def _read_styles(zf):
    return parse(zf.read('word/styles.xml')) if 'word/styles.xml' in zf.namelist() else None

def audit(source,target):
    """Compare protected visible content in source and accepted-view target.

    Reject whole bibliography changes, citation result changes, and disappearance
    of citation spans, even when all non-text field instruction nodes survive.
    """
    with ZipFile(source) as zs,ZipFile(target) as zt:
        a=manifest(parse(zs.read('word/document.xml')), styles_root=_read_styles(zs))
        b=manifest(parse(zt.read('word/document.xml')), styles_root=_read_styles(zt))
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
        a=manifest(parse(zs.read('word/document.xml')), styles_root=_read_styles(zs))
        rt=parse(zt.read('word/document.xml'))
        t_styles=_read_styles(zt)
    for el in list(rt.iter(W+'del')):
        parent=el.getparent()
        if parent is not None:parent.remove(el)
    for el in list(rt.iter(W+'ins')):
        parent=el.getparent()
        if parent is None:continue
        ix=parent.index(el)
        for child in list(el):parent.insert(ix,deepcopy(child));ix+=1
        parent.remove(el)
    b=manifest(rt, styles_root=t_styles)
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
