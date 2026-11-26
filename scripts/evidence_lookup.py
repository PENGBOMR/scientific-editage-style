#!/usr/bin/env python3
"""Retrieve A-class editorial examples, atomic word edits, 448 comments, and quarantine warnings (V4.0).

Supports:
- Default / --full: searches sentence pairs (shortlist 360 or full 2075) for backward compatibility.
- --atomic: searches 7,007 cleaned pure-Editage word-boundary atomic edits (A_atomic_word_edits_cleaned.csv)
  and flags any matching quarantined anti-rule edits (A_quarantined_questionable_edits.csv).
- --comments: searches 448 anchored Editage editor comments (A_editage_comments_448.csv).
"""
from __future__ import annotations
import argparse
import csv
import json
import re
from pathlib import Path
from difflib import SequenceMatcher

ROOT = Path(__file__).resolve().parents[1]


def lookup(query: str, limit: int = 5, full: bool = False):
    fn = 'A_sentence_pairs.csv' if full else 'A_micro_edit_shortlist_360_unreviewed.csv'
    path = ROOT / 'evidence' / fn
    q = re.sub(r'\s+', ' ', query).strip().casefold()
    qwords = set(re.findall(r'[a-z]+', q))
    matches = []
    with path.open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            old = re.sub(r'\s+', ' ', row['old']).strip()
            new = re.sub(r'\s+', ' ', row['new']).strip()
            old_l = old.lower()
            words = set(re.findall(r'[a-z]+', old_l))
            if not qwords:
                score = 0
            else:
                coverage = len(qwords & words) / len(qwords)
                exact = 1 if q in old_l else 0
                score = coverage + 0.8 * exact + 0.15 * SequenceMatcher(None, q, old_l[:min(150, len(old_l))]).ratio()
            if score >= 0.6:
                matches.append({
                    'score': round(score, 3),
                    'file': row['file'],
                    'paragraph': row['paragraph'],
                    'categories': row.get('categories', ''),
                    'old': old,
                    'new': new,
                    'status': 'AUTO_ALIGNED_NOT_MANUALLY_VERIFIED',
                })
    return sorted(matches, key=lambda x: (-x['score'], -float(x.get('score', 0))))[:limit]


def lookup_atomic(query: str, limit: int = 8):
    clean_p = ROOT / 'evidence' / 'A_atomic_word_edits_cleaned.csv'
    quar_p = ROOT / 'evidence' / 'A_quarantined_questionable_edits.csv'
    q = re.sub(r'\s+', ' ', query).strip().casefold()
    hits = []
    warnings = []
    if clean_p.exists():
        with clean_p.open(encoding='utf-8-sig', newline='') as f:
            for row in csv.DictReader(f):
                wb = row['word_before'].strip()
                wa = row['word_after'].strip()
                ctx = (row['left_context'] + ' ' + wb + ' ' + row['right_context']).lower()
                if q == wb.lower() or q == wa.lower() or (len(q) >= 3 and q in ctx):
                    exact = 2.0 if q == wb.lower() else (1.5 if q in wb.lower() else 0.8)
                    hits.append({
                        'score': exact,
                        'tier': row['tier'],
                        'operation': row['operation'],
                        'word_before': wb,
                        'word_after': wa,
                        'context_before': f"...{row['left_context']}[{wb}]{row['right_context']}...",
                        'file': row['file'],
                        'para_index': row['para_index'],
                    })
    if quar_p.exists():
        with quar_p.open(encoding='utf-8-sig', newline='') as f:
            for row in csv.DictReader(f):
                wb = row['word_before'].strip()
                wa = row['word_after'].strip()
                if q and (q == wb.lower() or q == wa.lower() or (len(q) >= 4 and (q in wb.lower() or q in wa.lower()))):
                    warnings.append({
                        'operation': row['operation'],
                        'word_before': wb,
                        'word_after': wa,
                        'note': row['note'],
                        'file': row['file'],
                    })
    hits.sort(key=lambda x: -x['score'])
    return hits[:limit], warnings[:5]


def lookup_comments(query: str, limit: int = 5):
    comm_p = ROOT / 'evidence' / 'A_editage_comments_448.csv'
    if not comm_p.exists():
        return []
    q = re.sub(r'\s+', ' ', query).strip().casefold()
    out = []
    with comm_p.open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            ct = row['comment_text']
            if q in ct.lower() or q in row['category'].lower():
                out.append({
                    'file': row['file'],
                    'comment_id': row['comment_id'],
                    'category': row['category'],
                    'v4_routing': row['v4_routing'],
                    'comment_text': ct,
                    'para_before_excerpt': row['para_before_excerpt'],
                })
                if len(out) >= limit:
                    break
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument('phrase')
    p.add_argument('--limit', type=int, default=5)
    p.add_argument('--full', action='store_true', help='Search all 2075 candidate alignments')
    p.add_argument('--atomic', action='store_true', help='Search 7007 cleaned word-scale atomic edits + anti-rule warnings')
    p.add_argument('--comments', action='store_true', help='Search 448 Editage editor comments')
    p.add_argument('--out')
    a = p.parse_args()
    lim = min(20, max(1, a.limit))
    r = {
        'phrase': a.phrase,
        'source_index': '2075 machine-aligned candidates' if a.full else '360 micro shortlist, unreviewed',
        'warning': 'Examples must be verified in source DOCX before promoting to an editorial rule',
        'matches': lookup(a.phrase, lim, a.full),
    }
    if a.atomic:
        atomic_hits, quar_warn = lookup_atomic(a.phrase, lim)
        r['atomic_word_edits'] = atomic_hits
        r['quarantined_anti_rule_warnings'] = quar_warn
    if a.comments:
        r['editor_comments'] = lookup_comments(a.phrase, lim)
    txt = json.dumps(r, ensure_ascii=False, indent=2)
    if a.out:
        Path(a.out).write_text(txt, encoding='utf-8')
    print(txt)


if __name__ == '__main__':
    main()
