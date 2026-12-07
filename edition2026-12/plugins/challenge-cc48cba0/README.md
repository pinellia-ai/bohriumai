# dsh-review-audit · 每日复盘取数溯源与跨表对账插件

个人科研插件题（challenge-cc48cba0）交付包。
解决的真实困难：**复盘报告逐行算术几乎总是对的，错在跨表汇总与口径**——
人眼逐行看不出来，只有机器重算合计才会暴露。

## 包内三样东西（对应题面交付要求）

| 目录/文件 | 内容 |
|---|---|
| `plugin/` + `dsh-review-audit-0.1.0.tgz` | 插件完整文件（DSH 组合包源码 + 预构建 lib + tarball） |
| `sample/` | 可分享脱敏样例（全部虚构数据）：1 正例报告 + 账户合计 + 持仓输入 + 2 边界版式 + 10 个 HTML 坏例 + 10 个持仓坏例 |
| `real-run/` | **实际使用产物**：对我本人 9 份真实每日复盘报告（2026-06-22 至 07-31）的机检结果，含逐份 parsed/result 与批量汇总 |
| `SKILL.md` | 判据总表与工作流（26 条判据，文档↔代码双向零缺口） |
| `SUBMISSION.md` | 真实困难证据、实测记录、与原做法的对照 |

## 测试环境（如实声明）

| 项 | 值 |
|---|---|
| 本机 Node | v22.23.4（npm 10.9.9） |
| DSH CLI 包 | `@deepseek-ai/dsh@0.2.2-rc.5`（npm registry 最新版，已下载官方 tarball 并解包核对其 `docs/user/develop/basic/` 全部规范） |
| DSH 官方 Node 要求 | `engines.node >= 24.9.0`（取自官方包 package.json） |
| DSH 内安装实测 | **未完成**：本机执行环境反复中断长时 npm 安装（91 个依赖），多次尝试均被杀。已用官方 tarball 内文档逐条核对 bundle manifest / patch 写法 / peer+dev 双声明 / tarball 免授权安装路径合规 |
| 实际验证方式 | ① 预构建 lib 以零依赖 CLI 跑通全部任务（退出码 0/1/2/3 四档实测）；② tarball 解包后独立复跑正例/坏例/边界，结果一致；③ 自测 60/60（正例零误报、20 坏例全检出、边界分层、跨进程字节一致、文档↔代码双向核验） |

**不声称已在 DSH profile 内完成 `dsh plugin add` 实测**。在 Node ≥ 24.9 的机器上按下节命令安装即可；插件入口遵循官方 `defineTool` / `Schema` / `apply(ctx, config)` 规范，peer 依赖与宿主共享实例。

## 安装（DSH，Node ≥ 24.9）

```sh
# 官方推荐 tarball 形式：免 allowBuilds 授权（见官方 publish.zh.md「从 GitHub 安装：构建脚本这道坎」）
dsh plugin --profile demo add ./dsh-review-audit-0.1.0.tgz

# 只验证配置层不启动：应出现 "# == dsh-review-audit" 层
dsh --profile demo --dump-config

# 启动
dsh --profile demo
```

组合包 manifest：`package.json` 声明 `dsh.bundle.patch = ./cordis.patch.yml`；
patch 按**包名**引用（`- insert: [{id: review-audit, name: dsh-review-audit}]`）。
`@deepseek-ai/dsh-tools` 与 `@deepseek-ai/schemastery` 同时声明在 peerDependencies 与 devDependencies（官方规范：与宿主共享实例）。

### 配置项（cordis.patch.yml 或 profile 覆盖）

| 键 | 默认 | 说明 |
|---|---|---|
| `reportDirs` | `[]` | 允许读报告文件的目录白名单；为空只接受 html 全文参数 |
| `pullbackPct` | `0.017` | 条件单回落锁利比例 |
| `allowOddLot` | `false` | 送转零股开关（配置开关，不是放宽判据） |
| `requireTraceable` | `true` | 强制 source/locator/fetched_at |
| `maxPositions` | `100` | 单次核验持仓条数上限 |

## 不装 DSH 也能跑（零依赖 CLI，本机 Node 22 实测通过）

```sh
cd plugin

# ① 正例：应 all_pass，退出码 0
node lib/cli.js report ../sample/sample-report.html \
  --account ../sample/sample-account.json --out /tmp/good

# ② 坏例：应 blocked，退出码 2，检出 R1_period_total_mismatch
node lib/cli.js report ../sample/bad/B01_period_total.html \
  --account ../sample/sample-account.json --out /tmp/b01

# ③ 边界：观察池 → not_applicable(3)；缺股数列 → insufficient_columns(3)
node lib/cli.js report ../sample/sample-watchlist.html
node lib/cli.js report ../sample/sample-partial.html

# ④ 持仓输入核验（正例 0 / 坏例 2）
node lib/cli.js positions ../sample/sample-positions.json
node lib/cli.js positions ../sample/bad-positions/P01_search_source.json

# ⑤ 交易计划：688 开头 200 股起；触发价=实盘现价回落 1.7%
node lib/cli.js plan 688001 102.15 --shares 350 --budget 50000

# ⑥ 全量自测（60 断言）
node selftest/run_all.mjs

# ⑦ 批量核验一个目录的真实报告
node selftest/batch_real.mjs <报告目录> <输出根>
```

退出码：`0 all_pass / 1 warning / 2 blocked / 3 not_applicable·insufficient_columns / 4 输入错误`。
**3 不是通过**——没有可核验的表时绝不报 all_pass（这是本插件最重要的裁定纪律）。

## 到哪里核对结果

- 每次运行落 `parsed.json`（解析出的结构化行，每行带表号/行号/原文定位）、
  `result.json`（裁定+重算值+问题清单）、`report.md`（人读版）。
- 每条问题的 `locator` 指回报告原处；`expected`/`reported` 给出重算值与报告值。
- 实际使用产物看 `real-run/batch-summary.md`：9 份报告 → 5 份观察池(not_applicable)、
  2 份缺股数(insufficient_columns)、1 份 warning、1 份 **blocked（抓出 2 处真实错误）**。

## 真实使用证据（详见 SUBMISSION.md）

`real-run/20260731/` 对我 7 月 31 日真实复盘报告抓出：
1. 「本周合计锁利」写 4386，可加总明细相加 **5386，差 1000**（R1，critical）；
2. 「东芯T +2400」与「东芯T累计 +7190」并列同一求和表，**口径重叠重复计入**（R2，critical）。
同份报告 7 只持仓的逐行市值/浮盈亏全部自洽——证明错在跨表汇总，不在单行算术。

## 复用声明

未复用他人作品。判据来自我本人长期执行的四条交易纪律与复盘数据源纪律
（成本价在场 / 市值定仓位 / 200 股起 / 不清仓不结算 / 行情不用搜索 / 数字可回查），
本插件把它们从"文档里靠人记"做成"调用即校验"。