#!/usr/bin/env python3
"""Extract auditable tracked changes from DOCX. Does not edit source files.
Requires Python >=3.10 and lxml. Before = reject all surviving revisions, not
necessarily the historically first author submission. Intermediate = accept
configured editorial authors, reject other tracked authors. Paragraph marks and
layout are inventoried, not silently merged into a falsely reconstructed document.
"""
from __future__ import annotations
import argparse, csv, difflib, hashlib, json, re
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile, BadZipFile
from lxml import etree as ET

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
M = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
NS = {'w': W, 'm': M}
TEXT_REVS = {'ins', 'del', 'moveFrom', 'moveTo'}
STRUCT_REVS = {'cellIns', 'cellDel', 'cellMerge', 'numberingChange'}
TOKEN = re.compile(r"\w+(?:[’']\w+)*|[^\w\s]", re.UNICODE)

def local(e):
    return ET.QName(e).localname if isinstance(e.tag, str) else ''

def wa(e, name):
    return e.get('{'+W+'}'+name, '')

def is_rev(e):
    return isinstance(e.tag, str) and e.tag.startswith('{'+W+'}') and (local(e) in TEXT_REVS | STRUCT_REVS or local(e).endswith('PrChange'))

def is_text_wrapper(e):
    return e.tag in {'{'+W+'}'+t for t in TEXT_REVS} and local(e.getparent()) not in {'rPr', 'pPr', 'trPr', 'tcPr'}

def decision(e, mode, authors):
    accepted = mode == 'after' or (mode == 'editor' and wa(e, 'author') in authors)
    return accepted if local(e) in {'ins', 'moveTo'} else not accepted

def text_of(element, mode='after', authors=frozenset({'Author','作者'}), raw=False):
    """Namespace-aware text projection. No OCR; field instructions excluded.
    OMML text is linearized for search only; the full equation XML is exported.
    Nested w:p is a separate record, not duplicated in its containing paragraph.
    """
    def walk(e, root=False):
        if not isinstance(e.tag,str): return ''
        t=local(e)
        if not root and e.tag == '{'+W+'}p': return ''
        if e.tag.startswith('{'+W+'}') and (t in {'pPr','rPr','tblPr','trPr','tcPr','instrText','delInstrText'} or t.endswith('PrChange')): return ''
        if is_text_wrapper(e) and not raw and not decision(e,mode,authors): return ''
        if e.tag in {'{'+W+'}t','{'+W+'}delText','{'+M+'}t'}: return e.text or ''
        if e.tag == '{'+W+'}tab': return '\t'
        if e.tag in {'{'+W+'}br','{'+W+'}cr'}: return '\n'
        if e.tag == '{'+W+'}noBreakHyphen': return '\u2011'
        if e.tag == '{'+W+'}softHyphen': return '\u00ad'
        if e.tag in {'{'+W+'}footnoteReference','{'+W+'}endnoteReference'}: return '[NOTE:'+wa(e,'id')+']'
        if e.tag == '{'+W+'}sym': return '[SYMBOL:'+wa(e,'font')+':'+wa(e,'char')+']'
        if t == 'AlternateContent':
            choices=[c for c in e if local(c)=='Choice']; fall=[c for c in e if local(c)=='Fallback']
            return walk((choices or fall)[0]) if choices or fall else ''
        return ''.join(walk(c) for c in e)
    # Honor wrappers outside the paragraph, where present.
    if not raw:
        for a in element.iterancestors():
            if is_text_wrapper(a) and not decision(a,mode,authors):return ''
    return walk(element,True)

def dump(path, obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')

def jsonl(path, rows):
    with path.open('w',encoding='utf-8') as f:
        for row in rows:f.write(json.dumps(row,ensure_ascii=False)+'\n')

def csvout(path,rows,fields=None):
    fields=fields or (list(rows[0]) if rows else [])
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader()
        for r in rows:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in r.items()})

def word_count(s):return len(re.findall(r"[A-Za-z]+(?:[-’'][A-Za-z]+)*|\d+(?:[.,]\d+)*",s))

