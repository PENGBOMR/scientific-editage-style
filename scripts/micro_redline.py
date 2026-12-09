#!/usr/bin/env python3
"""Create real word-boundary Word revision marks (<w:del>/<w:ins>) from verified edits.

V4.1 Word-Scale Engine:
- Uses Unicode-lossless word/token-boundary diffing via word_scale_policy.py
  (never drops Greek/superscript/CJK characters and never slices mid-word).
- Uses shared ooxml_projection.py so nested textbox paragraphs never shift
  character offsets relative to reference_protection.py or format_protection.py.
- Isolates immutable containers (w:hyperlink, w:sdt, w:fldSimple, m:oMath,
  m:oMathPara, w:smartTag) and complex fields (w:fldChar) as read-only chunks,
  allowing safe edits to ordinary text runs outside them.
- Prevents superscript/italic format bleed on pure insertions, blocks
  invisible-only ghost revisions, checks numbers + math/statistical operators,
  validates overlaps in original paragraph coordinates, and enforces atomic
  word-span caps in BOTH COARSE (<= 6 words/op) and FINE (<= 10 words/op).

Usage:
  python scripts/micro_redline.py manuscript.docx edits.json \\
    --tracked out_tracked.docx --clean out_clean.docx --log out_edits.json \\
    [--mode COARSE|FINE|L1|L2|L3] [--on-unsafe block|query]
"""
from __future__ import annotations

import argparse
from copy import copy, deepcopy
from datetime import datetime, timezone
from difflib import SequenceMatcher
import json
from pathlib import Path
import sys
import zipfile
from lxml import etree

from ooxml_projection import (
    URI as W,
    NS,
    is_plain_run,
    own_elements,
    own_text_nodes,
    para_text,
    run_has_special_format,
)
from word_scale_policy import (
    MAX_ATOMIC_WORDS as MODE_MAX_OP_WORDS,
    REDLINE_MIN_SIM as MODE_MIN_SIM,
    count_words_in_span,
    is_invisible_only_diff,
    normalize_typography,
    same_numbers_and_operators,
    tokenize_with_offsets,
    word_level_opcodes,
)

XML = "http://www.w3.org/XML/1998/namespace"
M_URI = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def q(t: str) -> str:
    return "{" + W + "}" + t


def mq(t: str) -> str:
    return "{" + M_URI + "}" + t


class UnsafeEdit(Exception):
    pass


def run_text(r) -> str:
    elems = [ch for ch in r if ch.tag != q("rPr")]
    if not elems or not all(ch.tag == q("t") for ch in elems):
        raise UnsafeEdit("Run includes non-text elements (field, drawing, tab, break, lastRenderedPageBreak or unsupported markup)")
    return "".join(el.text or "" for el in elems)


def run_style(r) -> bytes:
    pr = r.find("w:rPr", namespaces=NS)
    return etree.tostring(pr, method="c14n") if pr is not None else b""


def clone_run(r, text: str, deletion: bool = False):
    rn = etree.Element(q("r"), attrib=dict(r.attrib))
    rpr = r.find("w:rPr", namespaces=NS)
    if rpr is not None:
        rn.append(deepcopy(rpr))
    t = etree.SubElement(rn, q("delText" if deletion else "t"))
    t.text = text
    if text[:1].isspace() or text[-1:].isspace():
        t.set("{" + XML + "}space", "preserve")
    return rn


def tracker(tag: str, id_: int, run, author: str, when: str):
    node = etree.Element(q(tag))
    node.set(q("id"), str(id_))
    node.set(q("author"), author)
    node.set(q("date"), when)
    node.append(run)
    return node


