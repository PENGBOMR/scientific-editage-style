# Scientific Writing Skill V4.0 快速使用指南

这是一个**证据链绑定的写作与润色 Skill + 确定性 Python/OOXML 门禁工具包**。系统提示词位于 `prompts/V3_SYSTEM_PROMPT_750_WORDS.md`。

## 核心双档位模式（严守单词/短词组尺度）

对 10 份纯净意得辑（Editage）手稿的 7,007 处原子级修订统计表明：75.4% 的删除和 81.4% 的插入仅为 1 个单词，98% 以上不超过 5 个单词。因此 V4.0 彻底废除整句抹除重写与词内字符切割，划分为两档：

- **`COARSE`（`L1`，粗润色，默认）**：原子替换跨度 **≤ 6 个单词**。仅修语法硬伤、主谓一致、冠词、固定介词搭配（`variations in`）、数字与单位空格/连字符、必选拼写规范。
- **`FINE`（`L2`，细润色）**：原子替换跨度 **≤ 10 个单词**。在粗润色基础上增加短词组降噪（`carried out -> conducted`、`plays an important role in -> is critical for`）、时间/对比连接词精确化（非时间 `while -> whereas`）、悬垂分词修复与冗长被动定语从句压缩。
- **`L3`（结构重写）**：仅在用户明确要求重写段落逻辑时启用。
- **`OFF/STANDARD/STRICT`**：独立的去 AI 机械腔调与 `P013` 范围语法错误（`between X–Y` / `from X–Y`）审查强度。

## 实际运行流程

1. 先阅读 `SKILL.md`、`references/decision_framework_v3.md`、`references/rule_book.md` 与 `reports/questionable_edits.md`（`P001–P016` 反模式黑名单）。
2. 如需检索语料库中的原子级词汇修订与编辑批注依据，运行：
   ```bash
   python scripts/evidence_lookup.py "while" --atomic --comments --limit 5
   ```
3. 生成 `proposals.json`，执行管线：
   ```bash
   python scripts/v3_pipeline.py input.docx proposals.json --out-dir result --mode COARSE --anti-ai STRICT
   ```
4. 查看 `gate_decisions.json`。`QUERY` 项目代表涉及科学事实、因果强度、模型定义或 `P001–P016` 风险的改动，须交由作者确认，绝不自动替作者拍板。
5. 检查生成的 `manuscript_v3_tracked.docx`（原生单词边界修订）与 `manuscript_v3_clean.docx`（接受修订后的纯净版），并执行页面级渲染视觉核验。
