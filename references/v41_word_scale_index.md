# V4.1 Word-Scale Polishing Index, Safeguards & Rubric

Compact fast-load entry card for `COARSE` and `FINE` word/short-phrase polishing. Links directly into `references/rule_book.md` without duplicating its 69 KB prose.

---

## 1. Issue-to-Rule Routing Index (`rule_book.md` Line Map)

| `issue` tag | Scope (`COARSE` / `FINE`) | Rule IDs | Exact `rule_book.md` Lines | Core Guardrail |
|---|---|---|---|---|
| `punctuation` / `hyphenation` | `COARSE` | `R001`, `R002` | L10–L63 | Distinguish range en-dash (`0–100 cm`), relation en-dash (`C–N`), minus sign (`−`), and hyphen; never produce `between X–Y` or `from X–Y` (`P013`). |
| `spelling` | `COARSE` | `R003` | L64–L84 | Lock US or UK spelling per manuscript; block lookalike typos (`scare` vs `scarce`, `P015`). |
| `agreement` / `countability` | `COARSE` | `R004`, `R005` | L85–L126 | Match predicate to syntactic head noun, not nearest prepositional noun; distinguish singular variable concept vs plural records. |
| `article` / `determiner` | `COARSE` | `R006` | L127–L147 | Decide `a/an/the/Ø` by first mention, definiteness, and countability—never globally add/drop `the`. |
| `preposition` | `COARSE` | `R007` | L148–L168 | Fix predicate collocations (`variations in`, `compared with`, `different from`, `respond to`); protect semantic prepositions (`from` vs `for`, `within`, `under`). |
| `comparison` | `FINE` | `R008` | L169–L189 | Align compared quantities (`that of` / `those in`) only when quantities—not entities—are mismatched. |
| `collocation` / `idiom` | `FINE` | `R009`–`R012` | L190–L273 | Simplify `utilize/employ -> use`, `with the help of -> using`, `certify -> identify`; never inflate plain verbs (`use -> utilize`) or inject AI buzzwords. |
| `redundancy` / `nominalization` | `COARSE`/`FINE` | `R013`, `R014`, `R019`, `R020`, `R023` | L274–L315, L400–L441, L484–L504 | Delete empty preambles (`The results showed that`), `in order to -> to`, `due to the fact that -> because`; unpack heavy nominalizations (`for an accurate assessment of -> to accurately assess`) in `FINE`. |
| `clause_junction` / `syntax` | `FINE` | `R015`–`R018` | L316–L399 | Split comma splices or overloaded trailing participle chains at the exact 2–4 word junction; prefer `This/These + summary noun` over bare `This`. |
| `modifier` / `referent` | `COARSE`/`FINE` | `R021`, `R022`, `R024`, `R025` | L442–L483, L505–L546 | Place `only` directly before its restricted target without scope drift; clarify bare `This/It` by adding 1 summary noun (`This decline`). |
| `abbreviation` / `terminology` | `COARSE` | `R026`–`R028` | L547–L609 | Define abbreviations once in Abstract and once in main text; lock metric-class terms (`concentration`, `density`, `stock`, `pool`, `flux`, `rate`, `P009`). |
| `tense` / `hedge` / `tone` | `COARSE`/`FINE` | `R029`–`R032` | L610–L693 | Past tense for completed operations/results; present tense for standing facts and `Figure X shows`; calibrate claims bidirectionally (neither escalate nor timidly weaken). |
| `title` / `abstract` / `results` | `COARSE`/`FINE` | `R033`–`R035` | L694–L755 | Keep Results assertive and numeric; place interpretation hedges in Discussion; never delete `±` / SD / CI definitions (`P006`). |

---

## 2. Protected Objects (`do_not_change` Machine-Enforced in `editorial_gate.py`)

