/**
 * 复盘报告解析器（零依赖，纯正则 + 手写表格扫描）
 *
 * 为什么需要它：复盘产物是 HTML 报告，人眼只能逐行看。
 * 逐行算术通常是对的（实测 7 只持仓的市值/浮盈亏全部自洽），
 * **错的是跨表汇总与口径**——只有把散落在多张表里的数字
 * 抽成结构化行，才能机器重算合计。
 *
 * 解析结果一律带 locator（第几张表、第几行、原文片段），
 * 保证每个抽出的数字都能回到报告原处核对（判据 D6）。
 */

/** 去掉 script/style，避免把脚本里的数字当数据。 */
export function stripNoise(html) {
  return String(html || '')
    .replace(/<script[\s\S]*?<\/script>/gi, '')
    .replace(/<style[\s\S]*?<\/style>/gi, '')
    .replace(/<!--[\s\S]*?-->/g, '');
}

/** HTML 实体还原（只处理报告中实际出现的几种）。 */
export function decodeEntities(s) {
  return String(s || '')
    .replace(/&nbsp;/g, ' ')
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'");
}

/** 单元格 → 纯文本。 */
export function cellText(fragment) {
  return decodeEntities(String(fragment || '').replace(/<[^>]*>/g, ' '))
    .replace(/\s+/g, ' ')
    .trim();
}

/**
 * 抽出所有表格。返回 [{index, heading, headers, rows:[{index, cells, raw}]}]
 * heading 取该表之前最近的 h1/h2/h3 文本，用于定位是哪张表。
 */
export function extractTables(html) {
  const clean = stripNoise(html);
  const tables = [];
  const tableRe = /<table\b[^>]*>([\s\S]*?)<\/table>/gi;
  let m;
  let idx = 0;
  while ((m = tableRe.exec(clean)) !== null) {
    const before = clean.slice(0, m.index);
    const heads = [...before.matchAll(/<h[1-3]\b[^>]*>([\s\S]*?)<\/h[1-3]>/gi)];
    const heading = heads.length ? cellText(heads[heads.length - 1][1]) : '';
    const body = m[1];

    const headers = [];
    const thead = body.match(/<thead\b[^>]*>([\s\S]*?)<\/thead>/i);
    if (thead) {
      for (const th of thead[1].matchAll(/<th\b[^>]*>([\s\S]*?)<\/th>/gi)) {
        headers.push(cellText(th[1]));
      }
    }

    const rows = [];
    // 只扫 tbody（无 tbody 时扫全表），跳过表头行
    const scope = (body.match(/<tbody\b[^>]*>([\s\S]*?)<\/tbody>/i) || [null, body])[1];
    let rIdx = 0;
    for (const tr of scope.matchAll(/<tr\b[^>]*>([\s\S]*?)<\/tr>/gi)) {
      const cells = [];
      for (const td of tr[1].matchAll(/<t[dh]\b[^>]*>([\s\S]*?)<\/t[dh]>/gi)) {
        cells.push(cellText(td[1]));
      }
      if (!cells.length) continue;
      if (!headers.length && !rows.length) {
        // 无 thead 且首行全是 th，视为表头
        if (/<th\b/i.test(tr[1]) && !/<td\b/i.test(tr[1])) {
          headers.push(...cells);
          continue;
        }
      }
      rows.push({ index: rIdx++, cells, raw: tr[0] });
    }
    tables.push({ index: idx++, heading, headers, rows });
  }
  return tables;
}

/**
 * 从文本里取第一个数字。支持 ¥、千分位、正负号、全角。
 * 返回 null 表示这个单元格没有数字（不是 0）。
 */
export function firstNumber(text) {
  const s = String(text || '').replace(/[¥￥,，\s]/g, '');
  const m = s.match(/([+-]?\d+(?:\.\d+)?)/);
  return m ? Number(m[1]) : null;
}

/** 取形如 `200@101.5` 的成交笔（可能多笔用 + 连接）。 */
export function parseFills(text) {
  const s = String(text || '');
  const out = [];
  for (const m of s.matchAll(/(\d+(?:\.\d+)?)\s*@\s*(\d+(?:\.\d+)?)/g)) {
    out.push({ shares: Number(m[1]), price: Number(m[2]) });
  }
  return out;
}

