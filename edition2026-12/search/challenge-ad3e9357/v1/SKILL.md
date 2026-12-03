---
name: patent-number-family-claim-status-audit
description: |
  专利与技术文献检索 Skill（组织方修订口径：finite 6 专利记录语料 + 3 份 USPTO 原文传真
  + 真实科学对比论文；号码/主题双查询分离；source-located claim 版本；当前官方法律状态
  unknown；observed links 非穷尽同族/等同权利要求范围；WO 合并 OCR 边界保留）。
  三器流水线：专利号规范化与同族归并口径审计（公开/授权/申请号不混用、优先权链脚本复核、
  简单/扩展族口径显式）、权利要求版本定位与法律状态口径审计（引文逐字命中该版本该条号、
  特征不越界、状态 snapshot_only、当前官方状态必须 unknown）、主题检索式/同主题发现/
  授权边界审计（双查询留档、要素重合引摘要原文、绿/黄/红分级+红源降级、受限原文不展示）。
---

# Patent Number-Family-Claim-Status Audit — 专利与技术文献检索 Skill

## 0. 运行时硬性契约（评分相关，优先级最高，逐条执行）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段。它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；contract 缺失时按本文件 §5 结构输出并在 uncertainty_notes 登记。
2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。
3. **组织方修订（本题权威口径，题面末尾「Concrete patent source scope」段）**：
   - 语料=**finite 6 专利记录 + 3 份 USPTO 原文传真 + 真实科学对比论文**（actual scientific comparison papers）；
   - **号码查询与主题查询分离**（distinct number/topic queries），各自留档检索式/来源/查询日期；
   - 权利要求解读须 **source-located claim versions**——定位到具体来源文件+版本+条号，引文逐字命中该版本原文；
   - **current official legal status unknown**——当前官方法律状态未知，整体声明 unknown，快照状态标 snapshot_only+快照日期，不得声称实时有效性；
   - **observed links not exhaustive families/equal claim scope**——观察到的链接不构成穷尽同族，也不构成等同权利要求范围；族结论标 family_completeness=observed_links_only，同族成员权利要求差异逐件说明；
   - **WO merged OCR boundary retained**——WO 合并 OCR 边界保留登记，不得当清洁文本引用；
   - Original16 model rubric unchanged。
4. **离线/授权边界**：检索与核验仅依据组织方语料快照；**不声称实时联网检索、全球覆盖或最新性；不编造专利记录、法律状态、权利要求文本**；不绕过付费墙、不上传受限数据、不对外展示受限库原文。
5. **事实依据**：实际输入文件是事实依据；不依据错误的领域标签补造数据。
6. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/`（台账 CSV/审计 JSON + result.json）。
7. **尽早落盘**：先写最小可用 result.json（status=partial）再增强；中断时已落盘内容诚实合法。
8. **预算**：64 模型请求 / 900 秒 / 16384 token。三器脚本化批处理，模型只做要素分解与异常裁决。
9. **交付物自检**：SKILL.md 与 README.md 一致，不一致以本节契约为准。

## 1. 用途与适用范围

技术查新/专利研究五问：① 保护什么（权利要求解读，版本定位）；② 同族关系（优先权链/成员/口径）；③ 有效性状态（快照口径，当前官方 unknown）；④ 同一技术主题还有谁（专利+技术文献分型）；⑤ 访问与展示权限（绿/黄/红分级+降级）。

**适用**：组织方 finite 专利语料+USPTO 传真+对比论文的离线查新；号码/主题双查询；字段口径冲突并列处理。
**不适用**（题面明确排除）：专利撰写、侵权判定、自由实施分析结论、专利价值评估；不替代专利律师或法律意见。

## 2. 输入识别（Step 0 续）

1. 读 `/input/case.json`：output_contract、case_id、research_question、`patent_records`（6 条：公开号/申请号/授权号/优先权号/日期/摘要/法律状态字段如有）、`literature_records`（对比论文标记）、`sources`（许可/受限标记/版本）、`claim_versions`（source_file+claims 原文，USPTO 传真对应）。
2. 读 task.md 与随附传真文件；**读实际文件而不是从标签假设内容**。
3. 语料 digest 锁定版本；权限信息逐源登记，不明标 unknown。

## 3. 三器流水线（全部捆绑脚本真实执行，纯 Python3 标准库）

### Step 1 号码与同族 — `scripts/patent_number_family_audit.py`（N1–N8）

```bash
python3 scripts/patent_number_family_audit.py --case /input/case.json \
  --normalized /app/work/patent_normalized.json --out /app/output/
