# SUBMISSION｜论文逻辑与论证审查 Skill（16d4414d）

## 好任务

**面向的任务**：论文**主张与证据断裂**的审查——读起来通顺、引用规范、数据齐全的稿件，
仍可能存在：结论强度超出数据支撑、引用不支持所引句、方法回答不了研究问题、
引言承诺的结果章节没交付、相关被写成因果。适用对象是审稿人、领域编辑与投稿前自查的作者。

**典型输入**：从稿件逐段抽取的 `claims.csv`（claim_id/claim_type/strength/quote/locator/
evidence_ids/primary）、证据清单 `evidence.csv`（kind=own_experiment/own_observation/cited_result/
model_simulation/expert_opinion + design + quote + locator）、章节结构 `sections.json`
（intro_promises/methods_delivered/abstract_conclusion/body_conclusion/figure_refs/text_figure_refs）。

**期望产出**：`claim_audit.csv`（逐主张 issues/severity/fix_suggestion）、`consistency.csv`
（承诺缺口/摘要-正文/图表引用逐项比对）、`audit_summary.json`、`counts.json` + result.json。

**明确不处理**（题面边界）：不润色、不查重、不学术不端判定、不参考文献格式检查、
不原始数据重分析、不投稿策略；意图不明（作者可能有理）→ needs_review 不硬判。

**为什么值得做**：AI 审稿在这题上的失败高度集中：①把审查做成摘要复述
（"本文结构完整、论证较为充分"无法核对）；②定位只到章节名；③**误读——把有意设置的对照组、
明确标注的假设情形、转述他人观点当成作者自相矛盾报出来**；④严重度一律"中"；⑤建议不可执行。
本 Skill 把「主张-证据逐条对齐」变成可复算的判定规则（E1-E5 + 三类主张严格区分）。

## 好作品

**入口与分工**：`SKILL.md` 为唯一入口（179 行）：论断-证据清单抽取 → 六类断裂比对 →
**脚本判定**（严重度可解释，不靠语感）→ 章节衔接比对。

| 文件 | 职责 |
|---|---|
| `scripts/claim_evidence_audit.py` | E1-E5 判定规则（unsupported/overclaim/citation_mismatch/hypothesis_as_fact/unlocatable）+ E6 一致性比对 + 可解释严重度分级 + 落到句子的修改建议生成 |
| `scripts/reconcile.py` | 主张数 = 各严重度计数之和 + clean 断言 |
| `scripts/make_demo.py` | 演示生成器（睡眠剥夺与记忆论文场景，正反例齐备） |

**核心判定规则（决定本题成败）**：
1. **三类主张严格区分**：author_claim（作者主张）/ cited_view（引用他人）/ hypothesis（假设情形）——
   **假设当结论是独立问题类型**（E4 hypothesis_as_fact），不与 overclaim 混同；
   引用他人观点不作作者主张判缺陷（防误读③）。
2. **强度-证据匹配**：causal 需要 own_experiment 且 design 含随机/对照；comparative 需要对照证据；
   证据全为 cited_result 且无本文数据 → citation_mismatch——主题相关≠支持。
3. **严重度可解释**：critical=主结论（--primary 指定）+ unsupported/overclaim 且不可仅靠改写修复；
   major=需补实验/分析；minor=可改写修复；clean=无问题。四类计数写进 summary。
4. **承诺-交付三清单对账**：引言承诺 ∧ 未交付 → FAIL 逐条列出缺哪个；摘要-正文强度不一致 → FAIL。

## 好效果

全部结论来自**本机真跑**，两条命令复现：

```bash
python3 "$SKILL_DIR/scripts/make_demo.py"
python3 "$SKILL_DIR/scripts/claim_evidence_audit.py" claims.csv --evidence evidence.csv --sections sections.json --primary C1
python3 "$SKILL_DIR/scripts/reconcile.py" counts.json
```

**实测（演示：睡眠剥夺与记忆论文，5 主张 4 证据）**：

| 项 | 结果 |
|---|---|
| 正例 C1（因果主张 + 本文 RCT 证据） | **clean**（own_experiment+randomized_controlled 通过 E2） |
| 正例 C4（引用他人观点，correlational） | **clean**（cited_view 不作作者主张判缺陷） |
| 坏例 C2（"proves...in all populations" 证据仅观察研究） | **overclaim+citation_mismatch**（major） |
| 坏例 C3（假设句用因果强度） | **hypothesis_as_fact**（major） |
| 坏例 C5（全称优越性断言无证据） | **unsupported**（major） |
| 一致性比对 | 6 checks：**承诺缺口 FAIL**（dose-response 未交付）+ **摘要-正文 FAIL**（强度不一致）+ 图表 WARN/PASS |
| 对账 | reconcile ALL PASS（主张数 = clean+major 计数闭合） |
| 修改建议 | 逐条落到句子（如"改写为 X 等报道…""加『我们推测/有待验证』标记"），非空话 |

**诚实性声明**：演示场景为自造样例（非官方案例答案）；E1-E5 判定是**词面与结构规则**，
语义级"引用是否真支持"仍需模型运行时比对，脚本保证的是**判定一致性、计数闭合与定位落查**；
无证据的判断不编造，标 unsupported/needs_review 留给复核。

### 本轮踩到的坑（已修复并写入实现，归入「好效果」块）

1. **evidence_ids 分隔符**：脚本按分号 `;` 切分，演示数据用逗号写成 "E1,E2" →
   整串不命中 evidence 表 → 误判 unsupported+overclaim。契约字段格式以脚本验收口径为准。
2. **evidence kind 枚举**：kind 须取 own_experiment/own_observation/cited_result/model_simulation/
   expert_opinion，自造 "randomized_controlled" 不在枚举 → own_exp=False → causal 必 overclaim；
   design 字段才承载 random/controlled 细节。
3. **主结论必须 --primary 指定**：C1 未进 primary 时 E2 误判会升 critical；
   正确指定后 C1 clean——严重度分级的"主结论"是显式声明，不是猜的。
