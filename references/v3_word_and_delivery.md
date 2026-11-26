# V3 — Word 原生修订与交付门禁

## Mandatory inputs and outputs

Input DOCX must remain intact. The editor must generate `proposals.json` from a careful read and approved sourced rules. Deliver:

- `manuscript_v3_tracked.docx` (real Word `w:del`/`w:ins` revision objects, separately accept/rejectable)
- `manuscript_v3_clean.docx` (accepted projection of *the same* revisions)
- `gate_decisions.json` (ACCEPT/QUERY/REJECT, with rationale)
- `native_redline_log.json` (exact changed span and ID)
- `delivery_gate.json` (package/object integrity findings)
- optional `author_queries.md` (science, claims, protected field changes)

## Runnable procedure

From the installed Skill root:

```bash
python scripts/v3_pipeline.py manuscript.docx proposals.json --out-dir v3_output --mode L1 --anti-ai STRICT
python scripts/ai_style_audit.py manuscript.docx --level STRICT --out v3_output/ai_style_diagnostics.json
```

The pipeline leaves all non-ACCEPT suggestions out of the file. **Review `QUERY` decisions**; never hide them. The pipeline's `XML_PASS_RENDER_REQUIRED` is NOT publication-ready or visually complete. Run the standard DOCX rendering tool (`render_docx.py` from your environment) on tracked *and* clean versions and visually inspect all pages for layout changes, tables, equations, figure captions, text boxes, footnotes, and references. If failed, fix and rerender before releasing. Scripts cannot replace human inspection of Word.

For an existing tracked DOCX, `micro_redline.py` intentionally refuses to stack conflicting revisions; resolve prior revisions in a copy or adopt a dedicated merge strategy. Never flatten EndNote/Zotero fields merely to make edits easy.

## Example proposal schema (illustrative sourced A-style case)

```json
{
  "edits": [
    {
      "before": "variations of vegetation CUE",
      "after": "variations in vegetation CUE",
      "category": "idiomatic",
      "issue": "preposition",
      "reason": "The editor's source example supports 'variation in' for the quantity that varies.",
      "confidence": "high"
    }
  ]
}
```

The source phrase is documented in `references/corpus_grounded_style_spec_v2.md`, A category. Prefer providing `paragraph_index` when a phrase occurs more than once.

## OOXML precautions

- Tables, figures/media, MathType and Word OMML, equations, fields, footnotes/endnotes, citations, bookmarks, comments, headers, content controls, styles, tracked revisions and relationships must not be removed to enable language edits.
- The existing v2 `scripts/micro_redline.py` refuses unsupported runs or mixed-format replacements. Treat refusal as a safety feature rather than overriding it.
- New `scripts/document_integrity.py` verifies object counts and title/author front matter. It **cannot** prove visual equivalence or support intentional front-matter removal without explicit override/manual check. In a blinded review, compare against the user's *intended blinded source*, not an unblinded title page.
- A source with existing unaccepted revisions must be resolved by the user or under an explicitly authorized, separate procedure before V3's ordinary pipeline.
- Both tracked and clean output must pass package integrity checks and full-page visual QA.
- Do not alter page counts intentionally; a change in pagination is a review signal, not an automatic proof of corruption.
- Never claim a clean file has accepted revisions without verifying its visible content corresponds to exactly the intended tracked insertions/deletions.

## Operational warnings

V3 scripts perform **conservative deterministic gates** and OOXML patching. They do not autonomously read a paper and decide which English phrases sound natural. Another editing model or human must supply candidate edits grounded in context. No tool can guarantee EndNote/MathType rendering across every Word installation. Use structured queries if a protected span cannot be safely altered.


V3.1: Read `references/original_document_protection.md` before any edit; `format_protection.json` MUST PASS before handing over either output.
