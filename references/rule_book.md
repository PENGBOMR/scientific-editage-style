# 规则书｜从单词尺度修订到有条件的编辑决策（R001–R035 · 合成示范公开版）

## 如何读本书

- **Tier A**：跨多类场景稳定适用，可作为常规检查规则。
- **Tier B**：依赖上下文或期刊偏好，修改前需结合前后句确认。
- **Tier C**：仅作局部建议或作者复核，绝不设为全局自动硬改。
- 为保护未发表手稿隐私，本书全部例句均为与真实编辑机制完全等价的 **100% 原创合成例句**。

## R001｜先识别字符功能，再统一区间、关系连接与复合修饰符；不得把所有横线全局替换。

Tier A；Level 0；标签 T03。

**触发条件：** 端点或配对实体已锁定，当前横线字符与其语义功能不符。
**不应修改：** 负数、数学减法、连字符复合词、化学键和作者锁定符号须分别处理；严禁制造 `between X–Y` 或 `from X–Y`（`P013`）。
**过度使用风险：** 全局横线替换会损坏负号与合法复合词。
**执行权限：** `automatic_with_symbol_lock`。

### EX001｜Abstract

Original

> Field monitoring spanned (2001-2022) across six temperate basins.

Edited

> Field monitoring spanned (2001–2022) across six temperate basins.

Diagnosis / why：闭合年份区间改用短连接号 `–`，端点数值不变。

### EX002｜Introduction

Original

> Long-term warming altered carbon-nitrogen coupling across alpine soils.

Edited

> Long-term warming altered carbon–nitrogen coupling across alpine soils.

Diagnosis / why：并列对等概念（`carbon–nitrogen`）使用短连接号 `–`，保留前置复合修饰符 `Long-term` 中的连字符 `-`。

## R002｜对同层三项以上列表执行一致的系列逗号格式，不把所有 and 前都加逗号。

Tier A；Level 0；标签 J01 / G06。

**触发条件：** 文档采用系列逗号（Oxford comma），且列项位于同一语法层级。
**不应修改：** 仅两项并列或动词并列不加逗号；含括号子列表须先明确层级。
**过度使用风险：** 误分组会改变变量归属。
**执行权限：** `automatic_after_list_parse`。

### EX003｜Abstract

Original

> Soil respiration responded to temperature, moisture and litter depth.

Edited

> Soil respiration responded to temperature, moisture, and litter depth.

Diagnosis / why：同层三项名词列表统一补充系列逗号。

## R003｜按单篇任务锁定英美拼写，再统一；不从一篇稿件强制推断所有期刊都用美式。

Tier A；Level 0；标签 J01。

**触发条件：** 任务已确认目标英语变体（US 或 UK），普通正文叙述词存在混用。
**不应修改：** 参考文献标题、软件标识符、专有名词、直接引文与原始检索词不得随正文改写。
**过度使用风险：** 改动检索词或文献标题会破坏可追溯性。
**执行权限：** `automatic_outside_protected_spans`。

### EX004｜Methods

Original

> Spatial modelling and nitrogen mineralisation were evaluated using a regional grid.

Edited

> Spatial modeling and nitrogen mineralization were evaluated using a regional grid.

Diagnosis / why：全稿锁定美式拼写后，统一普通叙述词变体。

## R004｜按主语中心词与实际数一致修复谓语，不按最近的名词决定单复数。

Tier B；Level 1；标签 G01。

**触发条件：** 主语中心词及其单复数明确无歧义。
**不应修改：** 集体名词单复数随英美变体变化或语义不清时不得机械修改。
**过度使用风险：** 反向误改会引入类似 `stored pool are`（`P008`）的语法错误。
**执行权限：** `automatic_when_unambiguous`。

### EX005｜Results

Original

> The distribution of nitrate concentrations across tributaries are strongly skewed.

Edited

> The distribution of nitrate concentrations across tributaries is strongly skewed.

Diagnosis / why：中心主语是单数 `distribution`，不按邻近复数名词 `tributaries` 匹配谓语。

## R005｜区分变量概念、一个观测值与多个观测值，再处理可数性和单复数。

