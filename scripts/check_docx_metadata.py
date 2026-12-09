#!/usr/bin/env python3
"""Read-only DOCX metadata and blinded-submission hygiene auditor (V4.2.0).

Inspects docProps/core.xml, docProps/app.xml, docProps/custom.xml, plus
(in --blinded mode) word/comments.xml, word/people.xml, and revision authors
in word/document.xml. Pure Python stdlib; never mutates input files.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W_BR = "{" + W_NS + "}"
DC_NS = "http://purl.org/dc/elements/1.1/"
CP_NS = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
DCTERMS_NS = "http://purl.org/dc/terms/"
EP_NS = "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
CUST_NS = "http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"

GENERATOR_FULL_RE = re.compile(
    r"^(?:generated\s+by\s+)?(?:python-docx|pandoc|libreoffice|aspose(?:\.words)?|docx4j)(?:[\s/\-][0-9][0-9a-z.\-]*)?$",
    re.I,
)
GENERATOR_EMBED_RE = re.compile(r"\b(?:generated\s+by\s+python-docx|python-docx)\b", re.I)

SENTINEL_UTC = datetime(2013, 12, 23, 23, 15, 0, tzinfo=timezone.utc)
MIN_VALID_UTC = datetime(2000, 1, 1, 0, 0, 0, tzinfo=timezone.utc)

BLINDED_CUSTOM_KEYS = {
    "author", "authors", "creator", "lastmodifiedby", "company", "manager",
    "organisation", "organization", "institution", "affiliation", "email",
}
GENERATOR_CUSTOM_KEYS = {"generator", "application", "createdby", "description"}
SAFE_TEMPLATES = {"", "normal", "normal.dot", "normal.dotm"}
WORD_RE = re.compile(r"\b[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*\b")


def _collapse_ws(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())


def _is_generator_text(s: str | None) -> bool:
    txt = _collapse_ws(s)
    if not txt:
        return False
    return bool(GENERATOR_FULL_RE.fullmatch(txt) or GENERATOR_EMBED_RE.search(txt))


def _parse_iso_utc(s: str | None) -> datetime | None:
    txt = _collapse_ws(s)
    if not txt:
        return None
    if txt.endswith("Z") or txt.endswith("z"):
        txt = txt[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(txt)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _body_lexical_proxy(zf: ZipFile) -> tuple[int, str]:
    """Count visible lexical tokens in word/document.xml (excluding delText/instrText)."""
    if "word/document.xml" not in zf.namelist():
        return 0, ""
    try:
        root = ET.fromstring(zf.read("word/document.xml"))
    except ET.ParseError:
        return 0, ""
    parts: list[str] = []
    # Recursive walk skipping w:del, w:moveFrom, w:instrText
    def _walk(node):
        if node.tag in (W_BR + "del", W_BR + "moveFrom", W_BR + "instrText", W_BR + "delText"):
            return
        if node.tag == W_BR + "t" and node.text:
            parts.append(node.text)
        elif node.tag in (W_BR + "p", W_BR + "br", W_BR + "cr", W_BR + "tab"):
            parts.append(" ")
        for ch in node:
            _walk(ch)
    _walk(root)
    text = "".join(parts)
    return len(WORD_RE.findall(text)), text


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _find_child_text(root: ET.Element, ns_uri: str, local: str) -> str | None:
    el = root.find(f"{{{ns_uri}}}{local}")
    if el is not None and el.text is not None:
        return el.text
    for ch in root:
        if _local_tag(ch.tag) == local and ch.text is not None:
            return ch.text
    return None


def audit(
    path: str | Path,
    *,
    blinded: bool = False,
    submission_mode: bool = False,
    author_names_file: str | Path | None = None,
    profile: dict | None = None,
) -> dict:
    p = Path(path)
    if p.suffix.lower() != ".docx":
        return {
            "schema_version": 1,
            "file": str(p),
            "status": "NOT_APPLICABLE",
            "findings": [],
            "coverage": ["non_docx_input"],
            "data": {
                "parts": [],
                "issues": [],
                "blinded": blinded,
                "submission_mode": submission_mode,
                "zotero_prefs_present": False,
            },
        }

    findings: list[dict] = []
    issues: list[dict] = []
    parts_meta: list[dict] = []
    coverage: list[str] = ["docProps/core.xml", "docProps/app.xml", "docProps/custom.xml"]
    if blinded:
        coverage.extend(["word/comments.xml", "word/people.xml", "word/document.xml:revision_authors"])

    extra_custom_keys = set()
    if isinstance(profile, dict):
        for k in profile.get("blinded_custom_keys", []) or []:
            extra_custom_keys.add(str(k).strip().lower())
    blinded_keys = BLINDED_CUSTOM_KEYS | extra_custom_keys

    gen_sev = "FAIL" if submission_mode else "REVIEW"
    ts_sev = "FAIL" if submission_mode else "REVIEW"
    unreadable_sev = "FAIL" if (blinded or submission_mode) else "REVIEW"
    zotero_prefs_present = False

    def _add(part: str, prop: str, code: str, severity: str, message: str, value_present: bool = True, details: dict | None = None):
        row = {
            "part": part,
            "property": prop,
            "code": code,
            "value_present": value_present,
        }
        issues.append(row)
        findings.append({
            "code": code,
            "severity": severity,
            "loc": None,
            "related": [],
            "message": message,
            "details": {**row, **(details or {})},
        })

    try:
        zf_ctx = ZipFile(p, "r")
    except (BadZipFile, OSError) as exc:
        _add("package", "zip", "METADATA_UNREADABLE", unreadable_sev, f"Cannot open DOCX archive: {exc}", value_present=False)
        return {
            "schema_version": 1,
            "file": str(p),
            "status": "FAIL" if unreadable_sev == "FAIL" else "REVIEW",
            "findings": findings,
            "coverage": coverage,
            "data": {
                "parts": parts_meta,
                "issues": issues,
                "blinded": blinded,
                "submission_mode": submission_mode,
                "zotero_prefs_present": False,
            },
        }

    with zf_ctx as zf:
        namelist = zf.namelist()
        names = set(namelist)
        body_words, body_text = _body_lexical_proxy(zf)

        # 1. docProps/core.xml
        part_name = "docProps/core.xml"
        if part_name in names:
            raw = zf.read(part_name)
            digest = hashlib.sha256(raw).hexdigest()
            try:
                root = ET.fromstring(raw)
                parts_meta.append({"name": part_name, "present": True, "parsed": True, "sha256": digest})
                creator = _collapse_ws(_find_child_text(root, DC_NS, "creator"))
                description = _collapse_ws(_find_child_text(root, DC_NS, "description"))
                last_mod_by = _collapse_ws(_find_child_text(root, CP_NS, "lastModifiedBy"))
                created_raw = _collapse_ws(_find_child_text(root, DCTERMS_NS, "created"))
                modified_raw = _collapse_ws(_find_child_text(root, DCTERMS_NS, "modified"))

                for prop_name, val in (("dc:creator", creator), ("dc:description", description), ("cp:lastModifiedBy", last_mod_by)):
                    if _is_generator_text(val):
                        _add(
                            part_name,
                            prop_name,
                            "METADATA_GENERATOR_FINGERPRINT",
                            gen_sev,
                            f"Generator fingerprint in {part_name} ({prop_name}); provenance warning: check that citation fields were not flattened.",
                            details={"provenance_warning": "check that citation fields were not flattened", "matched_generator": val if not blinded else "<redacted>"},
                        )

                if blinded:
                    for prop_name, val in (("dc:creator", creator), ("cp:lastModifiedBy", last_mod_by)):
                        if val and not _is_generator_text(val):
                            _add(
                                part_name,
                                prop_name,
                                "BLINDED_IDENTITY",
                                "FAIL",
                                f"Blinded submission identity leakage in {part_name} ({prop_name}); value redacted.",
                                details={"redacted": True},
                            )
                        elif val and _is_generator_text(val):
                            # Generator placeholder in creator is already flagged; under blinded also ensure creator is removed
                            _add(
                                part_name,
                                prop_name,
                                "BLINDED_IDENTITY",
                                "FAIL",
                                f"Non-empty {prop_name} in {part_name} under --blinded; value redacted.",
                                details={"redacted": True},
                            )

                created_dt = _parse_iso_utc(created_raw) if created_raw else None
                modified_dt = _parse_iso_utc(modified_raw) if modified_raw else None
                now_limit = datetime.now(timezone.utc) + timedelta(hours=24)

                for prop_name, raw_ts, dt in (("dcterms:created", created_raw, created_dt), ("dcterms:modified", modified_raw, modified_dt)):
                    if not raw_ts:
                        continue
                    if dt is None:
                        _add(part_name, prop_name, "METADATA_INVALID_TIMESTAMP", ts_sev, f"Unparseable ISO timestamp in {part_name} ({prop_name}).")
                    elif dt == SENTINEL_UTC:
                        _add(
                            part_name,
                            prop_name,
                            "METADATA_SENTINEL_TIMESTAMP",
                            ts_sev,
                            f"Default python-docx sentinel timestamp (2013-12-23T23:15:00Z) in {part_name} ({prop_name}); check document provenance.",
                            details={"timestamp_utc": dt.isoformat().replace("+00:00", "Z")},
                        )
                    elif dt < MIN_VALID_UTC:
                        _add(
                            part_name,
                            prop_name,
                            "METADATA_SENTINEL_TIMESTAMP",
                            ts_sev,
                            f"Implausible pre-2000 timestamp in {part_name} ({prop_name}).",
                            details={"timestamp_utc": dt.isoformat().replace("+00:00", "Z")},
                        )
                    elif dt > now_limit:
                        _add(
                            part_name,
                            prop_name,
                            "METADATA_FUTURE_TIMESTAMP",
                            ts_sev,
                            f"Future timestamp in {part_name} ({prop_name}).",
                        )
                if created_dt and modified_dt and created_dt > modified_dt + timedelta(seconds=60):
                    _add(part_name, "dcterms:created/modified", "METADATA_TIMESTAMP_ORDER", ts_sev, f"dcterms:created is later than dcterms:modified in {part_name}.")
            except ET.ParseError:
                parts_meta.append({"name": part_name, "present": True, "parsed": False, "sha256": digest})
                _add(part_name, "xml", "METADATA_UNREADABLE", unreadable_sev, f"Malformed XML in {part_name}.")
        else:
            parts_meta.append({"name": part_name, "present": False, "parsed": False, "sha256": None})

        # 2. docProps/app.xml
        part_name = "docProps/app.xml"
        if part_name in names:
            raw = zf.read(part_name)
            digest = hashlib.sha256(raw).hexdigest()
            try:
                root = ET.fromstring(raw)
                parts_meta.append({"name": part_name, "present": True, "parsed": True, "sha256": digest})
                app_name = _collapse_ws(_find_child_text(root, EP_NS, "Application"))
                template = _collapse_ws(_find_child_text(root, EP_NS, "Template"))
                company = _collapse_ws(_find_child_text(root, EP_NS, "Company"))
                manager = _collapse_ws(_find_child_text(root, EP_NS, "Manager"))

                if _is_generator_text(app_name):
                    _add(
                        part_name,
                        "Application",
                        "METADATA_GENERATOR_FINGERPRINT",
                        gen_sev,
                        f"Generator fingerprint in {part_name} (Application); check that citation fields were not flattened.",
                        details={"matched_generator": app_name if not blinded else "<redacted>"},
                    )
                if template and template.lower() not in SAFE_TEMPLATES:
                    _add(
                        part_name,
                        "Template",
                        "METADATA_TEMPLATE_LEAK",
                        "REVIEW",
                        f"Non-default document template recorded in {part_name} (Template).",
                        details={"template": "<redacted>" if blinded else template},
                    )
                if blinded:
                    for prop_name, val in (("Company", company), ("Manager", manager)):
                        if val:
                            _add(
                                part_name,
                                prop_name,
                                "BLINDED_IDENTITY",
                                "FAIL",
                                f"Blinded submission identity leakage in {part_name} ({prop_name}); value redacted.",
                                details={"redacted": True},
                            )

                def _int_stat(tag: str) -> int | None:
                    v = _collapse_ws(_find_child_text(root, EP_NS, tag))
                    if not v:
                        return None
                    try:
                        return int(v)
                    except ValueError:
                        return None

                app_words = _int_stat("Words")
                app_chars = _int_stat("Characters")
                app_pages = _int_stat("Pages")
                if body_words > 0:
                    if app_words is not None and app_words == 0:
                        _add(
                            part_name,
                            "Words",
                            "APP_STAT_ZERO",
                            "REVIEW",
                            f"{part_name} reports Words=0 while visible body contains ~{body_words} lexical tokens.",
                            details={"app_words": 0, "visible_proxy_words": body_words},
                        )
                    elif app_words is not None and body_words >= 100 and (app_words < 0.5 * body_words or app_words > 2.0 * body_words):
                        _add(
                            part_name,
                            "Words",
                            "APP_STAT_SUSPECT",
                            "REVIEW",
                            f"{part_name} Words={app_words} deviates >2x from visible body proxy ({body_words}); likely stale cached stats.",
                            details={"app_words": app_words, "visible_proxy_words": body_words},
                        )
                    if app_chars is not None and app_chars == 0:
                        _add(
                            part_name,
                            "Characters",
                            "APP_STAT_ZERO",
                            "REVIEW",
                            f"{part_name} reports Characters=0 while visible body text exists.",
                            details={"app_chars": 0, "visible_proxy_words": body_words},
                        )
                    if app_pages is not None and app_pages == 0:
                        _add(
                            part_name,
                            "Pages",
                            "APP_STAT_UNKNOWN",
                            "INFO",
                            f"{part_name} reports Pages=0 while body exists (Word recomputes on save).",
                            details={"app_pages": 0},
                        )
            except ET.ParseError:
                parts_meta.append({"name": part_name, "present": True, "parsed": False, "sha256": digest})
                _add(part_name, "xml", "METADATA_UNREADABLE", unreadable_sev, f"Malformed XML in {part_name}.")
        else:
            parts_meta.append({"name": part_name, "present": False, "parsed": False, "sha256": None})

        # 3. docProps/custom.xml
        part_name = "docProps/custom.xml"
        if part_name in names:
            raw = zf.read(part_name)
            digest = hashlib.sha256(raw).hexdigest()
            try:
                root = ET.fromstring(raw)
                parts_meta.append({"name": part_name, "present": True, "parsed": True, "sha256": digest})
                for prop_el in list(root):
                    if _local_tag(prop_el.tag) != "property":
                        continue
                    pname = (prop_el.get("name") or "").strip()
                    pnorm = pname.lower()
                    if pname.upper().startswith("ZOTERO_PREF"):
                        zotero_prefs_present = True
                        continue
                    pval = _collapse_ws("".join(prop_el.itertext()))
                    if not pval:
                        continue
                    if pnorm in GENERATOR_CUSTOM_KEYS and _is_generator_text(pval):
                        _add(
                            part_name,
                            pname,
                            "METADATA_GENERATOR_FINGERPRINT",
                            gen_sev,
                            f"Generator fingerprint in {part_name} property '{pname}'.",
                        )
                    if blinded and pnorm in blinded_keys:
                        _add(
                            part_name,
                            pname,
                            "BLINDED_IDENTITY",
                            "FAIL",
                            f"Blinded submission identity leakage in {part_name} property '{pname}'; value redacted.",
                            details={"redacted": True},
                        )
            except ET.ParseError:
                parts_meta.append({"name": part_name, "present": True, "parsed": False, "sha256": digest})
                _add(part_name, "xml", "METADATA_UNREADABLE", unreadable_sev, f"Malformed XML in {part_name}.")
        else:
            parts_meta.append({"name": part_name, "present": False, "parsed": False, "sha256": None})

        # 4. Blinded extra identity checks (comments, people.xml, revision authors, author-names-file)
        if blinded:
            if "word/comments.xml" in names:
                try:
                    croot = ET.fromstring(zf.read("word/comments.xml"))
                    c_authors = [el.get(W_BR + "author") for el in croot.iter(W_BR + "comment") if el.get(W_BR + "author")]
                    if c_authors:
                        _add(
                            "word/comments.xml",
                            "w:comment/@w:author",
                            "BLINDED_IDENTITY",
                            "FAIL",
                            f"Blinded submission contains {len(c_authors)} comment author attribution(s); values redacted.",
                            details={"count": len(c_authors), "redacted": True},
                        )
                except ET.ParseError:
                    _add("word/comments.xml", "xml", "METADATA_UNREADABLE", "FAIL", "Malformed word/comments.xml.")
            if "word/people.xml" in names:
                try:
                    proot = ET.fromstring(zf.read("word/people.xml"))
                    p_nodes = [el for el in proot.iter() if _local_tag(el.tag) == "person"]
                    if p_nodes:
                        _add(
                            "word/people.xml",
                            "person",
                            "BLINDED_IDENTITY",
                            "FAIL",
                            f"Blinded submission contains {len(p_nodes)} entry/entries in word/people.xml; values redacted.",
                            details={"count": len(p_nodes), "redacted": True},
                        )
                except ET.ParseError:
                    _add("word/people.xml", "xml", "METADATA_UNREADABLE", "FAIL", "Malformed word/people.xml.")
            if "word/document.xml" in names:
                try:
                    droot = ET.fromstring(zf.read("word/document.xml"))
                    rev_authors = 0
                    for el in droot.iter():
                        if _local_tag(el.tag) in {"ins", "del", "moveFrom", "moveTo", "rPrChange", "pPrChange", "sectPrChange", "tblPrChange"}:
                            if el.get(W_BR + "author"):
                                rev_authors += 1
                    if rev_authors:
                        _add(
                            "word/document.xml",
                            "revision/@w:author",
                            "BLINDED_IDENTITY",
                            "FAIL",
                            f"Blinded submission contains {rev_authors} revision author attribute(s); accept revisions before blinding.",
                            details={"count": rev_authors, "redacted": True},
                        )
                except ET.ParseError:
                    _add("word/document.xml", "xml", "METADATA_UNREADABLE", "FAIL", "Malformed word/document.xml.")
            if author_names_file:
                anp = Path(author_names_file)
                if anp.exists():
                    names_list = [ln.strip() for ln in anp.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
                    hit_count = 0
                    for nm in names_list:
                        if re.search(rf"(?<!\w){re.escape(nm)}(?!\w)", body_text, re.I):
                            hit_count += 1
                    if hit_count:
                        _add(
                            "word/document.xml",
                            "body_author_names",
                            "BLINDED_BODY_NAME_LEAK",
                            "FAIL",
                            f"Blinded submission body matches {hit_count} supplied author name(s); values redacted (<redacted>).",
                            details={"matched_name_count": hit_count, "redacted": True},
                        )

    if any(f["severity"] == "FAIL" for f in findings):
        status = "FAIL"
    elif any(f["severity"] == "REVIEW" for f in findings):
        status = "REVIEW"
    else:
        status = "PASS"

    return {
        "schema_version": 1,
        "file": str(p),
        "status": status,
        "findings": findings,
        "coverage": coverage,
        "data": {
            "parts": parts_meta,
            "issues": issues,
            "blinded": blinded,
            "submission_mode": submission_mode,
            "zotero_prefs_present": zotero_prefs_present,
        },
    }


def main():
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            try:
                _s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file", type=Path)
    ap.add_argument("--blinded", action="store_true", help="Fail on author/company/comment/revision identity leaks (redacted)")
    ap.add_argument("--submission-mode", action="store_true", help="Escalate generator fingerprints and sentinel timestamps to FAIL")
    ap.add_argument("--author-names-file", type=Path, help="Optional local newline-delimited author names file for --blinded body check")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    res = audit(
        args.file,
        blinded=args.blinded,
        submission_mode=args.submission_mode,
        author_names_file=args.author_names_file,
    )
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"DOCX metadata audit: {res['status']} — {args.file}")
        for f in res["findings"]:
            print(f"[{f['severity']}] {f['code']}: {f['message']}")
    raise SystemExit(1 if res["status"] == "FAIL" else 0)


if __name__ == "__main__":
    main()
