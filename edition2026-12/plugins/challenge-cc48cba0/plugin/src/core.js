/**
 * 复盘取数溯源与对账 · 核心判据（纯函数，无框架依赖，可独立测试）
 *
 * 这个模块把「每日 A 股复盘」里几条硬性交易纪律做成**可执行判据**，
 * 而不是写在文档里靠人记：
 *
 *  D1 行情来源纪律：复盘行情**不得来自搜索引擎**。
 *     优先级：通达信 > 腾讯降级（必须标注口径未校验）。
 *  D2 成本价必须在场：持仓表缺成本价 → 无法判断浮盈亏，直接拒。
 *  D3 仓位看市值不看股数：股数多 ≠ 仓位重。
 *  D4 最小交易单位：科创板 688 / 创业板 300 起 200 股，其余 100 股。
 *  D5 不清仓不结算：未清仓时不得单列「已实现盈亏」。
 *  D6 数字必须可回查：每个行情数字要带 source + locator + fetched_at，
 *     否则写作时无法回到原处核对。
 *
 * 所有判据都返回结构化 issue，不抛异常，便于上层汇总与人工裁定。
 */

export const SOURCE_TIERS = ['tdx', 'tencent_fallback'];
export const FORBIDDEN_SOURCES = [
  'web_search', 'search_engine', 'google', 'bing', 'baidu',
  'news', 'memory', 'llm_prior', 'estimate',
];

/** 板块 → 最小交易单位（股）。 */
export function lotSize(code) {
  const c = String(code || '').trim();
  if (/^(688|689)/.test(c)) return 200;      // 科创板
  if (/^(300|301)/.test(c)) return 200;      // 创业板
  if (/^(8|4)/.test(c)) return 100;          // 北交所按 100 起
  return 100;
}

export function boardOf(code) {
  const c = String(code || '').trim();
  if (/^(688|689)/.test(c)) return '科创板';
  if (/^(300|301)/.test(c)) return '创业板';
  if (/^(60)/.test(c)) return '沪市主板';
  if (/^(000|001|002|003)/.test(c)) return '深市主板';
  if (/^(8|4)/.test(c)) return '北交所';
  return '未知';
}

/**
 * D1 行情来源判定。
 * 返回 {ok, tier, issues}。tier 为 null 表示来源不可用。
 */
export function checkSource(quote) {
  const issues = [];
  const src = String(quote?.source || '').toLowerCase().trim();
  if (!src) {
    issues.push({
      code: 'D1_source_missing', severity: 'critical',
      detail: '行情未标注来源，无法判断是否为搜索所得',
    });
    return { ok: false, tier: null, issues };
  }
  if (FORBIDDEN_SOURCES.some((f) => src.includes(f))) {
    issues.push({
      code: 'D1_forbidden_source', severity: 'critical',
      detail: `来源 ${src} 属禁止通道：复盘行情不得来自搜索/记忆/估算`,
    });
    return { ok: false, tier: null, issues };
  }
  const tier = SOURCE_TIERS.find((t) => src.includes(t)) || null;
  if (!tier) {
    issues.push({
      code: 'D1_unknown_source', severity: 'warning',
      detail: `来源 ${src} 不在允许通道内（tdx / tencent_fallback）`,
    });
    return { ok: false, tier: null, issues };
  }
  if (tier === 'tencent_fallback') {
    // 降级必须标注，且估值口径未校验
    if (!quote.degraded_noted) {
      issues.push({
        code: 'D1_fallback_not_noted', severity: 'critical',
        detail: '使用腾讯降级但未标注「数据源：腾讯接口，通达信降级」',
      });
    }
    const hasValuation = ['pe', 'pb', 'pe_ttm', 'pb'].some(
      (k) => quote?.fields && Object.prototype.hasOwnProperty.call(quote.fields, k),
    );
    if (hasValuation && !quote.valuation_unverified) {
      issues.push({
        code: 'D1_valuation_caliber_unmarked', severity: 'critical',
        detail: '降级期间给出 PE/PB 却未标 [口径未校验]（腾讯为 TTM 口径）',
      });
    }
  }
  return { ok: !issues.some((i) => i.severity === 'critical'), tier, issues };
}

/** D6 可回查性：数字必须能回到原处。 */
export function checkTraceable(quote) {
  const issues = [];
  for (const k of ['source', 'locator', 'fetched_at']) {
    if (!quote?.[k]) {
      issues.push({
        code: 'D6_not_traceable', severity: 'critical',
        detail: `缺少 ${k}，写作时无法回到原处核对`,
      });
    }
  }
  if (quote?.fetched_at) {
    const t = Date.parse(quote.fetched_at);
    if (Number.isNaN(t)) {
      issues.push({
        code: 'D6_bad_timestamp', severity: 'critical',
        detail: `fetched_at 不是合法时间：${quote.fetched_at}`,
      });
    }
  }
  return { ok: issues.length === 0, issues };
}

/**
 * D2/D3/D4/D5 持仓表核验。
 * positions: [{code, name, shares, cost_price, last_price, quote}]
 */
