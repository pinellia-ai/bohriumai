/**
 * dsh-review-audit · 每日复盘取数溯源与对账插件
 *
 * 形态：DSH 组合包（bundle），注册三个工具供 Agent 调用。
 * 遵循 DSH 官方插件规范：导出 name / inject / Config / apply(ctx, config)。
 *
 * 解决的真實困难：
 *   复盘里每个数字都要能回到原处核对，且几条交易纪律（成本价在场、
 *   仓位看市值、200 股起、不清仓不结算、行情不用搜索）靠人记很容易漏。
 *   本插件把它们做成**调用即校验**，不合格直接拒绝出表。
 */
import Schema from '@deepseek-ai/schemastery';
import { defineTool } from '@deepseek-ai/dsh-tools';
import {
  checkSource, checkTraceable, checkPositions, triggerLines, verdict,
  lotSize, boardOf,
} from './core.js';
import { parseReport } from './parse_report.js';
import { reconcile } from './reconcile.js';

export const name = 'dsh-review-audit';
export const inject = ['tools'];

export const Config = Schema.object({
  reportDirs: Schema.array(String).default([])
    .description('允许读取复盘报告的目录白名单；为空则只接受直接传入的 HTML 文本'),
  pullbackPct: Schema.number().default(0.017)
    .description('条件单回落锁利比例，默认 1.7%'),
  allowOddLot: Schema.boolean().default(false)
    .description('是否允许零股（送转产生的非整数手）'),
  requireTraceable: Schema.boolean().default(true)
    .description('是否强制每个行情数字带 source/locator/fetched_at'),
  maxPositions: Schema.number().default(100)
    .description('单次核验的最大持仓条数'),
});

