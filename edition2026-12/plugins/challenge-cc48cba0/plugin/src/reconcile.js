/**
 * 跨表对账（本插件真正新增的能力）
 *
 * 实测发现：复盘报告的**逐行算术几乎总是对的**，
 * 错误集中在三处，而且人眼很难发现：
 *
 *  R1 跨表汇总不符：明细行相加 ≠ 表内"合计"行。
 *     真实案例：某周报告三笔已清仓 2381+2400+605=5386，
 *     而"本周合计锁利"写 4386，差 1000，逐行看完全正常。
 *
 *  R2 口径重叠重复计入：同一张求和表里同时出现
 *     「东芯T（本周那笔）+2400」与「东芯T累计 +7190」，
 *     累计本就含当笔，两行并列会被读成可相加。
 *
 *  R3 汇总口径与持仓表不自洽：总市值/总成本/浮亏合计
 *     必须能由持仓逐行重算得到；收益率分母是总成本不是总市值。
 *
 * 每条结论都带 locator（表号+行号+原文），可回报告原处核对。
 * 判据只做**重算与比对**，不修改任何数字，也不放宽阈值来让结果通过。
 */

const MONEY_TOL = 1.0;     // 元；报告普遍取整到元，容 1 元舍入
const PCT_TOL = 0.15;      // 百分点；报告保留一位小数

export function round2(x) { return Math.round(x * 100) / 100; }

function issue(code, severity, detail, locator, extra = {}) {
  return { code, severity, detail, locator: locator || null, ...extra };
}

/** R3-a 持仓逐行重算：市值、浮盈亏、百分比。 */
export function recomputePositionRows(rows) {
  const out = [];
  const issues = [];
  for (const r of rows || []) {
    const sh = Number(r.shares);
    const p = Number(r.last_price);
    const c = Number(r.cost_price);
    const mvCalc = Number.isFinite(sh) && Number.isFinite(p) ? round2(sh * p) : null;
    const pnlCalc = mvCalc != null && Number.isFinite(c) ? round2(mvCalc - sh * c) : null;
    const pctCalc = Number.isFinite(c) && c > 0 && Number.isFinite(p)
      ? round2((p - c) / c * 100) : null;

    if (mvCalc != null && r.market_value_reported != null
        && Math.abs(mvCalc - r.market_value_reported) > MONEY_TOL) {
      issues.push(issue('R3_row_market_value', 'critical',
        `市值应为 ${mvCalc}（${sh}×${p}），报告写 ${r.market_value_reported}`,
        r.locator, { expected: mvCalc, reported: r.market_value_reported }));
    }
    if (pnlCalc != null && r.unrealized_pnl_reported != null
        && Math.abs(pnlCalc - r.unrealized_pnl_reported) > MONEY_TOL) {
      issues.push(issue('R3_row_unrealized_pnl', 'critical',
        `浮盈亏应为 ${pnlCalc}，报告写 ${r.unrealized_pnl_reported}`,
        r.locator, { expected: pnlCalc, reported: r.unrealized_pnl_reported }));
    }
    if (pctCalc != null && r.unrealized_pct_reported != null
        && Math.abs(Math.abs(pctCalc) - Math.abs(r.unrealized_pct_reported)) > PCT_TOL) {
      issues.push(issue('R3_row_pct', 'warning',
        `浮盈亏比例应为 ${pctCalc}%，报告写 ${r.unrealized_pct_reported}%`,
        r.locator, { expected: pctCalc, reported: r.unrealized_pct_reported }));
    }
    // 符号一致性：盈利却标跌、亏损却标涨
    if (pnlCalc != null && r.unrealized_pnl_reported != null
        && Math.sign(pnlCalc) !== Math.sign(r.unrealized_pnl_reported)
        && Math.abs(pnlCalc) > MONEY_TOL) {
      issues.push(issue('R3_row_sign', 'critical',
        `盈亏符号相反：重算 ${pnlCalc}，报告 ${r.unrealized_pnl_reported}`, r.locator));
    }
    out.push({
      code: r.code, name: r.name, shares: sh,
      cost_price: Number.isFinite(c) ? c : null,
      last_price: Number.isFinite(p) ? p : null,
      market_value_calc: mvCalc, unrealized_pnl_calc: pnlCalc, unrealized_pct_calc: pctCalc,
      locator: r.locator,
    });
  }
  return { rows: out, issues };
}

