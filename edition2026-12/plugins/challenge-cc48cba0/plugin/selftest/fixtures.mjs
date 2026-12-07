/**
 * 自测夹具：全部为**脱敏虚构数据**，可随包分发。
 * 真实报告的产物另行存放（real-run/），不与夹具混用。
 *
 * 正例 GOOD 必须零误报；坏例由 GOOD **改真实字段**派生，
 * 每个坏例只坏一处，确保检出定位准确。
 */

const Q = (over = {}) => ({
  source: 'tdx',
  locator: 'tdx_quotes:600001',
  fetched_at: '2026-07-31T15:33:00+08:00',
  ...over,
});

/** 正例持仓：沪主板 / 深主板 / 创业板 / 科创板，股数均为合法手数。 */
export function goodPositions() {
  return [
    { code: '600001', name: '甲能源', shares: 3000, cost_price: 4.03, last_price: 4.19, quote: Q({ locator: 'tdx_quotes:600001' }) },
    { code: '002001', name: '乙锂业', shares: 600, cost_price: 69.87, last_price: 49.71, quote: Q({ locator: 'tdx_quotes:002001' }) },
    { code: '300001', name: '丙机电', shares: 400, cost_price: 51.70, last_price: 30.81, quote: Q({ locator: 'tdx_quotes:300001' }) },
    { code: '688001', name: '丁芯片', shares: 200, cost_price: 105.35, last_price: 102.15, quote: Q({ locator: 'tdx_quotes:688001' }) },
  ];
}

/** 正例报告 HTML：结构与真实报告同构，数字全部虚构且自洽。 */
export function goodHtml() {
  // 明细：A 1000@10 买 → 1000@12 卖 = +2000；B 200@50 → 200@55 = +1000
  // 本周合计 = 3000（与明细一致）
  return `<!DOCTYPE html><html><head><style>.up{color:red}</style></head><body>
<div class="card"><h2>本周已清仓操作收益</h2>
<table><thead><tr><th>交易</th><th>买入</th><th>卖出</th><th>盈利</th><th>评价</th></tr></thead>
<tbody>
<tr><td><b>甲标的 600001</b></td><td>1000@10</td><td>1000@12</td><td>+¥2,000</td><td>低买高卖</td></tr>
<tr><td><b>丁芯片 688001（T）</b></td><td>200@50</td><td>200@55</td><td>+¥1,000</td><td>做T</td></tr>
<tr style="font-weight:700"><td><b>本周合计锁利</b></td><td></td><td></td><td>+¥3,000</td><td></td></tr>
</tbody></table></div>
<div class="card"><h2>当前持仓</h2>
<table><thead><tr><th>标的</th><th>现价</th><th>日涨跌</th><th>成本</th><th>股数</th><th>市值</th><th>浮动盈亏</th><th>操作建议</th></tr></thead>
<tbody>
<tr><td><b>甲能源 600001</b></td><td>4.19</td><td>+0.72%</td><td>4.03</td><td>3000</td><td>¥12,570</td><td>+¥480 (4.0%)</td><td>🟢 持有</td></tr>
<tr><td><b>乙锂业 002001</b></td><td>49.71</td><td>-0.44%</td><td>69.87</td><td>600</td><td>¥29,826</td><td>-¥12,096 (28.9%)</td><td>🔴 反弹减200股</td></tr>
<tr><td><b>丙机电 300001</b></td><td>30.81</td><td>+5.37%</td><td>51.70</td><td>400</td><td>¥12,324</td><td>-¥8,356 (40.4%)</td><td>🔴 反弹做T</td></tr>
<tr><td><b>丁芯片 688001</b></td><td>102.15</td><td>+0.62%</td><td>105.35</td><td>200</td><td>¥20,430</td><td>-¥640 (3.0%)</td><td>🟡 等支撑加仓200股</td></tr>
</tbody></table></div>
<p>数据来源：通达信 · 2026年7月31日 15:33 · AI生成，不构成投资建议</p>
</body></html>`;
}

