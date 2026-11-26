#!/usr/bin/env python3
"""Strict protection gate for text-only Word editing (V2.1 / V3.1).

Compares source with tracked and accepted revisions without normalising the source.
Blocks changes to OOXML styles, section/page settings, font definitions, paragraph
formatting, run formatting for surviving characters, tables, images, headers,
footers, fields, links, drawings, and all non-text package parts.
A PASS does not imply identical pagination after legitimate text changes.
"""
from __future__ import annotations
import argparse
from copy import deepcopy
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile
from lxml import etree
from ooxml_projection import URI, W, NS, own_text_nodes

def parse(raw):
    return etree.fromstring(raw,parser=etree.XMLParser(remove_blank_text=False,resolve_entities=False))

def canonical(elem):
    return etree.tostring(elem,method='c14n')

def _plain_text_run(run):
    return run.tag==W+'r' and all(ch.tag in (W+'rPr',W+'t',W+'delText') for ch in run)

def _strip_only_plain_run_nodes(root):
    """Retain paragraph/table/section structure and every non-text OOXML node."""
    cp=deepcopy(root)
    for p in cp.xpath('.//w:p',namespaces=NS):
        for node in list(p):
            if _plain_text_run(node):
                p.remove(node)
            elif node.tag in (W+'ins',W+'del') and len(node) and all(_plain_text_run(ch) for ch in node):
                p.remove(node)
    return canonical(cp)

def _project_paragraph(p,view='accepted'):
    """Visible paragraph text and effective run formatting at each character.

    'rejected' reconstructs pre-edit text from deletions and excludes insertions.
    """
    items=[]
    for text_node in own_text_nodes(p, include_del=True):
        parents=list(text_node.iterancestors())
        has_del=any(x.tag in (W+'del',W+'moveFrom') for x in parents)
        has_ins=any(x.tag in (W+'ins',W+'moveTo') for x in parents)
        include= (not has_del) if view=='accepted' else (not has_ins)
        if not include:continue
        run=next((x for x in parents if x.tag==W+'r'),None)
        if run is None:
            continue
        rpr=run.find(W+'rPr')
        # A change in direct or run-style properties for unchanged letters is forbidden.
        sig=(canonical(rpr) if rpr is not None else b'')
        for c in text_node.text or '':items.append((c,sig))
    return items

def _unchanged_character_styles(src_chars,dst_chars):
    orig=''.join(c for c,s in src_chars)
    new=''.join(c for c,s in dst_chars)
    matcher=SequenceMatcher(None,orig,new,autojunk=False)
    mismatch=0;first=None
    for tag,a,b,c,d in matcher.get_opcodes():
        if tag=='equal':
            for i,j in zip(range(a,b),range(c,d)):
                if src_chars[i][1]!=dst_chars[j][1]:
                    mismatch+=1
                    if first is None:first={'original_index':i,'edited_index':j,'character':orig[i]}
        elif tag in ('insert','replace') and c<d:
            # Inserted wording must inherit an existing nearby source run style;
            # no newly invented font/size/highlight may be introduced.
            local={style for _,style in src_chars[a:b]}
            if not local:
                if a>0:local.add(src_chars[a-1][1])
                if a<len(src_chars):local.add(src_chars[a][1])
            if local:
                for j in range(c,d):
                    if dst_chars[j][1] not in local:
                        mismatch+=1
                        if first is None:first={'original_index':a,'edited_index':j,'character':new[j],
                                                'reason':'inserted text has a foreign run style'}
    return mismatch,first

