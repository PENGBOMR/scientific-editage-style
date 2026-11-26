# 单词与短词组尺度微编辑示范（100% 合成公开样本）

以下 8 条示范均以 100% 原创合成科研句子构建，展示高相似度（`>= 0.95`）下的最小化词边界修订。每条只修正明确缺陷，不重写原句主干。

## 1. 列表系列逗号统一（`PUNCTUATION_DASH_SPACE`，similarity=0.994）
- Before: Figure 4 Spatial patterns of foliar, root and litter calcium (Ca) concentrations (mg g⁻¹) across alpine grasslands based on random forest models.
- After: Figure 4 Spatial patterns of foliar, root, and litter calcium (Ca) concentrations (mg g⁻¹) across alpine grasslands based on random forest models.

## 2. 非限制性列举插入逗号（`PUNCTUATION_DASH_SPACE`，similarity=0.996）
- Before: Because stream DOC export depends on multiple processes such as production, transport, and mineralization, seasonal discharge creates wide variability across watersheds.
- After: Because stream DOC export depends on multiple processes, such as production, transport, and mineralization, seasonal discharge creates wide variability across watersheds.

## 3. 独立分句标点修正（`CLAUSE_JUNCTION_SPLIT`，similarity=0.995）
- Before: Stratified sampling was conducted across three elevation zones, with 10% of grid cells held out for testing: 48 plots were selected in the low zone, 62 in the mid zone, and 84 in the high zone.
- After: Stratified sampling was conducted across three elevation zones, with 10% of grid cells held out for testing; 48 plots were selected in the low zone, 62 in the mid zone, and 84 in the high zone.

## 4. 数值列表末尾补系列逗号（`PUNCTUATION_DASH_SPACE`，similarity=0.997）
- Before: Basin-level stocks were largest in Basin A (184.2 ± 42.1 Tg N), Basin B (142.6 ± 35.4 Tg N), Basin C (118.4 ± 29.8 Tg N) and Basin D (96.5 ± 22.3 Tg N).
- After: Basin-level stocks were largest in Basin A (184.2 ± 42.1 Tg N), Basin B (142.6 ± 35.4 Tg N), Basin C (118.4 ± 29.8 Tg N), and Basin D (96.5 ± 22.3 Tg N).

## 5. `not only ... but also` 搭配逗号清理（`PUNCTUATION_DASH_SPACE`，similarity=0.995）
- Before: This dataset not only maps magnesium distributions across forest stands but also supplies standardized baselines for biogeochemical models.
- After: This dataset not only maps magnesium distributions across forest stands, but also supplies standardized baselines for biogeochemical models.

## 6. 形容词与名词修饰语精准化（`LEXICAL_PRECISION`，similarity=0.991）
- Before: Compared with boreal catchments at high latitudes, temperate monsoon basins exhibited lower river DOC concentrations during peak discharge.
- After: Compared with boreal catchments at high latitudes, temperate monsoon basins exhibited lower riverine DOC concentrations during peak discharge.

## 7. 复数一致性校准（`AGREEMENT_NUMBER`，similarity=0.994）
- Before: This protocol follows the scenario logic of multi-model climate analysis while explicitly separating static substitution from dynamic ecosystem forecasts.
- After: This protocol follows the scenario logic of multi-model climate analyses while explicitly separating static substitution from dynamic ecosystem forecasts.

## 8. 多项并列清单系列逗号（`PUNCTUATION_DASH_SPACE`，similarity=0.996）
- Before: Future climate predictors were substituted, whereas land cover, bulk density, vegetation type, soil texture and topography were held fixed.
- After: Future climate predictors were substituted, whereas land cover, bulk density, vegetation type, soil texture, and topography were held fixed.
