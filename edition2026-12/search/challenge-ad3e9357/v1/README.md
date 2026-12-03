# patent-number-family-claim-status-audit — 专利与技术文献检索（波尔产品周赛第 5 期 · search 赛道 · challenge-ad3e9357）

版本：edition2026-12 v1（2026-12-03）。历史最高分基线 67.67（attempt 92440，2026-11-20，零脚本文字框架）→ 本期按**组织方修订「Concrete patent source scope」**改造为三器可复算流水线。

## 1. 用途与组织方修订口径（权威）

技术查新/专利研究五问（保护什么/同族/有效性/同主题玩家/权限），对 finite 语料完成**号码规范化与族归并 → 权利要求版本定位与状态口径 → 主题发现与授权边界**三段可复算审计。

题面末尾内嵌修订段（原文）：

> ## Concrete patent source scope
> Actual finite6patent record corpus with3originalUSPTO facsimiles, actual scientific comparison papers, distinct number/topicqueries and source-located claim versions; currentofficiallegalstatus unknown, observedlinks not exhaustivefamilies/equalclaimscope, WOmergedOCRboundary retained. Original16modelrubric unchanged.

落点解读（逐条对应脚本判据）：

| 修订条款 | 本 Skill 落实 | 核验器 |
|---|---|---|
| finite 6 专利语料 + 3 份 USPTO 传真 | claim_versions 带 source_file（传真路径）；语料 digest 锁定 | C1/C5 |
| 真实科学对比论文 | is_comparison_paper 须语料 comparison_paper 标记，冒标检出 | T3 |
| distinct number/topic queries | 号码/主题双查询分离留档，缺任一类阻断；主题式≥两类组合可解释 | T1 |
| source-located claim versions | 解读须 record_id+version_id+claim_no 三元组命中；引文逐字命中该版本该条号 | C1–C3 |
| current official legal status unknown | current_official_status 必须=unknown；快照状态 snapshot_only+日期+受控依据；滞后说明 | C6/C7 |
| observed links not exhaustive families | family_completeness=observed_links_only；声称穷尽阻断 | N6 |
| not equal claim scope | claims_equal_scope=true 阻断；同族差异逐件说明 | C8 |
| WO merged OCR boundary retained | ocr_merged 记录须 boundary_note；当清洁文本引用阻断；解读带 ocr_caveat | N7/C5 |

## 2. 与历史基线的差异（失分点诊断 → 逐条改造）

基线 SKILL.md 5191 字节 + README 2522 字节，**零脚本**：「族归并与要素匹配脚本化」是文字承诺无脚本；「q1 引权利要求条号」「snapshot_only 标记」「权限 unknown 不编造」全靠模型自觉，无核验器。基线对修订段六项硬口径（版本定位/双查询/当前状态 unknown/非穷尽/不等同/OCR 边界）均无判据。

| # | 基线病灶 | 本期改造 |
|---|---|---|
| 1 | 号码类型混用无核验（公开号/授权号/申请号） | number_type 受控+登记号==源字段规范化值，混用检出 |
| 2 | 规范化无复算 | raw→normalized 脚本复算（含千分位逗号），可逆映射 CSV 留痕 |
| 3 | 族归并「按族标识/优先权号」无复核 | basis 受控（priority_link/family_id_field）；优先权交集脚本复核；关键词命中≠同族；单件不成族 |
| 4 | 无族口径/穷尽边界 | family_scope（simple/extended）显式；observed_links_only 强制 |
| 5 | 权利要求解读无版本定位 | source-located 三元组+引文逐字+特征词面锚（说明书越界检出） |
| 6 | 法律状态「标 snapshot_only」无核验 | snapshot_only+ISO 日期+受控依据（转载页阻断）+无字段不编造 |
| 7 | 无当前官方状态口径 | current_official_status=unknown 强制+滞后说明+人工核验建议 |
| 8 | 无同族范围等同边界 | claims_equal_scope 阻断+差异逐件说明 |
| 9 | WO OCR 边界无登记 | boundary_note 保留+清洁文本引用阻断+ocr_caveat |
| 10 | 主题检索「关键词丢进通用搜索」 | 双查询分离+主题式≥两类组合（要素/IPC/CPC/申请人/布尔）+intent/日期/源回链 |
| 11 | 同主题匹配无依据核验 | 逐条要素重合+引摘要原文（词面交集<80% 检出错挂） |
| 12 | 权限「逐条登记」无分级降级 | 绿/黄/红受控+受限源不得标绿+红源降级方案+受限原文不展示 |
| 13 | 无覆盖率口径 | finite_corpus_only 强制；live_search_claimed 阻断 |
| 14 | 无确定性保证 | sorted() 遍历；跨哈希种子 10 产物 SHA256 一致（实测） |