Tier A；Level 1；标签 G05。

**触发条件：** 上下文能明确区分“单个变量概念”与“多组观测记录”。
**不应修改：** 专有变量名和缩写定义不因样本量大而随意复数化。
**过度使用风险：** 将变量概念本身复数化可能改变术语定义。
**执行权限：** `context_review`。

### EX006｜Discussion

Original

> Mean phosphorus concentration differed widely among the four catchment types.

Edited

> Mean phosphorus concentrations differed widely among the four catchment types.

Diagnosis / why：指代四类流域各自的多个测定均值，宜使用复数 `concentrations`。

## R006｜冠词按首次引入、特指与可数性判断，而不是把技术名词前的 the 全删或全加。

Tier A；Level 1；标签 G02。

**触发条件：** 名词短语的定指性、首次提及与可数性可由上下文唯一确定。
**不应修改：** 软件名、变量符号与泛指不可数抽象量的冠词规律不同于可数具体名词。
**过度使用风险：** 不能凭频率统计盲目全删或全加 `the`。
**执行权限：** `context_review`。

### EX007｜Methods

Original

> We trained random forest model to predict stream nitrate across study area.

Edited

> We trained a random forest model to predict stream nitrate across the study area.

Diagnosis / why：单数可数名词首次提及用 `a`，前文已限定的具体研究区用 `the`。

## R007｜按谓词与语义角色选择介词，修复搭配，而不是独立替换介词。

Tier A；Level 1；标签 G03 / L01。

**触发条件：** 动词或名词的固定介词搭配与语义角色清晰。
**不应修改：** 表示数据来源或条件边界的语义介词（如 `from`、`for`、`within`、`under`）不得随意互换。
**过度使用风险：** 错换介词会直接改变数据来源或归属关系。
**执行权限：** `context_review`。

### EX008｜Results

Original

> Seasonal variations of dissolved oxygen were correlated to water temperature.

Edited

> Seasonal variations in dissolved oxygen were correlated with water temperature.

Diagnosis / why：修复标准科研搭配 `variations in` 与 `correlated with`。

## R008｜比较句先对齐被比较的量，必要时补 that/those of；随后检查指代单复数。

Tier B；Level 1；标签 G05 / S02。

**触发条件：** 比较两组的同一物理量，省略后出现“量与实体错比”。
**不应修改：** 两个实体直接比较时不强行加 `that of`。
**过度使用风险：** 补 `that` 还是 `those` 必须严格核对先行词单复数。
**执行权限：** `context_review`。

### EX009｜Discussion

Original

> Forest topsoil carbon density was higher than grassland under similar annual rainfall.

Edited

> Forest topsoil carbon density was higher than that in grasslands under similar annual rainfall.

Diagnosis / why：对齐比较对象，使碳密度与碳密度比较，而非与生态系统直接比较。

## R009｜先校正词义与科研动作/量的关系，再考虑流畅；不要把近义词当等价词。

Tier A；Level 2；标签 L02 / T04。

**触发条件：** 原词把识别写成认证（`certify`），或把数值高低写成强弱（`strong concentration`）。
**不应修改：** `strong association` 本身指关联强度，不得机械改成 `high association`。
**过度使用风险：** 词义替换不能替代统计或方法学证明。
**执行权限：** `context_review`。

### EX010｜Methods

Original

> Cluster analysis was applied to certify three hydrological regimes with strong nitrate density.

Edited

> Cluster analysis was applied to identify three hydrological regimes with high nitrate density.

Diagnosis / why：`certify` 改 `identify`，数值量级的 `strong` 改 `high`。

## R010｜同义且无附加技术意义时，用 use 替代 employ/utilize，避免把简单动作写复杂。

Tier B；Level 2；标签 L01 / L03。

**触发条件：** 动词仅表示普通“使用某方法、传感器或模型”。
**不应修改：** `employment`、`utilization` 作为研究变量或专门概念时不可替换。
**过度使用风险：** 切忌反向拔高（绝不把 `use` 改成 `utilize` 或 `leverage`）。
**执行权限：** `optional_preference`。

