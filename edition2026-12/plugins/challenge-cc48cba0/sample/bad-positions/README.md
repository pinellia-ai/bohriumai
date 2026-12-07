# 持仓输入坏例

每个文件由 `sample-positions.json` 改真实字段派生，只坏一处。

- `P01_search_source.json` — D1 行情来自搜索引擎（应检出 `D1_forbidden_source`）
- `P02_no_cost.json` — D2 缺成本价（应检出 `D2_cost_price_missing`）
- `P03_realized_holding.json` — D5 未清仓却单列已实现盈亏（应检出 `D5_realized_while_holding`）
- `P04_lot_violation.json` — D4 科创板 300 股非 200 整数倍（应检出 `D4_lot_size_violation`）
- `P05_no_locator.json` — D6 缺 locator 无法回查（应检出 `D6_not_traceable`）
- `P06_fallback_unnoted.json` — D1 腾讯降级未标注（应检出 `D1_fallback_not_noted`）
- `P07_valuation_unmarked.json` — D1 降级给 PE 未标口径未校验（应检出 `D1_valuation_caliber_unmarked`）
- `P08_bad_timestamp.json` — D6 fetched_at 非法时间（应检出 `D6_bad_timestamp`）
- `P09_no_source.json` — D1 完全未标来源（应检出 `D1_source_missing`）
- `P10_unknown_source.json` — D1 来源不在允许通道（应检出 `D1_unknown_source`）