export function apply(ctx, config) {
  const cfg = config || {};

  // ---------------------------------------------------------- 工具 0（核心）
  ctx.tools.register(defineTool({
    name: 'review_reconcile_report',
    description:
      '对一份复盘报告做跨表对账：重算持仓逐行市值/浮盈亏、账户级合计与收益率，'
      '重算已清仓明细并检查本期合计是否相符，识别「单轮与累计口径并列导致重复计入」，'
      '并校验建议股数是否符合板块最小交易单位。'
      '每条问题都带表号/行号/原文定位，可回报告原处核对。'
      '无持仓表或缺股数列时返回 not_applicable / insufficient_columns，不会假报通过。',
    parameters: {
      html: {
        type: 'string', required: false,
        description: '复盘报告 HTML 全文（与 path 二选一）',
      },
      path: {
        type: 'string', required: false,
        description: '报告文件路径，须位于配置 reportDirs 白名单目录内',
      },
      reported_account: {
        type: 'object', required: false,
        description:
          '报告首屏自报的账户合计 {total_market_value,total_cost,'
          + 'total_unrealized_pnl,total_return_pct}，给出则与逐行重算比对',
      },
    },
    output: {
      schema: { type: 'object' },
      render: (_args, v) => {
        const lines = [`裁定：**${v.status}**（critical ${v.critical} / warning ${v.warning}）`];
        if (v.applicability) lines.push(`版式：${v.applicability.kind} — ${v.applicability.reason}`);
        if (v.note) lines.push(v.note);
        if (v.account) {
          lines.push('', `重算：总市值 ${v.account.total_market_value_calc}、`
            + `总成本 ${v.account.total_cost_calc}、浮盈亏 ${v.account.total_unrealized_pnl_calc}、`
            + `收益率 ${v.account.total_return_pct_calc}%`);
        }
        if (v.closed && v.closed.recomputed.length) {
          lines.push('', `可加总明细合计 ${v.closed.addable_sum_reported}，`
            + `报告本期合计 ${v.closed.period_total_reported ?? '未给出'}`);
          if (v.closed.excluded_cumulative_rows.length) {
            lines.push(`已剔除累计口径行：${v.closed.excluded_cumulative_rows.join('、')}`);
          }
        }
        if (v.issues.length) {
          lines.push('', '问题：');
          for (const i of v.issues) {
            const loc = i.locator ? `（表${i.locator.table} 行${i.locator.row}）` : '';
            lines.push(`- [${i.severity}] ${i.code}${loc}：${i.detail}`);
          }
        }
        return [{ type: 'text', text: lines.join('\n') }];
      },
    },
    async execute(args) {
      let html = args.html;
      if (!html && args.path) {
        const { readFile } = await import('node:fs/promises');
        const path = await import('node:path');
        const abs = path.resolve(args.path);
        const dirs = (cfg.reportDirs || []).map((d) => path.resolve(d));
        const allowed = dirs.some((d) => abs === d || abs.startsWith(d + path.sep));
        if (!allowed) {
          return {
            status: 'blocked', pass: false, critical: 1, warning: 0,
            position_rows: [], account: null, closed: { recomputed: [] },
            issues: [{
              code: 'INPUT_path_not_allowed', severity: 'critical',
              detail: `路径不在 reportDirs 白名单内：${abs}。请在插件配置中登记该目录，或改用 html 参数直接传全文。`,
              locator: null,
            }],
          };
        }
        html = await readFile(abs, 'utf8');
      }
      if (!html) {
        return {
          status: 'blocked', pass: false, critical: 1, warning: 0,
          position_rows: [], account: null, closed: { recomputed: [] },
          issues: [{
            code: 'INPUT_missing_html', severity: 'critical',
            detail: '需提供 html 全文或白名单内的 path', locator: null,
          }],
        };
      }
      const parsed = parseReport(html);
      return reconcile(parsed, args.reported_account || {}, {
        lotSize, boardOf, allowOddLot: cfg.allowOddLot,
      });
    },
  }));

  // ---------------------------------------------------------- 工具 1
  ctx.tools.register(defineTool({
    name: 'review_check_quote',
    description:
      '核验一条行情数据的来源与可回查性。复盘行情不得来自搜索引擎；'
      '通达信优先，腾讯降级必须标注且 PE/PB 标 [口径未校验]。'
      '返回是否可用与具体问题。',
    parameters: {
      source: {
        type: 'string', required: true,
        description: '数据来源标识，如 tdx / tencent_fallback / web_search',
      },
      locator: {
        type: 'string', required: false,
        description: '可回查位置，如 tdx_quotes:300745 或 qt.gtimg.cn/q=sz300745',
      },
      fetched_at: {
        type: 'string', required: false,
        description: '取数时间（ISO 8601）',
      },
      degraded_noted: {
        type: 'boolean', required: false,
        description: '降级时是否已标注「腾讯接口，通达信降级」',
      },
      valuation_unverified: {
        type: 'boolean', required: false,
        description: '降级给出 PE/PB 时是否已标 [口径未校验]',
      },
      fields: {
        type: 'object', required: false,
        description: '本次取到的字段名到值的映射，用于判断是否含估值字段',
      },
    },
    output: {
      schema: { type: 'object' },
      render: (_args, value) => [{
        type: 'text',
        text: value.pass
          ? `来源核验通过（通道：${value.tier || '未知'}）`
          : `来源核验未通过：\n${value.issues.map((i) => `- [${i.severity}] ${i.code}：${i.detail}`).join('\n')}`,
      }],
    },
    async execute(args) {
      const src = checkSource(args);
      const tr = cfg.requireTraceable === false
        ? { ok: true, issues: [] } : checkTraceable(args);
      const v = verdict(src, tr);
      return { ...v, tier: src.tier };
    },
  }));

  // ---------------------------------------------------------- 工具 2
  ctx.tools.register(defineTool({
    name: 'review_audit_positions',
    description:
      '核验持仓表并算出市值口径的仓位与浮盈亏。强制：每条带成本价；'
      '仓位按市值而非股数；科创板/创业板 200 股起；未清仓不得单列已实现盈亏。'
      '返回逐行结果、总市值、两种排序对照与问题清单。',
    parameters: {
      positions: {
        type: 'array', required: true,
        description:
          '持仓数组，每项 {code, name, shares, cost_price, last_price, '
          + 'quote:{source,locator,fetched_at,...}, realized_pnl?}',
      },
    },
    output: {
      schema: { type: 'object' },
      render: (_args, value) => {
        const head = value.pass
          ? `持仓核验通过：${value.rows.length} 条，总市值 ${value.total_market_value}`
          : `持仓核验未通过（${value.critical} 项 critical）`;
        const table = value.rows.map((r) =>
          `| ${r.code} | ${r.name} | ${r.shares} | ${r.cost_price ?? '缺'} | `
          + `${r.last_price ?? '缺'} | ${r.market_value ?? '-'} | `
          + `${r.weight == null ? '-' : (r.weight * 100).toFixed(2) + '%'} | `
          + `${r.unrealized_pnl ?? '-'} |`).join('\n');
        const probs = value.issues.length
          ? `\n问题：\n${value.issues.map((i) => `- [${i.severity}] ${i.code_under_test || ''} ${i.code}：${i.detail}`).join('\n')}`
          : '';
        const rank = value.ranking_differs
          ? `\n注意：按市值与按股数的仓位排序**不同**，看仓位请以市值为准。`
          : '';
        return [{
          type: 'text',
          text: `${head}\n\n| 代码 | 名称 | 股数 | 成本 | 现价 | 市值 | 仓位 | 浮盈亏 |\n`
            + `|---|---|---:|---:|---:|---:|---:|---:|\n${table}${rank}${probs}`,
        }];
      },
    },
    async execute(args) {
      const list = Array.isArray(args.positions) ? args.positions : [];
      if (list.length > (cfg.maxPositions ?? 100)) {
        return {
          pass: false, status: 'blocked', critical: 1, warning: 0,
          rows: [], total_market_value: 0,
          issues: [{
            code: 'INPUT_too_many_positions', severity: 'critical',
            detail: `持仓 ${list.length} 条超过上限 ${cfg.maxPositions}`,
          }],
        };
      }
      const res = checkPositions(list, { allowOddLot: cfg.allowOddLot });
      const v = verdict(res);
      return { ...v, ...res, issues: v.issues };
    },
  }));

  // ---------------------------------------------------------- 工具 3
  ctx.tools.register(defineTool({
    name: 'review_plan_lot',
    description:
      '按板块最小交易单位给出可执行的加减仓股数，并算做 T 回落锁利触发价。'
      '触发价必须基于用户报告的实盘现价，不用公开网站滞后行情。',
    parameters: {
      code: { type: 'string', required: true, description: '股票代码' },
      live_price: {
        type: 'number', required: true,
        description: '**用户报告的实盘现价**（不是公开网站查到的价）',
      },
      target_shares: {
        type: 'number', required: false,
        description: '想买卖的股数，将向下取整到合法手数',
      },
      budget: {
        type: 'number', required: false,
        description: '本次可用金额，给出该金额下的最大可买股数',
      },
    },
    output: {
      schema: { type: 'object' },
      render: (_args, value) => [{
        type: 'text',
        text: `${value.code}（${value.board}）最小单位 ${value.lot_size} 股\n`
          + (value.executable_shares != null
            ? `可执行股数：${value.executable_shares}（原意向 ${value.requested_shares}）\n` : '')
          + (value.max_affordable_shares != null
            ? `预算内最大可买：${value.max_affordable_shares} 股\n` : '')
          + (value.trigger
            ? `回落锁利触发价：${value.trigger.lock_profit_trigger}`
              + `（现价 ${value.trigger.last_price} 回落 ${(value.trigger.pullback_pct * 100).toFixed(1)}%）\n`
            : '')
          + (value.note || ''),
      }],
    },
    async execute(args) {
      const lot = lotSize(args.code);
      const price = Number(args.live_price);
      const out = {
        code: args.code, board: boardOf(args.code), lot_size: lot,
        requested_shares: args.target_shares ?? null,
        executable_shares: null, max_affordable_shares: null,
        trigger: triggerLines(price, { pullbackPct: cfg.pullbackPct }),
        note: '本工具只给可执行股数与触发价，不代下单。',
      };
      if (args.target_shares != null) {
        out.executable_shares = Math.floor(Number(args.target_shares) / lot) * lot;
      }
      if (args.budget != null && Number.isFinite(price) && price > 0) {
        out.max_affordable_shares = Math.floor(Number(args.budget) / price / lot) * lot;
      }
      if (!out.trigger) {
        out.note += ' 实盘现价非法，未给出触发价。';
      }
      return out;
    },
  }));
}