# 修订分类与计数口径

一个段落可以同时触发多层事件；同一个 XML 插入节点不是一个语义问题。局部 token 对齐可能把同一个术语拆成若干片段。归纳应以原句命题、实际改动和上下文为单位。

| 层级 | 处理对象 | 本批证据/限制 |
| --- | --- | --- |
| L0 | 机械与版式 | 系列逗号、拼写变体、区间字符；纯格式 XML 单列 |
| L1 | 语法 | 中心主语、数、冠词、介词、并列、时态 |
| L2 | 搭配与词义 | certify→identify、strong density→high density、use |
| L3 | 简洁性 | 删除读者提示、重复名词、非必要步骤词 |
| L4 | 句法结构 | 移长修饰语、拆分解释链、合并重复相邻句 |
| L5 | 段落与关系 | 对照/转折/因果标签、Results 实际发现导向 |
| L6 | 科学术语 | 缩写定义、指标记号；不代表已校正全部量纲 |
| L7 | 证据边界 | 部分真实调整+大量原有边界；后者不得记为新增 |
| L8 | 论文级编辑 | D 标题、C 摘要、分节任务；不证明全文科学有效 |

## A–P 多标签体系

A Mechanical；B Grammar；C Usage/Collocation；D Readability；E Concision；F Syntax；G Coherence；H Terminology；I Quantitative precision；J Methodological precision；K Evidence calibration；L Scope limitation；M Scientific logic；N Journal/house style；O Possible editor preference；P Questionable edit。

P 可以与其他标签并存：看起来是 E/F 的压缩或合句，可能同时造成 P/J/M，例如 synthetic_ref 和 synthetic_ref。

## 固定理由代码

G01 主谓一致；G02 冠词；G03 介词；G04 时态/完成状态；G05 数；G06 并列。
L01 搭配；L02 词义；L03 简洁；L04 冗余；L05 自然用法。
S01 重构；S02 修饰范围；S03 拆句；S04 信息顺序。
C01 段落连贯；C02 逻辑连接；C03 主题连续。
T01 术语一致；T02 缩写；T03 单位/符号；T04 指标区分。
E01 强度；E02 因果；E03 关联；E04 预测/敏感性；E05 范围；E06 不确定性。
M01 复现；M02 来源；M03 验证；M04 模型限制。
J01 文体；J02 标题；J03 图表。

## 自动筛查不是语义金标

candidate_category_distribution.csv 使用互斥主标签方便检查队列；local_edit_spans.jsonl 另含重叠候选标签。不能把分类名中的 L6/L7 当作已确认科学编辑成果。完整语义百分比需人工逐事件标注及一致性检查，本次不伪造。