### EX011｜Methods

Original

> We utilized a mixed-effects model and employed hourly thermistors at 10 cm depth.

Edited

> We used a mixed-effects model and installed hourly thermistors at 10 cm depth.

Diagnosis / why：去掉无附加技术含义的繁复动词。

## R011｜工具/方法关系优先用 using 明确表达；保留 by + 施事和 by + 动名词等合法结构。

Tier A；Level 2；标签 L01 / L03。

**触发条件：** `with the help of` 属于冗余工具引导语，或非生命工具前误用引发施事歧义。
**不应修改：** `by averaging`、`by 20%`、`by researchers` 均为合法英语结构，不得一刀切改为 `using`。
**过度使用风险：** 过度禁用 `by` 会破坏自然语法。
**执行权限：** `context_review`。

### EX012｜Abstract

Original

> Catchment boundaries were extracted with the help of a 30 m elevation grid.

Edited

> Catchment boundaries were extracted using a 30 m elevation grid.

Diagnosis / why：以简洁准确的 `using` 替代冗余短语 `with the help of`。

## R012｜把套话或绕行表达改为具体对象与动作，但保留真正的研究缺口。

Tier B；Level 3；标签 L03 / L04 / L05。

**触发条件：** 删去泛泛套话后，科研对象、缺口和动作依然完整。
**不应修改：** 有实质论证支撑的新方法方向不得无依据削弱贡献。
**过度使用风险：** 机械删除所有背景过渡句会让段落衔接生硬。
**执行权限：** `context_review`。

### EX013｜Introduction

Original

> In recent years, increasing attention has been paid to alpine runoff, which plays a pivotal role in downstream supply.

Edited

> Alpine snowmelt supplies more than half of summer river discharge in downstream valleys.

Diagnosis / why：删去空洞套话，直接交代具体科学事实（仅在正文已有依据时改写，否则保留最小删改）。

## R013｜删除无信息的读者提示语或重复存在句框架，把研究量放到句子主位。

Tier B；Level 3；标签 L03 / S04。

**触发条件：** 句首提示语仅重复“结果表明”，未传达估计方法或不确定性来源。
**不应修改：** `It was estimated using...` 交代了估计手段时不得直接删去动作，应将估计动词保留在谓语位置。
**过度使用风险：** 删掉估计属性会把模型估算伪装成直接实测。
**执行权限：** `context_review`。

### EX014｜Results

Original

> The results showed that soil respiration increased by 18% under summer warming.

Edited

> Soil respiration increased by 18% under summer warming.

Diagnosis / why：删去无信息汇报前缀，让具体观测变量直接作主语。

## R014｜强调语按信息价值取舍，既可压缩也可删除；不把 Notably/Importantly 设置为绝对黑名单。

Tier A；Level 3；标签 L03 / L04。

**触发条件：** 长强调外壳未传递额外科学信息，或在相邻段落高频堆砌。
**不应修改：** 强调词确用于标出关键反常结果时可保留；不得借强调词拔高主张。
**过度使用风险：** 绝对一刀切封杀会损失合理的话语焦点。
**执行权限：** `optional_preference`。

### EX015｜Discussion

Original

> It is particularly worth noting that winter fluxes accounted for 34% of annual emissions.

Edited

> Notably, winter fluxes accounted for 34% of annual emissions.

Diagnosis / why：压缩笨重强调外壳，同时保留作者对关键反常占比的强调意图。

## R015｜按信息负担移动背景和长修饰语，尽快呈现主语—谓语；不是固定要求所有背景前置。

Tier A；Level 4；标签 S01 / S02 / S04。

**触发条件：** 长插入语把主语与谓语拉得过远，或冗长前置列表延迟核心命题。
**不应修改：** 决定研究边界的必要限定语不得挪成松散附加语。
**过度使用风险：** 机械固定某一语序方向可能制造新的阅读负担。
**执行权限：** `context_review`。

### EX016｜Introduction

Original

> This moisture decline, when combined with higher summer vapor pressure deficit across dry slopes, slowed tree growth.

Edited