def direct_runs(p):
    """Project direct children of p into (elem, text, is_plain, is_zero_len_immutable).

    - Ordinary w:r outside complex fields with only w:rPr/w:t children: is_plain=True.
    - Runs inside complex Word fields (w:fldChar begin..end), runs with non-text
      elements (lastRenderedPageBreak, tab, br, drawing, softHyphen), w:ins/w:del,
      and inline containers (w:hyperlink, w:sdt, w:fldSimple, w:smartTag,
      m:oMath, m:oMathPara): is_plain=False (preserved untouched).
    """
    metadata_tags = {
        q("pPr"),
        q("bookmarkStart"),
        q("bookmarkEnd"),
        q("commentRangeStart"),
        q("commentRangeEnd"),
        q("proofErr"),
        q("permStart"),
        q("permEnd"),
    }
    immutable_containers = {
        q("hyperlink"),
        q("sdt"),
        q("fldSimple"),
        q("smartTag"),
        mq("oMath"),
        mq("oMathPara"),
    }
    ok = metadata_tags | immutable_containers | {q("r"), q("ins"), q("del")}
    unsupported = [ch.tag.rsplit("}", 1)[-1] for ch in p if ch.tag not in ok]
    if unsupported:
        raise UnsafeEdit("Unsupported child node(s): " + ",".join(unsupported))

    chunks = []
    field_depth = 0
    for ch in p:
        if ch.tag in metadata_tags:
            continue
        if ch.tag == q("r"):
            # Track complex field depth across this run's own elements
            has_fld = False
            start_depth = field_depth
            for sub in own_elements(ch):
                if sub.tag == q("fldChar"):
                    has_fld = True
                    ft = sub.get(q("fldCharType"))
                    if ft == "begin":
                        field_depth += 1
                    elif ft == "end":
                        field_depth = max(0, field_depth - 1)
            in_field = has_fld or start_depth > 0 or field_depth > 0
            txt = "".join(n.text or "" for n in own_text_nodes(ch, include_del=False))
            plain = (not in_field) and is_plain_run(ch)
            has_non_text = any(
                sub.tag in (q("drawing"), q("pict"), q("object"), q("tab"), q("br"), q("cr"), q("lastRenderedPageBreak"))
                for sub in ch
            )
            zero_imm = (not plain) and (len(txt) == 0) and (has_non_text or has_fld)
            chunks.append((ch, txt, plain, zero_imm))
        elif ch.tag == q("ins"):
            txt = "".join(n.text or "" for n in own_text_nodes(ch, include_del=False))
            chunks.append((ch, txt, False, len(txt) == 0))
        elif ch.tag == q("del"):
            chunks.append((ch, "", False, False))
        elif ch.tag in immutable_containers:
            txt = "".join(n.text or "" for n in own_text_nodes(ch, include_del=False))
            is_math = ch.tag in (mq("oMath"), mq("oMathPara"))
            chunks.append((ch, txt, False, is_math or len(txt) == 0))

    if "".join(t for _, t, _, _ in chunks) != para_text(p):
        raise UnsafeEdit("Paragraph projection mismatch")
    return chunks


