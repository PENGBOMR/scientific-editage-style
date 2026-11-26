# 不应学成规则的修订与反模式黑名单（P001–P016 · 合成示范版）

本清单记录 16 类在人工或自动语言润色中极易出现的误改与遗留错误，已由 `scripts/editorial_gate.py` 强制拦截或路由至 `AUTHOR QUERY`。为保护未发表稿件隐私，以下全部例句均为与真实错误机制完全等价的 **100% 原创合成示范**。

## P001｜把差异大改成统计显著

类型：无检验引入统计显著性（`QUERY`）。

Original

> Validation errors differed strongly among cross-validation designs.

Edited

> The validation errors differed significantly among the cross-validation designs.

为什么不能机械学习：原文未给出对不同交叉验证设计差异的统计检验结果；`significantly` 在科技论文中会被直接理解为统计显著。

应对：`AUTHOR QUERY`：确认是否存在对应统计检验；若无，保留 `strongly` 或 `markedly`，不得擅自改为 `significantly`。

## P002｜把已完成论文写成将开展的研究

类型：完成态误改将来时（`QUERY`）。

Original

> We define the areal C:N stock ratio across four standard soil layers and decompose it into coupled and decoupled classes.

Edited

> The areal C:N stock ratio will be defined across four standard soil layers and decomposed into coupled and decoupled classes.

为什么不能机械学习：论文已经完成分析并报告结果，引言中的研究工作陈述不得一刀切改成研究计划书式的将来时。

应对：`AUTHOR QUERY`：区分已完成工作与未来计划，保持已完成研究的过去时或一般现在时。

## P003｜压缩层界造成错误交叉引用

类型：深度或分组口径错配（`BLOCK / QUERY`）。

Original

> Soil observations were standardized to five 20 cm layers: 0–20, 20–40, 40–60, 60–80, and 80–100 cm.

Edited

> Soil observations were standardized to five 20 cm layers as described in Section 2.1.

为什么不能机械学习：若 Section 2.1 实际只分析了四层（0–80 cm），用交叉引用替代五层列表会让读者误用错误的分层定义。

应对：保留完整层界列表，或只引用确实列出相同五层的章节。

## P004｜合句改变研究归属

类型：研究主体与引用归属错移（`QUERY`）。

Original

> The five-layer carbon-density product was compiled and validated by Rivera et al. (2023); the present study uses those layered maps for nitrogen-coupling analysis.

Edited

> The five-layer carbon-density product was compiled and validated by Rivera et al. (2023), who used those layered maps for nitrogen-coupling analysis.

为什么不能机械学习：`the present study uses` 被改写为 `, who used`，主语从本文转移到被引作者名下，直接篡改了谁完成了后续分析。

应对：保持两项研究的独立主语与原引用附着关系。

## P005｜`etc.` 换 `that is` 使不完整列举变成穷尽定义

类型：非穷尽列举被误改穷尽（`QUERY`）。

Original

> Soil profiles were harmonized to five 20 cm intervals (0–20, 20–40 cm, etc.).

Edited

> Soil profiles were harmonized to five 20 cm intervals, that is, 0–20 cm and 20–40 cm.

为什么不能机械学习：`that is` 表示同义穷尽列举，后面仅写两层与前文 `five` 直接矛盾。

应对：补全全部五层，或改为明确的非穷尽引导词 `such as`，不得把部分列举写成穷尽定义。

## P006｜摘要删掉 `±` 的含义定义

类型：丢失不确定性口径说明（`QUERY`）。

Original

> Regional soil carbon density averaged 4.2 ± 0.9 kg C m⁻². Values after ± denote spatial SD harmonized to the basin scale.

Edited

> Regional soil carbon density averaged 4.2 ± 0.9 kg C m⁻².

为什么不能机械学习：摘要作为独立阅读单元，删去 `±` 定义容易让读者把空间变异标准差误解为模型预测误差或 95% 置信区间。

应对：`AUTHOR QUERY`：字数紧张时保留简短标注（如 `mean ± spatial SD`），绝不擅自删除或猜填为 `CI`。

## P007｜信息缺口改成机制缺口

类型：研究问题边界擅自升级（`QUERY`）。

Original

> Observational information on subsoil phosphorus turnover remains limited in cold basins.

Edited

> The mechanism of subsoil phosphorus turnover remains unclear in cold basins.

为什么不能机械学习：`information` 与 `mechanism` 并不等价；若研究仅做分布估算而非机理实验，改成机制缺口会制造虚假预期。

应对：回到作者实际研究设计核对，不得在语言润色中升级核心名词类别。

## P008｜润色后反而引入主谓不一致

类型：编辑引入新语法错误（`REJECT`）。

Original

> Nitrate leaching increased in basins where the stored pool is large.

Edited

> Nitrate leaching increased in basins where stored pool are large.

为什么不能机械学习：主语 `pool` 为单数，谓语却被错改为复数 `are`。

应对：硬拒绝此类语法倒退，交付前必须通读接受全部修订后的纯净版。

