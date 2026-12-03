# frontier-trend-evidence-audit — 研究前沿与趋势分析（证据审计版）

波尔产品周赛第 5 期 `challenge-073af7d3`（research 赛道）参赛作品。
基线为第 4 期 62.67 分版（仅 2 个通用脚本共 52 行）；本版按本期组织方修订口径逐题重做。

## 用途

围绕具体领域研究问题，对固定语料完成**时间趋势 / 主题演化 / 代表性工作 / 研究空白**四类可检查产物，
每条主张回链逐字证据，全部计数由脚本复算验收。核心立场：题面点名的五种 AI 常见误判
（检索前几条当前沿、关键词热度当趋势、术语换说法当新兴、被引最高当代表作、没检索到当空白）
在本 Skill 中都是**可执行拦截项**，不是口号。

## 本期输入口径（组织方修订，硬约束）

- **9 个真实来源 / 10 条记录**（来源可含多条记录）；以实际文件为准，不符登记差异不硬套。
- **前瞻性筛选/检索协议**：纳排规则先冻结后执行（frozen_before_run），逐条 screening_log。
- **精确来源证据**：主张必须附记录内逐字引文，脚本字符串回核。
- **有界提案**：claims + constraints 显式；不得主张全局完备性/全球新颖性/已完成实验。
- 旧占位/原生群体是不同输入身份，不得混用统计。原始公开 16 项评分口径不变。

## 触发语句

「研究前沿与趋势分析」「文献趋势/主题演化/代表作/研究空白」「前沿判断需要可核对年度分布」
「筛选协议要前瞻冻结」「空白要有排除证据」等，或平台加载本题固定案例时。

## 文件清单

| 文件 | 作用 |
|---|---|
| `SKILL.md` | 运行契约 + 7 步流水线 + 11 条数字门槛 + 12 项自查 + 13 行异常表 |
| `scripts/corpus_year_audit.py` | 身份核验/年份三态口径/年度统计/波动 vs 拐点/趋势主张复算/预印本口径敏感性 |
| `scripts/topic_evolution_audit.py` | 别名归并/同名异义拆分/演化五型事件（appear 反漂移、decline 统计支撑）/代表作覆盖与纯被引拦截/长尾首创通道 |
| `scripts/gap_protocol_audit.py` | 前瞻协议冻结核验/筛选日志全覆盖/空白三型排除证据链/有界提案越界正则拦截 |

纯 Python3 标准库，无第三方依赖，无网络调用。

## 契约速览（result.json 追加字段）

```json
{
  "case_id": "<原样>", "status": "success|partial|failed",
  "identity": {"records_actual": 10, "sources_actual": 9, "matches_revision": true},
  "reconciliation": {"checks": 20, "all_pass": true},
  "deliverables": {"corpus": "corpus.csv", "yearly": "yearly.csv", "...": "共 16 类"},
  "gaps": [], "needs_review": [], "uncertainty_notes": []
}
```

正式字段以 `/input/case.json` 的 `output_contract` 为准，逐字段原样落实。

## 关键判据（创新点）

1. **趋势复算**：主张的 start/end_count 必须等于 yearly 表对应年计数；direction 由计数推出；
   emerging 要求起点为 0。`basis=no_preprint` 自动与 all 口径对比，方向翻转 ⇒ basis_sensitive，
   未注明即 FAIL。
2. **波动 vs 拐点**：单年跳变幅度 ≥ max(2, 0.5×前值) 只是候选，次年同向延续才标 inflection_candidate。
3. **appear 反漂移**：主题在事件年前已有产出 ⇒ 不是新兴主题（术语换说法拦截）。
4. **decline 统计支撑**：事件年后产出 < 年前；无先前产出 ⇒ FAIL（不得臆断衰退）。
5. **代表作口径**：每阶段 ≥1 篇；理由只提被引 ⇒ pure_citation_ranking FAIL；
   first_method 必须有"首次/first/we propose"逐字证据；语料标记首创未入选 ⇒ recovery 登记。
