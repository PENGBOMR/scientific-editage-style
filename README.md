# Scientific Editage-Style Polishing (V4.2.0)

> 严格按专业学术编辑“单词与短词组尺度”对已有英文 `.docx` 论文做机械润色、投稿前确定性体检与 Stage 1 → Stage 2 交接门禁：原生 Word 词边界留痕、双档位控幅、反模式黑名单（`P001–P022`）硬拦截、英美拼写/复合词连字符/上标引文/图表交叉引用/元数据确定性核查，以及引文域与原稿排版零改动。
>
> *Deterministic word-scale scientific manuscript polishing, mechanical QA suite, Stage 1 -> Stage 2 handoff contract, and native Word OOXML redlining skill (V4.2.0) with `COARSE`/`FINE`/`MECH` tiers, bidirectional claim-strength protection, `P001–P022` anti-pattern blocking, and Zotero/EndNote/NoteExpress/Mendeley citation immunity.*
>
> **声明**：本项目为独立的学术润色规则与脚本工具包，并非 Editage（意得辑）官方产品，亦不代表任何商业润色机构背书。

---

## 它解决什么问题

论文终稿润色最怕四件事：

1. **大段涂改与切碎单词**：普通脚本用字符比对会把 `carried out -> conducted` 切出 `c[arri->onduct]ed` 这种乱码修订，或者直接整句删除重写。
2. **修语言修坏了科学含义**：顺手把 `strongly` 改成 `significantly`（无统计检验）、把相关改成因果（`associated -> caused`）、把 `concentration` 删成模糊指标，或反而把作者原文削弱得过度胆怯。
3. **学错人工编辑的失误**：真实润色稿里也存在人工改错（例如把合法的 `from X to Y` 错改成病句 `from X–Y`、合句改变研究归属、丢掉否定边界），照搬会引入新硬伤。
4. **破坏文献管理器与原稿版式**：直接重存 Word 导致 Zotero、EndNote、NoteExpress 引文域失效，或悄悄改掉字体、字号、页边距、公式和表格样式。

V4.2.0 把“能改一个词就不改短语，能改短语绝不重写整句”和整套科学、格式、引文保护与投稿前确定性机械体检做成了前置门禁与后置核验脚本。

---

## 双档位润色模式（词边界硬约束）

所有修改都在 Unicode 无损词边界生成原生 Word 修订（`<w:del>` / `<w:ins>`），永不在单词中间切断，且“无需修改”本身就是合法结果：

| 档位 | 适用场景 | 原子跨度上限 | 每句改动密度软上限 | 允许修改的内容 |
|---|---|---|---|---|
| **`COARSE` / `L1`（粗润色，默认）** | 语法纠错与投稿前保守校对 | **≤ 6 词** | **≤ 0.25** | 冠词、固定介词搭配、主谓一致、可数性、章节时态、标点与连接号、英美拼写单篇锁定、缩写首次定义、删明显空话前缀（如 `The results showed that`、`in order to -> to`）。 |
| **`FINE` / `L2`（细润色，需指定）** | 深度语言精修 | **≤ 10 词** | **≤ 0.45** | 含全部 `COARSE` 项，再加精准词简化（`utilize/employ -> use`、`with the help of -> using`、`while -> whereas`）、拆解笨重名词化、比较对象补齐（`that of`、`those in`）、并列去重、逗号粘连与长尾分词 2–4 词交界切分、`This + 概括名词` 衔接。 |
| **`L3`（结构重组，默认关闭）** | 仅在明确授权调整句段顺序时启用 | 需显式开启 | 不设软上限 | 仅在既有证据边界内调顺序，禁增新结果、新引用或新机制。 |

另配独立 `ANTI_AI` 审查档位（`OFF` / `STANDARD` / `STRICT`，默认 `STRICT`），只拦截**润色时新注入的 AI 装腔词与坏样式**，不强删作者原本合法的用词。

---

## 核心安全门禁（脚本自动拦截）