export function checkPositions(positions, opts = {}) {
  const issues = [];
  const rows = [];
  const allowOddLot = Boolean(opts.allowOddLot);
  let totalMv = 0;

  for (const p of positions || []) {
    const rowIssues = [];
    const code = p.code;
    const shares = Number(p.shares);
    const cost = Number(p.cost_price);
    const last = Number(p.last_price);

    // D2 成本价必须在场
    if (!Number.isFinite(cost) || cost <= 0) {
      rowIssues.push({
        code: 'D2_cost_price_missing', severity: 'critical',
        detail: '持仓缺成本价，无法判断浮盈亏（复盘硬规则）',
      });
    }
    if (!Number.isFinite(shares) || shares <= 0) {
      rowIssues.push({
        code: 'D2_shares_invalid', severity: 'critical',
        detail: `股数非法：${p.shares}`,
      });
    }
    if (!Number.isFinite(last) || last <= 0) {
      rowIssues.push({
        code: 'D2_price_invalid', severity: 'critical',
        detail: `现价非法：${p.last_price}`,
      });
    }

    const mv = Number.isFinite(shares) && Number.isFinite(last) ? shares * last : null;
    if (mv != null) totalMv += mv;

    // D4 最小交易单位
    const lot = lotSize(code);
    if (Number.isFinite(shares) && shares % lot !== 0 && !allowOddLot) {
      rowIssues.push({
        code: 'D4_lot_size_violation', severity: 'warning',
        detail: `${boardOf(code)}最小单位 ${lot} 股，当前 ${shares} 股不是整数倍`
          + '（若为送转产生的零股请在配置中开启 allowOddLot）',
      });
    }

    // D5 不清仓不结算
    if (p.realized_pnl != null && Number(p.realized_pnl) !== 0) {
      rowIssues.push({
        code: 'D5_realized_while_holding', severity: 'critical',
        detail: '未清仓却单列已实现盈亏；成本应一直摊在持仓上，清仓时才结算',
      });
    }

    const pnl = mv != null && Number.isFinite(cost) ? mv - shares * cost : null;
    const pnlPct = pnl != null && cost > 0 && shares > 0
      ? (last - cost) / cost : null;

    // 每条持仓的行情也要过来源与可回查判据
    const srcRes = checkSource(p.quote || {});
    const trRes = checkTraceable(p.quote || {});
    rowIssues.push(...srcRes.issues, ...trRes.issues);

    rows.push({
      code, name: p.name || '', board: boardOf(code),
      shares, cost_price: Number.isFinite(cost) ? cost : null,
      last_price: Number.isFinite(last) ? last : null,
      market_value: mv == null ? null : round2(mv),
      unrealized_pnl: pnl == null ? null : round2(pnl),
      unrealized_pct: pnlPct == null ? null : round4(pnlPct),
      lot_size: lot,
      source_tier: srcRes.tier,
      issues: rowIssues,
    });
    issues.push(...rowIssues.map((i) => ({ ...i, code_under_test: code, rule: i.code })));
  }

  // D3 仓位按市值排序，不按股数
  const byMv = [...rows].sort((a, b) => (b.market_value || 0) - (a.market_value || 0));
  const byShares = [...rows].sort((a, b) => (b.shares || 0) - (a.shares || 0));
  const rankDiffers = byMv.map((r) => r.code).join(',')
    !== byShares.map((r) => r.code).join(',');

  for (const r of rows) {
    r.weight = totalMv > 0 && r.market_value != null
      ? round4(r.market_value / totalMv) : null;
  }

  return {
    rows, total_market_value: round2(totalMv),
    ranking_by_market_value: byMv.map((r) => r.code),
    ranking_by_shares: byShares.map((r) => r.code),
    ranking_differs: rankDiffers,
    issues,
  };
}

/**
 * 做 T 触发线：按用户纪律「条件单回落 1.7% 锁利」。
 * 只给触发价，不下单；价位一律基于**用户报告的实盘现价**。
 */
export function triggerLines(lastPrice, opts = {}) {
  const pullback = Number(opts.pullbackPct ?? 0.017);
  const p = Number(lastPrice);
  if (!Number.isFinite(p) || p <= 0) return null;
  return {
    basis: 'user_reported_live_price',
    last_price: p,
    pullback_pct: pullback,
    lock_profit_trigger: round3(p * (1 - pullback)),
    note: '触发价基于用户报告的实盘现价；公开网站行情有滞后，不作挂单基准',
  };
}

export function round2(x) { return Math.round(x * 100) / 100; }
export function round3(x) { return Math.round(x * 1000) / 1000; }
export function round4(x) { return Math.round(x * 10000) / 10000; }

/** 汇总裁定。 */
export function verdict(...parts) {
  const issues = parts.flatMap((p) => p?.issues || []);
  const critical = issues.filter((i) => i.severity === 'critical');
  const warning = issues.filter((i) => i.severity === 'warning');
  return {
    pass: critical.length === 0,
    status: critical.length ? 'blocked' : (warning.length ? 'warning' : 'all_pass'),
    critical: critical.length,
    warning: warning.length,
    issues,
  };
}