#!/usr/bin/env python3
"""Shared OOXML paragraph projection utilities for V4.1.

Provides a single source of truth for text-node ownership and plain-run checks
across micro_redline.py, reference_protection.py, and format_protection.py so
that nested textbox paragraphs (w:txbxContent//w:p) never shift character
offsets or leak field/bookmark state into their enclosing outer paragraph.
"""
from __future__ import annotations

URI = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = "{" + URI + "}"
NS = {"w": URI}


def nearest_paragraph(node):
    """Return the nearest ancestor w:p element of node (excluding node itself)."""
    cur = node.getparent()
    while cur is not None:
        if cur.tag == W + "p":
            return cur
        cur = cur.getparent()
    return None


def belongs_to_paragraph(node, p) -> bool:
    """True iff the nearest w:p ancestor of node is p itself."""
    return nearest_paragraph(node) is p


def own_elements(p):
    """Yield descendant elements of p whose nearest w:p ancestor is p.

    Subtrees rooted at any nested w:p (e.g., inside w:txbxContent) are skipped
    so that each paragraph in .//w:body//w:p owns strictly its own content.
    """
    stack = list(reversed(list(p)))
    while stack:
        el = stack.pop()
        if el.tag == W + "p":
            continue
        yield el
        if len(el):
            stack.extend(reversed(list(el)))


def own_text_nodes(p, include_del: bool = False):
    """Yield w:t (and optionally w:delText) elements owned directly by p."""
    targets = (W + "t", W + "delText") if include_del else (W + "t",)
    for el in own_elements(p):
        if el.tag in targets:
            yield el


def para_text(p) -> str:
    """Visible w:t text belonging strictly to paragraph p (no nested textbox text)."""
    return "".join(n.text or "" for n in own_text_nodes(p, include_del=False))


def is_plain_run(r) -> bool:
    """True iff r is a plain w:r containing only optional w:rPr and w:t children."""
    if r.tag != W + "r":
        return False
    elems = [ch for ch in r if ch.tag != W + "rPr"]
    return bool(elems) and all(ch.tag == W + "t" for ch in elems)


def run_has_special_format(r) -> bool:
    """True iff run r carries superscript/subscript (vertAlign) or explicit italic (w:i)."""
    rpr = r.find(W + "rPr")
    if rpr is None:
        return False
    va = rpr.find(W + "vertAlign")
    if va is not None and (va.get(W + "val") or "").lower() in ("superscript", "subscript"):
        return True
    ital = rpr.find(W + "i")
    if ital is not None:
        val = (ital.get(W + "val") or "true").lower()
        if val not in ("0", "false", "off"):
            return True
    return False
