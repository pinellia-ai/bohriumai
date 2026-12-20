---
name: citation-fact-numeric-finding-audit
description: |
  引用与事实核验 Skill（第5期改造版）。对完整科学文本真实执行三器核验：
  引用支持四级判定（fully/partially/not_supported/unverifiable，主题相关≠完整支持，
  因果/全称过度推断检出）、数值与统计一致性（正文/表格/图注/摘要同指标同量纲对账，
  样本量/显著性矛盾检出）、typed findings 六类分型+严重度受控+证据逐字定位+
  四件套交付存在性核验。no forced or planted defect verdicts：每条结论指到具体
  原文位置，换人按记录复核可得同一批结论。
---

# Citation-Fact-Numeric-Finding Audit — 引用与事实核验（第5期改造版）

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
3. **组织方修订口径（Concrete source-bound audit，本题权威）**：
   - **Actual full scientific text replaces the legacy short audit excerpt**——对完整科学文本核验，不是短摘录。
   - Each task has its own concrete review facets, **typed findings** and evidence/revision requirements。
   - **No forced or planted defect verdicts**——不得为凑数硬判缺陷；每条 finding 须有原文证据定位，
     无问题如实输出空清单，不植入假缺陷。
   - Scientific source and original 16 rubric unchanged; new cases require a matching comparison。
4. **事实依据**：实际输入文件与原论文是事实依据；读实际文件不从标签假设来源内容；
   不依据错误领域标签补造数据；材料外事实标 unverifiable，**绝不凭空补结论**。
5. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/result.json` + 四件套文件。
6. **尽早落盘**：先写最小可用 result.json（status=partial）再增强。
7. **预算**：64 模型请求 / 900 秒 / 16384 token。引用清单/数值对账/分级核验全部脚本化。

## 1. 用途与本题三判据对策

判断做对与否看三件事：**每条结论能指到具体原文位置；判定与引文语义一致；
换一个人按记录复核能得到同一批结论**。

| 题面要求 | 本 Skill 对策 | 可复核产物 |
|---|---|---|
| 引用是否支持结论 | 四级判定逐条有逐字证据；因果/全称过度推断检出；主题相关≠完整支持 | support_audit.csv（S1-S8） |
| 事实来源可靠/证据定位 | loc 页/段可复算；claim 词面锚定定位段；孤儿/未引用对账 | support_summary.json |
| 数值与统计一致性 | 同指标同量纲跨位置对账；样本量/显著性矛盾检出；冲突须登记 | numeric_audit.csv（N1-N6） |
| typed findings 六类分型 | category/severity/kind/status 受控枚举；严重度与类型匹配 | finding_audit.csv（F1-F8） |
| 四件套交付 | findings/raw_outputs/run_log/scoring_sheet 存在性核验；评分表三列逐条核过 | finding_summary.json |
| 不硬凑缺陷 | confirmed 须证据逐字命中原文；needs_review 须 reason；无问题输出空清单 | 三器 blocking 对账 |

## 2. 输入识别（Step 0 续）

1. `ls /input/` 确认：论文文件（PDF/文本）、参考文献材料、被引内容（cited_texts）、事实核对源。
2. 记录材料形态：有文本层 PDF 直接抽取；扫描件先 OCR（标注置信度）；纯文本直接进流程。
3. 读 case.json：paragraphs（para/page/role/src）、tables、references、cited_texts、output_contract。

## 3. 工作流程（三器流水线，全部脚本真实执行）

### Step 1 引用清单 + 参考文献表 + 四级支持判定
- 脚本从正文抽取全部文内引用（编号式 [n]/作者-年份式），清单行数=标记总数（S1 对账）。
- 孤儿引用（正文引了表中无）/未引用条目（表中列了正文未引）分别列出（S2 计数对账）。
- 逐条判定 fully_supported/partially_supported/not_supported/unverifiable：
  证据=被引内容原文短句逐字（S5）；**因果论断但引文无因果⇒causal_overclaim；
  全称论断但引文无全称范围⇒scope_overclaim**（S6）；被引内容不在材料内⇒unverifiable+missing_reason（S5）。
- `python3 "$SKILL_DIR/scripts/citation_support_audit.py" --case case.json --review review.json --out work/`

### Step 2 数值与统计一致性
- 指标锚提取：数字前回溯找真实名词（跳过功能词 was/reached/after）；
  **编号锚（Table 1/Fig. 2/[3]）排除**；**单位/倍率锚（1 C/5 nm/25°C）用后置单位**防错挂前句名词。
- 同指标**同量纲分桶**（% 只与 % 比，裸数字只与裸数字比）跨角色对照；
  冲突须登记 numeric_audit（漏登检出 N2）；loc_pair 双方+detail 数值双方+severity（N3）。
- 样本量 n= 跨位置一致（N4）；p 值与显著/不显著词面同向（N5）。
- `python3 "$SKILL_DIR/scripts/numeric_consistency_audit.py" --case ... --review ... --out work/`

### Step 3 typed findings 分级 + 四件套交付
- 六类分型：fact_verification/citation_support/method_design/statistical_reporting/argument_chain/academic_norms。
- 四分类型：factual_error/insufficient_evidence/normative_issue/advisory；
  严重度 critical/major/minor/suggestion；**advisory 不得 critical/major；factual_error 不得降 suggestion**。
- confirmed 须 evidence_quote 逐字命中原文且落到定位段（F2）；needs_review 须 review_reason（F4）；
  unverifiable 须 missing_reason；critical/major 须 suggestion（F6）。
- 四件套存在性核验（--deliverables-dir）；评分表正确性/完整性/可复现性三列∈[0,1]+checked_by 签注（F8）。
- `python3 "$SKILL_DIR/scripts/finding_severity_audit.py" --case ... --review ... --out work/ --deliverables-dir output/`

### Step 4 汇总输出
- 三器 summary 全 blocking=0 才声称 success；有阻断如实 partial 并登记 gaps。
- 无问题如实输出空 findings（不硬凑）；待复核条目标 needs_review 不凭空补结论。

## 4. 输出契约（contract 缺失时的兜底结构）

```json
{
  "case_id": "<原样>",
  "task": "citation_fact_verification",
  "status": "success | partial | failed",
  "citation_inventory": {"in_text_total":5,"matched":4,"orphans":1,"unreferenced":1},
  "verifications": [{"cite_id":"c1","loc":{"page":1,"paragraph":1},"claim":"论断","ref":"[1]",
    "verdict":"not_supported","evidence_quote":"被引内容逐字短句","comparison":"比对说明",
    "suggestion":"修改建议","missing_reason":null}],
  "numeric_audit": [{"loc_pair":["para1(abstract)","table:T1"],"detail":"92% vs 88% 不一致","severity":"major"}],
  "findings": [{"finding_id":"f1","category":"statistical_reporting","severity":"major",
    "kind":"factual_error","status":"confirmed","loc":{"page":1,"paragraph":1},
    "evidence_quote":"原文逐字","basis":"判断依据","suggestion":"修改建议","review_reason":null}],
  "deliverables": {"findings":"findings.json","raw_outputs":["citations.csv","refs.csv","numeric_audit.csv"],
                   "run_log":"run_log.md","scoring_sheet":"scoring_sheet.csv"},
  "scoring_sheet": [{"item":"findings","correctness":1.0,"completeness":1.0,"reproducibility":1.0,
                     "checked_by":"script:finding_severity_audit"}],
  "stats": {"fully_supported":2,"partially":0,"not_supported":2,"unverifiable":1},
  "needs_review": [], "gaps": [], "uncertainty_notes": [], "changes": []
}
```

硬性要求：引用清单行数=正文标记总数（脚本验收）；四级判定逐条有逐字证据；
四件套文件全部真实存在于 /app/output；unverifiable 不猜；no planted defect verdicts。

## 5. 异常处理

| 情况 | 处置 | 退出码 |
|---|---|---|
| 原文/核验记录全空 | EMPTY_INPUT 如实登记 | 1 |
| case.json 损坏/NaN/缺失 | INPUT_UNUSABLE，status=failed | 2 |
| 被引内容不在材料内 | unverifiable+missing_reason，不猜 | — |
| 无文本层 | OCR+置信度标注 | — |
| 参考文献区解析不全 | 部分交付+gaps 说明 | — |
| 无法确认的条目 | needs_review+review_reason，不凭空补结论 | — |
| 无问题 | 如实输出空 findings，不硬凑缺陷 | — |
| 预算不足 | Step 1（清单与匹配）优先落盘 partial | — |

## 6. 自查清单

1. [ ] output_contract 全字段覆盖、case_id 原样？
2. [ ] 引用清单与正文标记数对账？孤儿/未引用计数一致？
3. [ ] 四级判定逐条有逐字证据？因果/全称过度推断检出？related≠supported？
4. [ ] 数值对账同指标同量纲？编号/单位锚正确？冲突全登记？样本量/显著性一致？
5. [ ] findings 六类分型+四分类型+严重度受控？严重度与类型匹配？
6. [ ] confirmed 证据逐字命中定位段？needs_review/unverifiable 有 reason？
7. [ ] 四件套齐全且真实存在？评分表三列逐条核过签注？
8. [ ] 无 planted defect verdicts？无问题输出空清单？
9. [ ] 三器 blocking=0 才 success？gaps/uncertainty 诚实？

## 7. 效率约束

预算 64 请求 / 900 秒 / 16384 token。引用抽取/数值对账/分级核验全部脚本化（三器合计 <2 秒）；
模型只负责四级判定的语义比对与 finding 依据撰写，计数/对账/定位核验一律脚本产出。

## 8. 本地实测记录（自造演示数据，非正式案例答案）

演示：钠离子电池层状氧化物正极论文 6 段（摘要/正文×3/图注/结论）+ 2 表格 + 4 参考文献 + 被引内容；
真实冲突：摘要 92% vs 表1 88%（retention）、n=120 vs n=150（样本量）、因果论断但引文仅相关、
全称结论超引文范围、孤儿引用 [9]、未引用条目 [4]。

- 正例三器全 PASS：引用 marks=5 refs=4 verifications=5 pass=5 blocking=0；
  数值 metrics=9 conflicts=1 entries=2 blocking=0（92% vs 88% 已登记）；
  发现 findings=6 pass=6 needs_review=1 blocking=0（四件套存在性核验通过）。合计 **6 个对账产物**。
- 坏例全检出退 1：引用 blocking=5（计数 7≠5/因果过度推断判 fully/证据非逐字/定位错段/unverifiable 无 reason）；
  数值 blocking=5（retention 冲突漏登/loc_pair 单端/detail 单值/severity 空/样本量不一致）；
  发现 blocking=9（类别 grammar 越界/advisory+critical 错配/证据不在原文/major 无建议/待复核无 reason/
  四件套 run_log+raw_outputs 缺失/评分未签注/评分 1.5 超范围）。
- 空输入×3 退 1；NaN JSON 退 2；缺失文件退 2。
- 跨哈希种子 PYTHONHASHSEED=1 vs 999：**6 产物 SHA256 完全一致**。
- v2 复现验证（scripts/make_demo.py 生成演示材料）：三器正例全 rc=0（引用 pass=4 blocking=0 /
  数值 blocking=0 / 发现 pass=3 blocking=0）；坏例计数谎报与过度推断判 fully 均 rc=1 检出。
  **实测驱动修复 1 处**：孤儿对账口径分裂（cited_in_text 存 "[n]" 带 vs ref_ids 存裸 "n"，
  差集恒全量误判孤儿）→ 统一裸编号口径 + S4/S5 兼容 "[3]"/"3" 两种 ref 写法，正例 blocking 7→0。
  经验：**集合差集对账两侧必须同一表示域**；演示复现命令见 SUBMISSION「好效果」。
- 实测驱动修复 3 处（数值锚提取）：①编号锚 Table 1/Fig. 2 被当测量指标→METRIC_STOP 排除；
  ②功能词 was/reached/after 错挂指标锚→回溯跳过功能词找真实名词+量纲分桶（% 只与 % 比）；
  ③倍率 1 C 的锚错挂前句 cycles 致 1 vs 150 误报→单位/倍率后置锚（unit:c）；
  引用编号 [3]/[9] 内数字整体跳过。经验：**数值对账的指标锚须排除编号/功能词/单位倍率，
  且同量纲分桶比较，否则跨句错挂必然误报**。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。