> Combined with higher summer vapor pressure deficit across dry slopes, this moisture decline slowed tree growth.

Diagnosis / why：移开主谓之间的长插入语，让主语 `this moisture decline` 紧贴动词 `slowed`。

## R016｜一个句子承担多个独立命题时分句，分别承载现象、解释与转折。

Tier B；Level 4；标签 S01 / S03。

**触发条件：** 独立发现、推论或限制被长尾分词链捆在同一句中，导致逻辑归因不清。
**不应修改：** 紧密单一限定或短并列不必硬拆；拆句时不得加入原文没有的因果词。
**过度使用风险：** 拆分后应配 `This + 概括名词`，避免裸 `This` 开头且避免每句同形。
**执行权限：** `context_review`。

### EX017｜Results

Original

> Dense surface litter intercepted storm rainfall, preventing overland runoff and reducing sediment loss on steep slopes.

Edited

> Dense surface litter intercepted storm rainfall. This cover prevented overland runoff and reduced sediment loss on steep slopes.

Diagnosis / why：仅在分句交界处做 3 词局部切分，用概括名词 `This cover` 清晰承接前句。

## R017｜先修复 comma splice，再建立明确的句间逻辑，不只替换连接副词。

Tier C；Level 4；标签 G06 / S03 / C02。

**触发条件：** 两个独立完整分句仅用 `, however,`、`, therefore,` 或 `, besides,` 粘连。
**不应修改：** 已用分号或并列连词合法连接的句子无须一律改为句号。
**过度使用风险：** 只换连接副词不改逗号标点无法消除语法错误。
**执行权限：** `context_review`。

### EX018｜Discussion

Original

> Canopy height increased across young stands, however, basal area changed little.

Edited

> Canopy height increased across young stands; however, basal area changed little.

Diagnosis / why：将逗号改为分号，修复逗号粘连并保留对比逻辑。

## R018｜相邻句重复对象且后一短句仅解释前句时可合并；保留原有关系强度。

Tier C；Level 4；标签 S01 / L03。

**触发条件：** 后句只是用形式主语外壳重复前句已明确给出的原因或条件。
**不应修改：** 若两句分别陈述实测结果与推测机制，严禁合并成确证因果句。
**过度使用风险：** 合并压缩时不得把相关关系拔高成因果归因。
**执行权限：** `context_review`。

### EX019｜Introduction

Original

> Boreal peatlands store large carbon stocks. This is mainly because waterlogged conditions slow decomposition.

Edited

> Boreal peatlands store large carbon stocks primarily because waterlogged conditions slow decomposition.

Diagnosis / why：删去重复形式主语外壳，保持原有因果机制范围不变。

## R019｜共享名词或修饰对象明确时合并重复词；并列项的层级和类别不能丢。

Tier B；Level 3；标签 L04 / G06。

**触发条件：** 并列成分共享同一中心名词，省去重复词后无任何歧义。
**不应修改：** 技术上属不同类别或带不同单位的量不得为简短而合并。
**过度使用风险：** 误省可能导致读者无法区分不同指标。
**执行权限：** `context_review`。

### EX020｜Methods

Original

> We measured aboveground biomass and belowground biomass at the end of each growing season.

Edited

> We measured aboveground and belowground biomass at the end of each growing season.

Diagnosis / why：共享中心名词 `biomass` 明确无歧义，省略首个重复词。

## R020｜not only…but also 仅在强调预期外追加信息时保留，普通输入并列可用 and。

Tier C；Level 3；标签 L03 / G06。

**触发条件：** 句子仅列举常规模型输入或并行步骤，并无递进意外含义。
**不应修改：** 论证重点确为对比常规做法的额外发现时可保留。
**过度使用风险：** 简化连词时不得漏掉任何一项输入变量。
**执行权限：** `optional_preference`。

### EX021｜Methods

Original

> Predictors included not only climate grids but also soil texture maps.

Edited

> Predictors included climate grids and soil texture maps.

Diagnosis / why：普通并列输入改为简洁的 `and`。

## R021｜把 only 放到真正被限制的对象之前，并确认限制范围未改变。

Tier C；Level 4；标签 S02 / E05。