/** R3-b 账户级合计：必须能由持仓逐行加总得到。 */
export function reconcileAccount(rows, reported = {}) {
  const issues = [];
  const usable = (rows || []).filter((r) => r.market_value_calc != null);
  const totalMv = round2(usable.reduce((s, r) => s + r.market_value_calc, 0));
  const totalCost = round2(usable.reduce((s, r) =>
    s + (r.cost_price != null ? r.shares * r.cost_price : 0), 0));
  const totalPnl = round2(totalMv - totalCost);
  const pct = totalCost > 0 ? round2(totalPnl / totalCost * 100) : null;

  const cmp = (key, calc, rep, sev, label) => {
    if (rep == null || calc == null) return;
    if (Math.abs(calc - rep) > MONEY_TOL) {
      issues.push(issue('R3_account_total', sev,
        `${label}重算为 ${calc}，报告写 ${rep}（差 ${round2(calc - rep)}）`,
        null, { expected: calc, reported: rep, field: key }));
    }
  };
  cmp('total_market_value', totalMv, reported.total_market_value, 'critical', '总市值');
  cmp('total_cost', totalCost, reported.total_cost, 'critical', '总成本');
  cmp('total_unrealized_pnl', totalPnl, reported.total_unrealized_pnl, 'critical', '浮亏合计');
  if (pct != null && reported.total_return_pct != null
      && Math.abs(pct - reported.total_return_pct) > PCT_TOL) {
    issues.push(issue('R3_account_return_pct', 'critical',
      `收益率应为 ${pct}%（分母＝总成本 ${totalCost}），报告写 ${reported.total_return_pct}%`,
      null, { expected: pct, reported: reported.total_return_pct }));
  }
  return {
    total_market_value_calc: totalMv,
    total_cost_calc: totalCost,
    total_unrealized_pnl_calc: totalPnl,
    total_return_pct_calc: pct,
    rows_counted: usable.length,
    issues,
  };
}

/**
 * R1 + R2 已清仓收益表对账。
 * 关键：把「累计」行剔出可加总集合，并显式报出口径重叠，
 * 而不是把它一起加进去凑数。
 */
