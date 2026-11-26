#!/usr/bin/env python3
"""V2.1/V3.1 strict 'words only' format preservation regression tests."""
import sys, json, tempfile, zipfile
from pathlib import Path
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_LINE_SPACING
from lxml import etree
from format_protection import audit, audit_pair
from micro_redline import modify

W='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'

def rewrite_part(source,destination,part,mutator):
    with zipfile.ZipFile(source) as zs,zipfile.ZipFile(destination,'w') as zo:
        for meta in zs.infolist():
            buf=zs.read(meta.filename)
            if meta.filename==part:
                rt=etree.fromstring(buf)
                mutator(rt)
                buf=etree.tostring(rt,encoding='UTF-8',xml_declaration=True)
            zo.writestr(meta,buf)

def run():
    names=[]
    def check(name,yes):
        if not yes:raise AssertionError(name)
        names.append(name)
    with tempfile.TemporaryDirectory() as td:
        td=Path(td)
        src=td/'source.docx'
        d=Document();st=d.styles['Normal'];st.font.name='Times New Roman';st.font.size=Pt(11)
        sec=d.sections[0];sec.top_margin=Cm(2.2);sec.bottom_margin=Cm(2.6)
        d.add_paragraph('A scientific manuscript title')
        d.add_paragraph('Authors and affiliations must remain')
        p=d.add_paragraph('This result was observed during 1982 to 2020. ')
        p.paragraph_format.space_before=Pt(7);p.paragraph_format.space_after=Pt(8)
        p.paragraph_format.line_spacing=1.37
        p.add_run('Statistically precise text.').bold=True
        d.add_paragraph('Another paragraph, preserved verbatim.')
        table=d.add_table(rows=2,cols=2)
        table.cell(0,0).text='Treatment';table.cell(0,1).text='Result'
        table.cell(1,0).text='Control';table.cell(1,1).text='0.691'
        d.add_paragraph('References remain in place.')
        d.save(src)
        tr=td/'tracked.docx';cl=td/'clean.docx';lg=td/'log.json'
        modify(src,[{'before':'during 1982 to 2020','after':'from 1982 to 2020','paragraph_index':2,'reason':'preposition'}],tr,cl,lg)
        check('TRACKED_ALL_FORMAT_AND_STRUCTURE_PROTECTED',audit(src,tr,'tracked')['status']=='PASS')
        check('CLEAN_ALL_FORMAT_AND_STRUCTURE_PROTECTED',audit(src,cl,'clean')['status']=='PASS')
        check('TRACKED_CLEAN_SAME_ACCEPTED_TEXT_STYLES',audit_pair(src,tr,cl)['status']=='PASS')
        check('TEXT_WAS_CHANGED',Document(cl).paragraphs[2].text.startswith('This result was observed from'))
        def font(root):
            n=root.find('.//'+W+'sz');n.set(W+'val','36')
        rewrite_part(cl,td/'font.docx','word/styles.xml',font)
        check('CHANGED_DEFAULT_FONT_SIZE_BLOCKED',audit(src,td/'font.docx')['status']=='BLOCK')
        def paragraphs(root):
            ppr=root.find('.//'+W+'pPr')
            assert ppr is not None
            spacing=etree.SubElement(ppr,W+'spacing');spacing.set(W+'before','400')
        rewrite_part(cl,td/'paragraphs.docx','word/document.xml',paragraphs)
        check('CHANGED_PARAGRAPH_SPACING_BLOCKED',audit(src,td/'paragraphs.docx')['status']=='BLOCK')
        def geometry(root):
            n=root.find('.//'+W+'pgMar');n.set(W+'top','2000')
        rewrite_part(cl,td/'margins.docx','word/document.xml',geometry)
        check('CHANGED_PAGE_MARGINS_BLOCKED',audit(src,td/'margins.docx')['status']=='BLOCK')
        def run_style(root):
            p=root.findall('.//'+W+'p')[2]
            r=next(r for r in p.findall(W+'r') if r.find(W+'t') is not None and r.find(W+'t').text)
            pr=r.find(W+'rPr')
            if pr is None:pr=etree.Element(W+'rPr');r.insert(0,pr)
            b=etree.SubElement(pr,W+'b');b.set(W+'val','1')
        rewrite_part(cl,td/'run-style.docx','word/document.xml',run_style)
        check('CHANGED_SURVIVING_RUN_STYLE_BLOCKED',audit(src,td/'run-style.docx')['status']=='BLOCK')
        def table_structure(root):
            row=root.find('.//'+W+'tr')
            row.getparent().remove(row)
        rewrite_part(cl,td/'table.docx','word/document.xml',table_structure)
        check('CHANGED_TABLE_BLOCKED',audit(src,td/'table.docx')['status']=='BLOCK')
        def old_text(root):
            p=root.find('.//'+W+'p')
            for ch in list(p):
                if ch.tag==W+'r':p.remove(ch)
        rewrite_part(cl,td/'missing-title.docx','word/document.xml',old_text)
        check('TITLE_DELETION_BLOCKED',audit(src,td/'missing-title.docx')['status']=='BLOCK')
        # Real complex 38-page manuscript with fields/math/drawings.
        real=Path('/mnt/data/Canary_Manuscript.docx')
        if real.exists():
            rt=td/'real-tracked.docx';rc=td/'real-clean.docx';rl=td/'real-log.json'
            modify(real,[{'before':'but descriptive relationships','after':'yet descriptive relationships','reason':'minimal link edit'}],rt,rc,rl)
            check('REAL_MANUSCRIPT_EQUATIONS_IMAGES_FIELDS_SURVIVE',audit_pair(real,rt,rc)['status']=='PASS')
    print('PROTECTION GATE:',len(names),'PASSED:',', '.join(names))
if __name__=='__main__':run()
