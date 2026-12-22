---
name: frontier-trend-evidence-audit
description: |
  研究前沿与趋势分析（本期修订口径：9 真实来源/10 记录、前瞻性筛选协议、精确来源证据、有界提案）。
  捆绑三个可运行审计脚本：年度口径与趋势主张复算（波动/拐点区分、预印本口径敏感性）、
  主题演化与代表作覆盖（术语漂移不得当新兴、纯被引排序拦截、长尾方法首创通道）、
  研究空白排除证据链与前瞻协议冻结核验（"没检索到"不算空白）。
  每条结论回链逐字证据，计数断言全部脚本验收，材料不足诚实降级，绝不虚构。
---

# 研究前沿与趋势分析 — 证据审计版 Skill（p5 v1）

## 运行时第一步：定位 Skill 包（**必做，否则脚本调用必然 FileNotFound**）

Skill 包被安装到独立目录（例如 `/skills/weekly-skill`），
**当前工作目录通常不是包目录**，因此直接写 scripts/xxx.py 这样的相对路径会失败。

先确定包根 `SKILL_DIR` = 本 SKILL.md 所在目录：

```bash
# 按序查找包根（含本 SKILL.md 与 scripts/ 的目录）
for d in . ./skill ./skills/* /skills/weekly-skill ..; do
  [ -f "$d/SKILL.md" ] && SKILL_DIR="$(cd "$d" && pwd)" && break
done
echo "$SKILL_DIR"
```

之后**所有脚本一律用绝对路径调用**（包根与 scripts/ 下都有同名入口，二者等价）：

```bash
python3 "$SKILL_DIR/scripts/<脚本名>.py" <参数...>
python3 "$SKILL_DIR/<脚本名>.py" <参数...>      # 等价
```

本文档后续示例中的 `$SKILL_DIR` 均指上面确定的包根。

## 0. 运行契约（最高优先）

1. **Step 0 必做**：读 `/input/case.json` 的 `output_contract`——result.json 的字段名与嵌套结构**逐字段原样落实**，一个不缺；`case_id` 从 case.json 原样读取，禁止自造。
2. 过程文件写 `/app/work/`；最终产物写 `/app/output/`（含 result.json 与全部对账产物）。
3. 只依据 `/input/` 实际文件执行；先 `ls /input/` 再读真实内容，不依据标签猜测材料。
4. 预算 64 请求 / 900 秒 / 单响应 16384 token：**先落盘最小可用 result.json（status=partial），再逐步增强**；中断也有诚实部分产物。
5. 不虚构数据、文献、实验状态；材料外内容标 `unverifiable/gap`。

## 1. 输入口径（本期组织方修订，硬约束）

本期为**具体多来源研究案例**（Organizer-authorized repair）：

1. **9 个真实来源 / 10 条记录**。来源数与记录数可以不等（一个来源可含多条记录）。以实际文件为准；实际不符时**不得硬套口径**，在 `uncertainty_notes` 登记差异。旧占位/原生群体是**不同输入身份**，不得混用其统计。
2. **具体领域研究问题**：研究问题必须落到具体对象/尺度/条件，不得写成"XX 领域综述"式空泛题。
3. **前瞻性筛选/检索协议**：纳排规则必须在执行筛选**之前**冻结（`frozen_before_run=true`）；事后修改必须登记 amendments（时间+理由）。每条记录都要有 screening_log 处置（include/exclude + 规则 ID + 理由），漏筛=FAIL。
4. **精确来源证据**：每条趋势/演化/代表作/空白/提案主张都要有记录内**逐字引文**，脚本回核字符串命中；引文不命中=FAIL，不得 paraphrase 冒充。
5. **有界提案与约束场景**：提案必须显式 claims（主张范围）+ constraints（不主张什么）。**不得主张全局完备性、全球新颖性、已完成实验**——脚本正则拦截，命中即 FAIL。
6. 原始公开 16 项评分口径不变。

## 2. 质量四问 → 可执行判据（本题核心）

题面明言：不看整理了多少篇、画了多少图，看四件事。本 Skill 把四问各绑定一个审计器：

| 题面四问 | 审计器 | 拦截的题面点名误判 |
|---|---|---|
| 趋势是否由可核对的年度分布支撑 | `corpus_year_audit.py` | 把检索前几条当"前沿"；把关键词热度当"趋势" |
| 演化是否说清"什么时候、因为什么变化" | `topic_evolution_audit.py` | 把术语换说法当"新兴主题"（appear 反漂移检查） |
| 代表作是否覆盖各阶段且口径可说明 | `topic_evolution_audit.py` | 把被引最高当"代表作"（纯被引排序 FAIL + 长尾首创通道） |
| 空白是否有排除证据而不是检索遗漏 | `gap_protocol_audit.py` | 把"没检索到"当"研究空白"（范围内记录逐条处置） |

