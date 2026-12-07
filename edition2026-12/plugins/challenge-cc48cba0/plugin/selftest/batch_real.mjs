/**
 * 批量核验真实复盘报告，产出可核对的汇总。
 * 用法：node selftest/batch_real.mjs <报告目录> <输出根>
 * 每份报告落一个子目录（parsed.json / result.json / report.md），
 * 汇总落 batch-summary.json + batch-summary.md。
 */
import fs from 'node:fs';
import path from 'node:path';
import { parseReport } from '../src/parse_report.js';
import { reconcile } from '../src/reconcile.js';
import { lotSize, boardOf } from '../src/core.js';

const RC = { all_pass: 0, warning: 1, blocked: 2, not_applicable: 3, insufficient_columns: 3 };

const [dir, outRoot] = process.argv.slice(2);
if (!dir || !outRoot) { console.error('用法: batch_real.mjs <报告目录> <输出根>'); process.exit(4); }

const files = fs.readdirSync(dir).filter((f) => /^2026.*\.html$/.test(f)).sort();
const rows = [];
for (const f of files) {
  const html = fs.readFileSync(path.join(dir, f), 'utf8');
  const parsed = parseReport(html);
  const res = reconcile(parsed, {}, { lotSize, boardOf });
  const stem = f.replace(/\.html$/, '');
  const od = path.join(outRoot, stem);
  fs.mkdirSync(od, { recursive: true });
  fs.writeFileSync(path.join(od, 'parsed.json'), JSON.stringify(parsed, null, 2) + '\n');
  fs.writeFileSync(path.join(od, 'result.json'), JSON.stringify({
    ...res, meta: { input: path.resolve(dir, f), generated_by: 'dsh-review-audit/batch' },
  }, null, 2) + '\n');
  rows.push({
    file: f, applicability: parsed.applicability.kind, status: res.status,
    rc: RC[res.status] ?? 2, critical: res.critical, warning: res.warning,
    positions: parsed.positions.length, closed_details: parsed.closed_details.length,
    codes: [...new Set(res.issues.map((i) => i.code))],
  });
  console.log(`${stem}  ${parsed.applicability.kind.padEnd(10)} ${res.status.padEnd(21)} rc=${RC[res.status] ?? 2} crit=${res.critical} warn=${res.warning}`);
}

const counts = {};
for (const r of rows) for (const c of r.codes) counts[c] = (counts[c] || 0) + 1;
const summary = {
  report_count: rows.length,
  by_status: rows.reduce((a, r) => { a[r.status] = (a[r.status] || 0) + 1; return a; }, {}),
  by_applicability: rows.reduce((a, r) => { a[r.applicability] = (a[r.applicability] || 0) + 1; return a; }, {}),
  issue_code_counts: counts,
  rows,
};
fs.writeFileSync(path.join(outRoot, 'batch-summary.json'), JSON.stringify(summary, null, 2) + '\n');

const md = ['# 真实复盘报告批量核验汇总', '',
  `共 ${rows.length} 份。`, '',
  '| 报告 | 版式 | 裁定 | 退出码 | critical | warning |',
  '|---|---|---|---:|---:|---:|'];
for (const r of rows) md.push(`| ${r.file} | ${r.applicability} | ${r.status} | ${r.rc} | ${r.critical} | ${r.warning} |`);
md.push('', '## 判据命中次数', '');
for (const [c, n] of Object.entries(counts).sort()) md.push(`- ${c}: ${n}`);
fs.writeFileSync(path.join(outRoot, 'batch-summary.md'), md.join('\n') + '\n');
console.log('\n汇总已写入', path.join(outRoot, 'batch-summary.md'));