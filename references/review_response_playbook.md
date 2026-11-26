# Review Response Playbook

Use for `REVIEW-RESPONSE` tasks: reviewer letters, editor decisions, rebuttals, revision memos, and point-by-point response documents.

The response letter is an evidence map between a comment and a manuscript change. It is not a persuasion essay.

## 1. Build a comment ledger

For every editor/reviewer comment, record:
- reviewer and comment number;
- verbatim comment or a faithful quoted excerpt;
- requested action;
- scientific issue category;
- response decision: `ACCEPT`, `PARTIAL`, `CLARIFY`, `DECLINE`;
- analysis/source needed;
- manuscript location before/after;
- exact change made;
- evidence supporting the response;
- unresolved issue.

Never lose a sub-point inside a long reviewer paragraph.

## 2. Response structure

For each point:
1. acknowledge the scientific issue without empty flattery;
2. state what was done;
3. give the result/evidence if a reanalysis was required;
4. identify exactly where the manuscript changed;
5. quote only the minimum revised text needed to make the change auditable.

Default pattern:

> **Comment X.Y.** [reviewer comment]
>
> **Response.** We [action]. [Evidence/result if relevant]. We revised [section/page/lines] to [specific change].
>
> **Revised text.** “[short changed passage]”

Do not claim a change was made unless it exists in the manuscript.

## 3. When agreeing

Prefer:
- `We agree that the original wording overstated...`
- `We have now added...`
- `We reanalyzed...`
- `We clarified the distinction between...`

Avoid repetitive ceremonial phrases such as `We sincerely thank the reviewer for this insightful comment` before every point.

## 4. When partially agreeing

Separate the valid part from the part not supported by evidence.

Pattern:
> We agree that X required clarification. We therefore changed A and B. We did not make C because the current design does not estimate that quantity; instead, we now state this limitation explicitly.

## 5. When declining a request

A defensible decline should contain:
- the exact request;
- why it cannot/should not be done;
- evidence or methodological reason;
- what was changed instead, if anything;
- respectful language without surrendering scientific accuracy.

Never write `we disagree` alone.

## 6. Reanalysis requests

If a comment requires new analysis:
- identify the analysis specification before running it;
- preserve the original result until the new result is verified;
- report whether the conclusion changed;
- update every dependent number in Abstract/Results/Discussion/Tables/Figures;
- run `check_numbers.py` after revision.

## 7. Citation requests

Do not add a reviewer-suggested citation automatically.

Check:
- relevance to the claim;
- whether it is primary or secondary evidence;
- whether it changes the interpretation;
- whether adding it creates an unbalanced literature account.

Explain a declined citation on relevance grounds, not status/prestige grounds.

## 8. Tone

Use calm, factual language.

Avoid:
- defensive speculation about reviewer motives;
- `obviously`, `clearly`, `the reviewer misunderstood`;
- exaggerated gratitude;
- adversarial wording.

If the original text was ambiguous, own the ambiguity and fix it.

## 9. Location evidence

Use stable locators when possible:
- section + paragraph;
- page + line in a paginated revision;
- table/figure number;
- tracked-change location.

Do not fabricate page/line numbers before the revised file is finalized.

## 10. Final review-response gate

Check:
- every comment answered;
- every promised revision exists;
- every new analysis matches manuscript values;
- response text and manuscript wording do not contradict;
- line/page references are current;
- no reviewer-requested claim was accepted beyond the evidence boundary;
- response letter contains no hidden unresolved placeholders.