export function reconcileClosed(details, totals) {
  const issues = [];
  const recomputed = [];
  for (const d of details || []) {
    const b = (d.buys || []).reduce((s, f) => s + f.shares * f.price, 0);
    const s = (d.sells || []).reduce((s2, f) => s2 + f.shares * f.price, 0);
    const qb = (d.buys || []).reduce((a, f) => a + f.shares, 0);
    const qs = (d.sells || []).reduce((a, f) => a + f.shares, 0);
    const canCalc = d.buys?.length && d.sells?.length;
    const profitCalc = canCalc ? round2(s - b) : null;
    if (canCalc && d.profit_reported != null
        && Math.abs(profitCalc - d.profit_reported) > MONEY_TOL) {
      issues.push(issue('R1_trade_profit', 'warning',
        `「${d.label}」按成交明细应为 ${profitCalc}，报告写 ${d.profit_reported}`,
        d.locator, { expected: profitCalc, reported: d.profit_reported }));
    }
    if (canCalc && qb !== qs) {
      issues.push(issue('R1_fill_quantity_mismatch', 'warning',
        `「${d.label}」买入 ${qb} 股 / 卖出 ${qs} 股不等，`
        + '差额部分的盈亏依赖未列出的底仓成本，不能按本表买卖差直接算',
        d.locator, { bought: qb, sold: qs }));
    }
    recomputed.push({
      label: d.label, code: d.code,
      profit_calc: profitCalc, profit_reported: d.profit_reported,
      is_cumulative: Boolean(d.is_cumulative),
      basis: canCalc ? 'fill_detail' : 'insufficient_detail',
      locator: d.locator,
    });
  }

  // R2 口径重叠：同一代码既有单轮行又有累计行
  const byCode = new Map();
  for (const d of details || []) {
    if (!d.code) continue;
    if (!byCode.has(d.code)) byCode.set(d.code, []);
    byCode.get(d.code).push(d);
  }
  const overlapping = [];
  for (const [code, list] of byCode) {
    const cum = list.filter((x) => x.is_cumulative);
    const single = list.filter((x) => !x.is_cumulative);
    if (cum.length && single.length) {
      overlapping.push({ code, cumulative: cum.map((x) => x.label), single: single.map((x) => x.label) });
      issues.push(issue('R2_overlapping_scope', 'critical',
        `${code} 同时列出「${single.map((x) => x.label).join('、')}」与`
        + `「${cum.map((x) => x.label).join('、')}」：累计口径已包含单轮，`
        + '并列于同一张求和表会被重复计入，必须分表或显式标注不可相加',
        cum[0].locator, { code_under_test: code }));
    }
  }

  // R1 合计重算：只用非累计明细
  const addable = recomputed.filter((r) => !r.is_cumulative && r.profit_reported != null);
  const sumReported = round2(addable.reduce((s, r) => s + r.profit_reported, 0));
  const weekTotal = (totals || []).find((t) => /本周|本期|当周/.test(t.label));
  if (weekTotal && weekTotal.profit_reported != null
      && Math.abs(sumReported - weekTotal.profit_reported) > MONEY_TOL) {
    issues.push(issue('R1_period_total_mismatch', 'critical',
      `「${weekTotal.label}」写 ${weekTotal.profit_reported}，`
      + `但可加总明细（已剔除累计口径行）相加为 ${sumReported}，`
      + `差 ${round2(sumReported - weekTotal.profit_reported)}`,
      weekTotal.locator, {
        expected: sumReported, reported: weekTotal.profit_reported,
        addends: addable.map((r) => ({ label: r.label, value: r.profit_reported })),
      }));
  }
  return {
    recomputed, overlapping,
    addable_sum_reported: sumReported,
    period_total_reported: weekTotal ? weekTotal.profit_reported : null,
    excluded_cumulative_rows: recomputed.filter((r) => r.is_cumulative).map((r) => r.label),
    issues,
  };
}

/**
 * R4 建议与最小交易单位自洽。
 * 真实案例：科创板 688110 底仓 100 股（低于 200 股最小单位），
 * 建议却写「等100加仓200股」——数量与板块规则冲突。
 */
export function checkAdviceLots(rows, lotSize, boardOf, opts = {}) {
  const issues = [];
  const allowOddLot = Boolean(opts.allowOddLot);
  for (const r of rows || []) {
    const lot = lotSize(r.code);
    if (!allowOddLot && Number.isFinite(r.shares) && r.shares % lot !== 0) {
      issues.push(issue('R4_holding_lot', 'warning',
        `${r.name} ${r.code} 属${boardOf(r.code)}，最小单位 ${lot} 股，`
        + `当前持仓 ${r.shares} 股不是整数倍`,
        r.locator, { code_under_test: r.code, lot_size: lot }));
    }
    const advice = String(r.advice || '');
    for (const m of advice.matchAll(/(加仓|减仓|买入|卖出|补仓)\s*(\d+)\s*股?/g)) {
      const n = Number(m[2]);
      if (n % lot !== 0) {
        issues.push(issue('R4_advice_lot', 'critical',
          `${r.name} ${r.code} 建议「${m[0]}」不是${boardOf(r.code)}最小单位 ${lot} 股的整数倍，无法执行`,
          r.locator, { code_under_test: r.code, lot_size: lot, suggested: n }));
      }
    }
  }
  return { issues };
}

/**
 * partial 版式（有成本列、缺股数列）能做的核验：
 * 只查成本价是否在场、是否为正数，**不假装重算了市值**。
 */
export function checkPartialCostPresence(parsed) {
  const issues = [];
  const checked = [];
  const tables = parsed.tables || [];
  const idx = parsed.applicability?.table;
  const meta = tables.find((t) => t.index === idx);
  if (!meta) return { checked, issues };
  for (const r of parsed.partial_rows || []) {
    if (r.cost_price == null || !(r.cost_price > 0)) {
      issues.push(issue('D2_cost_price_missing', 'critical',
        `${r.name || r.code} 缺成本价或成本价非正，无法判断浮盈亏`, r.locator));
    }
    checked.push({ code: r.code, name: r.name, cost_price: r.cost_price, locator: r.locator });
  }
  return { checked, issues };
}