```

- **N1 号码登记**：number_type 受控（publication/application/grant/priority）；raw 原值保留；规范化脚本复算（去空格/点/斜杠/连字符/千分位逗号+大写，国别码+编号+kind code），自报≠复算即阻断。
- **N2 类型-字段一致**：登记号必须等于源记录对应字段规范化值——**公开号与授权号混用检出**。
- **N3 日期口径**：filing_date/priority_date 各自 ISO 格式；申请日=优先权日须确认不静默混同（recovery）。
- **N4 全记录覆盖**：每条专利记录至少一个号码登记，漏登记检出。
- **N5 同族归并依据**：basis 须 priority_link 或 family_id_field——**关键词命中不构成同族**；声称优先权链则脚本复核成员优先权号交集，无交集阻断；单件不成族；一记录不得跨族重复归并；family_scope（simple/extended）显式。
- **N6 observed links 非穷尽**：family_completeness 必须=observed_links_only，声称穷尽即阻断。
- **N7 WO OCR 边界**：ocr_merged 记录须登记 boundary_note；treated_as_clean_text=true 即阻断。
- **N8 产物**：number_normalization_map.csv（raw→normalized 可逆映射）+ family_register.csv + number_family_summary.json。
- PCT 申请号等非常规形态 → recovery 升级人工确认，不静默判错。

### Step 2 权利要求与法律状态 — `scripts/claim_scope_status_audit.py`（C1–C8）

```bash
python3 scripts/claim_scope_status_audit.py --case /input/case.json \
  --claims /app/work/claim_analysis.json --out /app/output/
```

- **C1 版本定位**：每条解读须 record_id+version_id+claim_no 三元组命中语料 claim_versions——**source-located**，版本未知即阻断。
- **C2 条号真实+类型一致**：claim_no 存在于该版本；独立/从属类型与源一致。
- **C3 引文逐字**：quote 规范化空白后必须在该版本该条号原文内——版本错挂/杜撰检出。
- **C4 特征不越界**：每个技术特征词面须大部分（>66%）在该条权利要求原文内——**说明书实施例当权利要求特征检出**。
- **C5 来源文件**：claim 版本须有 source_file（USPTO 传真路径）；OCR 边界版本解读须带 ocr_caveat（recovery）。
- **C6 法律状态口径**：status 受控枚举；snapshot_only=true+快照日期 ISO；basis 受控（snapshot_field/uspto_facsimile/official_register_excerpt）——**转载页面/二手聚合站不得当登记依据**；source_locator 非空；**源记录无状态字段却给确定状态=编造，阻断**。
- **C7 当前官方状态**：current_official_status 必须=unknown（修订明确）；status_lag_note 说明滞后风险与人工回官方库核验建议。
- **C8 同族范围不等同**：claims_equal_scope=true 即阻断；scope_difference_note 逐件说明差异或标未核验。
- 产物：claim_analysis_ledger.csv（引文核验列逐条真实判定）+ legal_status_register.csv + claim_status_summary.json。

### Step 3 主题发现与授权边界 — `scripts/topic_landscape_rights_audit.py`（T1–T8）

```bash
python3 scripts/topic_landscape_rights_audit.py --case /input/case.json \
  --search /app/work/search_report.json --out /app/output/
