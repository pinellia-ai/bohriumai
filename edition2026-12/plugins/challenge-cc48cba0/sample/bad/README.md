# HTML 坏例

每个文件由 `sample-report.html` **改真实字节**派生，只坏一处。

- `B01_period_total.html` — 本周合计与明细不符（改合计单元格真实数字）（应检出 `R1_period_total_mismatch`）
- `B02_overlapping_scope.html` — 单轮T与累计T并列同一求和表（插入真实行）（应检出 `R2_overlapping_scope`）
- `B03_row_market_value.html` — 市值单元格与股数×现价不符（应检出 `R3_row_market_value`）
- `B04_row_pnl.html` — 浮盈亏单元格与(现价-成本)×股数不符（应检出 `R3_row_unrealized_pnl`）
- `B05_row_sign.html` — 亏损标的写成盈利（符号翻转）（应检出 `R3_row_sign`）
- `B06_advice_lot.html` — 科创板建议加仓100股（非200整数倍）（应检出 `R4_advice_lot`）
- `B07_holding_lot.html` — 科创板底仓100股（低于最小单位）（应检出 `R4_holding_lot`）
- `B08_trade_profit.html` — 单笔已清仓盈利与成交明细不符（应检出 `R1_trade_profit`）
- `B09_fill_qty.html` — 买卖股数不等却按买卖差直接算盈亏（应检出 `R1_fill_quantity_mismatch`）
- `B10_row_pct.html` — 浮盈亏比例与重算不符（应检出 `R3_row_pct`）
