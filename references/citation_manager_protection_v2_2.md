# Citation manager / reference-list protection (V2.2 and V3.2)

This reference applies to **language-only polishing** of an existing Word manuscript. It is not a citation-style editor.

## Hard invariant

- Treat the ORIGINAL DOCX as the only authoritative bibliographic artifact. In-text citations, footnote/endnote bibliography links, dynamically populated reference lists, `w:instrText`, `w:fldChar`, field display results, `w:fldSimple`, citation bookmarks, Zotero/EndNote/NoteExpress/Mendeley/Word bibliographic fields, associated relationships and custom XML are **immutable**.
- The text of every References/Bibliography/Literature Cited paragraph (and its formatting) remains exactly as supplied. Do not alphabetize, translate, spellcheck, standardize journal abbreviations, modify punctuation, or manually add/remove references during language editing.
- Plain text author–date/numeric citations are also protected. Do not change an author's spelling, year, separator, citation order or parentheses. Do not turn dynamic fields into plain text, nor paste the visible citation over a dynamic field.
- Edits to normal prose **adjacent** to a citation remain possible provided no protected span is touched. If no safe separation exists, leave it unchanged and add an AUTHOR QUERY rather than modifying the reference.
- In particular, `ADDIN NE.Ref.{...}` is a real **NoteExpress** citation-manager field, not plain text. Other recognized field instructions include Zotero's `ADDIN ZOTERO_ITEM CSL_CITATION`, EndNote's `ADDIN EN.CITE` and `ADDIN EN.REFLIST`, CSL / Mendeley forms, and Word CITATION/BIBLIOGRAPHY fields. Detection is provider-agnostic: all field regions are protected by default, even if unknown.

## Required operational protocol

1. Read source DOCX and scan field instructions plus bibliography boundaries. Run `python scripts/reference_protection.py source.docx source.docx` to inventory basic protected counts.
2. Prepare proposals for ordinary language only. Cross-check each candidate against protected spans **before writing XML**.
3. Apply corrections with `scripts/micro_redline.py` (V2.2) or `scripts/v3_pipeline.py` (V3.2), both of which enforce the citation guard. Do not rebuild the document using `python-docx Document().save(...)` or any other whole-document export.
4. For tracked and clean copies, run the reference guard AND general format guard:

```bash
python scripts/reference_protection.py source.docx output_tracked.docx --tracked
python scripts/reference_protection.py source.docx output_clean.docx
python scripts/format_protection.py source.docx output_tracked.docx --tracked
python scripts/format_protection.py source.docx output_clean.docx
```

5. Failure -> BLOCK: do not deliver the altered artifact. Record the proposed change and the reference-management risk for the author. Never flatten, unlink or delete citation fields to get the output through the guard.
6. Render and review all pages. Independently verify updates from the actual Zotero/EndNote/NoteExpress Word add-in when possible, using a **copy** of the document (e.g., update/refresh citations and bibliography). The tool cannot execute installed add-ins in the author's environment and therefore cannot guarantee future plugin refresh compatibility. Do not claim that passing OOXML checks proves a live plugin round trip.

## Coverage and conservative limits

`reference_protection.py` validates field results as well as reference-list text. It identifies common parenthetical/narrative author–year and bracketed numeric citations, protects all Word fields and bibliography content, and rejects unsafe overlapping proposals. Heuristics can overprotect some parenthesized dates and cannot identify every plain-text citation style or citation embedded in opaque/nonstandard storage. Such ambiguity is a QUERY, not permission to edit. For an expressly authorized reference-editing task, use a **separate bibliographic workflow** with the actual citation manager; that workflow is not part of this Skill's MICRO_POLISH pipeline.