def edits(before,after):
    # Word/punctuation token alignment with exact character offsets. Whitespace-only
    # changes are recorded separately; raw XML remains authoritative for all runs.
    a=list(TOKEN.finditer(before));b=list(TOKEN.finditer(after))
    sm=difflib.SequenceMatcher(None,[x.group() for x in a],[x.group() for x in b],autojunk=False)
    result=[]
    for op,i,j,k,l in sm.get_opcodes():
        if op=='equal':continue
        s=a[i].start() if i<len(a) else len(before);e=a[j-1].end() if j>i else s
        u=b[k].start() if k<len(b) else len(after);v=b[l-1].end() if l>k else u
        result.append({'operation':op,'before_start':s,'before_end':e,'after_start':u,'after_end':v,'deleted_span':before[s:e],'inserted_span':after[u:v]})
    if not result and before!=after:
        result=[{'operation':'whitespace','before_start':0,'before_end':len(before),'after_start':0,'after_end':len(after),'deleted_span':before,'inserted_span':after}]
    return result

def numeric_tokens(s):
    # Screening only: superscript flattening, equation indices and repeated numbers
    # can trigger a review. Never a licence to correct or remove values.
    return Counter(re.findall(r'(?<!\w)[−-]?\d[\d,]*(?:\.\d+)?(?:[eE][+-]?\d+)?',s))

def section_of(text, old):
    t=text.strip()
    if t.startswith('Abstract'):return ('Abstract','Abstract')
    if t.lower().startswith('highlights'):return ('Highlights','Highlights')
    if t.lower().startswith('abbreviation'):return ('Abbreviations',t)
    if re.match(r'^Keywords\s*:',t,re.I):return ('Keywords','Keywords')
    if re.match(r'^(?:[0-9]+[. ]+)?References\s*:?[ ]*$',t,re.I):return ('References','References')
    if old[0]=='References' and not re.match(r'^(?:Fig(?:ure)?\.?|Table)\s*\d',t):return old
    if len(t)<180 and re.match(r'^\d(?:\.\d+)*[. ]\s*[A-Za-z]',t):
        n=t.split()[0].rstrip('.')
        first=n.split('.')[0]
        sec={'1':'Introduction','2':'Methods','3':'Results','4':'Discussion','5':'Conclusions'}.get(first,old[0])
        return (sec,t)
    if re.match(r'^(?:Fig(?:ure)?\.?|Table)\s*\d',t) and old[0] in {'References','Captions','Tables'}:
        return ('Captions' if re.match(r'^Fig',t) else 'Tables',t[:100])
    return old

