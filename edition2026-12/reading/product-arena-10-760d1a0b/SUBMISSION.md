# SUBMISSION｜文献知识图谱构建（证据绑定版）

赛题：`product-arena-10-760d1a0b`（Reading 15 · Knowledge Graphs）

## 好任务

**面向的任务**：从两篇独立真实论文文本构建证据绑定的知识图谱——实体逐个绑定
本篇 `source_id` + 组织方 JATS `paragraph_id` + 原文短引，关系类型/方向/适用条件
与原文一致，跨篇合并必须给同一性证据，最后至少 3 个查询在真实邻接表上执行。
输入是 `corpus-manifest.json` / `material.json` / `primary-material.json` /
`secondary-material.json`（+ 原 JATS 留供核对）；产出是实体审计 CSV、证据索引、
对齐审计、冲突登记、边审计、查询结果、图谱导出与 result.json。

**为什么值得做**：KG 构建 Agent 的高频失败是「图谱看起来漂亮，但查无实据」：
实体是模型常识补全的、定位给了 PDF 页码而非 JATS 段落 ID、共现被当成因果、
通用术语重合（都叫 baseline）就跨篇合并、两篇的数值被合成一个结论。
这些错误逐条人眼复核极慢——本题把题面四问（抽得准/连得对/对得齐/查得到回得去）
全部做成**可执行判据**，三个审计脚本硬拦截，Agent 只做语义裁定。

**明确不处理**：正文已线性化、无图像像素/补充附件/底层数据——**不推断其中数值**；
根 DOI / title / authors 属于第一篇，不套到第二篇；同篇多种文件格式不算跨篇
证据（按 DOI 判跨篇）。材料外内容标 `unverifiable`/`gap`，不虚构文献。

## 好作品

**分工**：程序做词面命中/定位合规/合并依据/图查询的确定性核验，Agent 只做
实体类型判定、关系方向与条件、合并依据选择、冲突理由写作。

| 文件 | 职责 |
|---|---|
| `SKILL.md` | 运行契约 + 输入口径 + 四问对策表 + 六步流水线 + 数字门槛 + §5.5 实测输入契约 + 异常表 + 自查 |
| `scripts/entity_evidence_audit.py` | 实体真实性（词面命中）/ JATS 定位合规（PDF 页码硬阻断）/ 九级引文判定 / finding 支撑短引成分覆盖 |
| `scripts/cross_paper_align.py` | 合并依据核验 / 通用术语错并拦截（中心词判定）/ 假跨篇识别 / 冲突登记 / 重复节点处置 |
| `scripts/relation_query_audit.py` | 关系证据审计（因果词/比较词/跨篇 condition）/ 五类真实图查询 / 增量编号核验 / nodes/edges/graph 导出 |

**主要判断规则**

- **抽得准**：实体名必须在本篇真实词面出现（容忍大小写/线性化/括号缩写）；
  九级引文判定中 truncated（右边界截断）/ wrong_paragraph（段落错位）/
  paraphrase（词覆盖 ≥0.80 但非逐字，转述冒充原文）为阻断项。
- **连得对**：关系白名单 10 类 + 方向 + 适用条件；`causes` 需原文明确因果词、
  `improves/compared_with` 需比较词，共现线索词不构成因果；跨篇边必须给
  condition（不同论文的条件/样本/数值不得合成一个结论）；transcribed/inferred
  分级并须给来源/依据。
- **对得齐**：合并依据四类，`surface_variant` 只适用于同篇；通用术语表命中且
  跨篇 → 阻断，**词组按中心词判定**（pristine baseline 与 descriptor baseline
  不得合并）；声称 same_identifier 时引文里必须有可核对标识（DOI/GSE/PDB…）；
  同名不同对象登记 `keep_separate` + 理由 + 双方逐字证据。
- **查得到、回得去**：查询全部在**真实邻接表**上执行（neighbors/type_filter/
  condition_filter/BFS path/evidence_lookup），每条结果附
  `edge_id:source_id#paragraph_id` 证据定位；`expect_min=0` 是预期无结果的
  合法查询（判 expected_no_relation 而非召回失败）。
- **脚本输入契约（实测坑，§5.5 全表）**：entities.json 是**顶层数组**且单证据
  平铺在实体顶层（包外壳/数组传 quote 都会崩）；edges 端点字段是 **head/tail
  或 from/to**（用 source/target → 端点空 → 误报自环）；type_filter 按**关系
  类型**过滤（params.relation），不是实体类型。

## 好效果

**实际做过的验证**（纯标准库，无第三方依赖，三脚本 + 自造两篇式语料/实体/
合并/冲突/边/查询输入；全部来自自造样例实测，非官方基准分数）：

- **实体审计正例**：自造 material.json（两篇段落，source_id + paragraph_id +
  text 三键齐全）+ 顶层数组 entities.json（locator/quote/certainty=direct 平铺）→
  rc0、all_pass=true（词面命中、定位合规、引文判定通过）。
- **对齐审计正例+拦截**：merge 登记后缺 conflicts.json →
  `conflicts_registered_present` FAIL（expected=1 actual=0）正确报出；
  补同名冲突登记（keep_separate + 理由 + 双方证据）→ rc0、all_pass=true。
- **关系审计正例**：边用 head/tail 字段 + condition 必填 + type_filter 传
  params.relation → rc0、all_pass=true（查询在有效边子图真实执行、结果带证据定位）。
- **坏例拦截（契约错误模式）**：`{"entities":[...]}` 外壳报「必须为可解析 JSON
  数组」；evidence 数组传 quote 报 AttributeError（脚本按字符串处理）；edges 用
  source/target 报「端点不存在 + 自环」；material 段落缺 paragraph_id 报
  「段落索引建不起来」——全部与 §5.5 契约表一致，验证了契约文档与脚本行为对齐。
- **诚实边界**：空输入（实体/边/合并全空）→ 退出 1 且 `status_hint=empty_input`，
  不报虚假 ALL PASS；意外零结果如实登记 recall_gap 不臆造；FAIL 行保留在 CSV
  不掩盖；status 与 evidence 强一致（有 FAIL 时不得宣称 success）。

**限制**：通用术语表为内置高频集合（XRD/DFT/Adam/baseline/dataset…），冷门
中心词需按中心词判定规则人工登记；引文判定的线性化容差针对行内公式/上下标
线性化形态，不覆盖图像公式；`expect_min=0` 查询的语义正确性（是否真的预期无
结果）属 Agent 语义裁定，脚本只保证执行与定位真实。

## v3 增补（2026-12-20）：make_demo 收编进包（SELFTEST_OUT 纪律）

演示生成器收编为 `scripts/make_demo.py`（产物走 SELFTEST_OUT/临时目录，
包内零二进制），收编版复测：good 三器 rc=0 全 PASS（21 实体 13 关系
2 合并 2 冲突 6 查询）；bad 三器 rc=1 全检出。最小调用示例随包交付。