```

- **T1 双查询分离**：number 与 topic 两类查询都须留档（缺任一类阻断）；query_id 唯一；检索式非空；主题式须**要素/分类号（IPC/CPC 正则）/申请人/布尔至少两类组合**——单词串不算可解释检索式；intent/query_date/source_id 回链真实源。
- **T2 同主题依据**：逐条 overlap_elements 非空；basis_quote 引摘要/标题原文（词面交集<80% 检出错挂/杜撰）；type 与语料一致（专利/文献分型）；重合要素与主题要素词面无交集 → recovery 人工确认语义关联。
- **T3 对比论文真实**：is_comparison_paper 须语料 comparison_paper 标记——普通文献冒标对比论文检出。
- **T4 授权分级**：逐源许可登记（漏源阻断）；grade 绿/黄/红受控；**受限源不得标绿**；红源须降级方案（no_display/no_upload/metadata_only/escalate）；黄/红源须 display_scope。
- **T5 受限原文不展示**：受限源记录的引文出现在交付物且非 metadata_only → 阻断。
- **T6 覆盖口径**：coverage_claim=finite_corpus_only（或 observed_links_only）；live_search_claimed=true 阻断。
- **T7 命中对账**：hits 逐条真实在语料；hit_count 自报≠重算阻断。
- **T8 无结果如实**：零命中查询须 no_result_note（权限失败/降级原因）。
- 产物：query_ledger.csv + landscape_register.csv + rights_grade_register.csv + topic_rights_summary.json。

**三器退出码分层**：0=全部通过；1=有阻断或空输入；2=输入不可用（JSON 坏/NaN/文件缺失）；3=能力不可用。blocking_issues>0 时 result.json 不得声称检索核验完成，status=partial 并列出阻断项。

## 4. 工作流程（Agent 执行序）

1. Step 0 读契约与输入（§0/§2），落盘最小 result.json（partial）。
2. 技术要素表（结构/方法/用途）——查新比对基准；语料 digest。
3. 号码规范化登记+同族归并（优先权链依据）→ 写 patent_normalized.json → 跑器 1，阻断修复后重跑。
4. 权利要求解读（版本+条号定位，引文真实截取，特征分解不越界）+法律状态登记（快照口径）→ 写 claim_analysis.json → 跑器 2。
5. 号码/主题双查询留档+同主题发现（要素重合引摘要）+授权分级 → 写 search_report.json → 跑器 3。
6. 汇总 result.json（§5），五问各有结论或如实 no_data；status 按三器结果诚实定级。
7. 自查清单（§7）逐项过，落盘 /app/output/。

## 5. 输出契约（output_contract 缺失时的兜底结构）

```json
{
  "case_id": "<原样>",
  "task": "patent_tech_search",
  "status": "success | partial | failed",
  "corpus_digest": "<脚本对语料重算的 SHA256>",
  "tech_elements": {"structure": ["..."], "method": ["..."], "use": ["..."]},
  "q1_protection": [{"record_id": "p1", "version_id": "v_uspto_fac1", "claim_no": 1, "features": ["..."], "quote": "<原文逐字>", "source_locator": "facsimiles/... claim 1"}],
  "q2_family": [{"family_id": "F1", "members": ["p1", "p2", "p3", "p4"], "basis": "priority_link", "family_scope": "extended", "family_completeness": "observed_links_only"}],
  "q3_status": [{"record_id": "p1", "status": "granted", "snapshot_only": true, "snapshot_date": "2024-06-01", "basis": "snapshot_field", "no_data": false}],
  "current_official_status": "unknown",
  "q4_landscape": [{"record_id": "L1", "type": "literature", "is_comparison_paper": true, "overlap_elements": ["..."], "basis_quote": "<摘要原文>"}],
  "q5_rights": [{"source_id": "S3", "license": "commercial_subscription", "grade": "red", "degradation_plan": "metadata_only"}],
  "queries": [{"query_id": "Q1", "kind": "number", "expression": "...", "query_date": "...", "hits": ["..."]}],
  "ocr_boundaries": [{"record_id": "p4", "boundary_note": "WO 合并 OCR 边界保留"}],
  "field_conflicts": [], "coverage_claim": "finite_corpus_only",
  "gaps": [], "uncertainty_notes": ["法律状态为快照时点口径，当前官方状态 unknown，决策前须人工回官方库核验"],
  "changes": []
}
```

硬性要求：五问齐备或如实 no_data；q1 版本+条号定位引文逐字；q2 优先权依据+observed_links_only；q3 snapshot_only+当前官方 unknown；q4 逐条要素依据；q5 逐源分级+红源降级；不声称穷尽/实时/等同范围。

## 6. 异常处理

| 情况 | 处置 | 退出码/状态 |
|---|---|---|
| 权利要求文本缺失 | Q1 登记无法解读，不猜测保护范围 | no_data |
| claim 版本定位失败 | 阻断登记，不得引用不明版本 | 1 |
| 族字段缺失 | 优先权号交集复核；无依据不归并，标 inferred+uncertainty | recovery/1 |
| PCT/非常规号码形态 | recovery 升级人工确认格式 | recovery |
| 法律状态字段缺失 | status=unknown+no_data，不编造 | 0（如实） |
| 转载页/二手聚合站状态 | 不得当登记依据，阻断 | 1 |
| 受限库（红源） | metadata_only 降级，原文不展示不上传 | 降级留痕 |
| 权限查询失败/无结果 | no_result_note 如实登记 | 0（如实） |
| WO OCR 合并边界 | boundary_note 保留+ocr_caveat，不当清洁文本 | 1 若忽略 |
| 空语料/坏 JSON/缺失文件 | EMPTY_INPUT/INPUT_UNUSABLE 分层 | 1/2 |
| 预算不足 | Q1/Q4（查新核心）优先，partial 落盘 | partial |

## 7. 自查清单

1. [ ] output_contract 全部字段原样落实？case_id 原样？
2. [ ] 号码类型不混用（公开/授权/申请/优先权各自字段）？规范化可逆映射留痕？
3. [ ] 同族归并有优先权链/族标识依据（关键词命中≠同族）？交集脚本复核？
4. [ ] family_scope 显式+observed_links_only（不声称穷尽）？
5. [ ] WO OCR 边界登记保留，未当清洁文本引用？
6. [ ] 权利要求解读版本+条号定位？引文逐字命中？特征不越界（说明书≠权利要求）？
7. [ ] 法律状态 snapshot_only+快照日期+受控依据？无字段不编造？
8. [ ] current_official_status=unknown+滞后说明+人工核验建议？
9. [ ] 同族权利要求范围未声称等同？差异逐件说明？
10. [ ] 号码/主题双查询分离留档？主题式可解释（≥两类组合）？
11. [ ] 同主题逐条要素依据引摘要原文？对比论文语料真实标记？
12. [ ] 逐源许可分级？红源降级？受限原文未展示？
13. [ ] coverage_claim=finite_corpus_only？未声称实时/全球？
14. [ ] 三器退出码与 status 诚实对应？产物落 /app/output/？跨重复运行字节一致？

## 8. 效率约束与本地实测记录

预算 64 请求 / 900 秒：三器批处理（6 专利+2 文献演示集三器合计 <1 秒），模型只做要素分解与裁决。集合遍历一律 sorted()，同输入跨哈希种子产物字节一致。

**本地实测（自造演示数据 p5/data/demo_ad3e9357/，模拟钙钛矿封装查新语料，非真实专利/论文，非正式案例答案）**：
- 正例三器全 PASS：号码族 `records=6 numbers=20 families=1 members=4 blocking=0 recovery=1`（PCT/US2018/050111 非常规形态升级人工确认，非阻断）；权利要求状态 `versions=3 analyses=4 statuses=6 blocking=0`；主题权限 `queries=4 kinds=[number,topic] landscape=4 sources=3 rights=3 blocking=0`。合计 **10 个对账产物**。
- 坏例全检出退 1：号码族侧 blocking=8（公开号当授权号 number_type_field_mismatch、规范化丢 kind code、p5 漏号码登记、p6 优先权无交集硬归并 F1、keyword_match 单件成族 F2、声称穷尽、OCR 边界当清洁文本）；权利要求侧 blocking=11（版本错挂 claim_version_unknown、引文杜撰 not_verbatim、说明书特征越界×2、p2 无字段编造 granted、转载页依据、snapshot_only=false、当前状态声称 confirmed_active、滞后说明缺失、同族范围等同+差异说明缺失）；主题权限侧 blocking=11（缺号码查询、主题式单词串、命中数 99≠6、依据错挂、L2 冒标对比论文、p6 类型错标+重复、红源标绿、S2 漏登记、声称全球穷尽+实时、无结果未说明）。
- 空输入×3 退 1；NaN JSON 退 2；缺失文件退 2。
- 跨哈希种子 PYTHONHASHSEED=1 vs 999：10 产物 SHA256 完全一致。
- 实测驱动修复 1 处：号码规范化正则漏千分位逗号（US 10,123,456 B2 带逗号形态），演示 assert 失败暴露 → 规范化字符类补 `,`，脚本与演示生成器同步修复，正例 20 号码全部复算一致。另清理 claim 台账产物段一处冗余初稿代码（引文核验列改为逐条真实判定）。

## 9. 边界声明

- 本 Skill 处理 **finite 语料离线查新**，不声称实时联网检索、全球覆盖、穷尽同族或最新法律状态。
- 当前官方法律状态 unknown（修订明确）；快照状态仅供时点参考，研发决策前须人工回 USPTO/EPO 官方登记库核验。
- observed links 不构成等同权利要求范围；同族成员保护范围逐件比对，不推断等同。
- 不做侵权判定/自由实施分析/专利价值评估，不替代法律意见。
- 不绕过付费墙、不上传受限数据、不展示受限库原文；红源 metadata_only 降级。
- 特征/依据核验为词面锚定（非深层语义），中文摘要与英文要素的语义重合须人工确认（recovery 提示）。
- WO OCR 合并边界文本引用须带警示并人工对照传真。
- 演示数据为模拟语料，非真实专利/论文；正式运行以 /input/case.json 为准。
