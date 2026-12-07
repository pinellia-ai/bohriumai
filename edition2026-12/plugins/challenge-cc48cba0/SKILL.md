---
name: review-reconcile-audit
description: 每日持仓复盘的取数溯源与跨表对账。当需要核验复盘报告的数字能否回到原处、持仓表是否含成本价、仓位是否按市值而非股数衡量、已清仓收益合计是否与明细相符、建议股数是否符合板块最小交易单位时使用。
---

# 复盘取数溯源与跨表对账

## 这个 Skill 解决的具体困难

复盘报告写完之后，**逐行算术几乎总是对的**，错误集中在跨表汇总与口径。
实测 9 份真实复盘报告（2026-06-22 至 07-31）：

- 7 只持仓的「股数×现价＝市值」「(现价−成本)×股数＝浮盈亏」**全部自洽**；
- 但「本周合计锁利」写 4386，可加总明细相加是 **5386，差 1000**；
- 同一张求和表里「东芯T（本周那笔）+2400」与「东芯T累计 +7190」**并列**，
  累计口径本就含当笔，读表时会被重复计入；
- 科创板 688110 底仓 **100 股**，低于该板 200 股最小单位。

这三类问题人眼逐行看不出来，只有把散在多张表里的数字抽成结构化行、
机器重算合计才会暴露。本 Skill 把这件事做成**调用即校验**。

## 交付形态

DSH 组合包 `dsh-review-audit`（bundle），注册 4 个工具；
同时提供零依赖 CLI，不装 DSH 也能跑完整核验与批量回归。

## 判据总表

判据只重算与比对，**不修改任何数字，也不为了让结果通过而放宽阈值**。

### 取数纪律（工具 `review_check_quote` / `review_audit_positions`）

| code | 级别 | 判据 |
|---|---|---|
| `D1_source_missing` | critical | 行情未标来源，无法判断是否搜索所得 |
| `D1_forbidden_source` | critical | 来源属搜索/记忆/估算等禁止通道 |
| `D1_unknown_source` | warning | 来源不在允许通道（tdx / tencent_fallback） |
| `D1_fallback_not_noted` | critical | 用腾讯降级却未标注「腾讯接口，通达信降级」 |
| `D1_valuation_caliber_unmarked` | critical | 降级给 PE/PB 未标 [口径未校验]（腾讯为 TTM 口径） |
| `D2_cost_price_missing` | critical | 持仓缺成本价，无法判断浮盈亏 |
| `D2_shares_invalid` | critical | 股数非法 |
| `D2_price_invalid` | critical | 现价非法 |
| `D4_lot_size_violation` | warning | 持仓股数非板块最小单位整数倍 |
| `D5_realized_while_holding` | critical | 未清仓却单列已实现盈亏 |
| `D6_not_traceable` | critical | 缺 source / locator / fetched_at，无法回原处核对 |
| `D6_bad_timestamp` | critical | fetched_at 不是合法时间 |

### 跨表对账（工具 `review_reconcile_report`）

| code | 级别 | 判据 |
|---|---|---|
| `R1_period_total_mismatch` | critical | 本期合计 ≠ 可加总明细之和（已剔除累计口径行） |
| `R1_trade_profit` | warning | 单笔已清仓盈利与成交明细不符 |
| `R1_fill_quantity_mismatch` | warning | 买卖股数不等，盈亏依赖未列出的底仓成本 |
| `R2_overlapping_scope` | critical | 同一代码的单轮行与累计行并列于同一求和表 |
| `R3_row_market_value` | critical | 市值 ≠ 股数×现价 |
| `R3_row_unrealized_pnl` | critical | 浮盈亏 ≠ (现价−成本)×股数 |
| `R3_row_pct` | warning | 浮盈亏比例与重算不符 |
| `R3_row_sign` | critical | 盈亏符号与重算相反 |
| `R3_account_total` | critical | 总市值/总成本/浮亏合计与逐行加总不符 |
| `R3_account_return_pct` | critical | 收益率分母不是总成本 |
| `R4_holding_lot` | warning | 持仓股数非板块最小单位整数倍 |
| `R4_advice_lot` | critical | 建议加减仓股数无法按板块最小单位执行 |

### 输入期

