# V3 — 人类学者文风与 AI 式表达诊断 / Human-Scholar Voice Review

This module is an **editorial diagnostic tool**, not an AI-authorship detector, a style fingerprint classifier, or an instruction to manipulate scores on AI detectors.

## High-priority diagnostics

**A. Unnecessary em dash (`—`).** Identify genuine em dashes joining clauses or inserted asides. Ask whether a normal sentence boundary, comma, or parenthesis would improve conventional scientific readability. Do not ban every dash: *resistance–stability*, *C–N*, *20–40 cm*, signed ranges, hyphenated scientific adjectives, and mathematics contain valid en dashes or hyphens. Where the em dash is genuinely useful, keep it.

**B. Ornamental metaphor and figurative promises.** Inspect phrases whose rhetorical effect exceeds the exact scientific claim. Examples of search heuristics in `ai_style_audit.py` are *paves the way*, *unlocks the potential*, *opens new avenues*, and *a cornerstone of*. These strings are **engineering search triggers**, not A/B/C-verified mandatory bans. Domain metaphors that carry conventional meaning (carbon sink, nitrogen pool, resilience) are **not** removed merely for being figurative.

**C. Generic importance inflation.** Flag repeated empty formulations such as *plays a crucial role*, *provides valuable insights*, or emphatic policy declarations unsupported by measured findings. Delete or minimally replace an adjective only when it adds no justified information. Never replace a true, specific result with an equally vague synonym.

**D. Unnecessary roadmap language.** Review *Furthermore / Moreover / Importantly / Notably / Overall / Taken together* at the beginning of many adjacent paragraphs. They may be appropriate when carrying a real discourse relation; no blanket prohibition. More natural does not necessarily mean more informal.

**E. Repetitive sentence engineering.** Examine repeated “This study...” starts, three adjacent near-identical transitions, mechanically parallel paragraphs, ornamental conclusions. Preserve the author's rhythm where it supports information flow; do not force arbitrary sentence lengths or first-person quotas.

**F. Fake certainty.** Distinguish association, prediction, explanation, and independent causal proof. A claim-strength change is a science query even if it is shorter or sounds more confident.

## Strict mode is conservative about edits

1. Detect candidate issue.
2. Read surrounding sentence, evidence and IMRaD context.
3. Ask if the phrase is standard and meaningful in ecology/biogeochemistry.
4. If yes, **leave unchanged**.
5. If no, prefer deleting or changing the smallest possible span.
6. Re-read against original to ensure interpretation, citation and intended emphasis are intact.

Treat automated counts as triage only. The code never auto-edits based on keyword or punctuation detection. The list itself is a practical engineering layer prompted by user preferences, not an empirically validated AI-detection system.