**触发条件：** 上下文明确限定特定对象、子集或变量，而 `only` 误放在谓语之前。
**不应修改：** 若作者原意确是限定动词（唯一方式），则不得擅自移位。
**过度使用风险：** 移动 `only` 若引发语义范围漂移，须发 `AUTHOR QUERY` 确认。
**执行权限：** `author_check_when_scope_ambiguous`。

### EX022｜Discussion

Original

> Severe frost damage only occurred in exposed ridge plots.

Edited

> Severe frost damage occurred only in exposed ridge plots.

Diagnosis / why：将 `only` 移至受限地点短语 `in exposed ridge plots` 之前。

## R022｜连接词先匹配真实关系，再选择表达；并列、对比、让步和因果不可混用。

Tier A；Level 5；标签 C02 / L01。

**触发条件：** 前后分句为明确对比或转折，却混用时间词 `while` 或不当副词。
**不应修改：** 无真实因果关系时不得为凑流畅强行插入 `Therefore` 或 `Consequently`。
**过度使用风险：** 替换连接词会直接改变科学逻辑链。
**执行权限：** `context_review`。

### EX023｜Results

Original

> Topsoil carbon increased under grazing exclusion, while subsoil carbon remained unchanged.

Edited

> Topsoil carbon increased under grazing exclusion, whereas subsoil carbon remained unchanged.

Diagnosis / why：非时间对比关系使用 `whereas` 替代易产生时间歧义的 `while`。

## R023｜步骤顺序已由结构表达时可压缩顺序提示，保持读者仍能还原操作先后。

Tier B；Level 3；标签 L03 / C02。

**触发条件：** 实验或建模流程顺序清晰，重复路标词未增加复现信息。
**不应修改：** 多阶段依赖或条件分支必须保留清晰的顺序标记。
**过度使用风险：** 删过度会损害方法可复现性。
**执行权限：** `optional_preference`。

### EX024｜Methods

Original

> First, samples were air-dried; second, roots were removed; third, soils were sieved to 2 mm.

Edited

> Samples were air-dried, cleared of visible roots, and sieved to 2 mm.

Diagnosis / why：常规连续前处理用自然并行顺序即可准确复现。

## R024｜需要明确研究者动作时可用 we；不要将“非人主语”设为语法禁令。

Tier B；Level 4；标签 S01 / S04。

**触发条件：** 动作执行主体模糊，且稿件语态接受第一人称复数。
**不应修改：** `The model predicts`、`The results show` 表达清晰时无须一律改为 `we`。
**过度使用风险：** 机械反拟人化容易造出重复冗余的 `In this study, we...`。
**执行权限：** `optional_preference`。

### EX025｜Introduction

Original

> This paper attempts to separate climatic and edaphic effects on root biomass.

Edited

> Here, we separate climatic and edaphic effects on root biomass.

Diagnosis / why：研究设计选择动作归属研究者，表达更直接。

## R025｜In this study 是可选择的研究定位标记，不是必须删除的中式英语。

Tier B；Level 3；标签 L05 / C03。

**触发条件：** 段落从文献背景转向本文工作，需要清晰标出归属分界。
**不应修改：** 若同一段落相邻两句连续重复 `In this study`，则精简第二处。
**过度使用风险：** 按黑名单一概删除会模糊本文与前人工作的边界。
**执行权限：** `optional_preference`。

### EX026｜Abstract

Original

> Prior surveys focused on topsoil horizons. In this study, we quantified nitrogen stocks down to 100 cm.

Edited

> Prior surveys focused on topsoil horizons. In this study, we quantified nitrogen stocks down to 100 cm. (Keep unchanged)

Diagnosis / why：此处 `In this study` 明确切分前人工作与本文贡献，属于有效标记，无需删改。

## R026｜摘要和正文作为独立阅读单元分别检查首次定义，随后稳定使用缩写。

Tier A；Level 6；标签 T01 / T02。

**触发条件：** 缩写在摘要或正文各自首次出现且后文重复使用。
**不应修改：** 文献标题、引文、原始检索词不得按正文缩写规则替换。
**过度使用风险：** 漏定义或全称与缩写反复混用都会降低可读性。
**执行权限：** `context_review`。