/** 取 `名称 代码` 中的 6 位代码。 */
export function codeIn(text) {
  const m = String(text || '').match(/\b(\d{6})\b/);
  return m ? m[1] : null;
}

const POSITION_HEADERS = ['标的', '现价', '成本', '股数', '市值'];
const CLOSED_HEADERS = ['交易', '买入', '卖出', '盈利'];

function hasAll(headers, need) {
  return need.every((h) => headers.some((x) => x.includes(h)));
}

/**
 * 识别持仓表并抽成结构化行。
 * 列位置按表头名定位，**不按固定列序**——换一份报告列序变了仍能解析。
 */
export function parsePositions(tables) {
  for (const t of tables) {
    if (!hasAll(t.headers, POSITION_HEADERS)) continue;
    const col = (name) => t.headers.findIndex((h) => h.includes(name));
    const ci = {
      label: col('标的'), price: col('现价'), cost: col('成本'),
      shares: col('股数'), mv: col('市值'), pnl: col('浮动盈亏') >= 0 ? col('浮动盈亏') : col('浮盈亏'),
      advice: col('操作建议'),
    };
    const rows = [];
    for (const r of t.rows) {
      const label = r.cells[ci.label] || '';
      const code = codeIn(label);
      if (!code) continue;                        // 合计行没有代码，跳过
      const pnlCell = ci.pnl >= 0 ? r.cells[ci.pnl] : '';
      const pctM = String(pnlCell).match(/\(([-+]?\d+(?:\.\d+)?)%\)/);
      rows.push({
        code,
        name: label.replace(/\b\d{6}\b/, '').replace(/[🆕🔥🏆]/g, '').trim(),
        last_price: firstNumber(r.cells[ci.price]),
        cost_price: firstNumber(r.cells[ci.cost]),
        shares: firstNumber(r.cells[ci.shares]),
        market_value_reported: firstNumber(r.cells[ci.mv]),
        unrealized_pnl_reported: firstNumber(pnlCell),
        unrealized_pct_reported: pctM ? Number(pctM[1]) : null,
        advice: ci.advice >= 0 ? r.cells[ci.advice] : '',
        locator: { table: t.index, heading: t.heading, row: r.index, cell_text: label },
      });
    }
    if (rows.length) return { table: t, rows };
  }
  return { table: null, rows: [] };
}

/**
 * 识别「已清仓收益」表。这类表的坑在于：
 * 明细行、"本周合计"、"累计总盈利" 混在同一张表里，
 * 且可能出现「某笔T」与「T累计」两行口径重叠。
 */
export function parseClosedTrades(tables) {
  for (const t of tables) {
    if (!hasAll(t.headers, CLOSED_HEADERS)) continue;
    const col = (n) => t.headers.findIndex((h) => h.includes(n));
    const ci = { label: col('交易'), buy: col('买入'), sell: col('卖出'), profit: col('盈利') };
    const details = [];
    const totals = [];
    for (const r of t.rows) {
      const label = r.cells[ci.label] || '';
      const profit = firstNumber(r.cells[ci.profit]);
      const buys = parseFills(r.cells[ci.buy]);
      const sells = parseFills(r.cells[ci.sell]);
      // 汇总行 vs 明细行的判据：**带股票代码的就是明细行**。
      // 「东芯股份 688110（T累计）」虽含"累计"二字，但它讲的是某只票的
      // 累计口径明细，不是全表合计——若按关键词归为合计行，
      // 就会漏掉「单轮 + 累计并列」这个真实存在的重复计入问题。
      const code = codeIn(label);
      const isTotal = !code && /合计|总计|累计|总盈利/.test(label);
      const rec = {
        label,
        code,
        buys, sells,
        profit_reported: profit,
        is_cumulative: /累计/.test(label),
        locator: { table: t.index, heading: t.heading, row: r.index, cell_text: label },
      };
      if (isTotal) totals.push(rec); else details.push(rec);
    }
    if (details.length || totals.length) return { table: t, details, totals };
  }
  return { table: null, details: [], totals: [] };
}