| code | 级别 | 含义 |
|---|---|---|
| `INPUT_not_applicable` | warning | 报告无可核验持仓表（观察池/无表格） |
| `INPUT_missing_columns` | warning | 有成本列但缺股数列，无法重算 |
| `INPUT_path_not_allowed` | critical | 报告路径不在 `reportDirs` 白名单内 |
| `INPUT_missing_html` | critical | 既未给 html 全文也未给 path |
| `INPUT_too_many_positions` | critical | 持仓条数超过 `maxPositions` |

## 版式适用性：没有可核验的表 ≠ 核验通过

这是本 Skill 最要紧的一条。实测 9 份报告有三种版式：

| kind | 特征 | 裁定 | 退出码 |
|---|---|---|---|
| `full` | 有现价/成本/股数/市值 | 逐行+账户级全量重算 | 0/1/2 |
| `partial` | 有成本但缺股数 | `insufficient_columns`，只核成本在场性 | 3 |
| `watchlist` | 只有现价/PE/简评的观察池 | `not_applicable` | 3 |
| `none` | 未找到标的表 | `not_applicable` | 3 |

**若不区分，早期 7 份会一律报 all_pass —— 那是假通过，比报错更危险。**

## 工作流

1. **判版式**：解析报告全部表格 → `classifyApplicability`。非 full 直接给分层裁定，不假装核过。
2. **抽结构化行**：列位置**按表头名定位，不按固定列序**，换一份报告列序变了仍能解析。
   每行带 `locator{table,row,cell_text}`。
3. **区分明细行与汇总行**：**带 6 位股票代码的就是明细行**。
   「东芯股份 688110（T累计）」虽含"累计"二字，但讲的是某只票的累计口径明细，
   不是全表合计——按关键词归类会漏掉重复计入问题。
4. **重算**：逐行市值/浮盈亏/比例 → 账户级合计与收益率（分母＝总成本）。
5. **剔累计再求和**：累计口径行剔出可加总集合，并显式报 `R2_overlapping_scope`，
   不是把它一起加进去凑数。
6. **核建议可执行性**：建议股数须为板块最小单位整数倍。
7. **落产物**：`parsed.json` / `result.json` / `report.md`，每条问题带定位。

## 最小交易单位

| 板块 | 代码前缀 | 最小单位 |
|---|---|---|
| 科创板 | 688 / 689 | 200 股 |
| 创业板 | 300 / 301 | 200 股 |
| 沪深主板 | 60 / 000 / 001 / 002 / 003 | 100 股 |
| 北交所 | 8 / 4 | 100 股 |

送转产生的零股可开 `allowOddLot`，**这是配置开关，不是放宽判据**。

## 做 T 触发线

`triggerLines` 按「条件单回落 1.7% 锁利」给触发价，
`basis` 恒为 `user_reported_live_price`——**触发价必须基于用户报告的实盘现价**，
公开网站行情有滞后，不作挂单基准。只给价位，不代下单。

## 配置项

| 键 | 默认 | 说明 |
|---|---|---|
| `reportDirs` | `[]` | 允许读取报告的目录白名单；为空则只接受直接传入的 HTML |
| `pullbackPct` | `0.017` | 回落锁利比例 |
| `allowOddLot` | `false` | 是否允许零股 |
| `requireTraceable` | `true` | 是否强制 source/locator/fetched_at |
| `maxPositions` | `100` | 单次核验最大持仓条数 |

## 自查清单

1. 是否先判版式，非 full 是否给了分层裁定而非 all_pass？
2. 每条问题是否带 `locator`，能回报告原处核对？
3. 累计口径行是否已剔出求和集合，并报出重叠？
4. 合计是否由明细重算得到，而不是采信报告自报值？
5. 收益率分母是否为总成本？
6. 列定位是否按表头名而非固定列序？
7. 建议股数是否过了板块最小单位校验？
8. 触发价是否基于用户报告的实盘现价？
9. 是否未修改任何原始数字？
10. 是否未为通过而放宽阈值？

## 不声称的部分

本 Skill 不接行情源、不下单、不预测涨跌，也不声称提高收益率。
它只做一件事：**让复盘里的每个数字可回查、让跨表口径不自相矛盾**。
收益是错误与返工的减少，不是投资业绩的提升。