6. **空白排除证据链**：scope（来源+时间窗+检索词）内**每条记录**必须处置（support 或 excluded+理由），
   脚本自动找漏网记录；repeated_open ≥2 不同记录；conflict_open 双方逐字证据齐全且未裁决。
7. **前瞻协议**：frozen_before_run + screening_log 全覆盖 + rule_id 在协议内 + amendments 留痕。
8. **有界提案**：正则拦截「全局完备/全球新颖/已完成实验/实验已验证」类越界主张。

## 异常与退出码

| 退出码 | 含义 |
|---|---|
| 0 | 全部断言通过 |
| 1 | 有阻断项，或空输入（empty_input 不得报 ALL PASS） |
| 2 | 输入不可用（文件缺失/JSON 损坏） |
| 3 | 能力不可用（依赖缺失，降级人工清点） |

空语料/年份缺失/口径非法/同名异义/术语漂移/引文不命中/协议事后修改/证据冲突/文献量爆炸/
预算不足等 13 类处置见 SKILL.md §6。

## 实测记录（演示语料，示意数据非正式案例答案）

演示：锂金属负极枝晶抑制，9 来源/10 记录，2018-2024，三种 year_basis，
7 规范主题（含 baseline 同名异义拆分），4 演化事件，3 阶段 6 代表作，3 型空白，1 有界提案。

| 测试 | 结果 |
|---|---|
| 正例三器 | 全 PASS：20 项断言，20 个对账产物，blocking=0 |
| 口径敏感性 | t3 主张 all=flat / no_preprint=falling 被自动检出，已注明 ⇒ recovery 登记 |
| 坏例趋势 | 编造计数（claimed=9,table=2）+ 引文不命中 + 敏感未注明 ⇒ 全检出，退出 1 |
| 坏例演化 | 术语漂移当新兴（appear_but_prior_output:tp_sei:2）+ 臆断衰退（decline_without_prior_output）⇒ 检出 |
| 坏例代表作 | 纯被引排序 + 年份跨阶段（2022!in[2018,2019]）⇒ 检出 |
| 坏例空白/协议/提案 | 单记录冒充 repeated_open + 未冻结 + 漏筛 2 条 + 幻影规则 + 越界主张「全球首次发现/实验已验证」⇒ 全检出 |
| 空输入 | 三器均 empty_input 退出 1，不报 ALL PASS |
| 坏输入 | 缺失文件退出 2 |
| 可复现 | PYTHONHASHSEED=1 vs 999：20 产物 SHA256 完全一致 |

## 开发中修出的缺陷（真实记录）

1. 演示数据 g2 空白范围内 r03 未处置 ⇒ 审计器抓出 `in_scope_records_unhandled`，补排除登记（修数据不放宽判据）。
2. 语料标记 r08 方法首创但未入选代表作 ⇒ 长尾通道 recovery 抓出，补 st2 阶段 first_method 入选。
3. decline 坏例（主题从未出现却登记衰退）最初漏检 ⇒ 补 `decline_without_prior_output` / `decline_topic_never_appears` 判据。
4. decline 检查 before+after 重复遍历同一主题导致重复 issue ⇒ 改 `sorted(set(...))`。

## 复用方式

1. 换语料：按 README 契约准备 corpus.json / protocol.json / topics.json / representatives.json / gaps.json / proposals.json。
2. 三器命令行见各脚本 docstring；`--out` 指定产物目录。
3. 全部产物 CSV 可直接进 Excel/ pandas 复核；identity.json / evolution_summary.json / gap_summary.json 含 status_hint。
4. 确定性保证：集合遍历一律 sorted()，schema 槽位有序元组，跨进程跨哈希种子字节一致。

## 边界与不适用

- 不联网检索：语料以平台提供的真实文件为准；"空白"只在声明 scope 内成立，不外推全领域。
- 不主张全局完备性/新颖性/已完成实验（修订段明令，脚本强制）。
- 年份口径依赖记录元数据；口径缺失时阻断而非猜测。
- 主题归并规则由作者声明并留痕，脚本核验一致性，不自动语义聚类（避免不可复核的黑箱归并）。
