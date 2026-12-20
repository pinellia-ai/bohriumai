---
name: systematic-review-protocol-prisma-quality-audit
description: |
  系统性文献综述 Skill（第5期改造版）。五环节全核验：检索式留档（库/字段/布尔/
  同义词/时间/语言+每段意图）、纳排协议前瞻冻结（v1 先于筛选，中途放宽须版本+重判）、
  两轮筛选 PRISMA 计数脚本重算对账（逐条排除理由+标准号+判定人）、质量评价五维
  锚定原文+推导规则+影响结论、证据综合三层回链+冲突并列+空白由纳入集边界推导+
  有界提案。换人拿同样输入和记录可复跑基本一致的纳入集与结论。
---

# Systematic Review Protocol-PRISMA-Quality Audit — 系统性文献综述（第5期改造版）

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

## 0. 运行时硬性契约（评分相关，优先级最高，逐条执行）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段。
   它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；
   contract 缺失时按本文件 §4 结构输出并在 uncertainty_notes 登记。
2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。
3. **组织方修订口径（与 f8fb8bda/073af7d3 共用，本题权威）**：
   - 9 actual sources/10 records、concrete domain research questions、
     **prospective screening/search protocols**（前瞻协议）、exact-source evidence、
     explicit bounded proposal/constraint scenarios。
   - Original public 16 rubric unchanged。**Neither global completeness/novelty nor
     completed experiments are claimed**（不声称全球完备/新颖/已完成实验）。
   - Old placeholder/native populations are a different input identity。
4. **事实依据**：实际输入文件与原论文是事实依据；读实际文件不从标签假设来源内容；
   不依据错误领域标签补造数据；不编造检索命中/记录/引用。
5. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/result.json`。
6. **尽早落盘**：先写最小可用 result.json（status=partial）再增强。
7. **预算**：64 模型请求 / 900 秒 / 16384 token。协议与计数流先行；筛选批处理；综合最后组装。

## 1. 用途与本题三判据对策

判断做对与否看三件事：**纳入与排除的每一篇都有可查的理由；综述中每条论断能回链到具体证据；
换一个人拿着同样的输入和记录能复跑出基本一致的纳入集与结论**。

| 五环节 | 本 Skill 对策 | 可复核产物 |
|---|---|---|
| 检索式 | PICO 四要素+每条检索式 source/query/fields/time/language/intent+布尔/同义词 | protocol_audit.csv（Q1-Q7） |
| 纳排标准 | 条款化 id/kind/rule+版本化+**前瞻冻结**+中途变更须重判+优先级 | protocol_summary.json |
| 筛选记录 | 两轮逐条 decision/criteria/reason/judged_by+**PRISMA 计数脚本重算对账**+守恒 | screening_audit.csv（R1-R8） |
| 质量评价 | 五维 grades+逐维 quote 锚定全文+overall 推导规则+影响结论 | quality_audit.csv（G1-G8） |
| 可复核综合 | 证据表可比字段+论断三层回链+冲突并列+空白由纳入边界+有界提案+corpus_digest | quality_summary.json |

## 2. 输入识别（Step 0 续）

1. 读 `/input/case.json`：output_contract、case_id、research_question、records（题录/全文/版本/fixture）。
2. 协议前置：纳排标准 v1 版本化并 frozen_before_screening 后才开始筛选。
3. 语料盘点：记录数、全文可得性、版本链、重复导出 fixture。

## 3. 工作流程（三器流水线，全部脚本真实执行）

### Step 1 问题结构化 + 检索留档 + 纳排协议
- PICO 四要素（population/intervention/comparison/outcome）齐备。
- 检索式每条留档 source/query/fields/time_range/language/intent；query 须有 AND/OR/NOT 或同义词
  （防退化成一个关键词串）。
- 纳排条款化（id/kind∈inclusion|exclusion/rule）；criteria_version+frozen_before_screening；
  中途变更须 from/to_version+rejudged_records+reason；筛选引用标准号须真实存在。
- `python3 "$SKILL_DIR/scripts/search_protocol_audit.py" --case case.json --review review.json --out work/`

### Step 2 两轮筛选 + PRISMA 计数对账
- 题录轮（标题/摘要）+全文轮（对题录纳入者读全文）；逐条 decision/criteria/reason/judged_by。
- **PRISMA 计数流脚本重算**：identified→deduped（去重同一性 DOI/标题指纹）→title_screened_in→
  fulltext_in→included；reported≠recount 检出；全文轮纳入+排除=题录轮纳入（守恒）。
- 排除须标准号+理由；全文纳入须 basis_loc 锚定原文；全文缺失须 degraded_reason 降级声明；
  题录纳入者须进全文轮（漏轮检出）；included_set 与全文轮 included 重算一致。
- `python3 "$SKILL_DIR/scripts/screening_prisma_audit.py" --case ... --review ... --out work/`

### Step 3 质量评价 + 证据综合
- 质量评价覆盖纳入集（不漏评/不评非纳入）；五维（design/sample/control/statistics/bias）
  grades∈high|medium|low；**逐维 basis.quote 锚定全文**（不是一句"质量较高"）；
  overall 须推导规则；influence_on_synthesis 说明等级如何影响结论。
- 证据表可比字段（design/n/key_result/conditions/quality）；key_result 数字须在被引全文数字池。
- 综合论断三层（material_fact/inference/undetermined）+回链证据表 papers；inference 须 basis；
  undetermined 须 missing；conflict 须并列双方 conflict_sides≥2；禁则配否定豁免。
- **空白由纳入集边界推导**（"纳入研究均未覆盖 X"），不把"没检索到"当空白；
  bounded_proposal+constraints（有界提案）。
- 复跑要素：corpus_digest（输入身份锁定）+protocol_version+steps。
- `python3 "$SKILL_DIR/scripts/quality_synthesis_audit.py" --case ... --review ... --out work/`

### Step 4 汇总输出
- 三器 summary 全 blocking=0 才声称 success；有阻断如实 partial 并登记 gaps。
- 离线快照口径声明非实时检索；全文缺失降级；标准中途变更版本记录。

## 4. 输出契约（contract 缺失时的兜底结构）

```json
{
  "case_id": "<原样>",
  "task": "systematic_review",
  "status": "success | partial | failed",
  "protocol": {"question_structure":{"population":"...","intervention":"...","comparison":"...","outcome":"..."},
    "search_log":[{"source":"快照","query":"... AND ...","fields":["title","abstract"],
                   "time_range":"2015-2023","language":"en","synonyms":[],"intent":"..."}],
    "criteria":[{"id":"I1","kind":"inclusion","rule":"..."}],
    "criteria_version":"v1","frozen_before_screening":true,"criteria_priority":"E 优先于 I",
    "criteria_changes":[]},
  "prisma_counts": {"identified":10,"deduped":9,"title_screened_in":6,"fulltext_in":3,"included":3,"reconciled":true},
  "dedup_log": [{"kept":"r01","merged":["r10"],"key":"doi","fixture_note":"..."}],
  "screening_log": [{"paper":"r01","round":"title|fulltext","decision":"included|excluded",
    "criteria":"E2","reason":"...","judged_by":"reviewer-A","basis_loc":"...","degraded_reason":null}],
  "included_set": ["r01","r02","r06"],
  "quality": [{"paper":"r01","grades":{"design":"high","sample":"high","control":"high","statistics":"high","bias":"low"},
    "basis":{"design":{"quote":"全文逐字短句"}},"overall":"high","overall_rule":"五维全high⇒high",
    "influence_on_synthesis":"..."}],
  "evidence_table": [{"paper":"r01","design":"RCT","n":4744,"key_result":"HR 0.74","conditions":"...","quality":"high"}],
  "synthesis": {"themes":[{"topic":"...","verdict":"consistent|partial|conflict","papers":["r01"],
    "layer":"material_fact|inference|undetermined","note":"...","conflict_sides":[]}],
    "gaps":[{"gap":"纳入研究均未覆盖X","basis":"纳入集边界","bounded_proposal":"...","constraints":["..."]}]},
  "replay": {"corpus_digest":"<sha256>","protocol_version":"v1","steps":["..."]},
  "gaps": [], "uncertainty_notes": ["离线快照非实时检索"], "changes": []
}
```

硬性要求：prisma_counts 脚本重算对账；screening_log 逐条标准号+理由+判定人；
质量评价五维锚原文+推导规则；空白由纳入集边界推导；corpus_digest 锁定输入。

## 5. 异常处理

| 情况 | 处置 | 退出码 |
|---|---|---|
| 研究问题/语料/协议全空 | EMPTY_INPUT 如实登记 | 1 |
| case.json 损坏/NaN/缺失 | INPUT_UNUSABLE，status=failed | 2 |
| 全文缺失（仅题录） | 全文轮降级+degraded_reason 声明 | — |
| 标准中途变更 | 版本记录+重判受影响项 | — |
| 重复导出 fixture | 同 DOI 归并+fixture_note | — |
| 检索零命中 | 如实登记，不把"没检索到"当研究空白 | — |
| 预算不足 | 协议+筛选+对账优先落盘 partial | — |

## 6. 自查清单

1. [ ] output_contract 全字段覆盖、case_id 原样？
2. [ ] PICO 四要素？检索式留档+布尔/同义词+意图？
3. [ ] 纳排条款化+版本化+前瞻冻结？中途变更重判？标准号真实？
4. [ ] PRISMA 计数脚本重算对账？全文轮守恒？去重同一性？
5. [ ] 两轮筛选逐条理由+标准号+判定人？排除可查？漏轮检出？
6. [ ] 质量评价覆盖纳入集？五维锚原文？推导规则？影响结论？
7. [ ] 证据表可比字段？key_result 数字有据？论断三层回链？
8. [ ] 冲突并列双方？空白由纳入边界（非检索失败）？有界提案+约束？
9. [ ] corpus_digest 锁定输入？三器 blocking=0 才 success？
10. [ ] 不声称全球完备/新颖/已完成实验？离线快照声明？

## 7. 效率约束

预算 64 请求 / 900 秒 / 16384 token。协议与计数流先行；筛选批处理；
三器核验合计 <2 秒；模型只负责纳排判定/质量评级/综合论断撰写，
计数/对账/锚定核验一律脚本产出，不耗模型 token 做算术。

## 8. 本地实测记录（自造演示数据，非正式案例答案）

演示：SGLT2 抑制剂 HFrEF 心衰结局系统综述，10 记录/9 来源（r05 预印本+r06 正式版同 DOI
版本链；r10 重复导出 fixture；r09 HFpEF 全文缺失），7 纳排条款，2 检索式，
15 筛选记录（题录 9+全文 6），3 纳入（r01/r02/r06），3 质量评价，3 证据表，3 主题+1 空白。

- 正例三器全 PASS：协议 searches=2 criteria=7 version=v1 blocking=0；
  筛选 identified=10 deduped=9 title_in=6 fulltext_in=3 rows=15 pass=15 blocking=0；
  质量 included=3 quality=3 evidence=3 themes=3 gaps=1 blocking=0。合计 **6 个对账产物**。
- 坏例全检出退 1：协议 blocking=7（PICO 缺 outcome/检索式无布尔/无意图/未冻结/变更无重判无原因/幻影标准号 E99）；
  筛选 blocking=8（PRISMA identified 12≠10+included 5≠3/全文轮不守恒 r09/去重无同一性 r01-r08/
  排除无标准无理由/判定人缺失/题录纳入漏全文轮）；
  质量 blocking=9（漏评 r02/维度依据非逐字/无推导规则/证据数字 0.99 无据/论断无回链/
  空白来自没检索到/无界提案/无约束/digest 缺失）。
- 空输入×3 退 1；NaN JSON 退 2；缺失文件退 2。
- 跨哈希种子 PYTHONHASHSEED=1 vs 999：**6 产物 SHA256 完全一致**。
- 实测驱动修复 1 处（数据语义）：正例 theme3（HFpEF）原标 verdict=conflict 但 layer=undetermined
  且 conflict_sides=[]——conflict 须双方证据而 undetermined 是证据不足，语义互斥；
  HFpEF 在纳入集边界外无双方证据，改 verdict=partial（判据有效**修数据不放宽**）。
  经验：**verdict=conflict 与 layer=undetermined 互斥，冲突须有双方证据，边界外人群标 partial/undetermined**。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。