def patch_span(p, start: int, end: int, replacement: str, cid: int, author: str, when: str) -> int:
    chunks = direct_runs(p)
    if not chunks:
        raise UnsafeEdit("No ordinary text runs")
    whole = "".join(t for _, t, _, _ in chunks)
    if not (0 <= start <= end <= len(whole)):
        raise UnsafeEdit("Invalid offsets")
    if start == end and not replacement:
        return cid

    offset = 0
    spans = []
    for elem, t, is_plain, zero_imm in chunks:
        spans.append((offset, offset + len(t), elem, t, is_plain, zero_imm))
        offset += len(t)

    if start < end:
        touched = [s for s in spans if s[0] < end and s[1] > start]
        if not touched:
            raise UnsafeEdit("Target does not intersect text")
        if not all(s[4] for s in touched):
            raise UnsafeEdit("Target intersects a non-plain run, tracked revision, container, or Word field")
        if len({run_style(s[2]) for s in touched}) > 1:
            raise UnsafeEdit("Target crosses differently formatted runs")
        first, last = touched[0], touched[-1]
        before = first[3][: max(0, start - first[0])]
        after = last[3][max(0, end - last[0]) :]
        removed = whole[start:end]
    else:
        # Pure insertion at character offset `start`:
        # 1. Refuse ambiguous insertion right at a zero-length immutable block (equation/drawing)
        if any(s[5] and s[0] == start for s in spans):
            raise UnsafeEdit("Pure insertion sits adjacent to a zero-length immutable block (equation/drawing); expand context or route to QUERY")
        # 2. Identify left and right candidate spans at `start`
        left_cands = [s for s in spans if s[0] < start <= s[1]]
        right_cands = [s for s in spans if s[0] <= start < s[1]]
        left_s = left_cands[-1] if left_cands else None
        right_s = right_cands[0] if right_cands else None

        chosen = None
        if left_s and right_s and left_s is right_s:
            # Interior of a single run
            if not left_s[4]:
                raise UnsafeEdit("Insertion point lies inside a non-plain run, container, or Word field")
            chosen = left_s
        else:
            # Boundary between left_s and right_s (or paragraph start/end)
            left_plain = bool(left_s and left_s[4])
            right_plain = bool(right_s and right_s[4])
            left_special = bool(left_plain and run_has_special_format(left_s[2]))
            right_special = bool(right_plain and run_has_special_format(right_s[2]))

            if left_plain and not left_special:
                chosen = left_s
            elif right_plain and not right_special:
                # Prefer non-special right run over non-plain or superscript/italic left run
                chosen = right_s
            elif left_plain and left_special:
                # Avoid silent superscript/subscript/italic bleed into inserted plain prose
                raise UnsafeEdit("Pure insertion adjacent to superscript/subscript/italic run would inherit special formatting; expand span or route to QUERY")
            elif right_plain and right_special:
                raise UnsafeEdit("Pure insertion adjacent to superscript/subscript/italic run would inherit special formatting; expand span or route to QUERY")
            else:
                raise UnsafeEdit("Insertion point has no safe surrounding plain run")

        touched = [chosen]
        first = chosen
        split = start - first[0]
        before = first[3][:split]
        after = first[3][split:]
        removed = ""

    elements = []
    if before:
        elements.append(clone_run(first[2], before))
    if removed:
        elements.append(tracker("del", cid, clone_run(first[2], removed, deletion=True), author, when))
        cid += 1
    if replacement:
        elements.append(tracker("ins", cid, clone_run(first[2], replacement), author, when))
        cid += 1
    if after:
        elements.append(clone_run(first[2], after))
    ix = p.index(first[2])
    for ch in elements:
        p.insert(ix, ch)
        ix += 1
    for s in touched:
        p.remove(s[2])
    return cid


def new_tree(raw: bytes):
    return etree.fromstring(raw, parser=etree.XMLParser(remove_blank_text=False))


def bytes_xml(root) -> bytes:
    return etree.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)


def existing_revisions(root) -> bool:
    return bool(root.xpath(".//w:ins | .//w:del | .//w:moveFrom | .//w:moveTo", namespaces=NS))


def make_clean(doc, settings):
    d = deepcopy(doc)
    s = deepcopy(settings)
    for tag in (q("ins"), q("del")):
        matches = list(d.iter(tag))
        for el in matches:
            parent = el.getparent()
            if parent is None:
                continue
            ix = parent.index(el)
            if tag == q("ins"):
                for ch in list(el):
                    parent.insert(ix, deepcopy(ch))
                    ix += 1
            parent.remove(el)
    for el in list(s.findall("w:trackRevisions", namespaces=NS)):
        s.remove(el)
    return d, s


def same_numbers(a: str, b: str) -> bool:
    ok, _ = same_numbers_and_operators(a, b)
    return ok