## 3. 触发语句示例

- 「这件专利保护什么、同族还有谁、现在是否有效、同主题谁在做、我有权展示哪些」
- 「专利查新：号码/主题双查询，权利要求按 USPTO 传真版本定位，法律状态快照口径」
- 「patent family 归并 + claim scope 比对 + 授权边界绿黄红分级」

## 4. 输入清单与缺失处置

| 输入 | 来源 | 缺失处置 |
|---|---|---|
| case.json（output_contract/case_id/patent_records/literature_records/sources/claim_versions） | /input/case.json | contract 缺失→SKILL §5 兜底+uncertainty |
| task.md 与 USPTO 传真文件 | /input/ | 读实际文件，不从标签假设内容 |
| patent_normalized.json | Agent 产出（/app/work/） | 空输入→退 1 |
| claim_analysis.json | Agent 产出 | 同上 |
| search_report.json | Agent 产出 | 同上 |

## 5. 调用步骤

1. Step 0 读契约与输入；技术要素表；语料 digest；落盘最小 result.json（partial）。
2. 号码规范化+族归并→patent_normalized.json→跑器 1，阻断修复重跑。
3. 权利要求解读（版本+条号+逐字引文+特征分解）+状态登记→claim_analysis.json→跑器 2。
4. 双查询+同主题发现+授权分级→search_report.json→跑器 3。
5. 汇总 result.json 五问齐备；status 诚实定级；自查清单逐项过。

## 6. 捆绑脚本用法表（全部已本地实测跑通，纯 Python3 标准库）

| 脚本 | 字节 | 判据 | 用法 | 产物 |
|---|---|---|---|---|
| scripts/patent_number_family_audit.py | 10685 | N1–N8：号码类型受控/规范化复算/类型-字段一致/日期口径/全覆盖/族依据+优先权交集/口径显式/observed_links_only/OCR 边界 | `--case case.json --normalized patent_normalized.json --out OUTDIR` | number_normalization_map.csv + family_register.csv + number_family_summary.json |
| scripts/claim_scope_status_audit.py | 10841 | C1–C8：版本定位/条号真实/引文逐字/特征不越界/来源文件/状态快照口径+受控依据+不编造/当前官方 unknown/同族不等同 | `--case ... --claims claim_analysis.json --out OUTDIR` | claim_analysis_ledger.csv + legal_status_register.csv + claim_status_summary.json |
| scripts/topic_landscape_rights_audit.py | 13004 | T1–T8：双查询分离/主题式可解释/要素依据引摘要/对比论文真实/授权分级+红源降级/受限原文不展示/覆盖口径/命中对账/无结果如实 | `--case ... --search search_report.json --out OUTDIR` | query_ledger.csv + landscape_register.csv + rights_grade_register.csv + topic_rights_summary.json |

退出码分层（三器一致）：**0**=全部通过；**1**=有阻断或空输入；**2**=输入不可用（JSON 坏/NaN/文件缺失）；**3**=能力不可用。blocking_issues>0 时 result.json 不得声称 success。

## 7. 判定枚举表

- 号码类型：publication / application / grant / priority
- 族依据：priority_link / family_id_field（keyword_match 非法）；族口径：simple / extended；完备性：observed_links_only（唯一合法）
- 权利要求类型：independent / dependent；状态：granted / expired / withdrawn / rejected / pending / unknown
- 状态依据：snapshot_field / uspto_facsimile / official_register_excerpt（repost_blog 等非法）
- 查询类型：number / topic（两类都须留档）；记录类型：patent / literature
- 许可分级：green / yellow / red；红源降级：no_display / no_upload / metadata_only / escalate
- 覆盖口径：finite_corpus_only / observed_links_only；current_official_status：unknown（唯一合法）

## 8. 正反例实测记录（自造演示数据，非正式案例答案）

演示集：模拟钙钛矿太阳能电池封装查新语料——6 专利（p1 US10123456B2 授权/p2 US20190123456A1 公开/p3 EP3456789A1/p4 WO2019123456A1 OCR 合并/p5 CN109876543A 独立/p6 US11234567B2 关键词命中但优先权不同）+2 文献（L1 对比论文/L2 综述）+3 源（S1 USPTO green/S2 开放库 green/S3 商业受限 red）+3 份 claim 版本（USPTO 传真×2+WO OCR×1）。F1 族=共同优先权 US62/500,111 的 p1–p4（extended，observed_links_only）；p6 优先权 US62/700,222 无交集不归并。引文由脚本从源文本真实截取并 assert 命中。

