#!/usr/bin/env python3
"""V4.1 word-scale micro-polish pipeline: proposals -> safety gate -> Word tracked+clean -> delta & integrity audit.

Supports modes: COARSE (alias L1, 粗润色), FINE (alias L2, 细润色), and L3 (deep restructure).
All edits are applied at Unicode-lossless word-token boundaries via micro_redline.py.

V4.1 upgrades (backward compatible with V4.0 CLI/API):
- Fixes FINE/L2 allow_major bypass (only L3 unlocks major rewrite).
- Demotes ambiguous/absent source spans to QUERY before redlining instead of crashing.
- Infers manuscript section per paragraph when proposal omits 'section'.
- Enforces empirically calibrated soft sentence-level edit density caps (COARSE <= 0.25,
  FINE <= 0.45): demotes 'idiomatic' edits in over-edited sentences to QUERY while keeping 'must_fix'.
- Runs before/after ai_style_audit delta check (writes ai_style_delta.json; flags XML_PASS_STYLE_REGRESSION
  if high-severity style defects are newly introduced).
- Supports --on-unsafe {block,query} (default 'block'; 'query' returns PARTIAL status & CLI exit code 3).
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

from ai_style_audit import diff_findings, paragraphs, scan_paragraphs
from document_integrity import audit, get_struct
from editorial_gate import gate_edits
from format_protection import audit_pair
from micro_redline import UnsafeEdit, modify
from word_scale_policy import (
    SENTENCE_DENSITY_CAP,
    WORD_TOKEN_RE,
    normalize_mode,
    normalize_typography,
    sentence_token_change_ratio,
    split_sentences_with_offsets,
)

SECTION_HEADING_MAP = [
    (re.compile(r"^(?:\d+\.?\s*)?abstract\b", re.I), "abstract"),
    (re.compile(r"^(?:\d+\.?\s*)?introduction\b", re.I), "introduction"),
    (re.compile(r"^(?:\d+\.?\s*)?(?:materials?\s+and\s+)?methods?\b|methodology\b", re.I), "methods"),
    (re.compile(r"^(?:\d+\.?\s*)?results?\s+and\s+discussion\b", re.I), "discussion"),
    (re.compile(r"^(?:\d+\.?\s*)?results?\b", re.I), "results"),
    (re.compile(r"^(?:\d+\.?\s*)?discussion\b", re.I), "discussion"),
    (re.compile(r"^(?:\d+\.?\s*)?conclusions?\b", re.I), "conclusion"),
    (re.compile(r"^(?:\d+\.?\s*)?(?:references|bibliography|literature\s+cited|works\s+cited)\b", re.I), "references"),
]


def _infer_paragraph_sections(registry: list[dict]) -> dict[int, str]:
    sec = "front_matter"
    out = {}
    for row in registry:
        txt = row["text"].strip()
        if len(txt) <= 60:
            for rx, name in SECTION_HEADING_MAP:
                if rx.match(txt):
                    sec = name
                    break
        out[row["i"]] = sec
    return out


def _resolve_paragraph_index(proposal: dict, registry: list[dict]) -> tuple[int | None, int | None]:
    """Return (paragraph_index, char_offset) if uniquely locatable, else (None, None)."""
    before = proposal.get("before", "")
    if not before:
        return None, None
    norm_before = normalize_typography(before)

    def _find_in(text: str) -> int | None:
        if text.count(before) == 1:
            return text.index(before)
        if text.count(before) > 1:
            return None
        nt = normalize_typography(text)
        if len(nt) == len(text) and len(norm_before) == len(before) and nt.count(norm_before) == 1:
            return nt.index(norm_before)
        return None

    if proposal.get("paragraph_index") is not None:
        j = int(proposal["paragraph_index"])
        if 0 <= j < len(registry):
            off = _find_in(registry[j]["text"])
            if off is not None:
                return j, off
        return None, None

    hits = []
    for r in registry:
        off = _find_in(r["text"])
        if off is not None:
            hits.append((r["i"], off))
    if len(hits) == 1:
        return hits[0]
    return None, None


def _enforce_sentence_density(decisions: list[dict], registry: list[dict], mode: str) -> dict:
    """Apply empirically calibrated soft-QUERY cap on per-sentence token-change density."""
    mode_norm = normalize_mode(mode)
    cap = SENTENCE_DENSITY_CAP[mode_norm]
    # Group ACCEPTED decisions by (paragraph_index, sentence_index)
    by_sent: dict[tuple[int, int], list[tuple[dict, int, int, int, str]]] = {}
    sent_texts: dict[tuple[int, int], str] = {}

    for d in decisions:
        if d["status"] != "ACCEPT":
            continue
        loc = d.get("_resolved")
        if not loc:
            continue
        j, off = loc
        para_txt = registry[j]["text"]
        sents = split_sentences_with_offsets(para_txt)
        for s_idx, (s0, s1, stxt) in enumerate(sents):
            if s0 <= off < s1:
                key = (j, s_idx)
                sent_texts[key] = stxt
                by_sent.setdefault(key, []).append((d, off - s0, len(d["edit"]["before"]), s0, stxt))
                break

    max_ratio = 0.0
    exceeded = []
    for key, items in by_sent.items():
        stxt = sent_texts[key]
        if len(WORD_TOKEN_RE.findall(stxt)) < 8:
            continue
        # Simulate applying accepted edits right-to-left within this sentence
        sim = stxt
        for d, rel_off, blen, _, _ in sorted(items, key=lambda x: x[1], reverse=True):
            after = d["edit"]["after"]
            if 0 <= rel_off <= len(sim) - blen:
                sim = sim[:rel_off] + after + sim[rel_off + blen :]
        ratio, changed_w, total_w = sentence_token_change_ratio(stxt, sim)
        max_ratio = max(max_ratio, ratio)
        if ratio > cap:
            demoted_ids = []
            for d, _, _, _, _ in items:
                if str(d["edit"].get("category", "")).lower() == "idiomatic":
                    d.update(
                        status="QUERY",
                        reason=(
                            f"Sentence edit density {ratio:.2f} exceeds {mode_norm} soft cap {cap:.2f} "
                            f"({changed_w}/{total_w} words); idiomatic edit demoted to QUERY while must_fix retained"
                        ),
                    )
                    d.setdefault("flags", []).append(f"sentence_edit_density_exceeded({ratio:.2f}>{cap:.2f})")
                    demoted_ids.append(d.get("proposal_id"))
            exceeded.append({
                "paragraph_index": key[0],
                "sentence_index": key[1],
                "token_change_ratio": round(ratio, 3),
                "changed_words": changed_w,
                "total_words": total_w,
                "cap": cap,
                "demoted_proposal_ids": demoted_ids,
            })

    return {
        "mode": mode_norm,
        "sentence_density_cap": cap,
        "max_sentence_density": round(max_ratio, 3),
        "sentences_exceeding_cap": exceeded,
        "calibration_note": "Soft-QUERY baseline calibrated on 10 single-vendor pure-Editage manuscripts (COARSE micro p95=0.238->0.25; FINE all p90=0.457->0.45).",
    }


def run(source, proposals, out_dir, mode="COARSE", anti_ai="STRICT", author="Scientific editor", on_unsafe="block"):
    od = Path(out_dir)
    od.mkdir(parents=True, exist_ok=True)
    data = json.loads(Path(proposals).read_text(encoding="utf-8"))
    edits = data.get("edits") if isinstance(data, dict) else data
    if not isinstance(edits, list):
        raise ValueError('proposals must be list or {"edits":[]}')

    from reference_protection import assert_safe_edit, manifest as references_manifest, parse as parse_doc

    with ZipFile(source) as zin:
        registry = references_manifest(parse_doc(zin.read("word/document.xml")))

    # Infer paragraph sections and enrich proposals (non-destructively) before gating
    para_sections = _infer_paragraph_sections(registry)
    enriched_edits = []
    resolved_locs = []
    for e in edits:
        e_copy = dict(e)
        loc = _resolve_paragraph_index(e_copy, registry)
        resolved_locs.append(loc)
        if not e_copy.get("section") and loc[0] is not None:
            e_copy["section"] = para_sections.get(loc[0], "")
        enriched_edits.append(e_copy)

    decisions = gate_edits(enriched_edits, mode, anti_ai)

    # Check source span resolution + citation protection for every ACCEPTED edit
    for decision, loc in zip(decisions, resolved_locs):
        if decision["status"] != "ACCEPT":
            continue
        j, off = loc
        if j is None or off is None:
            decision.update(
                status="QUERY",
                reason="Ambiguous or absent source span in manuscript; specify paragraph_index and exact unique before",
            )
            decision.setdefault("flags", []).append("ambiguous_or_absent_source_span")
            continue
        decision["_resolved"] = (j, off)
        proposal = decision["edit"]
        try:
            assert_safe_edit(registry, j, off, proposal["before"], proposal["after"])
        except ValueError as exc:
            decision.update(status="QUERY", reason="Protected citation/bibliography: " + str(exc))
            decision.setdefault("flags", []).append("citation_manager_or_reference_list_read_only")

    # Empirically calibrated sentence-level edit density gate
    density_stats = _enforce_sentence_density(decisions, registry, mode)

    # Strip internal _resolved helper key before writing JSON
    for d in decisions:
        d.pop("_resolved", None)

    accepted = [d["edit"] for d in decisions if d["status"] == "ACCEPT"]
    (od / "gate_decisions.json").write_text(json.dumps(decisions, ensure_ascii=False, indent=2), encoding="utf-8")
    (od / "accepted_edits.json").write_text(json.dumps({"edits": accepted}, ensure_ascii=False, indent=2), encoding="utf-8")

    source_paras = paragraphs(source)
    before_findings = scan_paragraphs(source_paras, anti_ai)
    (od / "ai_style_diagnostics.json").write_text(
        json.dumps(
            {
                "disclaimer": "Potential style/usage diagnostics only; not authorship detection",
                "findings": before_findings,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    tracked = od / "manuscript_v3_tracked.docx"
    clean = od / "manuscript_v3_clean.docx"
    log = od / "native_redline_log.json"
    redline_meta: dict = {}

    report = {
        "status": "NOT_VALIDATED",
        "source": str(source),
        "mode": mode,
        "anti_ai": anti_ai,
        "on_unsafe": on_unsafe,
        "proposals": len(edits),
        "accepted": len(accepted),
        "applied": 0,
        "skipped_unsafe": 0,
        "skipped_non_plain_run": 0,
        "query": sum(x["status"] == "QUERY" for x in decisions),
        "rejected": sum(x["status"] == "REJECT" for x in decisions),
        "sentence_density": density_stats,
        "visual_qa": "NOT_PERFORMED",
        "tracked": str(tracked),
        "clean": str(clean),
    }

    if accepted:
        try:
            # V4.1 fix: allow_major is True ONLY for L3 (FINE/L2 enforces word-span caps!)
            applied_audit = modify(
                source,
                accepted,
                tracked,
                clean,
                log,
                author,
                allow_major=(normalize_mode(mode) == "L3"),
                mode=mode,
                on_unsafe=on_unsafe,
                meta=redline_meta,
            )
            report["applied"] = len(applied_audit)
            report["skipped_unsafe"] = len(redline_meta.get("skipped_unsafe", []))
            report["skipped_non_plain_run"] = redline_meta.get("skipped_non_plain_run", 0)
        except (UnsafeEdit, ValueError) as e:
            report.update(status="BLOCKED", error=str(e))
            (od / "delivery_gate.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            raise
    else:
        tracked.write_bytes(Path(source).read_bytes())
        clean.write_bytes(Path(source).read_bytes())
        log.write_text(json.dumps({"change_count": 0, "note": "No modification was made."}), encoding="utf-8")

    # Post-polish style delta & word-retention telemetry
    clean_paras = paragraphs(clean)
    after_findings = scan_paragraphs(clean_paras, anti_ai)
    style_delta = diff_findings(before_findings, after_findings)
    (od / "ai_style_delta.json").write_text(json.dumps(style_delta, ensure_ascii=False, indent=2), encoding="utf-8")

    src_words = WORD_TOKEN_RE.findall(" ".join(source_paras))
    dst_words = WORD_TOKEN_RE.findall(" ".join(clean_paras))
    unchanged_ratio = round(
        1.0 - min(1.0, sentence_token_change_ratio(" ".join(source_paras), " ".join(clean_paras))[0]),
        4,
    ) if src_words else 1.0
    report["style_delta_summary"] = {
        "before_findings": style_delta["before_count"],
        "after_findings": style_delta["after_count"],
        "introduced": style_delta["introduced_count"],
        "resolved": style_delta["resolved_count"],
        "high_severity_introduced": style_delta["high_severity_introduced_count"],
    }
    report["edit_telemetry"] = {
        "source_words": len(src_words),
        "clean_words": len(dst_words),
        "net_word_delta": len(dst_words) - len(src_words),
        "unchanged_word_ratio": unchanged_ratio,
        "edits_per_1k_words": round(report["applied"] / max(1, len(src_words)) * 1000.0, 2),
        "applied_vs_accepted": f"{report['applied']}/{report['accepted']}",
    }

    paragraphs_before = get_struct(source)["paragraphs"]
    allowed_front = {}
    for text in paragraphs_before[:16]:
        expected = text
        for e in accepted:
            old = e.get("before", "")
            new = e.get("after", "")
            if old and old in expected:
                expected = expected.replace(old, new, 1)
        if expected != text:
            allowed_front[text] = expected

    strict_protection = audit_pair(source, tracked, clean)
    (od / "format_protection.json").write_text(json.dumps(strict_protection, ensure_ascii=False, indent=2), encoding="utf-8")
    report["format_protection"] = strict_protection["status"]
    if strict_protection["status"] != "PASS":
        report.update(status="BLOCKED_FORMAT_PROTECTION")
        (od / "delivery_gate.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        raise RuntimeError("Source formatting/structure was changed; delivery blocked")

    i_t = audit(source, tracked, authorized_front_changes=allowed_front)
    i_c = audit(source, clean, authorized_front_changes=allowed_front)
    report["tracked_integrity"] = i_t
    report["clean_integrity"] = i_c

    if not all(x["status"] == "PASS" for x in [i_t, i_c]):
        report["status"] = "BLOCKED_STRUCTURE"
    elif style_delta["high_severity_introduced_count"] > 0:
        report["status"] = "XML_PASS_STYLE_REGRESSION"
    elif report["skipped_unsafe"] > 0:
        report["status"] = "XML_PASS_PARTIAL"
    else:
        report["status"] = "XML_PASS_RENDER_REQUIRED"

    (od / "delivery_gate.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if report["status"] == "BLOCKED_STRUCTURE":
        raise RuntimeError("Document integrity check failed; inspect delivery_gate.json")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source")
    p.add_argument("proposals")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--mode", choices=["COARSE", "FINE", "L1", "L2", "L3"], default="L1")
    p.add_argument("--anti-ai", choices=["OFF", "STANDARD", "STRICT"], default="STRICT")
    p.add_argument("--on-unsafe", choices=["block", "query"], default="block")
    p.add_argument("--author", default="Scientific editor")
    a = p.parse_args()
    try:
        r = run(a.source, a.proposals, a.out_dir, a.mode, a.anti_ai, a.author, on_unsafe=a.on_unsafe)
    except Exception as e:
        print("V3_PIPELINE_BLOCKED:", e, file=sys.stderr)
        sys.exit(2)
    print(
        json.dumps(
            {
                k: r[k]
                for k in [
                    "status", "proposals", "accepted", "applied", "skipped_unsafe",
                    "query", "rejected", "style_delta_summary", "edit_telemetry",
                    "tracked", "clean", "visual_qa",
                ]
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if r["status"] == "XML_PASS_PARTIAL":
        sys.exit(3)


if __name__ == "__main__":
    main()
