/**
 * 生成可分发的脱敏样例（全部虚构数据）。
 * 用法：node selftest/make_sample.mjs <样例输出目录>
 */
import fs from 'node:fs';
import path from 'node:path';
import {
  goodHtml, goodPositions, goodAccount, watchlistHtml, partialHtml, HTML_BAD, POS_BAD,
} from './fixtures.mjs';

const out = process.argv[2];
if (!out) { console.error('用法: make_sample.mjs <样例输出目录>'); process.exit(4); }
fs.mkdirSync(out, { recursive: true });

const w = (name, content) => fs.writeFileSync(path.join(out, name), content);
w('sample-report.html', goodHtml());
w('sample-account.json', JSON.stringify(goodAccount(), null, 2) + '\n');
w('sample-positions.json', JSON.stringify({ positions: goodPositions() }, null, 2) + '\n');
w('sample-watchlist.html', watchlistHtml());
w('sample-partial.html', partialHtml());

fs.mkdirSync(path.join(out, 'bad'), { recursive: true });
for (const b of HTML_BAD) {
  fs.writeFileSync(path.join(out, 'bad', `${b.id}.html`), b.apply(goodHtml()));
}
fs.writeFileSync(path.join(out, 'bad', 'README.md'),
  '# HTML 坏例\n\n每个文件由 `sample-report.html` **改真实字节**派生，只坏一处。\n\n'
  + HTML_BAD.map((b) => `- \`${b.id}.html\` — ${b.desc}（应检出 \`${b.expectCode}\`）`).join('\n') + '\n');

fs.mkdirSync(path.join(out, 'bad-positions'), { recursive: true });
for (const b of POS_BAD) {
  fs.writeFileSync(path.join(out, 'bad-positions', `${b.id}.json`),
    JSON.stringify({ positions: b.apply(goodPositions()) }, null, 2) + '\n');
}
fs.writeFileSync(path.join(out, 'bad-positions', 'README.md'),
  '# 持仓输入坏例\n\n每个文件由 `sample-positions.json` 改真实字段派生，只坏一处。\n\n'
  + POS_BAD.map((b) => `- \`${b.id}.json\` — ${b.desc}（应检出 \`${b.expectCode}\`）`).join('\n') + '\n');

console.log(`样例已生成：${HTML_BAD.length} 个 HTML 坏例 + ${POS_BAD.length} 个持仓坏例 + 5 份正例/边界样例`);