| 测试 | 结果 |
|---|---|
| 正例器 1 | records=6 numbers=20 families=1 members=4 blocking=0 recovery=1（PCT 号形态升级人工确认） |
| 正例器 2 | versions=3 analyses=4 statuses=6 blocking=0 |
| 正例器 3 | queries=4 kinds=[number,topic] landscape=4 sources=3 rights=3 blocking=0 |
| 坏例号码族侧 | blocking=8 退 1：公开号当授权号、规范化丢 kind code、p5 漏登记、p6 无交集硬归并、keyword_match 单件族、声称穷尽、OCR 当清洁文本 |
| 坏例权利要求侧 | blocking=11 退 1：版本错挂、引文杜撰、说明书特征越界×2、p2 编造 granted、转载页依据、snapshot_only=false、当前状态 confirmed_active、滞后说明缺、同族等同+差异说明缺 |
| 坏例主题权限侧 | blocking=11 退 1：缺号码查询、单词串主题式、命中 99≠6、依据错挂、L2 冒标对比论文、类型错标+重复、红源标绿、S2 漏登记、全球穷尽+实时声称、无结果未说明 |
| 空输入×3 | 退 1（EMPTY_INPUT 如实） |
| NaN JSON / 缺失文件 | 退 2（INPUT_UNUSABLE 分层） |
| 跨哈希种子 1 vs 999 | 10 产物 SHA256 完全一致 |

坏例埋点一律按 record_id/number_id/analysis_id/query_id 字典定位，不硬编码索引。

## 9. 实测驱动缺陷修复清单（1+1 处）

1. **号码规范化正则漏千分位逗号**：US 10,123,456 B2 形态（美式千分位）规范化后残留逗号，演示 assert 失败暴露 → 字符类补 `,`（脚本与演示生成器同步修复），正例 20 号码全部复算一致。经验：**号码规范化须覆盖真实著录形态（空格/点/斜杠/连字符/千分位逗号），用真实形态 assert 自检**。
2. **claim 台账产物段冗余初稿代码**：引文核验列初稿含恒真表达式 → 清理为逐条真实判定（版本+条号定位后逐字比对），台账 verbatim/NOT_VERBATIM 列可信。

## 10. 输出契约速览

result.json 必含（output_contract 优先，缺失时兜底）：case_id 原样 / task / status / corpus_digest / tech_elements / q1_protection（版本+条号+逐字引文+特征）/ q2_family（依据+口径+observed_links_only）/ q3_status（snapshot_only+日期+受控依据）/ current_official_status=unknown / q4_landscape（要素依据+对比论文标记）/ q5_rights（分级+降级）/ queries（双查询留档）/ ocr_boundaries / field_conflicts / coverage_claim=finite_corpus_only / gaps / uncertainty_notes / changes。

## 11. 异常速查

| 情况 | 处置 |
|---|---|
| 权利要求文本缺失 | no_data 如实，不猜测保护范围 |
| 版本定位失败 | 阻断，不引用不明版本 |
| 族字段缺失 | 优先权交集复核；无依据不归并 |
| PCT/非常规号码 | recovery 人工确认格式 |
| 状态字段缺失 | unknown+no_data，不编造 |
| 转载页状态 | 不得当登记依据 |
| 红源受限 | metadata_only 降级，原文不展示不上传 |
| 查询无结果/权限失败 | no_result_note 如实 |
| WO OCR 边界 | boundary_note+ocr_caveat，人工对照传真 |
| 空语料/坏 JSON | 退 1/退 2 分层 |
| 预算不足 | Q1/Q4 优先 partial |

## 12. 复用与生态

- 三器纯标准库（json/csv/re/os），无第三方依赖；可独立用于任何「finite 专利语料+传真版本+许可分级」的离线查新审计。
- 号码规范化器（norm_number）可单独复用于著录项清洗；优先权交集复核可复用于族归并质检。
- 演示生成器 p5/data/demo_ad3e9357/make_demo.py 可复现正反例（明示模拟语料）。
- 台账 CSV（号码映射/族谱/权利要求/状态/查询/同主题/权限）可直接给研发情报人工复核。

## 13. 边界声明

不做实时联网检索/全球覆盖/穷尽同族声称；当前官方法律状态 unknown，快照状态仅时点参考，决策前人工回官方库核验；observed links 不构成等同权利要求范围；不做侵权判定/自由实施分析/专利价值评估，不替代法律意见；不绕过付费墙/不上传受限数据/不展示受限库原文；特征与依据核验为词面锚定非深层语义，中英跨语言语义重合须人工确认；WO OCR 边界文本须人工对照传真。演示数据为模拟语料，正式运行以 /input/case.json 为准。

## 14. 版本与维护

- edition2026-12 v1：三器流水线+10 对账产物+修订六项硬口径（版本定位/双查询/当前状态 unknown/非穷尽/不等同/OCR 边界）。
- 维护：号码形态/状态枚举/分级枚举扩展时须同步三器与 README；实测记录以可复算输出为准。