def parse_document(path,docid,authors):
    pars=[];rawrevs=[];comments=[];maths=[];parts=[];counts=Counter();author_counts=defaultdict(Counter)
    with ZipFile(path) as z:
        xmlparts=[n for n in z.namelist() if n.startswith('word/') and n.endswith('.xml')]
        mainroot=None
        for part in xmlparts:
            root=ET.fromstring(z.read(part),ET.XMLParser(resolve_entities=False,no_network=True))
            if part=='word/document.xml':mainroot=root
            # Inventory every XML part, including formatting revisions not in body.
            pc=Counter(); tree=root.getroottree();nodes=[]
            for e in root.iter():
                if is_rev(e):
                    t=local(e);counts[t]+=1;pc[t]+=1;author_counts[wa(e,'author')][t]+=1
                    rawrevs.append({'event_id':f'{docid}:R{len(rawrevs)+1:05d}','document_id':docid,'part':part,
                        'xml_id':wa(e,'id'),'type':t,'author':wa(e,'author'),'date':wa(e,'date'),
                        'is_text_wrapper':is_text_wrapper(e),'xml_path':tree.getpath(e),
                        'ancestor_revisions':[{'type':local(a),'id':wa(a,'id'),'author':wa(a,'author')} for a in e.iterancestors() if is_rev(a)],
                        'raw_text':text_of(e,raw=True),'xml':ET.tostring(e,encoding='unicode',with_tail=False)})
            if pc:parts.append({'part':part,'counts':dict(pc)})
        assert mainroot is not None
        plist=mainroot.findall('.//w:p',NS); pids={id(p):i for i,p in enumerate(plist,1)}
        tree=mainroot.getroottree();section=('Front matter','Front matter')
        for i,p in enumerate(plist,1):
            before=text_of(p,'before',authors); mid=text_of(p,'editor',authors); after=text_of(p,'after',authors)
            in_table=any(a.tag=='{'+W+'}tc' for a in p.iterancestors())
            section=section_of(mid or before or after,section) if not in_table else section
            current=('Tables','table cell') if in_table else section
            if i==1:current=('Title','Title')
            rnodes=[e for e in p.iter() if is_rev(e)]
            flags=[]
            if any(not is_text_wrapper(e) and local(e) in TEXT_REVS for e in rnodes):flags.append('paragraph_or_structural_mark_revision')
            if any(any(is_text_wrapper(a) for a in e.iterancestors()) for e in rnodes):flags.append('nested_revision')
            if p.find('.//m:oMath',NS) is not None:flags.append('math_linearization_for_search_only')
            if p.find('.//w:object',NS) is not None:flags.append('embedded_object_requires_visual_review')
            if p.find('.//w:drawing',NS) is not None or p.find('.//w:pict',NS) is not None:flags.append('drawing_not_transcribed')
            if re.search(r'\[SYMBOL:',before+after):flags.append('legacy_symbol_requires_visual_review')
            row={'revision_id':f'{docid}:P{i:04d}','document_id':docid,'source_document':path.name,
                'part':'word/document.xml','paragraph_index':i,'xml_path':tree.getpath(p),'section':current[0],'subsection':current[1],
                'sentence_index':None,'original_text':before,'edited_text':mid,'all_accepted_text':after,
                'editor_authors':sorted(authors),'revision_authors':sorted(set(wa(e,'author') for e in rnodes)),
                'revision_xml_ids':[wa(e,'id') for e in rnodes],'raw_revision_count':len(rnodes),
                'changed_by_editor_projection':before!=mid,'changed_after_all':before!=after,
                'secondary_stage_changes':mid!=after,'in_table':in_table,'flags':flags,
                'words_before':word_count(before),'words_edited':word_count(mid),
                'edit_distance':None,'edit_distance_definition':'not computed; char similarity is supplied separately',
                'character_similarity':difflib.SequenceMatcher(None,before,mid,autojunk=False).ratio(),
                'change_type':[],'scientific_entity_involved':sorted(set(re.findall(r'\b(?:SOC|SOCD|TN|TND|BD|RF|RMSE|SSP\d+|BCmax|Cpot)\b',before+' '+mid))),
                'confidence':'XML projection; not linguistic validation','notes':'Original means reject surviving changes; not necessarily first author manuscript.',
                'numeric_multiset_changed':numeric_tokens(before)!=numeric_tokens(mid)}
            row['changes']=edits(before,mid)
            row['secondary_changes']=edits(mid,after) if mid!=after else []
            row['deleted_span']=[c['deleted_span'] for c in row['changes'] if c['deleted_span']]
            row['inserted_span']=[c['inserted_span'] for c in row['changes'] if c['inserted_span']]
            pars.append(row)
            for j,e in enumerate(p.findall('.//m:oMath',NS),1):
                xml=ET.tostring(e,encoding='unicode',with_tail=False)
                maths.append({'equation_id':row['revision_id']+f':M{j}','paragraph_id':row['revision_id'],'xml':xml,'sha256':hashlib.sha256(xml.encode()).hexdigest(),'search_text':text_of(e,'after',authors)})
        for i,r in enumerate(pars):
            r['local_context']={'previous_paragraph':pars[i-1]['edited_text'] if i else '', 'next_paragraph':pars[i+1]['edited_text'] if i+1<len(pars) else ''}
        # Comment endpoints are physical paragraph anchors. Multiline spans are
        # preserved as endpoint IDs; body text is not a substitute for anchoring.
        anchors=defaultdict(lambda:defaultdict(list))
        for i,p in enumerate(plist,1):
            for kind in ['commentRangeStart','commentRangeEnd','commentReference']:
                for e in p.findall('.//w:'+kind,NS):anchors[wa(e,'id')][kind].append(f'{docid}:P{i:04d}')
        if 'word/comments.xml' in z.namelist():
            cr=ET.fromstring(z.read('word/comments.xml'))
            for c in cr.findall('./w:comment',NS):
                text='\n'.join(text_of(p,'after',authors) for p in c.findall('.//w:p',NS))
                comments.append({'comment_id':docid+':C'+wa(c,'id'),'xml_id':wa(c,'id'),'author':wa(c,'author'),'date':wa(c,'date'),
                    'text':text,'anchors':dict(anchors.get(wa(c,'id'),{})),'xml':ET.tostring(c,encoding='unicode',with_tail=False)})
        comment_sidecars={n:z.read(n).decode('utf-8') for n in z.namelist() if re.match(r'word/(?:commentsExtended|commentsIds|commentsExtensible|people)\.xml$',n)}
        artifacts={'comment_sidecars':comment_sidecars,'maths':maths}
    profile={'document_id':docid,'source_document':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
        'revision_counts':dict(counts),'authors':{a:dict(v) for a,v in author_counts.items()},'revision_parts':parts,
        'paragraphs':len(pars),'nonempty_paragraphs':sum(bool(p['original_text'].strip() or p['all_accepted_text'].strip()) for p in pars),
        'editor_changed_paragraphs':sum(p['changed_by_editor_projection'] for p in pars),
        'all_changed_paragraphs':sum(p['changed_after_all'] for p in pars),
        'secondary_changed_paragraphs':sum(p['secondary_stage_changes'] for p in pars),
        'text_wrapper_nodes':sum(e['is_text_wrapper'] for e in rawrevs),
        'structural_ins_del_nodes':sum(e['type'] in TEXT_REVS and not e['is_text_wrapper'] for e in rawrevs),
        'comments':len(comments),'math_objects':len(maths),
        'words_before':sum(p['words_before'] for p in pars),'words_edited':sum(p['words_edited'] for p in pars),
        'nonempty_dates':sorted(set(e['date'] for e in rawrevs if e['date'])),
        'unresolved_comment_anchor_ids':sorted(set(anchors)-{c['xml_id'] for c in comments})}
    return pars,rawrevs,comments,profile,artifacts

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input-dir',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    files=list(args.input_dir.glob('*.docx'))
    if not files:ap.error('No .docx files found')
    files.sort(key=lambda f: f.name)
    allpars=[];events=[];com=[];profiles=[];maths=[]
    for i,f in enumerate(files):
        docid=chr(65+i) if i<26 else 'D'+str(i+1)
        try:p,e,c,prof,art=parse_document(f,docid,frozenset({'Author','作者'}))
        except (BadZipFile,ET.XMLSyntaxError,AssertionError) as ex:raise RuntimeError(f'Cannot parse {f}: {ex}') from ex
        allpars+=p;events+=e;com+=c;profiles.append(prof);maths+=art['maths']
        dump(args.out/f'{docid}_comment_sidecars.json',art['comment_sidecars'])
    jsonl(args.out/'all_paragraphs.jsonl',allpars)
    changed=[p for p in allpars if p['raw_revision_count'] or p['changed_after_all']]
    jsonl(args.out/'revision_pairs.jsonl',changed);csvout(args.out/'revision_pairs.csv',changed)
    jsonl(args.out/'raw_revision_events.jsonl',events);dump(args.out/'profiles.json',profiles)
    jsonl(args.out/'comments.jsonl',com);jsonl(args.out/'equations.jsonl',maths)
    local_events=[]
    for p in allpars:
        for i,c in enumerate(p['changes'],1):
            local_events.append({'edit_id':p['revision_id']+f':E{i:03d}','paragraph_id':p['revision_id'],'document_id':p['document_id'],'section':p['section'],**c,
                'before_context':p['original_text'][max(0,c['before_start']-90):c['before_end']+90],
                'after_context':p['edited_text'][max(0,c['after_start']-90):c['after_end']+90]})
    jsonl(args.out/'local_edit_spans.jsonl',local_events);csvout(args.out/'local_edit_spans.csv',local_events)
    stats=[]
    for doc in profiles:
        for sec in sorted(set(p['section'] for p in allpars if p['document_id']==doc['document_id'])):
            ps=[p for p in allpars if p['document_id']==doc['document_id'] and p['section']==sec and (p['original_text'].strip() or p['edited_text'].strip())]
            edits_n=sum(len(p['changes']) for p in ps);words=sum(p['words_before'] for p in ps)
            stats.append({'document_id':doc['document_id'],'section':sec,'nonempty_paragraphs':len(ps),'changed_paragraphs':sum(p['changed_by_editor_projection'] for p in ps),'words_before':words,'words_after':sum(p['words_edited'] for p in ps),'aligned_edits':edits_n,'edits_per_1000_original_words':round(edits_n/words*1000,2) if words else None})
    csvout(args.out/'section_density.csv',stats)
    print(json.dumps({'documents':profiles,'paragraph_pairs':len(changed),'raw_revisions':len(events),'aligned_local_edits':len(local_events),'comments':len(com)},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