/**
 * partial 版式抽行：有成本列但无股数列时，仍把代码/名称/成本抽出来，
 * 供「成本价在场性」核验用。**不臆造股数**。
 */
export function parsePartialRows(tables, tableIndex) {
  const t = tables.find((x) => x.index === tableIndex);
  if (!t) return [];
  const col = (n) => t.headers.findIndex((h) => h.includes(n));
  const ci = { label: col('标的') >= 0 ? col('标的') : col('名称'), cost: col('成本') };
  if (ci.label < 0 || ci.cost < 0) return [];
  const out = [];
  for (const r of t.rows) {
    const label = r.cells[ci.label] || '';
    const code = codeIn(label);
    if (!code) continue;
    out.push({
      code,
      name: label.replace(/\b\d{6}\b/, '').replace(/[🆕🔥🏆]/g, '').trim(),
      cost_price: firstNumber(r.cells[ci.cost]),
      locator: { table: t.index, heading: t.heading, row: r.index, cell_text: label },
    });
  }
  return out;
}

/** 抓页脚数据来源声明（判据 D1 的输入）。 */
export function parseSourceFooter(html) {
  const text = cellText(stripNoise(html));
  const m = text.match(/数据来源[：:]\s*([^·]{1,40})(?:·\s*([^·]{1,60}))?/);
  if (!m) return { declared: null, fetched_at_text: null };
  return {
    declared: m[1].trim(),
    fetched_at_text: m[2] ? m[2].trim() : null,
  };
}

/**
 * 适用性判定：**没有可核验的持仓表 ≠ 核验通过**。
 *
 * 实测 9 份历史报告有三种版式：
 *   full        —— 有 现价/成本/股数/市值，可逐行重算（7/23v2、7/31）
 *   partial     —— 有成本与市值但缺股数（7/17、7/23），只能查在场性不能重算
 *   watchlist   —— 只有 现价/PE/简评 的观察池（6/22–7/03），本就不是持仓表
 *
 * 若不区分，早期 7 份会一律报 all_pass —— 那是**假通过**，
 * 比报错更危险：使用者会以为已经核过了。
 */
export function classifyApplicability(tables, positions) {
  if (positions && positions.length) {
    return { kind: 'full', reason: '找到含现价/成本/股数/市值的持仓表，可逐行重算' };
  }
  for (const t of tables) {
    const h = t.headers.join('|');
    if (/标的|名称|股票/.test(h) && /成本/.test(h) && !/股数/.test(h)) {
      return {
        kind: 'partial',
        reason: `表 ${t.index}「${t.heading}」有成本列但缺股数列，`
          + '无法重算市值与浮盈亏；只能核验成本价是否在场',
        table: t.index,
        missing_columns: ['股数'],
      };
    }
  }
  for (const t of tables) {
    const h = t.headers.join('|');
    if (/标的|名称|股票/.test(h) && /现价/.test(h)) {
      return {
        kind: 'watchlist',
        reason: `表 ${t.index}「${t.heading}」为观察池（无成本/股数），不属于持仓核验范围`,
        table: t.index,
      };
    }
  }
  return { kind: 'none', reason: '未找到任何标的表，无法核验' };
}

/** 一次性解析整份报告。 */
export function parseReport(html) {
  const tables = extractTables(html);
  const pos = parsePositions(tables);
  const closed = parseClosedTrades(tables);
  const applicability = classifyApplicability(tables, pos.rows);
  const partialRows = applicability.kind === 'partial'
    ? parsePartialRows(tables, applicability.table) : [];
  return {
    partial_rows: partialRows,
    table_count: tables.length,
    tables: tables.map((t) => ({ index: t.index, heading: t.heading, headers: t.headers, row_count: t.rows.length })),
    positions: pos.rows,
    positions_table: pos.table ? pos.table.index : null,
    closed_details: closed.details,
    closed_totals: closed.totals,
    closed_table: closed.table ? closed.table.index : null,
    source_footer: parseSourceFooter(html),
    applicability,
  };
}