def audit(source,target,view='clean',max_flags=30):
    """Return PASS or BLOCK. 'tracked' checks accept/reject projections."""
    errors=[]
    src=Path(source);dst=Path(target)
    if view not in ('clean','tracked'):raise ValueError(view)
    with ZipFile(src) as zs,ZipFile(dst) as zd:
        s=set(zs.namelist());d=set(zd.namelist())
        if s!=d:
            errors.append({'type':'PACKAGE_MEMBERS_CHANGED','removed':sorted(s-d)[:10],'added':sorted(d-s)[:10]})
        for name in sorted(s&d):
            if name in ('word/document.xml','word/settings.xml'):continue
            if zs.read(name)!=zd.read(name):
                errors.append({'type':'PROTECTED_PART_CHANGED','file':name})
                if len(errors)>=max_flags:break
        sr=parse(zs.read('word/document.xml'));dr=parse(zd.read('word/document.xml'))
        if _strip_only_plain_run_nodes(sr)!=_strip_only_plain_run_nodes(dr):
            errors.append({'type':'DOCUMENT_NON_TEXT_STRUCTURE_OR_FORMAT_CHANGED',
                           'note':'Check paragraph properties, section/page settings, tables, object positions, fields and protected OOXML nodes'})
        sp=sr.xpath('.//w:body//w:p',namespaces=NS)
        dp=dr.xpath('.//w:body//w:p',namespaces=NS)
        if len(sp)!=len(dp):errors.append({'type':'PARAGRAPH_COUNT_CHANGED','source':len(sp),'edited':len(dp)})
        for n,(p,q) in enumerate(zip(sp,dp)):
            x=_project_paragraph(p)
            if view=='tracked':
                original=_project_paragraph(q,view='rejected')
                if x!=original:
                    errors.append({'type':'ORIGINAL_TEXT_OR_FORMAT_NOT_RECOVERABLE','paragraph_index':n})
                y=_project_paragraph(q,view='accepted')
            else:
                y=_project_paragraph(q)
            if x and not y:
                errors.append({'type':'NONEMPTY_PARAGRAPH_ERASED','paragraph_index':n})
            mism,first=_unchanged_character_styles(x,y)
            if mism:errors.append({'type':'SURVIVING_TEXT_FONT_OR_RUN_STYLE_CHANGED','paragraph_index':n,'characters':mism,'first':first})
            if len(errors)>=max_flags:break
        # Bibliography text and display text of in-text citations are protected
        # separately: the general formatting check permits ordinary w:t edits.
        from reference_protection import audit_view as reference_audit
        ref_check=reference_audit(source,target,view=view)
        if ref_check['status']!='PASS':
            errors.extend(ref_check['errors'][:max(0,max_flags-len(errors))])
        so=parse(zs.read('word/settings.xml'));do=parse(zd.read('word/settings.xml'))
        for root in (so,do):
            for el in list(root.findall(W+'trackRevisions')):root.remove(el)
        if canonical(so)!=canonical(do):
            errors.append({'type':'WORD_SETTINGS_CHANGED','note':'Only the trackRevisions flag is allowed to differ'})
        if view=='clean':
            if dr.xpath('.//w:ins | .//w:del',namespaces=NS):
                errors.append({'type':'CLEAN_HAS_REVISIONS'})
        else:
            # Only root-level text revision wrappers are permissible, not formatting changes.
            for el in dr.xpath('.//w:rPrChange | .//w:pPrChange | .//w:sectPrChange | .//w:tblPrChange',namespaces=NS):
                errors.append({'type':'FORMATTING_REVISION_FOUND','tag':el.tag})
                if len(errors)>=max_flags:break
    return {'status':'PASS' if not errors else 'BLOCK','source':str(src),'target':str(dst),
            'view':view,'errors':errors[:max_flags],
            'guarded':'all OOXML parts excluding authorized text revisions and settings.trackRevisions',
            'pagination_note':'Legitimate text changes can reflow lines/pages; identical pagination is not guaranteed.'}

def audit_pair(source,tracked,clean):
    x=audit(source,tracked,'tracked');y=audit(source,clean,'clean');errors=list(x['errors'])+list(y['errors'])
    if x['status']=='PASS' and y['status']=='PASS':
        with ZipFile(tracked) as zt,ZipFile(clean) as zc:
            at=parse(zt.read('word/document.xml'))
            bc=parse(zc.read('word/document.xml'))
            a=at.xpath('.//w:body//w:p',namespaces=NS)
            b=bc.xpath('.//w:body//w:p',namespaces=NS)
            for i,(p,q) in enumerate(zip(a,b)):
                if _project_paragraph(p,'accepted')!=_project_paragraph(q,'accepted'):
                    errors.append({'type':'TRACKED_ACCEPTED_AND_CLEAN_MISMATCH','paragraph_index':i})
                    break
    return {'status':'PASS' if not errors else 'BLOCK','tracked':x,'clean':y,'errors':errors}

def main():
    ap=argparse.ArgumentParser(description='Strict no-reformat text editing integrity check')
    ap.add_argument('source');ap.add_argument('edited');ap.add_argument('--tracked',action='store_true');ap.add_argument('--out')
    args=ap.parse_args();r=audit(args.source,args.edited,'tracked' if args.tracked else 'clean')
    if args.out:Path(args.out).write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(0 if r['status']=='PASS' else 2)
if __name__=='__main__':main()
