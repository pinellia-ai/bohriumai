/**
 * 预构建：把 src/*.js 复制到 lib/。
 *
 * 为什么要交付预构建产物：DSH 官方文档说明，从 git 安装插件需要包内
 * 提供 prepare 脚本，且用户必须显式 allowBuilds 授权才会执行；
 * 交付 lib/ + tarball 可让 `dsh plugin add ./x.tgz` 直接可用，免授权坎。
 *
 * 本项目源码即 ESM JS，无需转译，构建只做复制 + 校验，保证 lib 与 src 一致。
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const SRC = path.join(ROOT, 'src');
const LIB = path.join(ROOT, 'lib');

fs.mkdirSync(LIB, { recursive: true });
const files = fs.readdirSync(SRC).filter((f) => f.endsWith('.js')).sort();
const manifest = [];
for (const f of files) {
  const buf = fs.readFileSync(path.join(SRC, f));
  fs.writeFileSync(path.join(LIB, f), buf);
  manifest.push({ file: f, bytes: buf.length, sha256: createHash('sha256').update(buf).digest('hex') });
}
// 逐字节回读校验，确保 lib 不是陈旧副本
for (const m of manifest) {
  const back = fs.readFileSync(path.join(LIB, m.file));
  const h = createHash('sha256').update(back).digest('hex');
  if (h !== m.sha256) { console.error(`构建校验失败：${m.file}`); process.exit(1); }
}
fs.writeFileSync(path.join(LIB, 'build-manifest.json'), JSON.stringify({
  built_from: 'src', node: process.version, files: manifest,
}, null, 2) + '\n');
console.log(`已构建 ${manifest.length} 个模块到 lib/，逐字节校验通过`);