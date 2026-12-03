# nanopub-granularity-evidence-provenance-audit

阅读14｜Nanopublication（product-arena-09-0e8befd4）第 5 期改造版 v1。
围绕题面四问「拆得细 / 对得上 / 追得回 / 读得懂」，把基线的文字要求变成 **3 个纯标准库审计器的可执行判据**，全部计数与判定真实产出 CSV/JSON 对账产物。

## 用途与触发

- 把论文段落拆成单一可判断真假的科研断言，绑定最小充分证据与原文位置，组装 assertion/provenance/publication_info 三层 nanopublication 结构并导出机器可读 JSON。
- 触发语句示例：「把这段结论拆成 nanopublication」「每条断言绑定证据和出处」「检查断言粒度/证据对齐/来源链」「导出可复核的三元组结构」。
- 允许聚焦子场景（断言拆解/证据绑定/来源元数据/质量检查/导出复核），不要求完整 Nanopublication 系统。

## 与基线（64.0 分包）的差异

| 基线病灶 | 本版改造 |
|---|---|
| 四问写成「立得住/连得上/改得动/查得清」，与本期题面「拆得细/对得上/追得回/读得懂」错配 | 逐问对齐本期题面，每问配可执行判据与专属审计器 |
| 仅 1 个 29 行通用对账器（reconcile.py），粒度/对齐/出处全靠模型手做 | 3 个本题专属审计器（G1-G8 / E1-E7 / P1-P6），共 21 类可复算判据 |
| 「复合句拆分并记录」无判据 | 长度≤220、≥2谓词+连接词⇒compound_not_split、split_from 条件词必须进 qualifiers |
| 「无证据标 unverifiable」无最小性/定位核验 | quote 逐字+char 切片/段落/页码至少一种可复算+≤400 字符+indirect 必带推理链+覆盖率 |
| 「作者/年份(材料内可得)」无据核验 | content 来源 authors/year/doi 逐个原文命中；missing 必须 null+reason；同论文元数据一致 |
| 无序列化校验 | 严格解析拒 NaN/Infinity、键 snake_case、标量字符串、round-trip 不变 |
| 无受控词表/字段字典/断言样例 | vocab_and_fields.json（15 关系+字段字典）+ assertion_samples.json（20 条样例） |

## 输出契约速览

result.json 含 case.json `output_contract` 全部字段（原样）+ case_id 原样 + status + deliverables + reconciliation（三器 blocking 计数）+ gaps/needs_review/uncertainty_notes。三器 blocking 合计>0 ⇒ status=partial，不得带病宣称 success。

## 捆绑脚本用法（全部已本地实测跑通）

| 脚本 | 调用 | 产物 | 判据 |
|---|---|---|---|
| assertion_granularity_audit.py | `--assertions assertions.json --out DIR` | granularity_audit.csv / granularity_summary.json / split_suggestions.json | G1 长度≤220；G2 复合句拆分；G3 逐字回核+数字不得凭空；G4 条件保留；G5 主体一致；G6 全称量词同范围；G7 np_id 唯一+词表；G8 置信度依据 |
| evidence_alignment_audit.py | `--evidence evidence.json --assertion-ids a01,a02,... --out DIR` | alignment_audit.csv / locator_verification.csv / alignment_summary.json / trim_suggestions.json | E1 quote 逐字；E2 定位复算（char/段落/页）；E3 最小充分≤400；E4 indirect 推理链；E5 冲突显式；E6 覆盖率 unbound=0；E7 evidence_id 唯一 |
| provenance_export_audit.py | `--nanopubs nanopubs.json --out DIR` | provenance_audit.csv / export_readability.csv / provenance_summary.json / version_recovery.json | P1 三层+五要素；P2 链路闭合+元数据一致；P3 元数据有据/missing 处置；P4 去重 merge_of；P5 机器可读 round-trip；P6 版本链 |

退出码分层：0 全过 / 1 有阻断或空输入（写 empty_input summary，不报 ALL PASS）/ 2 输入不可用（坏 JSON、文件缺失、NaN 严格解析拦截）。

## 关键判据设计（创新落点）