Never silently alter, drop, or invert:
1. **Numbers and operators**: digits, decimals, scientific notation, `<`, `>`, `≤`, `≥`, `=`, `±`, `%`, `‰`, `×`, `~`, `≈`.
2. **Negations and scope qualifiers (Counter-checked)**: `no`, `not`, `never`, `cannot`, `without`, `only`, `all`, `none`, `neither`, `nor`, `except`, `unless`, `lack`, `absence`, `within`, `under`, `rather than`, `provided that`, `held fixed`, `assuming`, `conditioned on`, `should not be merged`.
3. **Metric-class distinctions (`P009`)**: `concentration`, `density`, `stock`, `pool`, `flux`, `rate`, `yield`, `budget`, `fraction`, `ratio`, `content`, `storage`, `sequestration`, `emission`, `uptake`.
4. **Core evidence nouns (`P007`) & uncertainty definitions (`P006`)**: `information` vs `mechanism`, `±`, `SD`, `SE`, `CI`, `IQR`, `RMSE`, `MAE`, `bootstrap`.
5. **Claim strength (bidirectional)**: never move **upward** (`associated -> caused`, `suggest -> prove`, `strongly -> significantly` without test) AND never move **downward** (`showed -> suggested`, adding hedges in `Results`) without author `QUERY`.
6. **Word order**: permuting the same multiset of content words (`higher in X than in Y` -> `higher in Y than in X`) is always flagged as `QUERY`.

---

## 3. Lexicon Injection Policy (`references/v41_word_scale_lexicon.json`)

The V4.1 lexicon gates **newly introduced words in `after` that were absent in the same `before` span**—it never forces deletion of legitimate words the author already chose:
- **`unambiguous_ai_buzzwords`**: penalized strictly when newly injected during polishing (`STRICT -> REJECT`, `STANDARD -> QUERY`). Note that words such as `remarkably`, `fundamentally`, `commence`, and `ascertain` are not universally illegal English; they are blocked only when an automated polisher **injects** them into plainer author text.
- **`sense_guarded_ai_words`**: words with legitimate scientific senses (`modulate`, `attenuate`, `delineate`, `elicit`, `foster`, `amplify`, `precipitate`, `architecture`, `granular`, `trajectory`, `realm`, `nexus`, `nascent`) pass freely when domain context matches `sense_guards`, and route only to `QUERY` (never hard `REJECT`) when newly injected without domain context.
- **`markedly` is intentionally NOT penalized** so it remains freely available for `P001` replacements of unverified `significantly`.

---

## 4. Word-Scale Polishing Rubric & Quantitative Guardrails

| Metric | Target / Cap | Action When Breached |
|---|---|---|
| Atomic span (`COARSE` / `L1`) | `<= 6` words per `<w:del>`/`<w:ins>` | `QUERY` in gate; `UnsafeEdit` in `micro_redline.py` |
| Atomic span (`FINE` / `L2`) | `<= 10` words per `<w:del>`/`<w:ins>` | `QUERY` in gate; `UnsafeEdit` in `micro_redline.py` (V4.1 enforces strictly—no `allow_major` bypass) |
| Local ±4-token window similarity | `COARSE >= 0.72`; `FINE >= 0.52` | Prevents long unchanged `before` context from masking local rewrites |
| Per-sentence token-change density (`>= 8` words) | `COARSE <= 0.25`; `FINE <= 0.45` (soft-QUERY baseline calibrated on 10 single-vendor pure-Editage manuscripts: micro p95 = 0.238, all-Editage p90 = 0.457) | Demotes `idiomatic` edits in that sentence to `QUERY`; retains `must_fix` grammar fixes |
| Zero-drift paragraph stop rule | 0 unauthorized shifts in number, operator, negation, metric class, or attribution | Even **1** drift in a paragraph triggers full review of that paragraph's proposals |
| Post-polish style regression (`ai_style_delta.json`) | 0 newly introduced high-severity style defects (`em_dash`, `P013`, `ai_buzzword`, `stacked_hedge`, `overclaim_absolute`, `apology_or_reviewer_patch`, `internal_code_token`) | Marks pipeline status `XML_PASS_STYLE_REGRESSION` |
