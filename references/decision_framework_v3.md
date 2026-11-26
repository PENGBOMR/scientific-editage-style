# V4 — Keep-or-Edit Decision & Word-Scale Editage Framework / 独立编辑决策层

## Core Principle: Word-Scale Granularity (`单词/短词组尺度`)

**能改一个词，就不改一个短语；能改一个短语，就绝不重写整句或整段。**
Empirical analysis of all 11 Editage-edited DOCX manuscripts in the training corpus (7,277 `<w:del>` nodes and 7,717 `<w:ins>` nodes) proves that real human editors at Editage operate almost exclusively at the **word and short-phrase scale**:
- **75.4% of `<w:del>` and 81.4% of `<w:ins>` spans are a single word/token.**
- **93.4% of `<w:del>` and 96.6% of `<w:ins>` spans are <= 3 words.**
- **98.0% of `<w:del>` and 99.0% of `<w:ins>` spans are <= 5 words.**

Therefore, both **粗润色 (`COARSE` / `L1`)** and **细润色 (`FINE` / `L2`)** MUST apply tracked changes (`<w:del>` / `<w:ins>`) at the **word/token boundary** (`scripts/micro_redline.py` `word_level_opcodes`), never slicing mid-word (`c[arri->onduct]ed`) and never wiping and replacing whole sentences or paragraphs.

## Two Primary Editage Polishing Modes (`粗润色` vs `细润色`)

| Mode | Alias | User Trigger | Allowed Operations & Word-Scale Cap | Corpus Evidence Base | Default |
|---|---|---|---|---|---|
| **COARSE (粗润色)** | `L1` | 粗润色 / 基础润色 / 标准润色 / 默认润色 | Articles (`a/an/the`), prepositions (`in/of/on/from/to/with`), subject–verb agreement (`was/were`, `has/have`), countability (`data are`, plural records), section-appropriate tense (`investigates -> investigated`), punctuation, serial comma, en-dash (`–`) for ranges/pairs, hyphenation, US/UK spelling lock, abbreviation first-use lock, and obvious deadwood deletion (`The results showed that`, `in order to -> to`, `during the period of -> from`). **Max atomic `<w:del>`/`<w:ins>` span: <= 6 words; soft per-sentence density cap <= 0.25** (calibrated on 10 single-vendor pure-Editage manuscripts; micro p95 = 0.238). | 3,052 pure Editage `COARSE` atomic edits + Han (2007) Word Usage | **Yes** |
| **FINE (细润色)** | `L2` | 细润色 / 深度润色 / Editage风格润色 / 去AI味精修 | All `COARSE` operations PLUS: lexical precision (`certify -> identify`, `strong N density -> high N density`, `employed/utilized -> used`, `with the help of -> using`, `while -> whereas`, `on the contrary -> in contrast`, `due to -> because of / owing to`), unpacking heavy nominalizations (`for an accurate assessment of -> to accurately assess`), comparison object alignment (`than sample B -> than that of sample B`, `compared to wetland -> compared with those in wetlands`), repeated noun/article pruning in series (`aboveground and underground biomass`), local clause-junction surgery (`, besides, -> . In addition,`, `, preventing X -> . This barrier prevents X`), and B-class human cohesion (`This + summary noun`). **Max atomic `<w:del>`/`<w:ins>` span: <= 10 words (strictly enforced in both gate and CLI); soft per-sentence density cap <= 0.45** (all-Editage p90 = 0.457; never whole-sentence deletion). | 3,955 pure Editage `FINE` atomic edits + 448 Editor Comments + 9 B-class Human Benchmarks + V4.1 Lexicon | Opt-in / Explicit |
| **DEEP (结构重组)** | `L3` | 重构段落 / 结构改写 (explicit only) | Sentence/paragraph reordering within supplied evidence boundaries; requires explicit user authorization. | IMRaD section playbooks | No |

Separately: `ANTI_AI = OFF | STANDARD | STRICT` (default **STRICT**). STRICT means *audit intensely against B-class human baselines and C-class usage rules*, **not** *rewrite whole sentences*.

## Anti-Rule Blacklist (`P001–P016` Quarantined Editage Errors)

Do **not** blindly imitate every edit found in raw tracked manuscripts. Specifically, `scripts/editorial_gate.py` and `reports/questionable_edits.md` block or quarantine:
- **P001**: Replacing `strongly` with `significantly` without a verified statistical test (`QUERY`).
- **P002**: Turning a completed study's Introduction objective into future tense `will be defined` (`QUERY`).
- **P003**: Compressing a 5-layer depth list into a cross-reference to a 4-layer section (`BLOCK/QUERY`).
- **P004**: Merging clauses with `, who used`, shifting study attribution from the present study to a cited paper (`QUERY`).
- **P005**: Replacing non-exhaustive `etc.` with exhaustive `that is` on an incomplete list (`QUERY`).
- **P006**: Deleting the definition of `±` (e.g., spatial-variability SD vs CI) from the Abstract without retaining a brief qualifier (`QUERY`).
- **P007**: Replacing an `information` gap with a `mechanism` gap without study-design support (`QUERY`).
- **P008 / P015**: Editor-introduced agreement errors (`where stored pool are large`) or surviving lookalike typos (`research on the subsoil is scare` instead of `scarce`) (`REJECT`).
- **P009**: Deleting `concentration` when contrasting concentration `C:N` against stock-density `areal C:N stock ratio` (`QUERY`).
- **P010**: Replacing literal literature search strings (`carbon sequestration`) with abbreviations (`C sequestration`) (`QUERY`).
- **P011**: Leaving participial sentence fragments (`Using linear interpolation... to estimate...`) without a finite verb (`AUTHOR QUERY`).
- **P012**: Deleting negative epistemic boundaries (`should not be merged with...`) (`BLOCK/QUERY`).
- **P013**: Replacing `from X to Y` or `between X and Y` with ungrammatical `between X–Y` or `from X–Y` (e.g., `between 2000–2020`, `ranging between 0.5–1.0`, `from 1982–2020`) (`REJECT` automatically in `editorial_gate.py`).
- **P014**: Escalating observational model metrics (`R²`, `p`) or spatial patterns into causal proof (`verifying / validating / proves`) (`QUERY`).
- **P016**: Modifying in-text citation brackets (`") (" -> ";"`) directly in text instead of preserving citation-manager fields (`QUERY`).

## Four-Pass Word-Scale Decision Pipeline

1. **Science, Format & Citation Lock**: Snapshot numbers, units, claims, model names, formulas, citation fields (`reference_protection.py`), and OOXML structure (`format_protection.py`).
2. **Word-Scale Candidate Generation (`COARSE` or `FINE`)**: Identify concrete grammatical, collocational, or stylistic defects. Express each fix as the smallest word-aligned span (with just enough unchanged neighbouring words to locate the span uniquely in the paragraph; `micro_redline.py` will automatically strip unchanged words and wrap only the modified words in `<w:del>`/`<w:ins>`).
3. **Human-Scholar Voice & C-Class Usage Audit (`ai_style_audit.py`)**: Check em dashes (B-class rate: 0.12 / 1k words), generic AI clichés, bare ambiguous `This/It` openings, and Han (2007) Word Usage pitfalls.
4. **Gate & Reverse Audit (`editorial_gate.py`)**: Run deterministic gate (`ACCEPT / REJECT / QUERY`). Route any semantic, numerical, or citation-adjacent issue to structured `AUTHOR QUERY` notes (modeled on the 448 Editage editor comments).