## P009｜删除 `concentration` 弱化指标类别对比

类型：指标口径限定词缺失（`QUERY`）。

Original

> Stock-weighted ratios diverged markedly from conventional concentration C:N ratios across forested basins.

Edited

> Stock-weighted ratios diverged markedly from conventional C:N ratios across forested basins.

为什么不能机械学习：句子的核心区分正是浓度口径与储量密度口径；删除 `concentration` 会直接破坏指标对比。

应对：锁定 `concentration`、`density`、`stock`、`pool`、`flux`、`rate` 等指标类限定词，禁止当作冗余词删除。

## P010｜文献检索字符串被纳入缩写替换

类型：原始检索词遭篡改（`QUERY`）。

Original

> Literature searches combined the terms "soil organic carbon", "bulk density", and "nitrogen stock" in Web of Science.

Edited

> Literature searches combined the terms "SOC", "BD", and "N stock" in Web of Science.

为什么不能机械学习：检索式中的完整词串决定文献复现性，不能按正文习惯替换成缩写。

应对：`AUTHOR QUERY`：把逐字检索字符串与普通正文叙述分开，前者逐字保护。

## P011｜原有分词残句未被修复

类型：缺少限定动词的残句遗留（`AUTHOR QUERY`）。

Original

> Using linear interpolation between reported layer midpoints to estimate parameter averages within standard 20 cm intervals.

Edited

> Using linear interpolation between reported layer midpoints, to estimate parameter averages within standard 20 cm intervals.

为什么不能机械学习：全句缺少主语和限定动词，只调整逗号不能修复句子结构。

应对：向作者发出 `AUTHOR QUERY` 确认执行主体，建议补主谓结构（如 `We used linear interpolation...`），不得编造方法细节。

## P012｜删除否定边界并混同不确定性来源

类型：丢失否定性限制条件（`BLOCK / QUERY`）。

Original

> Basin-area sensitivity spans 0.42–0.58 Pg N, and this range should not be merged with model-refitting error or spatial variability.

Edited

> Basin-area sensitivity spans 0.42–0.58 Pg N; however, this range reflects model-refitting error or spatial variability.

为什么不能机械学习：原文明确禁止混同三种不确定性来源，删掉 `should not be merged with` 后语义彻底反转。

应对：通过计数门禁严格保护所有否定词与边界限定语，不得借压缩删去否定约束。

## P013｜把合法的 `from X to Y` / `between X and Y` 错改为 `between X–Y` / `from X–Y`

类型：混合范围语法病句（`REJECT`，脚本自动拦截）。

Original

> Canopy reflectance ranged from 0.15 to 0.45 during the period from 1995 to 2022.

Edited

> Canopy reflectance ranged between 0.15–0.45 during the period between 1995–2022.

为什么不能机械学习：英文出版规范（Chicago Manual of Style、Nature、AGU）明确禁止 `between X–Y` 和 `from X–Y`（短连接号 `–` 本身已经表示 `to`）。

应对：自动 `REJECT`。必须写成 `from X to Y`、`between X and Y`，或在无前置介词时写闭合区间 `1995–2022`、`(0.15–0.45)`。

## P014｜将观测关联或模型拟合拔高为 `verifying / validating` 因果证明

类型：主张强度越界拔高（`QUERY`）。

Original

> Cross-validated R² and RMSE were used to evaluate the predictive accuracy of the empirical curve.

Edited

> Cross-validated R² and RMSE were used for verifying the ecological mechanism behind the empirical curve.

为什么不能机械学习：回归或机器学习的 `R²` 与 `RMSE` 只反映拟合优度或预测误差，不能证明生态机理或普适因果律。

应对：路由至 `QUERY`，保留 `evaluating`、`testing` 或 `supporting`。

## P015｜遗留或引入拼写形近错词（`scare` vs `scarce`）

类型：形近词拼写错误（`REJECT`）。

Original / Erroneous

> Direct measurements of deep-soil nitrogen remain scare in boreal catchments.

Corrected

> Direct measurements of deep-soil nitrogen remain scarce in boreal catchments.

为什么不能机械学习：`scare` 能躲过常规拼写检查但词义完全错误。

应对：在 `COARSE` 与 `FINE` 模式中专项拦截形近错词（如 `scare/scarce`、`principle/principal`、`affect/effect`、`predominate/predominant`）。

## P016｜直接修改相邻引文括号破坏文献管理器域

类型：手工合并引文括号（`BLOCK / AUTHOR QUERY`）。

Original

> Similar declines occurred in temperate peatlands (Chen, 2020) (Patel, 2021).

Edited

> Similar declines occurred in temperate peatlands (Chen, 2020; Patel, 2021).

为什么不能机械学习：直接改写 Word 文本中的相邻引文括号会破坏 Zotero、EndNote 或 NoteExpress（`ADDIN NE.Ref`）域代码，下次刷新文献库时改动会丢失或报错。

应对：由 `reference_protection.py` 强制禁止直接改引文文本，统一输出 `AUTHOR QUERY` 提示作者在原文献管理器中合并引用。
