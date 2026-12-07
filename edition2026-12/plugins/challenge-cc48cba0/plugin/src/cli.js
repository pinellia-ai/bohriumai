#!/usr/bin/env node
/**
 * 命令行入口：不依赖 DSH 运行时也能跑完整核验，便于评委复测与批量回归。
 *
 *   node lib/cli.js report <报告.html> [--account account.json] [--out DIR]
 *   node lib/cli.js positions <positions.json> [--out DIR]
 *   node lib/cli.js plan <code> <live_price> [--shares N] [--budget M]
 *
 * 退出码分层（与 DSH 工具裁定一致）：
 *   0 all_pass            —— 全部判据通过
 *   1 warning             —— 有非致命问题
 *   2 blocked             —— 有 critical，结果不可用
 *   3 not_applicable / insufficient_columns —— 输入不适用或缺列，**不是通过**
 *   4 输入错误（文件缺失/JSON 坏）
 */
import fs from 'node:fs';
import path from 'node:path';
import { parseReport } from './parse_report.js';
import { reconcile } from './reconcile.js';
import {
  lotSize, boardOf, checkPositions, triggerLines, verdict,
} from './core.js';

const RC = {
  all_pass: 0, warning: 1, blocked: 2,
  not_applicable: 3, insufficient_columns: 3,
};

function arg(flag, def = null) {
  const i = process.argv.indexOf(flag);
  return i >= 0 && process.argv[i + 1] ? process.argv[i + 1] : def;
}

function readJson(p) {
  return JSON.parse(fs.readFileSync(p, 'utf8'));
}

function emit(outDir, name, obj) {
  if (!outDir) return;
  fs.mkdirSync(outDir, { recursive: true });
  fs.writeFileSync(path.join(outDir, name), JSON.stringify(obj, null, 2) + '\n', 'utf8');
}

function summaryMd(res, meta) {
  const L = [];
  L.push('# 复盘核验结果', '');
  L.push(`- 输入：${meta.input}`);
  L.push(`- 版式判定：${res.applicability ? res.applicability.kind : 'n/a'}`);
  L.push(`- 裁定：**${res.status}**（critical ${res.critical} / warning ${res.warning}）`);
  if (res.note) L.push(`- 说明：${res.note}`);
  L.push('');
  if (res.account) {
    L.push('## 账户级重算', '');
    L.push('| 项目 | 重算值 |', '|---|---:|');
    L.push(`| 总市值 | ${res.account.total_market_value_calc} |`);
    L.push(`| 总成本 | ${res.account.total_cost_calc} |`);
    L.push(`| 浮动盈亏 | ${res.account.total_unrealized_pnl_calc} |`);
    L.push(`| 收益率(分母=总成本) | ${res.account.total_return_pct_calc}% |`);
    L.push('');
  }
  if (res.position_rows && res.position_rows.length) {
    L.push('## 持仓逐行重算', '');
    L.push('| 代码 | 名称 | 股数 | 成本 | 现价 | 市值(重算) | 浮盈亏(重算) | 比例 |');
    L.push('|---|---|---:|---:|---:|---:|---:|---:|');
    for (const r of res.position_rows) {
      L.push(`| ${r.code} | ${r.name} | ${r.shares} | ${r.cost_price ?? '缺'} | `
        + `${r.last_price ?? '缺'} | ${r.market_value_calc ?? '-'} | `
        + `${r.unrealized_pnl_calc ?? '-'} | ${r.unrealized_pct_calc ?? '-'}% |`);
    }
    L.push('');
  }
  if (res.closed && res.closed.recomputed.length) {
    L.push('## 已清仓明细重算', '');
    L.push('| 项目 | 按成交明细 | 报告值 | 口径 |');
    L.push('|---|---:|---:|---|');
    for (const r of res.closed.recomputed) {
      L.push(`| ${r.label} | ${r.profit_calc ?? '明细不足'} | ${r.profit_reported ?? '-'} | `
        + `${r.is_cumulative ? '累计(不可与单轮相加)' : '单轮'} |`);
    }
    L.push('');
    L.push(`- 可加总明细合计：**${res.closed.addable_sum_reported}**`);
    L.push(`- 报告本期合计：${res.closed.period_total_reported ?? '未给出'}`);
    if (res.closed.excluded_cumulative_rows.length) {
      L.push(`- 已剔除的累计口径行：${res.closed.excluded_cumulative_rows.join('、')}`);
    }
    L.push('');
  }
  L.push('## 问题清单（可回原处核对）', '');
  if (!res.issues.length) L.push('无。');
  for (const i of res.issues) {
    const loc = i.locator
      ? `表${i.locator.table} 行${i.locator.row}「${i.locator.cell_text}」`
      : '报告级';
    L.push(`- **[${i.severity}] ${i.code}** — ${i.detail}`);
    L.push(`  - 定位：${loc}`);
    if (i.expected !== undefined) L.push(`  - 应为 ${i.expected}，报告为 ${i.reported}`);
  }
  L.push('');
  return L.join('\n');
}

