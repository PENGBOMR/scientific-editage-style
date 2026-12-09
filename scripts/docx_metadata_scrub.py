#!/usr/bin/env python3
"""Standalone opt-in DOCX metadata scrub utility (V4.2.0).

Strictly separate from v3_pipeline.py so format_protection.py's byte-identical
non-text ZIP part guarantee during language redlining is never weakened.
- Never overwrites the input file in place.
- Cleans only docProps/core.xml and docProps/app.xml by default.
- Preserves docProps/custom.xml (e.g. ZOTERO_PREF_*) byte-for-byte by default.
- Preserves ZIP entry order, compression, [Content_Types].xml, word/document.xml,
  and verifies post-scrub byte identity + text_sha256 invariance before publishing.
"""
from __future__ import annotations

import argparse
from copy import copy
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from check_docx_metadata import (
    BLINDED_CUSTOM_KEYS,
    CP_NS,
    CUST_NS,
    DC_NS,
    DCTERMS_NS,
    EP_NS,
    GENERATOR_CUSTOM_KEYS,
    SAFE_TEMPLATES,
    SENTINEL_UTC,
    MIN_VALID_UTC,
    W_BR,
    _collapse_ws,
    _is_generator_text,
    _local_tag,
    _parse_iso_utc,
    audit as audit_metadata,
)

# Register canonical OOXML docProps namespace prefixes so output XML stays clean
ET.register_namespace("cp", CP_NS)
ET.register_namespace("dc", DC_NS)
ET.register_namespace("dcterms", DCTERMS_NS)
ET.register_namespace("dcmitype", "http://purl.org/dc/dcmitype/")
ET.register_namespace("xsi", "http://www.w3.org/2001/XMLSchema-instance")
ET.register_namespace("vt", "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes")


def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _sha256_file(p: Path) -> str:
    return _sha256_bytes(p.read_bytes())


def _canonical_doc_text_sha256(doc_xml_bytes: bytes) -> str:
    """Compute canonical accepted-view visible text SHA-256 directly from word/document.xml."""
    root = ET.fromstring(doc_xml_bytes)
    lines: list[str] = []

    def _collect(node, buf):
        if node.tag in (W_BR + "del", W_BR + "moveFrom", W_BR + "delText", W_BR + "instrText"):
            return
        if node.tag == W_BR + "t" and node.text:
            buf.append(node.text)
        elif node.tag == "{http://schemas.openxmlformats.org/officeDocument/2006/math}t" and node.text:
            buf.append(node.text)
        elif node.tag == W_BR + "tab":
            buf.append("\t")
        elif node.tag in (W_BR + "br", W_BR + "cr"):
            buf.append("\n")
        for ch in node:
            _collect(ch, buf)

    for pnode in root.iter(W_BR + "p"):
        buf: list[str] = []
        _collect(pnode, buf)
        txt = "".join(buf).replace("\u00a0", " ")
        txt = re.sub(r"[ \t]+", " ", txt).strip()
        if txt:
            lines.append(txt)
    return _sha256_bytes("\n".join(lines).encode("utf-8"))


def _has_pending_revisions(doc_xml_bytes: bytes) -> bool:
    root = ET.fromstring(doc_xml_bytes)
    for el in root.iter():
        if el.tag in (W_BR + "ins", W_BR + "del", W_BR + "moveFrom", W_BR + "moveTo"):
            return True
    return False