/** 正例的账户级合计（由持仓逐行算出，供 R3 比对）。 */
export function goodAccount() {
  const rows = goodPositions();
  const mv = rows.reduce((s, r) => s + r.shares * r.last_price, 0);
  const cost = rows.reduce((s, r) => s + r.shares * r.cost_price, 0);
  return {
    total_market_value: Math.round(mv * 100) / 100,
    total_cost: Math.round(cost * 100) / 100,
    total_unrealized_pnl: Math.round((mv - cost) * 100) / 100,
    total_return_pct: Math.round((mv - cost) / cost * 10000) / 100,
  };
}

/** watchlist 版式（观察池，无成本/股数）——应判 not_applicable，不得 all_pass。 */
export function watchlistHtml() {
  return `<html><body><div class="card"><h2>观察池</h2>
<table><thead><tr><th>标的</th><th>现价</th><th>涨幅</th><th>PE</th><th>简评</th></tr></thead>
<tbody><tr><td><b>戊通讯 000002</b></td><td>¥39.43</td><td>+4.06%</td><td>36.0</td><td>放量大涨</td></tr></tbody></table>
</div><p>数据来源：通达信 · 2026年6月22日 15:33</p></body></html>`;
}

/** partial 版式（有成本、缺股数）——应判 insufficient_columns。 */
export function partialHtml() {
  return `<html><body><div class="card"><h2>持仓两周对比</h2>
<table><thead><tr><th>标的</th><th>现价</th><th>日涨幅</th><th>成本</th><th>市值</th><th>浮动盈亏</th></tr></thead>
<tbody>
<tr><td><b>甲能源 600001</b></td><td>4.19</td><td>+0.7%</td><td>4.03</td><td>¥12,570</td><td>+¥480</td></tr>
<tr><td><b>乙锂业 002001</b></td><td>49.71</td><td>-0.4%</td><td>69.87</td><td>¥29,826</td><td>-¥12,096</td></tr>
</tbody></table></div><p>数据来源：通达信 · 2026年7月17日 15:33</p></body></html>`;
}

/**
 * 坏例集：每项 {id, desc, expectCode, apply}
 * apply 对**结构化数据或 HTML 真实字节**做单点破坏。
 */
export const HTML_BAD = [
  {
    id: 'B01_period_total', desc: '本周合计与明细不符（改合计单元格真实数字）',
    expectCode: 'R1_period_total_mismatch',
    apply: (h) => h.replace('<td>+¥3,000</td>', '<td>+¥2,000</td>'),
  },
  {
    id: 'B02_overlapping_scope', desc: '单轮T与累计T并列同一求和表（插入真实行）',
    expectCode: 'R2_overlapping_scope',
    apply: (h) => h.replace(
      '<tr style="font-weight:700"><td><b>本周合计锁利</b></td>',
      '<tr><td><b>丁芯片 688001（T累计）</b></td><td>多次</td><td>多次</td><td>+¥5,000</td><td>做T之王</td></tr>\n'
      + '<tr style="font-weight:700"><td><b>本周合计锁利</b></td>'),
  },
  {
    id: 'B03_row_market_value', desc: '市值单元格与股数×现价不符',
    expectCode: 'R3_row_market_value',
    apply: (h) => h.replace('<td>¥12,570</td>', '<td>¥12,750</td>'),
  },
  {
    id: 'B04_row_pnl', desc: '浮盈亏单元格与(现价-成本)×股数不符',
    expectCode: 'R3_row_unrealized_pnl',
    apply: (h) => h.replace('-¥12,096 (28.9%)', '-¥10,096 (28.9%)'),
  },
  {
    id: 'B05_row_sign', desc: '亏损标的写成盈利（符号翻转）',
    expectCode: 'R3_row_sign',
    apply: (h) => h.replace('-¥8,356 (40.4%)', '+¥8,356 (40.4%)'),
  },
  {
    id: 'B06_advice_lot', desc: '科创板建议加仓100股（非200整数倍）',
    expectCode: 'R4_advice_lot',
    apply: (h) => h.replace('等支撑加仓200股', '等支撑加仓100股'),
  },
  {
    id: 'B07_holding_lot', desc: '科创板底仓100股（低于最小单位）',
    expectCode: 'R4_holding_lot',
    apply: (h) => h.replace('<td>105.35</td><td>200</td><td>¥20,430</td>', '<td>105.35</td><td>100</td><td>¥20,430</td>'),
  },
  {
    id: 'B08_trade_profit', desc: '单笔已清仓盈利与成交明细不符',
    expectCode: 'R1_trade_profit',
    apply: (h) => h.replace('<td>1000@12</td><td>+¥2,000</td>', '<td>1000@12</td><td>+¥2,500</td>'),
  },
  {
    id: 'B09_fill_qty', desc: '买卖股数不等却按买卖差直接算盈亏',
    expectCode: 'R1_fill_quantity_mismatch',
    apply: (h) => h.replace('<td>1000@10</td><td>1000@12</td>', '<td>1000@10</td><td>800@12</td>'),
  },
  {
    id: 'B10_row_pct', desc: '浮盈亏比例与重算不符',
    expectCode: 'R3_row_pct',
    apply: (h) => h.replace('-¥12,096 (28.9%)', '-¥12,096 (18.9%)'),
  },
];