1. **全称量词同范围核验**：不是「原文别处有全称词」就放行——提取量词后 40 字符内的限定对象（scope），要求 scope 短语在证据中命中。坏例「All perovskite devices always degrade under any humidity」对证据「All stability tests were conducted in a controlled chamber」被正确拦截（scope=perovskite devices always 无对应）。
2. **定位可复算**：char_start/char_end 由 `source_text.index(quote)` 真实计算，审计器重切片比对，杜绝手数偏移；paragraph/page 索引包含性同验。
3. **最小充分性**：quote>400 字符⇒evidence_not_minimal；≥3 谓词小句⇒trim_suggestions 登记裁剪建议（recovery 不阻断）。
4. **直接 vs 间接**：kind=indirect 必带 inference_basis 推理链（如「接触角增大→疏水性增强→水分侵入减少，非直接观测」），原文明示 inferred 的机制不得标 direct。
5. **元数据三态**：content（逐个原文命中）/filename（注明依据）/missing（null+reason，填值即 FAIL），杜绝凭空补作者/年份/DOI。
6. **去重合并**：同(subject,relation,object)重复必须 merge_of 指向存在的 np_id，否则 duplicate_assertion_unmerged。

## 本地实测记录（自造演示数据，非正式案例答案）

演示领域：钙钛矿太阳能电池湿度稳定性（6 段原文含作者/年份/DOI 元数据句，random.seed(42) 固定）。

| 测试 | 结果 |
|---|---|
| 正例粒度审计 | assertions=6 pass=6 blocking=0 recovery=0，退出 0 |
| 正例对齐审计 | bindings=6 covered=6 unbound=0 blocking=0，退出 0 |
| 正例出处导出审计 | nanopubs=6 papers=1 blocking=0 recovery=0，退出 0 |
| 坏例粒度（整段塞字段/复合未拆/条件丢失/主体混淆/过宽/词表外/重复id） | blocking=11，退出 1，全部埋点检出 |
| 坏例对齐（篡改数字/定位错/整篇当证据/indirect无依据/无绑定） | blocking=9，退出 1，全部埋点检出 |
| 坏例出处（作者无据/年份无据/missing填值/元数据不一致/链路断/重复未合并） | blocking=14，退出 1，全部埋点检出 |
| 坏例导出（NaN/非snake键/嵌套标量） | 严格解析拦截 non_finite_constant:NaN，退出 2 |
| 空输入×3 | 均退出 1 + empty_input summary，不报 ALL PASS |
| 坏 JSON / 缺失文件 | 均退出 2 INPUT_UNUSABLE |
| 跨哈希种子（PYTHONHASHSEED=1 vs 999，每轮重生成演示） | 11 产物 SHA256 完全一致 |

正例合计 18 项检查（6+6+6）、11 个对账产物。

## 实测暴露并修复的缺陷（2 处）

1. **G3 内容交集判据过严**：原要求「中英文词同时缺失且全部缺失」才报 content_not_in_span，纯英文断言永远不触发；改为缺失比例≥80%（且≥2 词）即报，正例无误报。
2. **G6 全称量词放行漏洞**：原判据「原文存在任何全称词」即放行，坏例「All perovskite devices always…」借证据段「All stability tests…」的全称词蒙混过关；改为提取量词限定对象（scope）要求同范围命中，坏例正确检出 overbroad_quantifier:scope=perovskite devices always。

两处均**修判据不放宽**，修复后正例 6/6 PASS、坏例全检出。

## 复用与生态

- `vocab_and_fields.json`：15 项关系受控词表（含方向与证据要求）+ kind/metadata_source 词表 + 19 字段字典，可直接被其他 nanopub 工具引用。
- `assertion_samples.json`：20 条断言样例（6 正例 + 4 坏例教学 + 10 关系模式示例），每条标注预期判定与教训，可作拆解培训题集。
- 三器输入输出均为约定 JSON/CSV，可独立嵌入其他流水线；纯标准库无版本依赖。

## 边界声明

- 审计器核验的是**结构合规与证据有据**，不替代领域专家对断言科学真值的判断；supports 语义判定由模型给出，审计器核验其登记完整性。
- 演示数据为自造（钙钛矿领域），非任何真实案例答案；正式案例以平台 /input/ 为准。
- 扫描件 OCR 置信度受限、证据跨图表定位、原文无法访问等情形按 SKILL.md §5 诚实降级，不反推不虚构。
- 本 Skill 不声称完整 Nanopublication 系统（RDF/SPARQL 端点等不在范围），聚焦题面允许的子场景突破。

## 版本

p5 v1（2026-12）。基线：第 4 期 64.0 分包（attempt 104449）。本题无组织方修订段（题面全文与 b2_revisions.json 双查确认），按本期题面四问改造。