## 3. 执行流水线（真实执行，逐步留痕）

### Step 1 语料清点与身份核验（corpus.json → corpus.csv / identity.json）
登记全部记录 `{record_id, source_id, title, year, year_basis, topics, text, locator}`。
- `year_basis` 三态必填：`online`（在线发表）/ `print`（见刊）/ `preprint`（预印本）。
- 身份核验：实际来源数/记录数 vs 修订口径 9/10，不符登记 recovery 不硬套。
- record_id 重复、source_id 缺失、年份非法 → 阻断。

### Step 2 前瞻协议冻结 + 逐条筛选（protocol.json → screening_log.csv）
先写协议（研究问题/来源范围/时间窗/检索词/纳入/排除），`frozen_before_run=true`，再逐条 screening_log。
验收：log 覆盖全部记录、无幻影记录、decision 只有 include/exclude、rule_id 必须在协议规则表内。

### Step 3 年度统计与趋势主张复算（yearly.csv / yearly_by_basis.csv / inflections.csv / trend_audit.csv）
```
python3 "$SKILL_DIR/scripts/corpus_year_audit.py" --corpus corpus.json --claims trend_claims.json \
    --sources /input/<材料目录> --out /app/work
```
- 每条趋势主张：direction ∈ rising/falling/flat/emerging，window 两端计数**必须能在 yearly 表复算**，方向必须由计数推出（emerging 要求起点为 0）。
- **波动 vs 拐点**：单年跳变且幅度 ≥ max(2, 0.5×前值) 只是候选；次年同向延续才标 `inflection_candidate`，否则 `single_year_fluctuation`。年份不连续不判拐点。
- **口径敏感性**：`basis=no_preprint` 的主张自动与 all 口径对比，方向翻转 ⇒ `basis_sensitive`，主张必须 `basis_sensitivity_noted=true` 否则 FAIL。

### Step 4 主题归并与演化事件（topic_yearly.csv / evolution_audit.csv）
```
python3 "$SKILL_DIR/scripts/topic_evolution_audit.py" --corpus corpus.json --topics topics.json \
    --reps representatives.json --sources /input/<材料目录> --out /app/work
```
- canonical 主题表 + aliases 归并；别名冲突（一词映射两主题）→ 阻断。
- **同名异义**（如 baseline=对照电池/基线模型）必须 homonyms 显式拆分，surface 不得同时是单一别名。
- 事件五型：appear/merge/split/decline/drift。merge 须 ≥2 before；split 须 ≥2 after；drift 须新旧词面+同一实体证据。
- **appear 反漂移**：主题在事件年之前已有产出 ⇒ 不是新兴，FAIL（`appear_but_prior_output`）。
- **decline 统计支撑**：事件年后产出必须少于年前；无先前产出/从未出现 ⇒ FAIL。
- 证据年份不得晚于事件年份（"因为什么变化"须有当时或更早依据）。

### Step 5 代表作选取（rep_coverage.csv / rep_audit.csv）
- 阶段划分 stages（窗口不重叠语义由作者说明），**每阶段 ≥1 篇**，缺覆盖=FAIL。
- criterion ∈ first_method/milestone/synthesis/other；入选年份必须落在阶段窗口内。
- **纯被引排序拦截**：理由只提被引/引用数而无首创/里程碑/综合/覆盖依据 ⇒ FAIL。
- `first_method` 主张必须有"首次/首创/first/we propose"类**逐字证据**。
- **长尾通道**：语料标记 first_method 却未入选 ⇒ recovery 登记，须说明排除理由（不静默遗漏方法首创）。

### Step 6 研究空白 + 有界提案（gap_audit.csv / gap_exclusions.csv / proposal_audit.csv）
```
python3 "$SKILL_DIR/scripts/gap_protocol_audit.py" --corpus corpus.json --gaps gaps.json \
    --protocol protocol.json --proposals proposals.json --out /app/work
```
空白三型各有硬判据：
- `repeated_open`：≥2 条**不同记录**逐字提出该问题且未解决；
- `method_failure`：必须给 `object_or_scale`（对象/尺度限定）+ 失效逐字证据；
- `conflict_open`：pro/con 双方逐字证据都在，且不得标 resolved。
**排除证据链（本题创新落点）**：每个空白必须给 scope（来源集合+时间窗+检索词）+ exclusion_criteria + 范围内**每条记录**的处置（support 或 excluded_records+理由）。脚本自动算出范围内未处置记录，有一条漏网 ⇒ FAIL。"没检索到"从此无法冒充空白。
提案：claims+constraints 必填；正则拦截"全局完备/全球新颖/已完成实验"类越界主张。