/** 顶层对账：把四组判据串起来，返回可直接落盘的结果。 */
export function reconcile(parsed, reportedAccount = {}, opts = {}) {
  const { lotSize, boardOf } = opts;
  const app = parsed.applicability || { kind: 'full' };

  // 无适用持仓表时**不得报 all_pass**，如实给出 not_applicable / insufficient。
  if (app.kind === 'watchlist' || app.kind === 'none') {
    const closedOnly = reconcileClosed(parsed.closed_details, parsed.closed_totals);
    const crit = closedOnly.issues.filter((i) => i.severity === 'critical');
    return {
      status: crit.length ? 'blocked' : 'not_applicable',
      pass: false,
      applicability: app,
      critical: crit.length,
      warning: closedOnly.issues.filter((i) => i.severity === 'warning').length,
      position_rows: [], account: null,
      closed: {
        recomputed: closedOnly.recomputed, overlapping: closedOnly.overlapping,
        addable_sum_reported: closedOnly.addable_sum_reported,
        period_total_reported: closedOnly.period_total_reported,
        excluded_cumulative_rows: closedOnly.excluded_cumulative_rows,
      },
      issues: [...closedOnly.issues, issue('INPUT_not_applicable', 'warning',
        `本报告无可核验持仓表：${app.reason}。已清仓表仍照常对账。`, null)],
      note: '未做持仓核验，请勿把本结果读作「持仓已核对通过」。',
    };
  }
  if (app.kind === 'partial') {
    const pres = checkPartialCostPresence(parsed);
    const closedOnly = reconcileClosed(parsed.closed_details, parsed.closed_totals);
    const all = [...pres.issues, ...closedOnly.issues];
    const crit = all.filter((i) => i.severity === 'critical');
    const warn = all.filter((i) => i.severity === 'warning');
    return {
      status: crit.length ? 'blocked' : 'insufficient_columns',
      pass: false,
      applicability: app,
      critical: crit.length, warning: warn.length,
      position_rows: [], cost_presence_checked: pres.checked, account: null,
      closed: {
        recomputed: closedOnly.recomputed, overlapping: closedOnly.overlapping,
        addable_sum_reported: closedOnly.addable_sum_reported,
        period_total_reported: closedOnly.period_total_reported,
        excluded_cumulative_rows: closedOnly.excluded_cumulative_rows,
      },
      issues: [...all, issue('INPUT_missing_columns', 'warning',
        `${app.reason}。已核验成本价在场性与已清仓表，市值/浮盈亏未重算。`, null)],
      note: '缺列导致无法重算，请补股数列后重跑；不要把本结果读作全量通过。',
    };
  }

  const rowRes = recomputePositionRows(parsed.positions);
  const acct = reconcileAccount(rowRes.rows, reportedAccount);
  const closed = reconcileClosed(parsed.closed_details, parsed.closed_totals);
  const lots = lotSize && boardOf
    ? checkAdviceLots(parsed.positions, lotSize, boardOf, opts)
    : { issues: [] };

  const issues = [...rowRes.issues, ...acct.issues, ...closed.issues, ...lots.issues];
  const critical = issues.filter((i) => i.severity === 'critical');
  const warning = issues.filter((i) => i.severity === 'warning');
  return {
    status: critical.length ? 'blocked' : (warning.length ? 'warning' : 'all_pass'),
    pass: critical.length === 0,
    applicability: app,
    critical: critical.length,
    warning: warning.length,
    position_rows: rowRes.rows,
    account: acct,
    closed: {
      recomputed: closed.recomputed,
      overlapping: closed.overlapping,
      addable_sum_reported: closed.addable_sum_reported,
      period_total_reported: closed.period_total_reported,
      excluded_cumulative_rows: closed.excluded_cumulative_rows,
    },
    issues,
  };
}