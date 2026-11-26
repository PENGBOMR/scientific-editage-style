#!/usr/bin/env python3
"""Regression tests: Zotero/EndNote/NoteExpress/native fields and plain reference lists."""
import json,sys,tempfile,zipfile
from pathlib import Path
from docx import Document
from lxml import etree
from micro_redline import modify,UnsafeEdit
from reference_protection import audit_view,manifest,parse
from format_protection import audit_pair
W='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'

def add_field(p,code,visible):
    def run(type_,value=None):
        r=etree.SubElement(p._p,W+'r')
        if type_=='fld':
            n=etree.SubElement(r,W+'fldChar');n.set(W+'fldCharType',value)
        elif type_=='code':
            n=etree.SubElement(r,W+'instrText');n.text=value
        else:etree.SubElement(r,W+'t').text=value
    run('fld','begin');run('code',code);run('fld','separate');run('text',visible);run('fld','end')

def tamper(src,dst,old,new):
    with zipfile.ZipFile(src) as zi,zipfile.ZipFile(dst,'w') as zo:
        for meta in zi.infolist():
            raw=zi.read(meta.filename)
            if meta.filename=='word/document.xml':
                rt=parse(raw)
                found=False
                for t in rt.iter(W+'t'):
                    if t.text and old in t.text:
                        t.text=t.text.replace(old,new);found=True;break
                assert found,old
                raw=etree.tostring(rt,xml_declaration=True,encoding='UTF-8',standalone=True)
            zo.writestr(meta,raw)

def run():
    names=[]
    def check(x,yes):
        if not yes:raise AssertionError(x)
        names.append(x)
    with tempfile.TemporaryDirectory() as temp:
        t=Path(temp);s=t/'source.docx'
        d=Document();d.add_paragraph('Title of scientific manuscript')
        d.add_paragraph('In our analysis, growth was lower during 1982 to 2020 (Smith et al., 2021) across the network.')
        d.add_paragraph('Evidence from Smith et al. (2022) agrees with [5] in several sites.')
        for vendor,code in [('ZOTERO','ADDIN ZOTERO_ITEM CSL_CITATION {"citationItems":[]}'),
                            ('ENDNOTE','ADDIN EN.CITE <EndNote/>'),
                            ('NOTEEXPRESS','ADDIN NE.Ref.{E5BD567E-8E1E-44C5-B413-533212235384}'),
                            ('MENDELEY','ADDIN CSL_CITATION {"citationID":"x"}'),
                            ('WORD','CITATION Smith\\l 1033')]:
            p=d.add_paragraph(f'{vendor} shows growth during 1982 to 2020 ')
            add_field(p,code,'(Jones et al., 2018)')
            p.add_run(' and recovered later.')
        d.add_paragraph('References')
        d.add_paragraph('Smith, A. 2021. Sample paper. Ecology 10:100-105.')
        d.add_paragraph('Jones, B. 2018. Another paper. Nature 12:10-20.')
        d.save(s)
        tr=t/'tr.docx';cl=t/'cl.docx';log=t/'log.json'
        modify(s,[{'before':'during 1982 to 2020','after':'from 1982 to 2020','paragraph_index':1}],tr,cl,log)
        check('PLAIN_AUTHOR_YEAR_ADJACENT_EDIT_ALLOWED',audit_pair(s,tr,cl)['status']=='PASS')
        check('REFERENCES_VERBATIM_AFTER_NORMAL_EDIT',audit_view(s,cl)['status']=='PASS')
        for index,vendor in enumerate(['ZOTERO','ENDNOTE','NOTEEXPRESS','MENDELEY','WORD'],start=3):
            b=t/(vendor+'_tr.docx');c=t/(vendor+'_cl.docx');l=t/(vendor+'_log.json')
            modify(s,[{'before':'during 1982 to 2020','after':'from 1982 to 2020','paragraph_index':index}],b,c,l)
            check(vendor+'_ADJACENT_PROSE_EDIT_ALLOWED',audit_pair(s,b,c)['status']=='PASS')
            try:
                modify(s,[{'before':'(Jones et al., 2018)','after':'(Taylor et al., 2018)', 'paragraph_index':index}],
                       t/'blocked-tr.docx',t/'blocked-cl.docx',t/'blocked.json')
                raise AssertionError(vendor+'_FIELD_EDIT_NOT_BLOCKED')
            except UnsafeEdit:pass
            check(vendor+'_FIELD_RESULT_EDIT_BLOCKED',True)
        def reject(before,after,idx,label):
            try:
                modify(s,[{'before':before,'after':after,'paragraph_index':idx}],t/'refuse1.docx',t/'refuse2.docx',t/'refuse.json')
                raise AssertionError(label)
            except UnsafeEdit:check(label,True)
        reject('Smith et al., 2021','Taylor et al., 2021',1,'PLAIN_AUTHOR_YEAR_CANNOT_CHANGE')
        reject('Smith et al. (2022)','Taylor et al. (2022)',2,'NARRATIVE_CITATION_CANNOT_CHANGE')
        reject('[5]','(5)',2,'NUMERIC_CITATION_CANNOT_CHANGE')
        reject('Sample paper','Improved paper',9,'REFERENCE_LIST_CANNOT_CHANGE')
        tamper(cl,t/'tamper-cite.docx','Smith et al., 2021','Jones et al., 2021')
        check('ALTERED_PLAIN_CITATION_CAUGHT_BY_OUTPUT_AUDIT',audit_view(s,t/'tamper-cite.docx')['status']=='BLOCK')
        tamper(cl,t/'tamper-refs.docx','Sample paper','Corrupted paper')
        check('ALTERED_REFERENCE_ENTRY_CAUGHT_BY_OUTPUT_AUDIT',audit_view(s,t/'tamper-refs.docx')['status']=='BLOCK')
        tamper(cl,t/'tamper-field.docx','Jones et al., 2018','Taylor et al., 2018')
        check('ALTERED_FIELD_DISPLAY_CAUGHT_BY_OUTPUT_AUDIT',audit_view(s,t/'tamper-field.docx')['status']=='BLOCK')
        # Compare real user's NoteExpress file with and without a legal minor edit.
        real=Path('/mnt/data/Canary_Manuscript.docx')
        if real.exists():
            with zipfile.ZipFile(real) as z:
                doc=parse(z.read('word/document.xml'))
                assert any('NE.Ref.' in (node.text or '') for node in doc.iter(W+'instrText'))
            check('USER_MANUSCRIPT_NOTEEXPRESS_NE_REF_IDENTIFIED',True)
            rb=t/'real-tr.docx';rc=t/'real-cl.docx';rl=t/'real.json'
            modify(real,[{'before':'but descriptive relationships','after':'yet descriptive relationships'}],rb,rc,rl)
            check('USER_MANUSCRIPT_NATIVE_NOTEEXPRESS_FIELDS_PRESERVED',audit_pair(real,rb,rc)['status']=='PASS')
            try:
                with zipfile.ZipFile(real) as z:r=manifest(parse(z.read('word/document.xml')))
                idx=next(x['i'] for x in r if '(Pimm,1984;' in x['text'])
                modify(real,[{'before':'Pimm,1984','after':'Smith,1984','paragraph_index':idx}],t/'bad-tr.docx',t/'bad-cl.docx',t/'bad.json')
                raise AssertionError('MODIFY_REAL_NOTEEXPRESS_FIELD')
            except UnsafeEdit:check('USER_MANUSCRIPT_NOTEEXPRESS_DIRECT_CHANGE_BLOCKED',True)
    print('CITATION PROTECTION:',len(names),'PASS:',', '.join(names))
if __name__=='__main__':run()
