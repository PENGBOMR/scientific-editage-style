#!/usr/bin/env python3
"""Stage 1 -> Stage 2 handoff manifest validator & post-Stage-2 anti-regression checker (V4.2.0).

Pure Python stdlib. Shared by audit_manuscript.py and v3_pipeline.py.
Validates privacy-clean stage1_handoff.json (schema 1.0) emitted by
human-plain-scientific-writing V1.3.0 (plain_human_audit.py v4), rejects
duplicate JSON keys and booleans-as-integers, verifies SHA-256 bindings and
shared _shared/SHARED_MANIFEST.json parity, and enforces post-Stage-2
<=2% per-section drift, <=8% cumulative S0->S2 parity, and zero cadence/AI regression.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re

from _shared import (
    Document,
    SentenceRecord,
    evaluate_cadence,
    hyphen_neutral_word_count,
    load_document_structure,
    load_shared_compounds,
    prose_word_count,
    scope_for_section,
    split_sentences_local,
)

SHA64_RE = re.compile(r"^[a-f0-9]{64}$")
SCRIPTS_DIR = Path(__file__).resolve().parent
SHARED_MANIFEST_PATH = SCRIPTS_DIR / "_shared" / "SHARED_MANIFEST.json"
ALLOWED_S1_VERDICTS = {"PASS", "PASS_WITH_WARNINGS", "WARN"}


def _strict_json_loads(raw_text: str) -> dict:
    """Parse JSON while rejecting duplicate keys at any object nesting level."""
    def _no_dups(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj:
                raise ValueError(f"Duplicate JSON key in handoff manifest: {k!r}")
            obj[k] = v
        return obj
    data = json.loads(raw_text, object_pairs_hook=_no_dups)
    if not isinstance(data, dict):
        raise ValueError("Handoff manifest root must be a JSON object")
    return data


def _is_strict_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _parse_utc(ts: str | None) -> datetime | None:
    if not isinstance(ts, str) or not ts.strip():
        return None
    s = ts.strip()
    if s.endswith("Z") or s.endswith("z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _render_para_plain(p) -> str:
    """Mirror Stage 1 paragraph prose rendering (stripping citation/affil superscripts)."""
    chars = list(p.text)
    n = len(chars)
    for inl in p.inlines:
        if inl.kind in ("SUP_CITE", "SUP_AFFIL", "SUP_FOOTMARK", "FIELD_CITE", "FIELD_BIB"):
            for i in range(max(0, inl.span.start), min(n, inl.span.end)):
                chars[i] = " "
    return re.sub(r"[ \t]+", " ", "".join(chars)).strip()


def compute_section_word_counts(doc: Document) -> dict[str, dict]:
    """Compute hyphen-neutral & raw prose word counts per leaf heading_sha256_12."""
    compounds = load_shared_compounds()
    buckets: dict[str, dict] = {}
    for p in doc.paragraphs:
        if p.role not in ("PROSE", "LIST_ITEM"):
            continue
        if p.section in ("FRONT_MATTER", "REFERENCES"):
            continue
        h12 = hashlib.sha256(p.section_id.encode("utf-8")).hexdigest()[:12]
        if h12 not in buckets:
            buckets[h12] = {
                "heading_sha256_12": h12,
                "section_role": p.section,
                "raw_words": 0,
                "hyphen_neutral_words": 0,
            }
        txt = _render_para_plain(p)
        buckets[h12]["raw_words"] += len(re.findall(r"[A-Za-z0-9]+(?:['\u2019\-][A-Za-z0-9]+)*", txt))
        buckets[h12]["hyphen_neutral_words"] += hyphen_neutral_word_count(txt, compounds=compounds)
    return {k: v for k, v in buckets.items() if v["raw_words"] > 0}


def sentence_fingerprint_12(sentence: str) -> str:
    return hashlib.sha256(re.sub(r"\s+", " ", sentence.strip()).encode("utf-8")).hexdigest()[:12]


def validate_handoff(
    doc: Document,
    handoff_path: str | Path | None = None,
    *,
    stage1_source: str | Path | None = None,
    waive_reason: str | None = None,
) -> dict:
    """Validate stage1_handoff.json against the input Document.

    Returns dict with keys:
      status: VERIFIED | RESAVED | MISMATCH | ABSENT | WAIVED | INVALID |
              S1_FAIL | S1_PARITY_FAIL | PENDING_REVISIONS | NOT_REQUESTED
      contract_mode: bool (True only for VERIFIED / RESAVED)
      reasons: list[str]
      dialect: str | None
      locked_sentences: set[str] (sorted list in JSON)
      manifest: dict | None
    """
    if handoff_path is None:
        if waive_reason:
            return {
                "status": "WAIVED",
                "contract_mode": False,
                "waive_reason": waive_reason,
                "reasons": [f"Stage 1 handoff explicitly waived: {waive_reason}"],
                "dialect": None,
                "locked_sentences": [],
                "manifest": None,
            }
        return {
            "status": "ABSENT",
            "contract_mode": False,
            "reasons": ["No --stage1-handoff manifest provided"],
            "dialect": None,
            "locked_sentences": [],
            "manifest": None,
        }

    hp = Path(handoff_path)
    if not hp.exists():
        return {
            "status": "INVALID",
            "contract_mode": False,
            "reasons": [f"Handoff manifest file not found: {hp}"],
            "dialect": None,
            "locked_sentences": [],
            "manifest": None,
        }

    try:
        m = _strict_json_loads(hp.read_text(encoding="utf-8"))
    except Exception as exc:
        return {
            "status": "INVALID",
            "contract_mode": False,
            "reasons": [f"Malformed handoff manifest JSON: {exc}"],
            "dialect": None,
            "locked_sentences": [],
            "manifest": None,
        }

    reasons: list[str] = []

    # 1. Schema & producer checks
    if m.get("schema") != "plain-human-handoff":
        reasons.append(f"Unexpected schema: {m.get('schema')!r}")
    sv = str(m.get("schema_version", ""))
    if not sv.startswith("1."):
        reasons.append(f"Unsupported schema_version: {sv!r} (expected 1.x)")

    prod = m.get("producer")
    if not isinstance(prod, dict):
        reasons.append("Missing producer object")
    else:
        av = prod.get("audit_version")
        ctv = prod.get("canonical_text_version")
        if not _is_strict_int(av) or av < 4:
            reasons.append(f"producer.audit_version must be integer >= 4, got {av!r}")
        if not _is_strict_int(ctv) or ctv != 1:
            reasons.append(f"producer.canonical_text_version must be 1, got {ctv!r}")
        m_shared_sha = prod.get("shared_manifest_sha256")
        if m_shared_sha and SHARED_MANIFEST_PATH.exists():
            local_shared_sha = hashlib.sha256(SHARED_MANIFEST_PATH.read_bytes()).hexdigest()
            if m_shared_sha != local_shared_sha:
                reasons.append(
                    f"shared_manifest_sha256 mismatch: manifest={m_shared_sha[:12]} vs local={local_shared_sha[:12]}"
                )

    created_dt = _parse_utc(m.get("created_utc"))
    if created_dt is None:
        reasons.append(f"Invalid created_utc timestamp: {m.get('created_utc')!r}")
    elif created_dt > datetime.now(timezone.utc) + timedelta(hours=24):
        reasons.append(f"created_utc is in the future: {m.get('created_utc')!r}")

    out_obj = m.get("output")
    if not isinstance(out_obj, dict):
        reasons.append("Missing output object")
    else:
        for k in ("docx_sha256", "text_sha256"):
            v = out_obj.get(k)
            if not isinstance(v, str) or not SHA64_RE.fullmatch(v):
                reasons.append(f"Invalid output.{k}: expected 64-hex SHA-256")
        if not isinstance(out_obj.get("tracked_changes_pending"), bool):
            reasons.append("output.tracked_changes_pending must be boolean")

    if reasons:
        return {
            "status": "INVALID",
            "contract_mode": False,
            "reasons": reasons,
            "dialect": None,
            "locked_sentences": [],
            "manifest": m,
        }

    # 2. Pending revisions check (must refuse stacking tracked changes!)
    if out_obj.get("tracked_changes_pending") is True or doc.has_revisions:
        return {
            "status": "PENDING_REVISIONS",
            "contract_mode": False,
            "reasons": ["Input or handoff reports tracked_changes_pending=true; accept Stage 1 revisions before running Stage 2."],
            "dialect": m.get("dialect"),
            "locked_sentences": [],
            "manifest": m,
        }

    # 3. Stage 1 audit verdict & parity checks
    verdict = m.get("verdict") or (m.get("audit") or {}).get("verdict")
    fail_cnt = (m.get("audit") or {}).get("fail", 0)
    if verdict not in ALLOWED_S1_VERDICTS or (not _is_strict_int(fail_cnt)) or fail_cnt > 0:
        return {
            "status": "S1_FAIL",
            "contract_mode": False,
            "reasons": [f"Stage 1 audit did not pass (verdict={verdict!r}, fail={fail_cnt!r})."],
            "dialect": m.get("dialect"),
            "locked_sentences": [],
            "manifest": m,
        }

    mode = m.get("mode", "smooth")
    parity = m.get("parity")
    if mode == "smooth":
        if not isinstance(parity, dict) or parity.get("status") != "PASS":
            return {
                "status": "S1_PARITY_FAIL",
                "contract_mode": False,
                "reasons": [f"Stage 1 smooth-mode parity is not PASS (got {parity.get('status') if isinstance(parity, dict) else None!r})."],
                "dialect": m.get("dialect"),
                "locked_sentences": [],
                "manifest": m,
            }

    # 4. Optional Stage 1 source digest binding
    if stage1_source is not None:
        src_obj = m.get("source")
        src_p = Path(stage1_source)
        if not src_p.exists():
            return {
                "status": "MISMATCH",
                "contract_mode": False,
                "reasons": [f"Specified --stage1-source does not exist: {src_p}"],
                "dialect": m.get("dialect"),
                "locked_sentences": [],
                "manifest": m,
            }
        actual_src_sha = hashlib.sha256(src_p.read_bytes()).hexdigest()
        if not isinstance(src_obj, dict) or src_obj.get("docx_sha256") != actual_src_sha:
            return {
                "status": "MISMATCH",
                "contract_mode": False,
                "reasons": ["Stage 1 source DOCX SHA-256 does not match manifest.source.docx_sha256."],
                "dialect": m.get("dialect"),
                "locked_sentences": [],
                "manifest": m,
            }

    # 5. Output digest binding (exact docx_sha256 -> VERIFIED; resilient text_sha256 -> RESAVED; else MISMATCH)
    if doc.source_sha256 == out_obj["docx_sha256"]:
        status = "VERIFIED"
        note = "Exact DOCX byte SHA-256 matches Stage 1 handoff manifest."
    elif doc.text_sha256 == out_obj["text_sha256"]:
        status = "RESAVED"
        note = "Canonical text SHA-256 matches Stage 1 handoff manifest (re-saved after Stage 1)."
    else:
        return {
            "status": "MISMATCH",
            "contract_mode": False,
            "reasons": [
                f"Content changed after Stage 1: input text_sha256={doc.text_sha256[:12]} != manifest={out_obj['text_sha256'][:12]}."
            ],
            "dialect": m.get("dialect"),
            "locked_sentences": [],
            "manifest": m,
        }

    locks = m.get("locks") or {}
    locked_hashes = list(locks.get("restructured_sentence_sha256_12") or [])

    return {
        "status": status,
        "contract_mode": True,
        "reasons": [note],
        "dialect": m.get("dialect"),
        "locked_sentences": locked_hashes,
        "manifest": m,
    }


def _extract_cadence_records(doc: Document) -> list[SentenceRecord]:
    compounds = load_shared_compounds()
    recs: list[SentenceRecord] = []
    for p in doc.paragraphs:
        if p.role not in ("PROSE", "LIST_ITEM"):
            continue
        if p.section in ("FRONT_MATTER", "REFERENCES", "DATA_AVAILABILITY", "CODE_AVAILABILITY", "ACKNOWLEDGEMENTS", "AUTHOR_CONTRIBUTIONS", "COMPETING_INTERESTS", "FUNDING", "FIGURE_LEGENDS", "TABLES", "FIGURES", "GRAPHICAL_ABSTRACT", "BACK_MATTER"):
            continue
        txt = _render_para_plain(p)
        for idx, s in enumerate(split_sentences_local(txt), 1):
            wc = prose_word_count(s, compounds=compounds)
            recs.append(SentenceRecord(
                paragraph_index=p.index,
                local_index=idx,
                section=p.section,
                section_id=p.section_id,
                text=s,
                word_count=wc,
                eligible=True,
            ))
    return recs


def evaluate_post_stage2_regression(
    before_doc: Document,
    after_doc: Document,
    handoff_info: dict,
    *,
    style_delta: dict | None = None,
) -> dict:
    """Enforce post-Stage-2 parity (<=2% S1->S2, <=8% S0->S2) & zero cadence/AI regression."""
    errors: list[dict] = []
    warnings: list[dict] = []

    before_sec = compute_section_word_counts(before_doc)
    after_sec = compute_section_word_counts(after_doc)

    # 1. Stage 2 per-section drift cap: 100 * abs(final - accepted) <= 2 * accepted (0 -> 0 exact)
    sec_deltas: list[dict] = []
    manifest = handoff_info.get("manifest") or {}
    s0_map = {}
    parity_obj = manifest.get("parity")
    if isinstance(parity_obj, dict):
        for row in parity_obj.get("sections", []) or []:
            if "heading_sha256_12" in row:
                s0_map[row["heading_sha256_12"]] = row

    all_keys = sorted(set(before_sec.keys()) | set(after_sec.keys()))
    before_total = sum(v["hyphen_neutral_words"] for v in before_sec.values())
    after_total = sum(v["hyphen_neutral_words"] for v in after_sec.values())

    for h12 in all_keys:
        b_w = before_sec.get(h12, {}).get("hyphen_neutral_words", 0)
        a_w = after_sec.get(h12, {}).get("hyphen_neutral_words", 0)
        s2_ok = (a_w == 0) if b_w == 0 else (100 * abs(a_w - b_w) <= 2 * b_w)
        pct = round(100.0 * (a_w - b_w) / b_w, 2) if b_w > 0 else (0.0 if a_w == 0 else 100.0)
        rec = {"heading_sha256_12": h12, "stage1_words": b_w, "stage2_words": a_w, "stage2_delta_pct": pct, "pass_s2_2pct": s2_ok}
        if not s2_ok:
            errors.append({
                "code": "STAGE2_SECTION_DRIFT_EXCEEDED",
                "heading_sha256_12": h12,
                "stage1_words": b_w,
                "stage2_words": a_w,
                "delta_pct": pct,
            })
        if h12 in s0_map:
            s0_w = int(s0_map[h12].get("words_in", b_w))
            cum_cap = max(12, round(0.08 * s0_w)) if s0_w > 0 else 0
            cum_ok = (a_w == 0) if s0_w == 0 else (abs(a_w - s0_w) <= cum_cap)
            rec["stage0_words"] = s0_w
            rec["pass_s0_s2_8pct"] = cum_ok
            if not cum_ok:
                errors.append({
                    "code": "CUMULATIVE_S0_S2_PARITY_EXCEEDED",
                    "heading_sha256_12": h12,
                    "stage0_words": s0_w,
                    "stage2_words": a_w,
                    "cap_words": cum_cap,
                })
        sec_deltas.append(rec)

    tot_ok = (after_total == 0) if before_total == 0 else (100 * abs(after_total - before_total) <= 2 * before_total)
    if not tot_ok:
        errors.append({
            "code": "STAGE2_TOTAL_DRIFT_EXCEEDED",
            "stage1_total_words": before_total,
            "stage2_total_words": after_total,
        })

    # 2. Per-paragraph em-dash non-regression (cannot mask a new em dash by deleting one elsewhere!)
    for p_b, p_a in zip(before_doc.paragraphs, after_doc.paragraphs):
        if p_b.role not in ("PROSE", "LIST_ITEM"):
            continue
        em_b = p_b.text.count("—")
        em_a = p_a.text.count("—")
        if em_a > em_b:
            errors.append({
                "code": "STAGE2_EM_DASH_INTRODUCED",
                "paragraph_index": p_a.index,
                "before_count": em_b,
                "after_count": em_a,
            })

    # 3. Cadence non-regression (using shared _shared.evaluate_cadence)
    cad_b = evaluate_cadence(_extract_cadence_records(before_doc))
    cad_a = evaluate_cadence(_extract_cadence_records(after_doc))
    streaks_b = {(s["paragraph_index"], s["length"]): s for s in cad_b.get("short_streaks", [])}
    # Check if any NEW qualifying streak appeared or an existing streak lengthened / escalated
    b_by_para = {}
    for s in cad_b.get("short_streaks", []):
        b_by_para[s["paragraph_index"]] = max(b_by_para.get(s["paragraph_index"], 0), s["length"])
    for s in cad_a.get("short_streaks", []):
        prev_len = b_by_para.get(s["paragraph_index"], 0)
        if s["length"] > prev_len:
            errors.append({
                "code": "STAGE2_CADENCE_STREAK_REGRESSION",
                "paragraph_index": s["paragraph_index"],
                "before_max_streak": prev_len,
                "after_streak": s["length"],
            })
    if cad_a.get("strict_would_fail") and not cad_b.get("strict_would_fail"):
        errors.append({
            "code": "STAGE2_CADENCE_STRICT_ESCALATION",
            "before_strict_would_fail": False,
            "after_strict_would_fail": True,
        })

    # 4. High-severity style_delta non-regression
    if style_delta and style_delta.get("high_severity_introduced_count", 0) > 0:
        errors.append({
            "code": "STAGE2_HIGH_SEVERITY_STYLE_INTRODUCED",
            "count": style_delta["high_severity_introduced_count"],
            "introduced": style_delta.get("introduced", [])[:10],
        })

    return {
        "schema_version": 1,
        "status": "PASS" if not errors else "BLOCK",
        "errors": errors,
        "warnings": warnings,
        "section_deltas": sec_deltas,
        "totals": {
            "stage1_words": before_total,
            "stage2_words": after_total,
            "pass_s2_2pct": tot_ok,
        },
        "cadence": {
            "before_strict_would_fail": bool(cad_b.get("strict_would_fail", False)),
            "after_strict_would_fail": bool(cad_a.get("strict_would_fail", False)),
            "before_streaks": len(cad_b.get("short_streaks", [])),
            "after_streaks": len(cad_a.get("short_streaks", [])),
        },
    }
