# References and Citations

References are evidence infrastructure, not decoration.

## 1. No invention

Never invent:
- author;
- title;
- year;
- journal;
- volume;
- issue;
- pages/article number;
- DOI;
- PMID;
- URL;
- dataset identifier.

If uncertain, mark the entry unresolved.

## 2. Journal style controls

Use the verified target journal style.

If no style is known:
- preserve the manuscript's existing consistent style;
- or use a neutral internally consistent draft style;
- mark final formatting unresolved.

Do not call a style "APA 7" unless it is actually being applied.

## 3. Citation scope

A citation should support the clause or sentence it follows.

Avoid attaching a citation to a sentence with several claims if the source supports only one.

Split or relocate citations.

## 4. Synthesis

Use literature to support themes, not to create a sequence of author summaries.

Weak:
> A et al. found X. B et al. found Y. C et al. found Z.

Better:
> Field experiments generally support X under moist conditions, whereas responses under drought remain inconsistent (citations).

## 5. Multiple citations

Use multiple independent sources when the claim represents a broad consensus or disputed pattern.

Do not inflate citation count merely to look comprehensive.

## 6. Primary vs secondary evidence

Prefer primary evidence for:
- quantitative results;
- methods;
- original mechanisms;
- datasets.

Use reviews for:
- field-level synthesis;
- broad framing;
- terminology/history.

Do not cite a review as if it performed a specific experiment when the primary paper is available and relevant.

## 7. Citation audit

For a complete manuscript, check:
- every in-text citation has a reference entry;
- every reference entry is cited, unless journal permits uncited bibliographies;
- author-year pairs match;
- same-year suffixes a/b/c are consistent;
- group authors are consistent;
- software/dataset references follow journal rules;
- preprints and accepted versions are labeled correctly.

## 8. DOI and metadata verification path

When verification is requested, use this order when available:
1. **Publisher article page** or official journal metadata for the final bibliographic record.
2. **Crossref REST API** (`https://api.crossref.org/works/<doi>` for a known DOI; title/author bibliographic query for discovery).
3. **DOI resolver** (`https://doi.org/<doi>`) to confirm resolution and canonical destination.
4. **PubMed/NCBI** for biomedical records and PMID-linked metadata.
5. **DataCite** for datasets/software/repository DOIs when appropriate.

Rules:
- normalize DOI formatting consistently;
- compare title, first author, year, container title, and article identifier before accepting a match;
- do not infer a DOI from approximate title similarity alone;
- flag retractions, corrections, expressions of concern, preprint-to-version-of-record changes, and duplicate/versioned records when relevant;
- never mutate a reference automatically when authoritative sources disagree.

For bulk audits, preserve a machine-readable verification log with `input`, `matched_record`, `source`, `confidence`, and `unresolved_reason`.

## 9. Source hierarchy for claims

Prefer:
1. original/official source;
2. peer-reviewed primary paper;
3. authoritative review or synthesis;
4. reputable database;
5. secondary summary only when necessary.

## 10. Historical phrase/source materials

Older writing guides can inform style but should not control:
- current reference formats;
- journal submission rules;
- modern statistical reporting;
- current terminology.

Use them as writing-principle sources, not current journal policy.

## 11. Reference deletion

Never silently delete a suspicious or duplicate-looking reference.

First determine:
- true duplicate;
- same author/year but different paper;
- online-first vs final version;
- preprint vs published version.

Report uncertain cases.

## 12. Deterministic citation audit

For author-year manuscripts, run:

```bash
python scripts/check_citations.py manuscript.docx
```

Use the script to surface missing/listed citations, then review false positives manually. Numeric styles require a dedicated parser or journal/reference-manager export; do not pretend the author-year checker covers them.

## 13. Citation placement

Place citations where their evidence function is clear.

Avoid a long paragraph with a single citation at the end if the reader cannot tell which claims it supports.