function main() {
  const [cmd, a1, a2] = process.argv.slice(2);
  const outDir = arg('--out');

  if (cmd === 'report') {
    if (!a1 || !fs.existsSync(a1)) { console.error('报告文件不存在'); return 4; }
    const html = fs.readFileSync(a1, 'utf8');
    const parsed = parseReport(html);
    const acctPath = arg('--account');
    let reported = {};
    if (acctPath) {
      if (!fs.existsSync(acctPath)) { console.error('account.json 不存在'); return 4; }
      reported = readJson(acctPath);
    }
    const res = reconcile(parsed, reported, { lotSize, boardOf });
    const meta = { input: path.resolve(a1), generated_by: 'dsh-review-audit/cli' };
    emit(outDir, 'parsed.json', parsed);
    emit(outDir, 'result.json', { ...res, meta });
    if (outDir) {
      fs.mkdirSync(outDir, { recursive: true });
      fs.writeFileSync(path.join(outDir, 'report.md'), summaryMd(res, meta), 'utf8');
    }
    console.log(`${res.status}  critical=${res.critical} warning=${res.warning}`);
    for (const i of res.issues) console.log(`  [${i.severity}] ${i.code}: ${i.detail}`);
    return RC[res.status] ?? 2;
  }

  if (cmd === 'positions') {
    if (!a1 || !fs.existsSync(a1)) { console.error('positions.json 不存在'); return 4; }
    let ps;
    try { ps = readJson(a1); } catch { console.error('positions.json 解析失败'); return 4; }
    const list = Array.isArray(ps) ? ps : ps.positions;
    if (!Array.isArray(list)) { console.error('positions.json 需为数组或含 positions 数组'); return 4; }
    const r = checkPositions(list, { allowOddLot: arg('--allow-odd-lot') === 'true' });
    const v = verdict(r);
    const out = { ...v, ...r, issues: v.issues };
    emit(outDir, 'result.json', out);
    console.log(`${v.status}  critical=${v.critical} warning=${v.warning}`);
    console.log(`总市值 ${r.total_market_value}；按市值排序 ${r.ranking_by_market_value.join(',')}`);
    if (r.ranking_differs) console.log('注意：按股数排序与按市值排序不同，看仓位以市值为准');
    for (const i of v.issues) console.log(`  [${i.severity}] ${i.code}: ${i.detail}`);
    return RC[v.status] ?? 2;
  }

  if (cmd === 'plan') {
    const price = Number(a2);
    const lot = lotSize(a1);
    const shares = arg('--shares');
    const budget = arg('--budget');
    const out = {
      code: a1, board: boardOf(a1), lot_size: lot,
      executable_shares: shares != null ? Math.floor(Number(shares) / lot) * lot : null,
      max_affordable_shares: budget != null && price > 0
        ? Math.floor(Number(budget) / price / lot) * lot : null,
      trigger: triggerLines(price),
    };
    emit(outDir, 'result.json', out);
    console.log(`${a1}（${out.board}）最小单位 ${lot} 股`);
    if (out.executable_shares != null) console.log(`可执行股数 ${out.executable_shares}`);
    if (out.max_affordable_shares != null) console.log(`预算内最大可买 ${out.max_affordable_shares}`);
    if (out.trigger) console.log(`回落锁利触发价 ${out.trigger.lock_profit_trigger}（现价 ${price} 回落 1.7%）`);
    else { console.log('现价非法，未给触发价'); return 4; }
    return 0;
  }

  console.error('用法: cli.js report <html> [--account f] [--out DIR] | positions <json> [--out DIR] | plan <code> <price>');
  return 4;
}

process.exit(main());