def _locate_and_reconcile_typography(para_txt: str, before: str, after: str) -> tuple[int, str, str] | None:
    """Locate `before` in `para_txt`; fall back to normalized typography matching if exact fails.

    When falling back to normalized typography (curly quotes, NBSP), original
    characters on unchanged tokens are preserved verbatim so zero ghost diffs
    are generated.
    """
    cnt = para_txt.count(before)
    if cnt == 1:
        return para_txt.index(before), before, after
    if cnt > 1:
        return None  # ambiguous exact match

    # Normalized typography fallback (requires 1-to-1 character length alignment)
    norm_para = normalize_typography(para_txt)
    norm_before = normalize_typography(before)
    if len(norm_para) != len(para_txt) or len(norm_before) != len(before):
        return None
    if norm_para.count(norm_before) != 1:
        return None
    start = norm_para.index(norm_before)
    actual_before = para_txt[start : start + len(before)]
    norm_after = normalize_typography(after)
    if norm_before == norm_after:
        return None  # invisible-only diff

    # Project edits from (norm_before -> after) onto actual_before keeping original chars on equal spans
    ops = word_level_opcodes(norm_before, norm_after)
    rebuilt = []
    if len(norm_after) != len(after):
        return None
    for tag, a0, a1, b0, b1 in ops:
        if tag == "equal":
            rebuilt.append(actual_before[a0:a1])
        else:
            rebuilt.append(after[b0:b1])
    actual_after = "".join(rebuilt)
    return start, actual_before, actual_after