### Step 7 汇总交付
把全部 CSV/JSON 对账产物移入 `/app/output/`，写 result.json（§4），run_log.md 记录每步真实命令/输入/输出摘要/计数。

## 4. 输出契约

result.json 顶层必须包含 case.json `output_contract` 的**全部字段**（原样字段名），并追加：

```json
{
  "case_id": "<从 /input/case.json 原样读取>",
  "status": "success | partial | failed",
  "identity": {"records_actual": 10, "sources_actual": 9, "matches_revision": true},
  "deliverables": {
    "corpus": "corpus.csv", "yearly": "yearly.csv", "yearly_by_basis": "yearly_by_basis.csv",
    "inflections": "inflections.csv", "trend_audit": "trend_audit.csv",
    "topic_yearly": "topic_yearly.csv", "evolution_audit": "evolution_audit.csv",
    "rep_coverage": "rep_coverage.csv", "rep_audit": "rep_audit.csv",
    "gap_audit": "gap_audit.csv", "gap_exclusions": "gap_exclusions.csv",
    "protocol_audit": "protocol_audit.csv", "screening_log": "screening_log.csv",
    "proposal_audit": "proposal_audit.csv",
    "reconciliation": ["year_reconciliation.csv", "topic_reconciliation.csv", "gap_reconciliation.csv"],
    "run_log": "run_log.md"
  },
  "reconciliation": {"checks": 20, "all_pass": true},
  "gaps": [], "needs_review": [], "uncertainty_notes": []
}
```

（示意结构；正式字段以 output_contract 为准，上述为追加的对账与诚实性字段。）

## 5. 数字门槛（交付前必须全部通过）

1. 身份：records/sources 实际数已登记；与 9/10 口径不符时差异显式记录。
2. yearly 合计 + year_unknown 数 = 记录总数；by_basis 合计 = yearly 合计。
3. 每条趋势主张的 start/end_count 与 yearly 表复算一致；方向由计数推出。
4. 口径敏感主张 100% 注明；拐点候选有次年延续证据。
5. 主题归属全部经别名归一，无 unmapped；topic_yearly 合计 = 归属总数。
6. appear 事件 0 个反漂移违规；decline 事件 100% 有统计支撑。
7. 每阶段代表作 ≥1；纯被引排序入选 0 个；first_method 主张 100% 有首创逐字证据。
8. screening_log 覆盖全部记录，无幻影；rule_id 全部在协议内；协议 frozen_before_run=true。
9. 每个空白范围内记录处置率 100%；repeated_open ≥2 不同记录；conflict_open 双方证据齐全。
10. 提案 claims/constraints 齐全，越界主张 0 个。
11. 三张 reconciliation.csv 全 PASS（或 FAIL 已显式登记且 status=partial）。

任一门槛未过：能修则修；不能修则在 gaps/needs_review 显式登记并把 status 降为 partial，**不得带病宣称 success**。

## 6. 异常处理

| 情况 | 处置 |
|---|---|
| 检索为空/语料 0 记录 | `status_hint=empty_input`，退出 1；一切趋势/演化/空白结论不成立，不得报 ALL PASS |
| 实际来源/记录数 ≠ 9/10 | 以实际文件为准，identity.json 登记差异（recovery），不硬套不虚构 |
| 年份缺失 | 记录标 year_unknown，不参与趋势统计，corpus.csv 留痕 |
| year_basis 缺失/非法 | 阻断；补齐口径后重跑（在线/见刊/预印本对结论影响必须可核） |
| 主题严重歧义（同名异义） | homonyms 显式拆分；未拆分而静默合并 ⇒ alias_collision/homonym FAIL |
| 术语漂移被当新兴 | appear_but_prior_output 拦截；改登记 drift 事件并给同一实体证据 |
| 证据互相冲突 | conflict_open 双方逐字登记，不擅自裁决；标 needs_review |
| 引文不命中原文 | quote_not_verbatim FAIL；回原文重摘，不得 paraphrase 冒充逐字 |
| 协议事后修改 | amendments 登记时间+理由；未登记 ⇒ not_frozen FAIL |
| 文献量爆炸 | 先落盘身份+年度统计（机械步骤脚本化），主张审计分批增量 |
| 脚本/依赖不可用 | 降级为逐条人工清点并在 run_log 说明口径；退出码 3 表示能力不可用，不虚构脚本输出 |
| 输入文件缺失/JSON 损坏 | 退出码 2（输入不可用），result.json 标 failed 并列明缺失文件 |
| 预算不足 | 按 Step 顺序优先落盘已完成产物，status=partial 列明未完成步骤 |

