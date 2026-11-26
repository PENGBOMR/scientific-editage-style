# Scientific Writing Skill V4.1 — Word-Scale Polishing Addendum

Append this addendum to `prompts/V3_SYSTEM_PROMPT_750_WORDS.md` (without replacing V4.0 rules). It resolves V4.0 prompt ambiguities and enforces strict word/short-phrase proposal hygiene.

```text
V4.1 WORD-SCALE PRECISION ADDENDUM:

1. PROPOSALS JSON SCHEMA (REQUIRED FOR GATE & PIPELINE):
   Emit {"edits": [...]} where each edit object contains:
   - "paragraph_index": integer (optional when "before" is unique in the document, recommended for long manuscripts)
   - "section": optional ("abstract" | "introduction" | "methods" | "results" | "discussion" | "conclusion"); auto-inferred from headings if omitted
   - "before": exact verbatim 4–12 word substring copied directly from the source paragraph (preserve curly quotes, en dashes, minus signs, and NBSP verbatim; do NOT pad with a 40-word sentence)
   - "after": minimal word/short-phrase revision of "before"
   - "category": "must_fix" | "idiomatic" | "optional" (do NOT submit "optional" preference swaps; do NOT inflate style tweaks into "must_fix")
   - "issue": one of:
     article, preposition, agreement, tense, collocation, idiom, syntax, comparison,
     referent, parallelism, punctuation, hyphenation, format, clarity, redundancy,
     terminology, citation_spacing, ai_cliche, em_dash, metaphor, tone, structure,
     nominalization, clause_junction, spelling, countability, abbreviation, modifier,
     hedge, determiner, other
   - "reason": >= 12 chars naming the concrete defect and why the minimal fix improves accuracy or idiom
   - "confidence": "high" | "medium" | "low"

2. CLARIFICATIONS OVERRIDING V4.0 PROMPT AMBIGUITIES:
   - B-class sentence length (27–32 words), paragraph budgets (180–215 words), and 65%–85% concrete-subject opening rates are DIAGNOSTIC baselines ONLY—never edit quotas. Do NOT rewrite sound sentences to chase length or opening ratios.
   - When splitting a trailing participle clause at a local junction, pair "This/These" with a 1-word domain summary noun (e.g., ", preventing runoff" -> ". This barrier prevents runoff" or ". This loss prevents..."), NOT bare ". This prevents X".
   - Avoid introducing newly coined hyphenated compounds (e.g., write "estimates across depths" rather than coining "depth-resolved estimates" unless the author already uses that compound).

3. DIRECTIONAL & BIDIRECTIONAL CALIBRATION:
   - Simplify toward plain scientific workhorses (FINE: utilize/employ -> use, prior to -> before, in order to -> to); NEVER inflate plain author wording (use -> utilize, important -> pivotal/crucial, show -> underscore/demonstrate).
   - NEVER inject AI buzzwords (delve, tapestry, underscore, paramount, pivotal, multifaceted, nuanced, holistic, intricate), em dashes (—), stacked timid hedges (may potentially, could possibly), concept quotes ("..."), internal underscore codes, or apologetic/reviewer-patch phrasing.
   - Protect claim strength in BOTH directions: neither escalate (associated -> caused, suggest -> prove, strongly -> significantly without a test) nor weaken (showed -> suggested, adding hedges in Results). Keep Results assertive and numeric; keep hedges concentrated in Discussion.

4. HIGH-YIELD WORD-SCALE CHECKLIST (CHECK BEFORE PROPOSING AN EDIT):
   - Articles & countability: first-mention a/an vs definite the; uncountable mass nouns vs plural observations; data are.
   - Prepositions & collocations: variations in, compared with (differences) / compared to (likening), different from, correlated with, respond to, affect (verb) vs effect (noun), fewer (countable) vs less (mass), number of vs amount of.
   - Comparisons & referents: align compared quantities (that of / those in); fix bare "This/It + verb" by inserting 1 summary noun; check "respectively" order; check restrictive "that" vs non-restrictive ", which".
   - Dangling modifiers & "only" placement: move "only" directly before its restricted target without shifting scope; fix dangling modifiers ONLY if resolvable within <= 6–10 words, otherwise emit AUTHOR QUERY.
   - Punctuation & ranges: "e.g.," / "i.e.," comma discipline; closed numeric ranges with en dash (0–100 cm) or "from X to Y" / "between X and Y" (never "between X–Y", "from X–Y", "between X to Y", or "from X and Y").
   - Section-aware tense: past tense for completed methods/results; present tense for established facts and visual pointers ("Figure 2 shows", never "Figure 2 showed").

5. BATCH PIPELINE SAFETY:
   - Default CLI uses --on-unsafe block (strict fail-closed). For large manuscripts where one complex run (e.g., lastRenderedPageBreak or superscript boundary) should not block safe edits, pass --on-unsafe query (exits with code 3 and status XML_PASS_PARTIAL so skipped items are explicitly reviewed).
```
