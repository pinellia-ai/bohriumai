/**
 * 四步实测：正例零误报 → 坏例全检出 → 边界退出码分层 → 跨进程字节一致。
 * 运行：node selftest/run_all.mjs
 * 退出码：0 全通过 / 1 有断言失败 / 2 夹具或环境错误
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';
import { parseReport } from '../src/parse_report.js';
import { reconcile } from '../src/reconcile.js';
import {
  lotSize, boardOf, checkSource, checkTraceable, checkPositions, triggerLines, verdict,
} from '../src/core.js';
import {
  goodPositions, goodHtml, goodAccount, watchlistHtml, partialHtml, HTML_BAD, POS_BAD,
} from './fixtures.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..');
let pass = 0; const fails = [];

function ok(name, cond, extra = '') {
  if (cond) { pass++; console.log(`  PASS ${name}`); }
  else { fails.push(name); console.log(`  FAIL ${name} ${extra}`); }
}
const opts = { lotSize, boardOf };
const codesOf = (r) => r.issues.map((i) => i.code);

// ---------------------------------------------------------------- A 正例
console.log('\n[A] 正例零误报');
{
  const p = parseReport(goodHtml());
  ok('A01 解析出4条持仓', p.positions.length === 4, `got ${p.positions.length}`);
  ok('A02 解析出2条已清仓明细', p.closed_details.length === 2, `got ${p.closed_details.length}`);
  ok('A03 适用性=full', p.applicability.kind === 'full');
  const r = reconcile(p, goodAccount(), opts);
  ok('A04 正例 all_pass', r.status === 'all_pass', JSON.stringify(codesOf(r)));
  ok('A05 正例零 critical', r.critical === 0);
  ok('A06 正例零 warning', r.warning === 0, JSON.stringify(codesOf(r)));
  ok('A07 来源脚注解析', p.source_footer.declared === '通达信');

  const pr = checkPositions(goodPositions());
  const v = verdict(pr);
  ok('A08 持仓工具正例通过', v.pass, JSON.stringify(v.issues.map((i) => i.code)));
  ok('A09 市值排序≠股数排序被标出', pr.ranking_differs === true);
  ok('A10 权重合计≈1',
    Math.abs(pr.rows.reduce((s, x) => s + (x.weight || 0), 0) - 1) < 0.001);
}

// ---------------------------------------------------------------- B 坏例
console.log('\n[B] HTML 坏例全检出（改真实字节）');
for (const b of HTML_BAD) {
  const bad = b.apply(goodHtml());
  if (bad === goodHtml()) { ok(`${b.id} 夹具确实改动了字节`, false, 'apply 未生效'); continue; }
  const r = reconcile(parseReport(bad), goodAccount(), opts);
  ok(`${b.id} ${b.desc}`, codesOf(r).includes(b.expectCode),
    `期望 ${b.expectCode}，实得 ${JSON.stringify(codesOf(r))}`);
}

console.log('\n[B2] 持仓数组坏例全检出');
for (const b of POS_BAD) {
  const ps = b.apply(goodPositions());
  const v = verdict(checkPositions(ps));
  ok(`${b.id} ${b.desc}`, v.issues.some((i) => i.code === b.expectCode),
    `期望 ${b.expectCode}，实得 ${JSON.stringify(v.issues.map((i) => i.code))}`);
}

// ---------------------------------------------------------------- C 边界
console.log('\n[C] 边界与退出码分层');
{
  const w = reconcile(parseReport(watchlistHtml()), {}, opts);
  ok('C01 观察池判 not_applicable', w.status === 'not_applicable', w.status);
  ok('C02 观察池不得 pass', w.pass === false);

  const pa = reconcile(parseReport(partialHtml()), {}, opts);
  ok('C03 缺股数判 insufficient_columns', pa.status === 'insufficient_columns', pa.status);
  ok('C04 缺列不得 pass', pa.pass === false);
  ok('C05 缺列仍核成本在场性', (pa.cost_presence_checked || []).length === 2);

  const empty = reconcile(parseReport('<html><body>无表格</body></html>'), {}, opts);
  ok('C06 空报告 not_applicable', empty.status === 'not_applicable', empty.status);
  ok('C07 空报告不得 pass', empty.pass === false);

  ok('C08 lotSize 科创板200', lotSize('688001') === 200);
  ok('C09 lotSize 创业板200', lotSize('300001') === 200);
  ok('C10 lotSize 沪主板100', lotSize('600001') === 100);
  ok('C11 lotSize 深主板100', lotSize('002001') === 100);
  ok('C12 boardOf 正确', boardOf('688001') === '科创板' && boardOf('600001') === '沪市主板');

  ok('C13 非法现价不出触发价', triggerLines(-1) === null);
  ok('C14 触发价按1.7%回落', triggerLines(100).lock_profit_trigger === 98.3);
  ok('C15 触发价基准=实盘报价', triggerLines(100).basis === 'user_reported_live_price');

  ok('C16 空持仓数组不崩', Array.isArray(checkPositions([]).rows));
  ok('C17 null 持仓不崩', Array.isArray(checkPositions(null).rows));
  ok('C18 缺 source 判不可用', checkSource({}).ok === false);
  ok('C19 合法通达信来源通过', checkSource({ source: 'tdx' }).ok === true);
  ok('C20 降级已标注且无估值可通过',
    checkSource({ source: 'tencent_fallback', degraded_noted: true }).ok === true);
  ok('C21 缺 fetched_at 判不可回查', checkTraceable({ source: 'tdx', locator: 'x' }).ok === false);

  // 零股开关：开启后同一输入不再报手数问题（配置生效而非放宽判据）
  const odd = goodPositions(); odd[3].shares = 300;
  ok('C22 默认拒零股', verdict(checkPositions(odd)).issues.some((i) => i.code === 'D4_lot_size_violation'));
  ok('C23 allowOddLot 生效',
    !checkPositions(odd, { allowOddLot: true }).issues.some((i) => i.code === 'D4_lot_size_violation'));
}

// ---------------------------------------------------------------- D 跨进程一致
console.log('\n[D] 跨进程/环境字节一致');
{
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'review-audit-'));
  const script = path.join(tmp, 'emit.mjs');
  fs.writeFileSync(script, `
import {parseReport} from ${JSON.stringify(path.join(ROOT, 'src/parse_report.js'))};
import {reconcile} from ${JSON.stringify(path.join(ROOT, 'src/reconcile.js'))};
import {lotSize,boardOf} from ${JSON.stringify(path.join(ROOT, 'src/core.js'))};
import {goodHtml,goodAccount} from ${JSON.stringify(path.join(HERE, 'fixtures.mjs'))};
const r=reconcile(parseReport(goodHtml()),goodAccount(),{lotSize,boardOf});
process.stdout.write(JSON.stringify(r));
`);
  const runs = ['1', '999', '12345'].map((seed) => execFileSync(process.execPath, [script], {
    env: { ...process.env, NODE_HASH_SEED: seed, TZ: 'Asia/Shanghai' }, encoding: 'utf8',
  }));
  ok('D01 三次运行字节完全一致', runs[0] === runs[1] && runs[1] === runs[2]);
  const tzRun = execFileSync(process.execPath, [script], {
    env: { ...process.env, TZ: 'UTC' }, encoding: 'utf8',
  });
  ok('D02 换时区结果不变', tzRun === runs[0]);
  fs.rmSync(tmp, { recursive: true, force: true });
}

// ---------------------------------------------------------------- E 文档一致
console.log('\n[E] 文档承诺 ↔ 代码实现');
{
  const skill = fs.existsSync(path.join(ROOT, '..', 'SKILL.md'))
    ? fs.readFileSync(path.join(ROOT, '..', 'SKILL.md'), 'utf8') : '';
  const core = fs.readFileSync(path.join(ROOT, 'src/core.js'), 'utf8');
  const rec = fs.readFileSync(path.join(ROOT, 'src/reconcile.js'), 'utf8');
  const par = fs.readFileSync(path.join(ROOT, 'src/parse_report.js'), 'utf8');
  const impl = core + rec + par;
  ok('E00 SKILL.md 存在且非空（否则 E 组为空转）', skill.length > 500, `len=${skill.length}`);
  const promised = [...new Set([...skill.matchAll(/\b([DR]\d_[a-z_]+)\b/g)].map((m) => m[1]))];
  ok('E00b 文档确实列出了判据（非空集合）', promised.length >= 20, `got ${promised.length}`);
  const missing = promised.filter((c) => !impl.includes(`'${c}'`));
  ok('E01 SKILL.md 承诺的判据全部有实现', missing.length === 0, JSON.stringify(missing));

  // 两个独立正则分别抓两种写法，避免合并分支写错导致集合为空却"通过"
  // 判据码形如 D1_source_missing / R3_row_pct，**含小写字母**，
  // 字符类必须含 a-z，否则只能匹配到 "D1_" 前缀而整体失配（曾导致集合为空却报通过）。
  const emitted = [...new Set([
    ...[...impl.matchAll(/issue\(\s*'([A-Za-z0-9_]+)'/g)].map((m) => m[1]),
    ...[...impl.matchAll(/code:\s*'([A-Za-z0-9_]+)'/g)].map((m) => m[1]),
  ])];
  ok('E01b 确实抓到代码判据（非空集合）', emitted.length >= 20, `got ${emitted.length}`);
  const undocumented = emitted.filter((c) => !skill.includes(c));
  ok('E02 代码产出的判据全部写进文档', undocumented.length === 0, JSON.stringify(undocumented));
}

console.log(`\n===== ${pass} passed, ${fails.length} failed =====`);
if (fails.length) { console.log('FAILED:', fails.join(', ')); process.exit(1); }
console.log('ALL PASS');
process.exit(0);