## 7. 自查清单

1. [ ] output_contract 全部字段逐字段落实？case_id 原样？
2. [ ] 身份核验：9 来源/10 记录口径差异已登记（或一致）？
3. [ ] 协议 frozen_before_run？screening_log 全覆盖、规则 ID 全部在协议内？
4. [ ] 每条趋势主张数字可复算、方向由计数推出？口径敏感已注明？
5. [ ] 拐点 vs 波动区分有次年延续证据？
6. [ ] appear 事件无反漂移违规？drift 有新旧词面+同一实体证据？同名异义已拆分？
7. [ ] decline 有统计支撑（tail < head）？证据年份不晚于事件年？
8. [ ] 每阶段代表作覆盖？无纯被引排序？first_method 有首创逐字证据？长尾未入选已说明？
9. [ ] 每个空白有 scope+排除条件+范围内记录 100% 处置？repeated_open ≥2 记录？conflict 双方齐全？
10. [ ] 提案 claims/constraints 齐全？无"全局完备/全球新颖/已完成实验"越界主张？
11. [ ] 三张 reconciliation.csv 全 PASS（或 FAIL 显式登记 + partial）？
12. [ ] run_log.md 记录真实命令与输出？status 诚实？

## 8. 效率约束

- 计数/复算/回核一律脚本执行（scripts/ 已捆绑，纯 Python3 标准库，无第三方依赖），不手算大表。
- 单步产物落盘后再进下一步；同一文件重复读取用缓存摘要。
- 模型请求优先用于判定与写作（主题归并理由、代表作口径、空白陈述），机械抽取交给脚本。
- 9 来源/10 记录规模下三器全跑 <5 秒；预算主要留给证据摘取与结论写作。

## 9. 最小调用示例（示意，非正式结果）

输入：`/input/case.json`（含 output_contract）+ 本题材料（9 来源文件/10 记录）。
调用：按 §3 流水线 Step 1→7 执行 → `/app/output/result.json` + 16 类对账产物 + run_log.md。
示意输出片段：`{"case_id":"demo","status":"partial","identity":{"records_actual":10,"sources_actual":9,"matches_revision":true},"reconciliation":{"checks":20,"all_pass":true},"gaps":["示例缺口"]}`（仅示意接口，不是任何真实案例答案）。

## 附：捆绑脚本（scripts/，真实可运行，纯标准库）

**可复用资源 `schema/`（生态交付项）**：`input_schemas.json`（语料/主题词表/
趋势主张/研究空白四类输入结构约定，含 year_basis 三态口径、主题归并规则、
拐点判据、空白逐条处置规则）+ `schema/README.md`。按 schema 产出即可被
三器直接核验复算；主题词表与时间切片口径可作为其他文献计量工具的导入
格式复用。

- `scripts/corpus_year_audit.py` — 身份/年份口径/年度统计/波动拐点/趋势主张复算/口径敏感性
- `scripts/topic_evolution_audit.py` — 别名归并/同名异义/演化五型事件/代表作覆盖与口径
- `scripts/gap_protocol_audit.py` — 前瞻协议冻结/筛选日志/空白排除证据链/有界提案

退出码统一：0 全过 / 1 有阻断或空输入 / 2 输入不可用 / 3 能力不可用。
确定性：全部集合遍历 sorted()、schema 槽位有序元组；PYTHONHASHSEED 1 vs 999 实测全部产物字节一致。
用法与输出以脚本头部 docstring 为准；产物写入 --out 目录后移入 /app/output/。
本地实测（scripts/make_demo.py 一键复现，RAG 2019-2024 演示语料，9 来源/10 记录）：
正例三器全 PASS（corpus 2 claims 7 checks blocking=0 recovery=1 口径敏感性登记 /
topic 6 主题 4 事件 3 阶段 5 代表作 blocking=0 / gap 2 空白 1 提案 10 筛选 blocking=0）；
坏例三组全检出（corpus blocking=5 / topic blocking=7 / gap blocking=6 组 FAIL），
空输入退 1、坏 JSON 退 2。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。
