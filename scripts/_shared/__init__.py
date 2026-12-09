# VENDORED — DO NOT EDIT; edit upstream in PENGBOMR/human-plain-scientific-writing
"""Shared pure-stdlib foundation for Stage 1 (human-plain-scientific-writing)
and Stage 2 (scientific-editage-style).

Zero external dependencies (Python 3.10+ stdlib only).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .manuscript_structure import (
    Document,
    Inline,
    InputError,
    Paragraph,
    Span,
    canonical_text,
    canonical_text_sha256,
    hyphen_neutral_word_count,
    is_productive_triple_hyphen,
    load_document_structure,
    load_shared_compounds,
    validate_shared_compounds,
)
from .cadence_metrics import (
    SentenceRecord,
    evaluate_cadence,
    prose_word_count,
    scope_for_section,
    split_sentences_local,
)

SHARED_DIR = Path(__file__).resolve().parent


def load_shared_json(filename: str) -> dict:
    path = SHARED_DIR / filename
    return json.loads(path.read_text(encoding="utf-8"))


def load_style_ownership() -> dict:
    data = load_shared_json("style_ownership.json")
    rules = data.get("rules", {})
    for rule_id, owners in rules.items():
        abs_count = sum(1 for v in owners.values() if v == "absolute")
        if abs_count != 1:
            raise ValueError(
                f"Ownership invariant violated for {rule_id}: expected 1 absolute owner, got {abs_count}"
            )
    return data


def verify_shared_manifest() -> tuple[bool, list[str]]:
    manifest_path = SHARED_DIR / "SHARED_MANIFEST.json"
    if not manifest_path.exists():
        return False, ["SHARED_MANIFEST.json missing"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    files = manifest.get("files", {})
    for rel_name, expected_sha in sorted(files.items()):
        fpath = SHARED_DIR / rel_name
        if not fpath.exists():
            errors.append(f"missing: {rel_name}")
            continue
        actual = hashlib.sha256(fpath.read_bytes()).hexdigest()
        if actual != expected_sha:
            errors.append(f"sha256 mismatch for {rel_name}: expected {expected_sha}, got {actual}")
    return len(errors) == 0, errors


__all__ = [
    "Document",
    "Inline",
    "InputError",
    "Paragraph",
    "SHARED_DIR",
    "SentenceRecord",
    "Span",
    "canonical_text",
    "canonical_text_sha256",
    "evaluate_cadence",
    "hyphen_neutral_word_count",
    "is_productive_triple_hyphen",
    "load_document_structure",
    "load_shared_compounds",
    "load_shared_json",
    "load_style_ownership",
    "prose_word_count",
    "scope_for_section",
    "split_sentences_local",
    "validate_shared_compounds",
    "verify_shared_manifest",
]