### EX027｜Introduction

Original

> Soil organic carbon (SOC) declined with depth, and soil organic carbon varied by elevation.

Edited

> Soil organic carbon (SOC) declined with depth, and SOC varied by elevation.

Diagnosis / why：正文首次定义 `SOC` 后，后续同一单元内稳定使用缩写。

## R027｜缩写既避免反复释义，也避免一次性缩写；先建立全文用量与术语表。

Tier A；Level 6；标签 T02 / L03。

**触发条件：** 某缩写在独立阅读单元内只出现一次，或已定义后仍反复写出全称。
**不应修改：** 图表标题为保证独立可读性可展开全称；标准化学式与统计符号不按一次性缩写删除。
**过度使用风险：** 摘要与正文不可混成一个计数序列。
**执行权限：** `context_review`。

### EX028｜Abstract

Original

> Mean annual precipitation (MAP) strongly shaped runoff, while air temperature showed weaker effects. (MAP never appears again in Abstract)

Edited

> Mean annual precipitation strongly shaped runoff, while air temperature showed weaker effects.

Diagnosis / why：摘要中仅出现一次的变量不引入一次性缩写。

## R028｜把同一个计算指标映射到一个规范记号；比值、变量与术语定义同时锁定。

Tier B；Level 6；标签 T01 / T04。

**触发条件：** 同一计算量在文中出现多个飘移写法（如同一比值时而写 `C/N` 时而写 `C:N`）。
**不应修改：** 浓度比与储量密度比属于不同物理量，严禁混为一谈；不得改动公式独立变量。
**过度使用风险：** 涉及指标记号统一须经作者确认，不替作者猜定定义。
**执行权限：** `author_check_for_metric_mapping`。

### EX029｜Discussion

Original

> Both mass C:N and areal C/N ratio were mapped, but the latter diverged in organic soils.

Edited

> Both concentration-based C:N and stock-based C:N ratios were mapped, and the stock-based ratio diverged in organic soils.

Diagnosis / why：明确锁定两个不同指标的名称与记号，消除斜杠与冒号混用歧义。

## R029｜区分产品提供决策依据与研究已完成决策，必要时明确潜在用途。

Tier C；Level 7；标签 E01 / E05。

**触发条件：** 空间图件或模型仅提供信息支撑，并未整合完整成本与管理约束。
**不应修改：** 研究确已完成多目标优先区优化并报告决策规则时，不必一律降级。
**过度使用风险：** 信息产品本身不等于已验证的政策或管理成效。
**执行权限：** `context_review`。

### EX030｜Abstract

Original

> These maps optimize restoration budgets across regional watersheds.

Edited

> These maps can inform restoration planning across regional watersheds.

Diagnosis / why：将未经验证的管理优化宣称校准为有边界的决策支持表述。

## R030｜未实施的验证或扩展以 would/could 等条件表达，不把工作建议写成已完成方法。

Tier B；Level 7；标签 E06 / M04。

**触发条件：** 描述未来补充采样、跨期验证或可选模型扩展（本文并未实际运行）。
**不应修改：** 本文已实际完成并产出结果的敏感性检验不得改为假设语气。
**过度使用风险：** 时态与情态直接决定研究完成状态，属于科学事实保护。
**执行权限：** `context_review`。

### EX031｜Discussion

Original

> Separating temporal trends from spatial gradients requires multi-decade resampling across these plots.

Edited

> Separating temporal trends from spatial gradients would require multi-decade resampling across these plots.

Diagnosis / why：用条件情态 `would require` 明确这是尚未实施的未来需求。

## R031｜用“不意味着…；而是…”澄清可推断与不可推断内容，避免只加笼统谨慎词。

Tier C；Level 7；标签 E01 / E05 / C02。

**触发条件：** 读者容易把局部验证表现外推成整条核算链无误差或因果已证。
**不应修改：** 原研究已严格证明的部分不得无差别削弱，亦不凭空附加多余限制。
**过度使用风险：** 反事实澄清必须指向具体变量或步骤，避免沦为套路结尾。
**执行权限：** `context_review`。