def _serialize_xml(root: ET.Element, default_ns: str | None = None) -> bytes:
    if default_ns:
        ET.register_namespace("", default_ns)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _scrub_core(raw: bytes, *, blinded: bool) -> tuple[bytes, list[dict]]:
    root = ET.fromstring(raw)
    changes: list[dict] = []
    for el in list(root):
        local = _local_tag(el.tag)
        val = _collapse_ws(el.text)
        remove = False
        reason = None
        redacted = False

        if local in ("creator", "description", "lastModifiedBy") and _is_generator_text(val):
            remove = True
            reason = "METADATA_GENERATOR_FINGERPRINT"
        elif blinded and local in ("creator", "lastModifiedBy") and val:
            remove = True
            reason = "BLINDED_IDENTITY"
            redacted = True
        elif local in ("created", "modified") and val:
            dt = _parse_iso_utc(val)
            if dt is None or dt == SENTINEL_UTC or dt < MIN_VALID_UTC:
                remove = True
                reason = "METADATA_SENTINEL_TIMESTAMP"

        if remove:
            root.remove(el)
            changes.append({
                "part": "docProps/core.xml",
                "element": local,
                "reason": reason,
                "transition": "present -> removed" if redacted else f"{val} -> removed",
            })
    if not changes:
        return raw, []
    return _serialize_xml(root), changes


def _scrub_app(raw: bytes, *, blinded: bool, remove_suspect_stats: bool, audit_issues: list[dict]) -> tuple[bytes, list[dict]]:
    root = ET.fromstring(raw)
    changes: list[dict] = []
    suspect_props = {
        iss["property"]
        for iss in audit_issues
        if iss.get("part") == "docProps/app.xml" and iss.get("code") in ("APP_STAT_ZERO", "APP_STAT_SUSPECT", "APP_STAT_UNKNOWN")
    }
    gen_app_removed = False
    for el in list(root):
        local = _local_tag(el.tag)
        val = _collapse_ws(el.text)
        remove = False
        reason = None
        redacted = False

        if local == "Application" and _is_generator_text(val):
            remove = True
            reason = "METADATA_GENERATOR_FINGERPRINT"
            gen_app_removed = True
        elif local == "Template" and val and val.lower() not in SAFE_TEMPLATES:
            remove = True
            reason = "METADATA_TEMPLATE_LEAK"
            redacted = blinded
        elif blinded and local in ("Company", "Manager") and val:
            remove = True
            reason = "BLINDED_IDENTITY"
            redacted = True
        elif remove_suspect_stats and local in suspect_props:
            remove = True
            reason = "APP_STAT_REMOVED"

        if remove:
            root.remove(el)
            changes.append({
                "part": "docProps/app.xml",
                "element": local,
                "reason": reason,
                "transition": "present -> removed" if redacted else f"{val} -> removed",
            })
    if gen_app_removed:
        for el in list(root):
            if _local_tag(el.tag) == "AppVersion":
                val = _collapse_ws(el.text)
                root.remove(el)
                changes.append({
                    "part": "docProps/app.xml",
                    "element": "AppVersion",
                    "reason": "METADATA_GENERATOR_FINGERPRINT",
                    "transition": f"{val} -> removed" if not blinded else "present -> removed",
                })
    if not changes:
        return raw, []
    return _serialize_xml(root, default_ns=EP_NS), changes


def _scrub_custom(raw: bytes, *, blinded: bool, drop_custom: bool) -> tuple[bytes, list[dict]]:
    """By default preserve docProps/custom.xml byte-for-byte (protects ZOTERO_PREF_*)."""
    if not blinded and not drop_custom:
        return raw, []
    root = ET.fromstring(raw)
    changes: list[dict] = []
    for el in list(root):
        if _local_tag(el.tag) != "property":
            continue
        pname = (el.get("name") or "").strip()
        pnorm = pname.lower()
        if drop_custom:
            root.remove(el)
            changes.append({
                "part": "docProps/custom.xml",
                "element": pname,
                "reason": "DROP_CUSTOM_EXPLICIT",
                "transition": "present -> removed",
            })
        elif blinded and not pname.upper().startswith("ZOTERO_PREF") and (pnorm in BLINDED_CUSTOM_KEYS or pnorm in GENERATOR_CUSTOM_KEYS):
            root.remove(el)
            changes.append({
                "part": "docProps/custom.xml",
                "element": pname,
                "reason": "BLINDED_IDENTITY" if pnorm in BLINDED_CUSTOM_KEYS else "METADATA_GENERATOR_FINGERPRINT",
                "transition": "present -> removed",
            })
    if not changes:
        return raw, []
    return _serialize_xml(root, default_ns=CUST_NS), changes