1. **引文与参考文献零改动（`reference_protection.py`）**：Zotero、EndNote（`ADDIN EN.CITE`）、NoteExpress（`ADDIN NE.Ref`）、Mendeley、Word 引文域及其显示文本、纯文本引用和整段 References 全部只读，绝不解除域或直接手动合并引文括号 `) (`；相邻正文若无法安全分离，自动跳过并输出 `AUTHOR QUERY`。
2. **原稿格式与结构零改动（`format_protection.py`）**：严禁用 `python-docx` 重建文档。改动后对非文字 ZIP 部件逐字节比对（仅允许 `word/settings.xml` 修订开关变化），锁死字体、字号、行距、页边距、标题层级、表格、图片、公式（`m:oMath`）、超链接、书签和斜体/上下标样式，任一异常直接 `BLOCK` 拦截交付。
3. **22 条反模式黑名单（`P001–P022`）**：硬拦截或转交作者确认的常见误改，包括无检验加 `significantly`（`P001`）、已完成研究误改将来时（`P002`）、合句改变研究归属（`P004`）、`etc.` 误改穷尽词 `that is`（`P005`）、删 `±` 定义（`P006`）、`information` 擅改 `mechanism`（`P007`）、删 `concentration` 混淆指标类别（`P009`）、缩写原始文献检索词（`P010`）、删否定边界（`P012`）、把 `from X to Y` / `between X and Y` 错改成 `from X–Y` / `between X–Y`（`P013`）、关联拔高成因果验证（`P014`）、形近拼写错词如 `scare/scarce`（`P015`）、破坏引文括号（`P016`），以及 V4.2.0 新增的 Stage 1 交接契约越界（`P017`）、跨方言误改（`P018`）、复合词连字符越界（`P019`）、数学/单位上标误损（`P020`）、引文相邻标点与数字引文内部误改（`P021`）及图表/SI 交叉引用误损（`P022`）。
4. **双向主张强度与防注入检查（`editorial_gate.py` + `ai_style_audit.py`）**：数字与算符（`< > ≤ ≥ = ± % ‰ × ~ ≈`）锁死；否定词与限定词按数量核对；拦截词序互换（如 `higher in X than in Y` 倒置）；知识断言与因果断言双向保护（既禁拔高也禁怯懦削弱）；润色后自动跑风格回归对比，新引入高危 AI 瑕疵直接标 `XML_PASS_STYLE_REGRESSION`。

---

## 与 `human-plain-scientific-writing`（V1.3.0）的两阶段硬交接分工