/** 持仓数组坏例（工具 review_audit_positions 的输入层）。 */
export const POS_BAD = [
  {
    id: 'P01_search_source', desc: 'D1 行情来自搜索引擎',
    expectCode: 'D1_forbidden_source',
    apply: (ps) => { ps[0].quote.source = 'web_search'; return ps; },
  },
  {
    id: 'P02_no_cost', desc: 'D2 缺成本价',
    expectCode: 'D2_cost_price_missing',
    apply: (ps) => { delete ps[1].cost_price; return ps; },
  },
  {
    id: 'P03_realized_holding', desc: 'D5 未清仓却单列已实现盈亏',
    expectCode: 'D5_realized_while_holding',
    apply: (ps) => { ps[2].realized_pnl = 1200; return ps; },
  },
  {
    id: 'P04_lot_violation', desc: 'D4 科创板 300 股非 200 整数倍',
    expectCode: 'D4_lot_size_violation',
    apply: (ps) => { ps[3].shares = 300; return ps; },
  },
  {
    id: 'P05_no_locator', desc: 'D6 缺 locator 无法回查',
    expectCode: 'D6_not_traceable',
    apply: (ps) => { delete ps[0].quote.locator; return ps; },
  },
  {
    id: 'P06_fallback_unnoted', desc: 'D1 腾讯降级未标注',
    expectCode: 'D1_fallback_not_noted',
    apply: (ps) => { ps[0].quote.source = 'tencent_fallback'; return ps; },
  },
  {
    id: 'P07_valuation_unmarked', desc: 'D1 降级给 PE 未标口径未校验',
    expectCode: 'D1_valuation_caliber_unmarked',
    apply: (ps) => {
      ps[0].quote = { ...ps[0].quote, source: 'tencent_fallback', degraded_noted: true, fields: { pe_ttm: 18.4 } };
      return ps;
    },
  },
  {
    id: 'P08_bad_timestamp', desc: 'D6 fetched_at 非法时间',
    expectCode: 'D6_bad_timestamp',
    apply: (ps) => { ps[0].quote.fetched_at = '昨天收盘'; return ps; },
  },
  {
    id: 'P09_no_source', desc: 'D1 完全未标来源',
    expectCode: 'D1_source_missing',
    apply: (ps) => { delete ps[0].quote.source; return ps; },
  },
  {
    id: 'P10_unknown_source', desc: 'D1 来源不在允许通道',
    expectCode: 'D1_unknown_source',
    apply: (ps) => { ps[0].quote.source = 'some_blog'; return ps; },
  },
];