def scrub_metadata(
    input_path: str | Path,
    output_path: str | Path | None = None,
    *,
    log_path: str | Path | None = None,
    expected_input_sha256: str | None = None,
    delivery_gate: str | Path | None = None,
    blinded: bool = False,
    submission_mode: bool = False,
    remove_suspect_stats: bool = False,
    drop_custom: bool = False,
    dry_run: bool = False,
) -> dict:
    inp = Path(input_path)
    if not inp.exists():
        raise FileNotFoundError(f"Input DOCX not found: {inp}")
    if output_path is not None and inp.resolve() == Path(output_path).resolve():
        raise ValueError("Refusing to overwrite input DOCX in place; supply a distinct --out path.")

    input_sha = _sha256_file(inp)
    if expected_input_sha256 and input_sha != expected_input_sha256.lower():
        raise ValueError(f"Input SHA-256 mismatch: expected {expected_input_sha256}, got {input_sha}")

    gate_ref = None
    if delivery_gate is not None:
        gp = Path(delivery_gate)
        gate_data = json.loads(gp.read_text(encoding="utf-8"))
        if gate_data.get("format_protection") != "PASS":
            raise ValueError(f"Delivery gate receipt {gp} does not have format_protection == PASS")
        gate_ref = {"path": str(gp.name), "status": gate_data.get("status"), "format_protection": gate_data.get("format_protection")}

    pre_audit = audit_metadata(inp, blinded=blinded, submission_mode=submission_mode)

    with ZipFile(inp, "r") as zi:
        infolist = zi.infolist()
        names = [info.filename for info in infolist]
        if len(names) != len(set(names)):
            raise ValueError("Refusing DOCX with ambiguous duplicate ZIP member names.")
        if any(n.startswith("_xmlsignatures/") for n in names):
            raise ValueError("Refusing digitally signed DOCX package.")
        if "word/document.xml" not in names:
            raise ValueError("DOCX missing word/document.xml.")
        doc_xml_bytes = zi.read("word/document.xml")
        if _has_pending_revisions(doc_xml_bytes):
            raise ValueError("Input DOCX has pending tracked revisions (w:ins/w:del); accept revisions first.")
        doc_xml_sha = _sha256_bytes(doc_xml_bytes)
        text_sha = _canonical_doc_text_sha256(doc_xml_bytes)

        replacements: dict[str, bytes] = {}
        all_changes: list[dict] = []
        per_part_digests: dict[str, dict] = {}

        for target, fn in (
            ("docProps/core.xml", lambda raw: _scrub_core(raw, blinded=blinded)),
            ("docProps/app.xml", lambda raw: _scrub_app(raw, blinded=blinded, remove_suspect_stats=remove_suspect_stats, audit_issues=pre_audit["data"]["issues"])),
            ("docProps/custom.xml", lambda raw: _scrub_custom(raw, blinded=blinded, drop_custom=drop_custom)),
        ):
            if target in names:
                before_raw = zi.read(target)
                after_raw, chg = fn(before_raw)
                if chg:
                    replacements[target] = after_raw
                    all_changes.extend(chg)
                    per_part_digests[target] = {
                        "before_sha256": _sha256_bytes(before_raw),
                        "after_sha256": _sha256_bytes(after_raw),
                    }

        result: dict = {
            "schema_version": 1,
            "mode": "dry_run" if (dry_run or output_path is None) else "write",
            "input_file": inp.name,
            "input_sha256": input_sha,
            "output_file": Path(output_path).name if output_path else None,
            "output_sha256": None,
            "word_document_xml_sha256": doc_xml_sha,
            "text_sha256": text_sha,
            "delivery_gate_receipt": gate_ref,
            "blinded": blinded,
            "submission_mode": submission_mode,
            "custom_xml_preserved": "docProps/custom.xml" not in replacements,
            "changed_parts": sorted(replacements.keys()),
            "per_part_digests": per_part_digests,
            "changes": all_changes,
            "pre_audit_status": pre_audit["status"],
            "post_audit_status": None,
            "warnings": (["--drop-custom removed docProps/custom.xml entries (may affect Zotero preferences)"] if drop_custom else []),
        }

        if dry_run or output_path is None:
            if log_path is not None:
                Path(log_path).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return result

        outp = Path(output_path)
        outp.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".scrub_", suffix=".docx", dir=str(outp.parent))
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            with ZipFile(tmp_path, "w") as zo:
                for info in infolist:
                    data = replacements[info.filename] if info.filename in replacements else zi.read(info.filename)
                    zo.writestr(copy(info), data)

            # Self-verification on reopened archive before publishing
            with ZipFile(tmp_path, "r") as zv:
                if zv.testzip() is not None:
                    raise RuntimeError("CRC failure in scrubbed DOCX archive")
                out_names = [i.filename for i in zv.infolist()]
                if out_names != names:
                    raise RuntimeError("ZIP member list or order changed during metadata scrub")
                allowed_changed = set(replacements.keys())
                for name in names:
                    if name in allowed_changed:
                        continue
                    if zv.read(name) != zi.read(name):
                        raise RuntimeError(f"Non-target ZIP member altered during scrub: {name}")
                out_doc_bytes = zv.read("word/document.xml")
                if _sha256_bytes(out_doc_bytes) != doc_xml_sha:
                    raise RuntimeError("word/document.xml SHA-256 changed during scrub")
                if _canonical_doc_text_sha256(out_doc_bytes) != text_sha:
                    raise RuntimeError("Canonical text_sha256 changed during scrub")

            post_audit = audit_metadata(tmp_path, blinded=blinded, submission_mode=submission_mode)
            os.replace(tmp_path, outp)
            result["output_sha256"] = _sha256_file(outp)
            result["post_audit_status"] = post_audit["status"]
            result["verification"] = "PASS"
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

    if log_path is not None:
        Path(log_path).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main():
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            try:
                _s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path, help="Accepted clean DOCX to scrub (never overwritten)")
    ap.add_argument("--out", type=Path, help="Output DOCX path (omit or pass --dry-run to preview only)")
    ap.add_argument("--write", action="store_true", help="Explicitly confirm write when --out is given")
    ap.add_argument("--dry-run", action="store_true", help="Preview changes without writing an output DOCX")
    ap.add_argument("--log", type=Path, help="Write JSON diff receipt to this path")
    ap.add_argument("--expected-input-sha256", help="Verify exact input SHA-256 before scrubbing")
    ap.add_argument("--delivery-gate", type=Path, help="Optional v3_pipeline delivery_gate.json receipt to verify")
    ap.add_argument("--blinded", action="store_true", help="Remove author/company/manager/custom identity fields (redacted log)")
    ap.add_argument("--submission-mode", action="store_true", help="Audit post-scrub output with --submission-mode")
    ap.add_argument("--remove-suspect-stats", action="store_true", help="Remove zero/suspect app.xml stats so Word recalculates them")
    ap.add_argument("--drop-custom", action="store_true", help="WARNING: drop docProps/custom.xml properties (may drop ZOTERO_PREF_*)")
    args = ap.parse_args()

    is_dry = args.dry_run or (args.out is None)
    try:
        res = scrub_metadata(
            args.input,
            args.out,
            log_path=args.log,
            expected_input_sha256=args.expected_input_sha256,
            delivery_gate=args.delivery_gate,
            blinded=args.blinded,
            submission_mode=args.submission_mode,
            remove_suspect_stats=args.remove_suspect_stats,
            drop_custom=args.drop_custom,
            dry_run=is_dry,
        )
    except Exception as exc:
        print(f"METADATA_SCRUB_ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)

    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