| 阶段与需求 | 用哪一个 | 绝对规则所有权（`scripts/_shared/style_ownership.json`） |
|---|---|---|
| **Stage 1**：草稿拗口、节奏过碎、AI 味重、名词堆叠或从中文提纲起草，**保各节字数把句子改平实**，并输出 `stage1_handoff.json` | [`human-plain-scientific-writing`（V1.3.0）](https://github.com/PENGBOMR/human-plain-scientific-writing) | 绝对负责：`ai.*`、`prose.choppy_cadence`、`prose.noun_stack`、`prose.long_sentence_split`、`prose.section_parity` |
| **Stage 2**：已有通顺英文 `.docx` 投稿前做 **Editage 词级语法/机械校对、三方言拼写、复合词连字符、上标/编号引文核查、图表/SI 交叉引用、元数据体检与原生留痕** | **`scientific-editage-style`（V4.2.0，本技能）** | 绝对负责：`mech.*`、`editage.P001_P022`、`journal.*`、`claim.strength_ladder`；对 Stage 1 规则仅做非回归增量检查 |

> 独立调用 Stage 2 保持 100% 向后兼容（报告 `stage1_handoff.status = "NOT_REQUESTED"`）；投稿终检加上 `--stage1-handoff stage1_handoff.json --submission-gate` 即可启用两阶段硬交接（核验哈希、禁止未接受修订叠加、锁死 Stage 1 改写句仅走 `COARSE`、强制单节连字符中性字数漂移 `≤ ±2%` 且累计 `S0→S2 ≤ ±8%`）。

---

## 快速安装（30 秒）

要求：**Python 3.10+**。`scripts/_shared/` 及独立机械核查与元数据清理脚本仅依赖 Python 标准库；原生 Word OOXML 留痕、格式/引文域保护、AI 风格回归检查与完整测试套件需安装 `lxml`（`pip install -r requirements.txt`）。

直接克隆到技能目录，重开对话即生效：

```bash
# Antigravity
git clone https://github.com/PENGBOMR/scientific-editage-style.git ~/.gemini/config/skills/scientific-editage-style

# Codex
git clone https://github.com/PENGBOMR/scientific-editage-style.git ~/.codex/skills/scientific-editage-style

# 通用 Agent 目录
git clone https://github.com/PENGBOMR/scientific-editage-style.git ~/.agents/skills/scientific-editage-style
```

---

## 怎么用

### 方式一：直接在对话里调用（推荐）

- **默认粗润色（最保守，只修硬语法与搭配）**
  > 用 `scientific-editage-style` 对 `manuscript.docx` 做 `COARSE` 粗润色，严格保护引文域、参考文献、数字和原稿排版，输出原生修订版、纯净版和需要我确认的 `AUTHOR QUERY` 清单。
- **深度细润色（修词汇精度、名词化与局部句法衔接）**
  > 用 `scientific-editage-style` 对 `manuscript.docx` 做 `FINE` 细润色并开启 `--anti-ai STRICT` 和 `--on-unsafe query`，每处修改保持词或短词组尺度，不得整句重写。
- **只做投稿前整篇体检（不改正文）**
  > 用 `scientific-editage-style` 对 `manuscript.docx` 运行整篇投稿前核查（占位符、文内引用与文末列表匹配、跨节数字一致性、分节字数和 AI 风格诊断），给我一份问题清单。

### 方式二：命令行直接运行内置工具链

#### 1. 一键运行 V4.2.0 润色与门禁流程

准备好包含字词级修改提案的 `proposals.json`（每项含 `before`、`after`、`category`、`issue`、`reason`、`confidence`，可选 `paragraph_index`、`section`）后运行：

```bash
# 粗润色（默认严格失败即阻断）
python scripts/v3_pipeline.py manuscript.docx proposals.json \
  --out-dir output_coarse --mode COARSE --anti-ai STRICT

# 细润色（遇到贴近引文域或跨格式的个别高风险项时隔离为 QUERY，不中断整批）
python scripts/v3_pipeline.py manuscript.docx proposals.json \
  --out-dir output_fine --mode FINE --anti-ai STRICT --on-unsafe query
```

> 使用 `--on-unsafe query` 时，若跳过个别高风险修改，程序返回状态 `XML_PASS_PARTIAL`（退出码 `3`），方便逐条人工复核。

#### 2. 单独跑投稿前综合体检、独立元数据清理与全套回归测试

```bash
# 整篇综合核查（占位符、上标/编号/作者年份引文与位置、三方言拼写、复合词连字符、图表/SI交叉引用、元数据、跨节数字、字数、Stage 1 交接）
python scripts/audit_manuscript.py manuscript.docx \
  --dialect auto --citation-placement auto --si-file si.docx \
  --stage1-handoff stage1_handoff.json --submission-gate

# 独立可选：在最终接受全部修订后的纯净稿上清理 python-docx/模板元数据（绝不在润色管线内自动改写；默认保留 ZOTERO_PREF_*）
python scripts/docx_metadata_scrub.py accepted_clean.docx \
  --out submission_clean.docx --log scrub_log.json [--blinded] [--remove-suspect-stats]

# 润色前后独立复验原稿格式与引用域零改动
python scripts/reference_protection.py manuscript.docx output_fine/manuscript_v3_tracked.docx --tracked
python scripts/format_protection.py manuscript.docx output_fine/manuscript_v3_tracked.docx --tracked

# 运行全套结构、_shared 哈希一致性与回归自检（21 项验收 + 59 项 V4.1 + 85 项 V4.2 = 165 项测试）
python scripts/validate_skill.py
python scripts/run_tests.py
```

---

## 交付产物说明

每次运行 `v3_pipeline.py` 绝不覆盖原稿，会在 `--out-dir` 下生成完整可审计交付包：

- `manuscript_v3_tracked.docx`：原生 Word 词边界修订版，可在 Word 审阅面板逐条接受或拒绝。
- `manuscript_v3_clean.docx`：与修订版接受全部修改后逐字一致的纯净稿。
- `gate_decisions.json`：每条修改提案的 `ACCEPT` / `REJECT` / `QUERY` 判定及理由（凡涉科学边界、语义分歧或反模式风险的条目均不自动拍板，直接归入 `QUERY`）。
- `native_redline_log.json`：写入 XML 的精确改写清单与跳过的安全提示。
- `ai_style_delta.json` & `delivery_gate.json`：润色前后风格增量核查、引文与排版完整性门禁报告。
- `stage1_verification.json`、`stage1_regression.json` & `stage2_report.json`（合同模式下）：Stage 1 交接验证、单节 `≤ ±2%` / 累计 `≤ ±8%` 字数与节奏防回归报告及哈希链回执。

---

## 诚实边界

- **脚本只做门禁与原生写入，不替代逐页视觉审查**：拿到 `XML_PASS` 后，仍需在 Word 或导出 PDF 后逐页肉眼检查分页、公式、图表和参考文献。
- **插件刷新需在原环境实测**：OOXML 静态保护能确保域代码零改动，但不能替代在装有 Zotero、EndNote 或 NoteExpress 插件的 Word 副本里实际点一次刷新测试。
- **公开仓库不含未发表手稿原语料**：若你基于本工具包做二次开源分发，切勿提交未发表论文原句、商业编辑原始批注或无再分发授权的第三方出版物摘录。

---

## 目录结构

```text
scientific-editage-style/
├── SKILL.md                                  # V4.2.0 主控规则、任务分类与两阶段交接规范
├── VERSION                                   # 4.2.0
├── .gitattributes                            # 锁定 scripts/_shared/** LF 字节一致
├── QUICKSTART_zh.md                          # 中文快速上手
├── V4_STYLE_SPEC_zh.md                       # V4 词尺度规范与语料标尺说明
├── lexicons/dialect_pairs.json               # 三方言（US / Oxford-UK / UK-ise）策展词表
├── prompts/                                  # 系统提示词与 proposals.json 规范
├── profiles/                                 # 默认个人风格与单篇项目配置示例
├── references/                               # 规则书(R001–R035)、索引、词库与保护协议
├── reports/questionable_edits.md             # P001–P016 反模式黑名单详解（门禁扩展至 P022）
├── tests/                                    # 验收测试集 + V4.2 85 项全合成测试 (test_v42_mechanical.py)
└── scripts/                                  # 确定性门禁、机械核查、独立元数据清理、OOXML 修订、保护脚本与 _shared/
```
