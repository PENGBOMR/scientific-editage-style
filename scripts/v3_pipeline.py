#!/usr/bin/env python3
"""V4.2.0 word-scale micro-polish pipeline: proposals -> safety gate -> Word tracked+clean -> delta, integrity & Stage 1 contract audit.

Supports modes: COARSE (alias L1, 粗润色), FINE (alias L2, 细润色), and L3 (deep restructure).
All edits are applied at Unicode-lossless word-token boundaries via micro_redline.py.

V4.2.0 additive upgrades (100% backward compatible with all V4.0/V4.1 CLI/API calls):
- Optional Stage 1 -> Stage 2 handoff contract (--stage1-handoff / --stage1-manifest,
  --submission-gate / --require-stage1, --waive-stage1):
  - Refuses immediately if tracked_changes_pending == true or input has revisions.
  - Enforces P017 (sentence-boundary contract + merge symmetry), P018 (noun-stack),
    P019 (dialect injection), P020 (hyphenation witness), P021 (citation adjacency),
    and P022 (cross-reference anchor immutability).
  - Caps Stage-1 restructured locked sentences to COARSE even when pipeline runs FINE.
  - Runs post-Stage-2 anti-regression (<=2% per-section hyphen-neutral drift, <=8%
    cumulative S0->S2 parity, per-paragraph zero new em dashes / high-severity style /
    cadence streak regressions), writing stage1_verification.json, stage1_regression.json,
    and stage2_report.json hash chain.
- Optional --mech {spelling,hyphen,spelling,hyphen} (default off) generates deterministic
  <=2-token MECH proposals exempt from semantic sentence-density caps.
- Preserves format_protection.audit_pair byte-identity on ALL docProps/* metadata parts.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

from ai_style_audit import diff_findings, paragraphs, scan_paragraphs
from check_hyphenation import audit_document as audit_hyphenation_doc
from check_spelling import audit_document as audit_spelling_doc
from document_integrity import audit, get_struct
from editorial_gate import gate_edits, gate_one
from format_protection import audit_pair
from manuscript_io import ensure_utf8_stdio, load_structured
from micro_redline import UnsafeEdit, modify
from stage1_contract import (
    evaluate_post_stage2_regression,
    sentence_fingerprint_12,
    validate_handoff,
)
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
    """Apply empirically calibrated soft-QUERY cap on per-sentence token-change density.

    V4.2.0: MECH edits (category == 'mech' or verified mechanical_witness) are exempt
    from semantic edit-density caps so mechanical fixes never starve language edits.
    """
    mode_norm = normalize_mode(mode)
    cap = SENTENCE_DENSITY_CAP[mode_norm]
    by_sent: dict[tuple[int, int], list[tuple[dict, int, int, int, str]]] = {}
    sent_texts: dict[tuple[int, int], str] = {}

    for d in decisions:
        if d["status"] != "ACCEPT":
            continue
        if str(d["edit"].get("category", "")).lower() == "mech" or d.get("mechanical_witness"):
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
        sim = stxt
        for d, rel_off, blen, _, _ in sorted(items, key=lambda x: x[1], reverse=True):
            after = d["edit"]["after"]
            if 0 <= rel_off <= len(sim) - blen:
                sim = sim[:rel_off] + after + sim[rel_off + blen:]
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
        "calibration_note": "Soft-QUERY baseline calibrated on 10 single-vendor pure-Editage manuscripts (COARSE micro p95=0.238->0.25; FINE all p90=0.457->0.45); MECH edits exempt.",
    }


def _generate_mech_proposals(
    doc,
    registry: list[dict],
    mech_kinds: set[str],
    *,
    dialect: str | None,
    uk_variant: str | None,
) -> list[dict]:
    """Deterministically generate verified <=2-token MECH proposals when --mech is explicitly enabled."""
    generated: list[dict] = []
    # Map paragraph text to registry index for reliable lookup
    reg_by_text: dict[str, list[int]] = {}
    for row in registry:
        if not row["refs"]:
            reg_by_text.setdefault(row["text"], []).append(row["i"])

    def _window_context(para_txt: str, start: int, end: int, repl: str) -> tuple[str, str] | None:
        # Expand to include 1–2 surrounding words so span is uniquely locatable in paragraph
        lo = start
        hi = end
        # Expand 1 word left and 1 word right
        m_left = re.search(r"(\S+\s+)$", para_txt[:lo])
        if m_left:
            lo -= len(m_left.group(1))
        m_right = re.match(r"^(\s+\S+)", para_txt[hi:])
        if m_right:
            hi += len(m_right.group(1))
        before = para_txt[lo:hi]
        after = para_txt[lo:start] + repl + para_txt[end:hi]
        if para_txt.count(before) == 1 and before != after:
            return before, after
        return None

    if "spelling" in mech_kinds and dialect and dialect not in ("auto", "UNRESOLVED_MIXED"):
        sp = audit_spelling_doc(doc, spelling=dialect, uk_variant=uk_variant)
        repl_key = "replacement_us" if dialect == "us" else ("replacement_uk_ise" if dialect == "uk_ise" else "replacement_uk_oxford")
        for idx in sp["data"]["minority"]:
            occ = sp["data"]["occurrences"][idx]
            repl = occ.get(repl_key)
            if not repl or repl == occ["surface"]:
                continue
            p_obj = doc.paragraphs[occ["loc"]["paragraph_index"] - 1]
            cands = reg_by_text.get(p_obj.text, [])
            if len(cands) != 1:
                continue
            win = _window_context(p_obj.text, occ["loc"]["start"], occ["loc"]["end"], repl)
            if win:
                generated.append({
                    "paragraph_index": cands[0],
                    "before": win[0],
                    "after": win[1],
                    "category": "mech",
                    "proposal_class": "MECH",
                    "issue": "spelling",
                    "reason": f"MECH dialect normalization to target '{dialect}': {occ['surface']} -> {repl}",
                    "confidence": "high",
                })

    if "hyphen" in mech_kinds:
        hy = audit_hyphenation_doc(doc)
        for cand in hy["data"]["candidates"]:
            if cand["rule_id"] not in ("ALWAYS_HYPHEN_SIGNED_RANK", "ALWAYS_HYPHEN_TTEST", "ALWAYS_HYPHEN_OPEN", "UNIT_ADJECTIVE_HYPHEN", "NEVER_HYPHEN_LY_ADVERB"):
                continue
            if not cand.get("after"):
                continue
            p_obj = doc.paragraphs[cand["loc"]["paragraph_index"] - 1]
            cands = reg_by_text.get(p_obj.text, [])
            if len(cands) != 1:
                continue
            win = _window_context(p_obj.text, cand["loc"]["start"], cand["loc"]["end"], cand["after"])
            if win:
                generated.append({
                    "paragraph_index": cands[0],
                    "before": win[0],
                    "after": win[1],
                    "category": "mech",
                    "proposal_class": "MECH",
                    "issue": "hyphenation",
                    "reason": f"MECH hyphenation normalization ({cand['rule_id']}): {cand['before']} -> {cand['after']}",
                    "confidence": "high",
                })

    return generated


def _is_in_locked_sentence(para_txt: str, char_off: int, locked_hashes: set[str]) -> bool:
    if not locked_hashes:
        return False
    for s0, s1, stxt in split_sentences_with_offsets(para_txt):
        if s0 <= char_off < s1:
            return sentence_fingerprint_12(stxt) in locked_hashes
    return False


def run(
    source,
    proposals,
    out_dir,
    mode="COARSE",
    anti_ai="STRICT",
    author="Scientific editor",
    on_unsafe="block",
    *,
    stage1_handoff: str | Path | None = None,
    stage1_source: str | Path | None = None,
    require_stage1: bool = False,
    waive_stage1: str | None = None,
    dialect: str | None = None,
    uk_variant: str | None = None,
    mech: str | None = None,
):
    od = Path(out_dir)
    od.mkdir(parents=True, exist_ok=True)
    src_path = Path(source)
    data = json.loads(Path(proposals).read_text(encoding="utf-8"))
    edits = list(data.get("edits") if isinstance(data, dict) else data)
    if not isinstance(edits, list):
        raise ValueError('proposals must be list or {"edits":[]}')

    # Load structured document for Stage 1 contract verification & optional MECH generation
    before_doc = load_structured(src_path)
    handoff_info: dict = {
        "status": "NOT_REQUESTED",
        "contract_mode": False,
        "reasons": ["Standalone Stage 2 run (no --stage1-handoff provided)."],
        "dialect": None,
        "locked_sentences": [],
        "manifest": None,
    }
    if stage1_handoff is not None or require_stage1 or waive_stage1 is not None:
        handoff_info = validate_handoff(
            before_doc,
            stage1_handoff,
            stage1_source=stage1_source,
            waive_reason=waive_stage1,
        )
        verif_out = {k: v for k, v in handoff_info.items() if k != "manifest"}
        verif_out["input_docx_sha256"] = before_doc.source_sha256
        verif_out["input_text_sha256"] = before_doc.text_sha256
        (od / "stage1_verification.json").write_text(json.dumps(verif_out, ensure_ascii=False, indent=2), encoding="utf-8")

        if handoff_info["status"] == "PENDING_REVISIONS":
            raise RuntimeError("STAGE1_PENDING_REVISIONS: " + "; ".join(handoff_info["reasons"]))
        if require_stage1 and handoff_info["status"] not in ("VERIFIED", "RESAVED", "WAIVED"):
            raise RuntimeError(f"STAGE1_HANDOFF_BLOCKED ({handoff_info['status']}): " + "; ".join(handoff_info["reasons"]))

    contract_mode = bool(handoff_info.get("contract_mode"))
    locked_hashes = set(handoff_info.get("locked_sentences") or [])
    effective_dialect = dialect
    if (not effective_dialect or effective_dialect == "auto") and handoff_info.get("dialect") and handoff_info["dialect"] != "auto":
        effective_dialect = handoff_info["dialect"]
    if effective_dialect == "auto":
        effective_dialect = None

    from reference_protection import assert_safe_edit, manifest as references_manifest, parse as parse_doc

    with ZipFile(src_path) as zin:
        styles_root = parse_doc(zin.read("word/styles.xml")) if "word/styles.xml" in zin.namelist() else None
        registry = references_manifest(parse_doc(zin.read("word/document.xml")), styles_root=styles_root)

    # Optional deterministic MECH proposal generation (--mech spelling,hyphen; default off)
    if mech:
        mech_kinds = {x.strip().lower() for x in mech.split(",") if x.strip()}
        mech_props = _generate_mech_proposals(
            before_doc,
            registry,
            mech_kinds,
            dialect=effective_dialect,
            uk_variant=uk_variant,
        )
        edits.extend(mech_props)

    para_sections = _infer_paragraph_sections(registry)
    enriched_edits = []
    resolved_locs = []
    contexts: dict[int, dict] = {}

    for idx, e in enumerate(edits):
        e_copy = dict(e)
        loc = _resolve_paragraph_index(e_copy, registry)
        resolved_locs.append(loc)
        if not e_copy.get("section") and loc[0] is not None:
            e_copy["section"] = para_sections.get(loc[0], "")
        if loc[0] is not None and loc[1] is not None:
            row = registry[loc[0]]
            before_para = row["text"]
            off = loc[1]
            b_str = e_copy.get("before", "")
            a_str = e_copy.get("after", "")
            after_para = before_para[:off] + a_str + before_para[off + len(b_str):]
            cite_spans = [(rs, re_, rkind) for rs, re_, rkind in row.get("regions", [])]
            contexts[idx] = {
                "before_paragraph": before_para,
                "after_paragraph": after_para,
                "edit_offset": off,
                "citation_spans": cite_spans,
            }
        enriched_edits.append(e_copy)

    # Gate edits (capping Stage-1 restructured locked sentences to COARSE even when pipeline runs FINE)
    decisions = []
    seen_targets = set()
    for i, e_copy in enumerate(enriched_edits):
        eff_mode = mode
        loc = resolved_locs[i]
        if contract_mode and locked_hashes and loc[0] is not None and loc[1] is not None:
            if _is_in_locked_sentence(registry[loc[0]]["text"], loc[1], locked_hashes):
                if normalize_mode(mode) in ("FINE", "L2", "L3"):
                    eff_mode = "COARSE"
        d = gate_one(
            e_copy,
            eff_mode,
            anti_ai,
            manuscript_dialect=effective_dialect,
            uk_variant=uk_variant,
            context=contexts.get(i),
            contract_mode=contract_mode,
        )
        d["proposal_id"] = i + 1
        if eff_mode != mode:
            d["locked_sentence_capped_to"] = "COARSE"
        if d["status"] == "ACCEPT":
            key = (e_copy.get("paragraph_index"), e_copy.get("before"))
            if key in seen_targets:
                d.update(status="QUERY", reason="Duplicate target; potential overlapping edits")
            seen_targets.add(key)
        decisions.append(d)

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

    density_stats = _enforce_sentence_density(decisions, registry, mode)
    for d in decisions:
        d.pop("_resolved", None)

    accepted = [d["edit"] for d in decisions if d["status"] == "ACCEPT"]
    (od / "gate_decisions.json").write_text(json.dumps(decisions, ensure_ascii=False, indent=2), encoding="utf-8")
    (od / "accepted_edits.json").write_text(json.dumps({"edits": accepted}, ensure_ascii=False, indent=2), encoding="utf-8")

    source_paras = paragraphs(src_path)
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
        "source": str(src_path),
        "mode": mode,
        "anti_ai": anti_ai,
        "on_unsafe": on_unsafe,
        "stage1_handoff_status": handoff_info["status"],
        "contract_mode": contract_mode,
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
            applied_audit = modify(
                src_path,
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
        tracked.write_bytes(src_path.read_bytes())
        clean.write_bytes(src_path.read_bytes())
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

    paragraphs_before = get_struct(src_path)["paragraphs"]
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

    strict_protection = audit_pair(src_path, tracked, clean)
    (od / "format_protection.json").write_text(json.dumps(strict_protection, ensure_ascii=False, indent=2), encoding="utf-8")
    report["format_protection"] = strict_protection["status"]
    if strict_protection["status"] != "PASS":
        report.update(status="BLOCKED_FORMAT_PROTECTION")
        (od / "delivery_gate.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        raise RuntimeError("Source formatting/structure was changed; delivery blocked")

    i_t = audit(src_path, tracked, authorized_front_changes=allowed_front)
    i_c = audit(src_path, clean, authorized_front_changes=allowed_front)
    report["tracked_integrity"] = i_t
    report["clean_integrity"] = i_c

    after_doc = load_structured(clean)
    # Post-Stage-2 anti-regression check when in contract mode
    regression_report = None
    if contract_mode:
        regression_report = evaluate_post_stage2_regression(
            before_doc,
            after_doc,
            handoff_info,
            style_delta=style_delta,
        )
        (od / "stage1_regression.json").write_text(json.dumps(regression_report, ensure_ascii=False, indent=2), encoding="utf-8")
        report["stage1_regression"] = regression_report["status"]

    if not all(x["status"] == "PASS" for x in [i_t, i_c]):
        report["status"] = "BLOCKED_STRUCTURE"
    elif regression_report and regression_report["status"] != "PASS":
        # Do not publish deliverables when aggregate Stage 1 regression gate fails
        tracked.unlink(missing_ok=True)
        clean.unlink(missing_ok=True)
        report["status"] = "BLOCKED_STAGE1_REGRESSION"
    elif style_delta["high_severity_introduced_count"] > 0:
        report["status"] = "XML_PASS_STYLE_REGRESSION"
    elif report["skipped_unsafe"] > 0:
        report["status"] = "XML_PASS_PARTIAL"
    else:
        report["status"] = "XML_PASS_RENDER_REQUIRED"

    (od / "delivery_gate.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    # Write Stage 2 hash-chain provenance receipt
    stage2_receipt = {
        "schema_version": 1,
        "tool_version": "4.2.0",
        "input_docx_sha256": before_doc.source_sha256,
        "input_text_sha256": before_doc.text_sha256,
        "output_docx_sha256": after_doc.source_sha256 if clean.exists() else None,
        "output_text_sha256": after_doc.text_sha256 if clean.exists() else None,
        "stage1_handoff_status": handoff_info["status"],
        "delivery_status": report["status"],
    }
    (od / "stage2_report.json").write_text(json.dumps(stage2_receipt, ensure_ascii=False, indent=2), encoding="utf-8")

    if report["status"] == "BLOCKED_STRUCTURE":
        raise RuntimeError("Document integrity check failed; inspect delivery_gate.json")
    if report["status"] == "BLOCKED_STAGE1_REGRESSION":
        raise RuntimeError("Post-Stage-2 anti-regression gate failed; inspect stage1_regression.json")
    return report


def main():
    ensure_utf8_stdio()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source")
    p.add_argument("proposals")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--mode", choices=["COARSE", "FINE", "L1", "L2", "L3"], default="L1")
    p.add_argument("--anti-ai", choices=["OFF", "STANDARD", "STRICT"], default="STRICT")
    p.add_argument("--on-unsafe", choices=["block", "query"], default="block")
    p.add_argument("--author", default="Scientific editor")
    p.add_argument("--stage1-handoff", "--stage1-manifest", dest="stage1_handoff", default=None)
    p.add_argument("--stage1-source", default=None)
    p.add_argument("--submission-gate", "--require-stage1", dest="require_stage1", action="store_true")
    p.add_argument("--waive-stage1", default=None)
    p.add_argument("--dialect", choices=["auto", "us", "uk", "uk_oxford", "uk_ise"], default="auto")
    p.add_argument("--uk-variant", choices=["ise", "ize"], default=None)
    p.add_argument("--mech", default=None, help="Optional comma-separated MECH auto-proposals: spelling,hyphen (off by default)")
    a = p.parse_args()
    try:
        r = run(
            a.source,
            a.proposals,
            a.out_dir,
            a.mode,
            a.anti_ai,
            a.author,
            on_unsafe=a.on_unsafe,
            stage1_handoff=a.stage1_handoff,
            stage1_source=a.stage1_source,
            require_stage1=a.require_stage1,
            waive_stage1=a.waive_stage1,
            dialect=a.dialect,
            uk_variant=a.uk_variant,
            mech=a.mech,
        )
    except Exception as e:
        print("V3_PIPELINE_BLOCKED:", e, file=sys.stderr)
        sys.exit(2)
    print(
        json.dumps(
            {
                k: r[k]
                for k in [
                    "status", "stage1_handoff_status", "proposals", "accepted", "applied",
                    "skipped_unsafe", "query", "rejected", "style_delta_summary",
                    "edit_telemetry", "tracked", "clean", "visual_qa",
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