### EX032｜Discussion

Original

> High random cross-validation R² may possibly suggest caution for unsampled mountain basins.

Edited

> High random cross-validation R² does not imply equal accuracy in unsampled mountain basins; rather, it reflects interpolation performance within sampled clusters.

Diagnosis / why：去掉堆叠怯懦词 `may possibly`，直接准确划清可推断与不可推断边界。

## R032｜先检查边界是否原有：保护关联/因果、敏感性/预测等限制，不能把保留算作新增贡献。

Tier A；Level 7；标签 E02 / E04 / E05。

**触发条件：** 压缩或精修原本已含方法—主张限制条件的句子。
**不应修改：** 原句原有的静态替换假设、样本范围或相关性限定必须完整保留。
**过度使用风险：** 精简语言时删掉原有边界会直接导致过度宣称（参见 `P012`）。
**执行权限：** `mandatory_preservation`。

### EX033｜Methods

Original

> Climate predictors were substituted while land cover and soil texture were held fixed; outputs represent climate-substitution sensitivity rather than dynamic future projections.

Edited

> Climate predictors were substituted while land cover and soil texture were held fixed; thus, outputs represent climate-substitution sensitivity rather than dynamic future projections.

Diagnosis / why：完整保留“固定非气候变量”与“非动态未来预测”两道原有边界。

## R033｜标题依据真实贡献组织“方法/框架—发现—研究系统”，是否扩写由信息缺口决定。

Tier C；Level 8；标签 J02 / E05。

**触发条件：** 标题漏掉核心方法特征、关键定量方向或研究系统范围。
**不应修改：** 严禁为追求吸引力加入未经证实的机制、因果、全球普适性或“首次”宣称。
**过度使用风险：** 标题扩写须始终由作者复核。
**执行权限：** `author_review`。

### EX034｜Title

Original

> Soil nitrogen in mountain grasslands

Edited

> Depth-stratified mapping reveals contrasting soil nitrogen stocks across mountain grasslands

Diagnosis / why：在既有证据范围内补齐方法特征与核心发现，不加入未经证实的机理或全局夸张词。

## R034｜摘要先检查信息槽位完整，再控制字数；压缩不得牺牲数值口径和关键不确定性定义。

Tier B；Level 8；标签 S01 / C01 / E06。

**触发条件：** 摘要缺少目标、关键数值或不确定性定义，或超过期刊字数上限需要压缩。
**不应修改：** 压缩字数时不得删掉 `±` 定义（`P006`）、深度范围或核心对照基线。
**过度使用风险：** 过度压缩容易造成独立阅读时的指标误解。
**执行权限：** `author_review`。

### EX035｜Abstract

Original

> Soil carbon stock averaged 6.4 ± 1.2 kg C m⁻² across 0–100 cm in the surveyed basins, where ± denotes spatial SD among catchments.

Edited

> Soil carbon stock across 0–100 cm averaged 6.4 ± 1.2 kg C m⁻² (mean ± spatial SD across catchments).

Diagnosis / why：在压缩字数的同时完整保留深度范围与 `±` 空间标准差定义。

## R035｜Results 主体陈述发现，图注负责导览；图号不能冒充统计分析本身。

Tier B；Level 8；标签 C01 / E05。

**触发条件：** Results 段落仅复述“Figure 2a shows X, Figure 2b shows Y”，未陈述实证发现与数值。
**不应修改：** 需要区分多面板或不同变量分组时可保留简洁括号导览。
**过度使用风险：** 删去图注式导览时不得遗漏模型范围或关键统计量。
**执行权限：** `context_review`。

### EX036｜Results

Original

> Figure 2a shows the variation of soil nitrogen with elevation, and Figure 2b shows the difference between forested and alpine plots.

Edited

> Soil nitrogen decreased by 31% along the elevation gradient (Figure 2a) and was 1.4-fold higher in forested than in alpine plots (p = 0.004; Figure 2b).

Diagnosis / why：把图号导览改为具体实证发现加括号图引用。