def modify(
    source,
    changes,
    tracked,
    clean,
    logfile,
    author: str = "Scientific editor",
    allow_major: bool = False,
    mode: str = "COARSE",
    on_unsafe: str = "block",
    meta: dict | None = None,
):
    mode_key = mode.upper() if mode.upper() in MODE_MAX_OP_WORDS else ("L3" if allow_major else "COARSE")
    max_op_words = MODE_MAX_OP_WORDS["L3" if allow_major and mode_key == "COARSE" else mode_key]
    min_sim = MODE_MIN_SIM["L3" if allow_major and mode_key == "COARSE" else mode_key]
    if on_unsafe not in ("block", "query"):
        raise ValueError(f"on_unsafe must be 'block' or 'query', got {on_unsafe!r}")

    if Path(source).resolve() in [Path(tracked).resolve(), Path(clean).resolve()]:
        raise UnsafeEdit("Refusing to overwrite source")
    if Path(tracked).resolve() == Path(clean).resolve():
        raise UnsafeEdit("Tracked and clean outputs must be separate files")

    with zipfile.ZipFile(source) as zi:
        names = set(zi.namelist())
        if "word/document.xml" not in names or "word/settings.xml" not in names:
            raise UnsafeEdit("DOCX must contain document.xml and settings.xml")
        doc = new_tree(zi.read("word/document.xml"))
        settings = new_tree(zi.read("word/settings.xml"))
        if existing_revisions(doc):
            raise UnsafeEdit("Input already contains revisions: accept/reject source changes first or use a dedicated merge workflow")
        paras = doc.xpath(".//w:body//w:p", namespaces=NS)
        from reference_protection import manifest as reference_manifest, assert_safe_edit

        styles_root = new_tree(zi.read("word/styles.xml")) if "word/styles.xml" in names else None
        registry = reference_manifest(doc, styles_root=styles_root)
        orig_texts = [para_text(p) for p in paras]

        cid = 1
        ids = []
        for el in doc.xpath(".//*[@w:id]", namespaces=NS):
            try:
                ids.append(int(el.get(q("id"))))
            except (ValueError, TypeError):
                pass
        if ids:
            cid = max(ids) + 1
        when = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

        skipped_unsafe = []
        planned_by_para: dict[int, list[dict]] = {}
        para_occupied_spans: dict[int, list[tuple[int, int, int]]] = {}

        def _handle_unsafe(edit_idx: int, edit_obj: dict, msg: str):
            if on_unsafe == "block":
                raise UnsafeEdit(msg)
            skipped_unsafe.append({
                "edit_index": edit_idx,
                "paragraph_index": edit_obj.get("paragraph_index"),
                "before": edit_obj.get("before", ""),
                "after": edit_obj.get("after", ""),
                "reason": msg,
            })

        # Pass 1: Validate every edit and compute offsets in ORIGINAL paragraph coordinates
        for i, edit in enumerate(changes):
            before = edit.get("before")
            after = edit.get("after")
            if not isinstance(before, str) or not before or not isinstance(after, str):
                _handle_unsafe(i, edit, f"Edit {i}: before must be nonempty and after must be a string")
                continue
            if before == after:
                continue
            if is_invisible_only_diff(before, after):
                _handle_unsafe(i, edit, f"Edit {i}: invisible-only typography diff (NBSP/curly quotes/NFC); refusing ghost revision")
                continue
            ok_num, num_msg = same_numbers_and_operators(before, after)
            if not ok_num:
                _handle_unsafe(i, edit, f"Edit {i}: {num_msg}; obtain author authorization")
                continue

            # Locate unique paragraph
            if "paragraph_index" in edit and edit["paragraph_index"] is not None:
                n = int(edit["paragraph_index"])
                if 0 <= n < len(paras):
                    located = _locate_and_reconcile_typography(orig_texts[n], before, after)
                    candidates = [(n, located)] if located is not None else []
                else:
                    candidates = []
            else:
                candidates = []
                for j, txt in enumerate(orig_texts):
                    loc = _locate_and_reconcile_typography(txt, before, after)
                    if loc is not None:
                        candidates.append((j, loc))

            if len(candidates) != 1:
                _handle_unsafe(
                    i,
                    edit,
                    f"Edit {i}: ambiguous or absent occurrence ({len(candidates)} matching paragraphs); specify paragraph_index and unique before",
                )
                continue

            j, (start, actual_before, actual_after) = candidates[0]
            if actual_before == actual_after or is_invisible_only_diff(actual_before, actual_after):
                _handle_unsafe(i, edit, f"Edit {i}: invisible-only typography diff after reconciliation")
                continue

            codes = word_level_opcodes(actual_before, actual_after)
            non_equal_ops = [op for op in codes if op[0] != "equal"]
            if not non_equal_ops:
                _handle_unsafe(i, edit, f"Edit {i}: strings differ but tokenizer yielded no non-equal opcodes")
                continue

            # Reject if any individual non-equal op is invisible-only
            if any(
                is_invisible_only_diff(actual_before[a0:a1], actual_after[b0:b1])
                for _, a0, a1, b0, b1 in non_equal_ops
            ):
                _handle_unsafe(i, edit, f"Edit {i}: contains invisible-only typography sub-diff (NBSP/curly quotes)")
                continue

            max_del_w = max((count_words_in_span(actual_before[a0:a1]) for _, a0, a1, _, _ in non_equal_ops), default=0)
            max_ins_w = max((count_words_in_span(actual_after[b0:b1]) for _, _, _, b0, b1 in non_equal_ops), default=0)
            similarity = SequenceMatcher(None, actual_before, actual_after, autojunk=False).ratio()

            if max(max_del_w, max_ins_w) > max_op_words and not allow_major:
                _handle_unsafe(
                    i,
                    edit,
                    f"Edit {i}: atomic span too wide (del={max_del_w} words, ins={max_ins_w} words > {max_op_words}); "
                    f"{mode_key} requires word/short-phrase scale edits, not sentence/paragraph replacement",
                )
                continue
            if similarity < min_sim and max(max_del_w, max_ins_w) > 3 and not allow_major:
                _handle_unsafe(
                    i,
                    edit,
                    f"Edit {i}: rewrite ratio too high (similarity={similarity:.2f} < {min_sim}); decompose into minimal word-scale edits",
                )
                continue

            # Exact interval-overlap detection in ORIGINAL paragraph coordinates
            sub_spans = [(start + a0, start + a1) for _, a0, a1, _, _ in non_equal_ops]
            occupied = para_occupied_spans.setdefault(j, [])
            overlapped = False
            for s0, s1 in sub_spans:
                for o0, o1, prev_idx in occupied:
                    is_ov = (s0 < o1 and o0 < s1) if (s0 < s1 and o0 < o1) else (s0 == o0 and s1 == o1) or (o0 < s0 < o1) or (s0 < o0 < s1)
                    if is_ov:
                        _handle_unsafe(i, edit, f"Edit {i}: overlapping target span with Edit {prev_idx} in paragraph {j} ({s0}:{s1} vs {o0}:{o1})")
                        overlapped = True
                        break
                if overlapped:
                    break
            if overlapped:
                continue

            # Citation / reference-list safety check in ORIGINAL coordinates
            try:
                assert_safe_edit(registry, j, start, actual_before, actual_after)
            except ValueError as exc:
                _handle_unsafe(i, edit, f"Edit {i}: {exc}")
                continue

            for s0, s1 in sub_spans:
                occupied.append((s0, s1, i))

            planned_by_para.setdefault(j, []).append({
                "edit_index": i,
                "edit": edit,
                "paragraph_index": j,
                "start": start,
                "before": actual_before,
                "after": actual_after,
                "codes": codes,
                "similarity": similarity,
                "max_del_w": max_del_w,
                "max_ins_w": max_ins_w,
            })

        # Pass 2: Apply planned edits per paragraph right-to-left in original coordinates
        audit = []
        for j, plan_list in sorted(planned_by_para.items()):
            plan_list.sort(key=lambda x: x["start"], reverse=True)
            for item in plan_list:
                p = paras[j]
                current = para_text(p)
                start = item["start"]
                actual_before = item["before"]
                actual_after = item["after"]
                codes = item["codes"]
                i = item["edit_index"]
                if current[start : start + len(actual_before)] != actual_before:
                    _handle_unsafe(i, item["edit"], f"Edit {i}: coordinate drift detected in paragraph {j}")
                    continue

                proposed = deepcopy(p)
                local_id = cid
                operations = []
                try:
                    for tag, a0, a1, b0, b1 in reversed(codes):
                        if tag == "equal":
                            continue
                        cid = patch_span(proposed, start + a0, start + a1, actual_after[b0:b1], cid, author, when)
                        operations.append({
                            "kind": tag,
                            "old": actual_before[a0:a1],
                            "new": actual_after[b0:b1],
                            "del_words": count_words_in_span(actual_before[a0:a1]),
                            "ins_words": count_words_in_span(actual_after[b0:b1]),
                        })
                    if para_text(proposed) != current[:start] + actual_after + current[start + len(actual_before) :]:
                        raise UnsafeEdit(f"Edit {i}: XML replacement projection mismatch")
                except UnsafeEdit as exc:
                    cid = local_id
                    _handle_unsafe(i, item["edit"], str(exc))
                    continue

                p.getparent().replace(p, proposed)
                paras[j] = proposed
                audit.append({
                    "edit_index": i,
                    "paragraph_index": j,
                    "before": actual_before,
                    "after": actual_after,
                    "reason": item["edit"].get("reason", ""),
                    "similarity": round(item["similarity"], 3),
                    "max_atomic_del_words": item["max_del_w"],
                    "max_atomic_ins_words": item["max_ins_w"],
                    "tracked_ids": list(range(local_id, cid)),
                    "micro_changes": operations[::-1],
                })

        audit.sort(key=lambda x: x["edit_index"])
        skipped_non_plain = sum(1 for x in skipped_unsafe if "non-plain run" in x["reason"] or "lastRenderedPageBreak" in x["reason"])
        if meta is not None:
            meta["applied"] = len(audit)
            meta["skipped_unsafe"] = skipped_unsafe
            meta["skipped_non_plain_run"] = skipped_non_plain

        if not audit:
            original_bytes = Path(source).read_bytes()
            Path(tracked).write_bytes(original_bytes)
            Path(clean).write_bytes(original_bytes)
            Path(logfile).write_text(
                json.dumps(
                    {
                        "status": "PASS_UNCHANGED" if not skipped_unsafe else "PARTIAL_NO_SAFE_EDITS",
                        "change_count": 0,
                        "skipped_unsafe_count": len(skipped_unsafe),
                        "skipped_non_plain_run_count": skipped_non_plain,
                        "skipped_unsafe": skipped_unsafe,
                        "format_protection": "PASS",
                        "edits": [],
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            return audit

        if settings.find("w:trackRevisions", NS) is None:
            settings.insert(0, etree.Element(q("trackRevisions")))
        clean_doc, clean_settings = make_clean(doc, settings)
        for output, d, s in [(tracked, doc, settings), (clean, clean_doc, clean_settings)]:
            with zipfile.ZipFile(output, "w") as zo:
                for info in zi.infolist():
                    if info.filename == "word/document.xml":
                        data = bytes_xml(d)
                    elif info.filename == "word/settings.xml":
                        data = bytes_xml(s)
                    else:
                        data = zi.read(info.filename)
                    zo.writestr(copy(info), data)

        for output in (tracked, clean):
            with zipfile.ZipFile(output) as z:
                if z.testzip() is not None:
                    raise UnsafeEdit(f"CRC error: {output}")
                dd = new_tree(z.read("word/document.xml"))
                if output == tracked and not existing_revisions(dd) and audit:
                    raise UnsafeEdit("No OOXML revision marks in tracked copy")
                if output == clean and existing_revisions(dd):
                    raise UnsafeEdit("Unexpected revisions in clean copy")

        from format_protection import audit_pair

        protection = audit_pair(source, tracked, clean)
        if protection["status"] != "PASS":
            for path in (tracked, clean):
                Path(path).unlink(missing_ok=True)
            raise UnsafeEdit("Original DOCX formatting/structure protection failed: " + json.dumps(protection["errors"][:4], ensure_ascii=False))

        Path(logfile).write_text(
            json.dumps(
                {
                    "status": "validated_xml" if not skipped_unsafe else "validated_xml_partial",
                    "mode": mode_key,
                    "granularity": "word_token_boundary_unicode_lossless",
                    "change_count": len(audit),
                    "skipped_unsafe_count": len(skipped_unsafe),
                    "skipped_non_plain_run_count": skipped_non_plain,
                    "skipped_unsafe": skipped_unsafe,
                    "edits": audit,
                    "format_protection": "PASS",
                    "note": "OOXML word-boundary tracked changes + format protection PASS; visual render still required.",
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        return audit


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source")
    ap.add_argument("edits_json")
    ap.add_argument("--tracked", required=True)
    ap.add_argument("--clean", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--author", default="Scientific editor")
    ap.add_argument("--mode", choices=["COARSE", "FINE", "L1", "L2", "L3"], default="COARSE")
    ap.add_argument("--on-unsafe", choices=["block", "query"], default="block")
    ap.add_argument("--allow-major-rewrite", action="store_true")
    a = ap.parse_args()
    data = json.loads(Path(a.edits_json).read_text(encoding="utf-8"))
    # V4.1 fix: FINE/L2 no longer sets allow_major=True (enforces word-span caps strictly)
    allow_major = a.allow_major_rewrite or (a.mode == "L3")
    meta: dict = {}
    try:
        edits = modify(
            a.source,
            data["edits"] if isinstance(data, dict) else data,
            a.tracked,
            a.clean,
            a.log,
            a.author,
            allow_major=allow_major,
            mode=a.mode,
            on_unsafe=a.on_unsafe,
            meta=meta,
        )
    except (UnsafeEdit, KeyError, IndexError, ValueError) as e:
        print("UNSAFE_EDIT:", e, file=sys.stderr)
        sys.exit(2)
    skipped = len(meta.get("skipped_unsafe", []))
    print(f"Created {len(edits)} verified word-scale XML tracked edit(s) (skipped_unsafe={skipped}): {a.tracked} / {a.clean}")
    if skipped > 0 and a.on_unsafe == "query":
        sys.exit(3)


if __name__ == "__main__":
    main()
