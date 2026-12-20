# SUBMISSION｜引用与事实核验 Skill（cbe96f01）

## 好任务

**面向的任务**：科研论文的**引用支持判定 + 事实/数值一致性核验 + 分级审查单**。
适用对象是编辑、审稿人与论文作者：引用格式规范、数据齐全的稿件仍可能"引用存在但引用不支持"——
摘要数值与表格冲突、样本量前后不一、结论超出引文范围（相关被写成因果、个例被写成全称）。
这些正是本题面「引用与事实核验」要求稳定完成的三件事。

**典型输入**：`case.json`（paragraphs 逐段原文 + references 参考文献表 + cited_texts 被引内容 + tables 表格），
评测 agent 产出的 `review.json`（citation_inventory / verifications / numeric_audit / findings / 四件套 / scoring_sheet）。

**期望产出**：三器对账产物——`support_audit.csv`（逐条引用四级判定核验）、`support_summary.json`、
`numeric_audit.csv`（跨位置数值冲突核验）、`numeric_summary.json`、`finding_audit.csv`（typed findings 分级核验）、
`finding_summary.json`，加 result.json（含 artifacts 绝对路径映射 + evidence 同源统计）。

**明确不处理**（题面边界）：不润色、不综述写作、不数据分析建模；不替代作者对研究结论的判断；
**no forced or planted defect verdicts**——无问题如实输出空清单，不硬凑缺陷。

**为什么值得做**：AI 审查最容易出的两类事故：①**引用幻觉对账**——报"引用存在"却不核"语义支持"，
把主题相关判成完整支持；②**数值锚错挂**——把 Table 1、[3] 这类编号当测量指标，把 1 C（倍率）的锚
错挂到前句名词，跨句产生假冲突。本 Skill 把这两类事故从"语感判断"变成**可复算的脚本对账**。

## 好作品

**入口与分工**：`SKILL.md` 为唯一入口（194 行）：Step 0 定位包根 + 读 output_contract 逐字段落实；
三器流水线（引用清单对账 → 数值锚提取分桶对账 → typed findings 分级）全部下沉脚本，
模型只负责四级判定的语义比对与 finding 依据撰写。

| 文件 | 职责 |
|---|---|
| `scripts/citation_support_audit.py` | S1-S8 引用核验：清单计数对账、孤儿/未引用、四级判定、证据逐字命中、因果/全称过度推断 |
| `scripts/numeric_consistency_audit.py` | N1-N6 数值核验：指标锚提取（排除编号/功能词/单位倍率）、同量纲分桶、冲突登记对账、样本量/显著性 |
| `scripts/finding_severity_audit.py` | F1-F8 发现分级核验：六类分型受控枚举、严重度-类型匹配、证据逐字命中、四件套存在性、评分表签注 |
| `scripts/make_demo.py` | 演示材料生成器（自造样例），产物落当前目录不污染提交包 |

**核心判定规则（决定本题成败）**：
1. **引用存在 ≠ 引用支持**：四级判定（fully/partially/not_supported/unverifiable）逐条要求
   `evidence_quote` 逐字命中被引内容（norm_ws 归一后 `in` 判定），claim 词面 50% 锚定到定位段——
   防止"引用真、结论假"的幻觉对账。
2. **过度推断检出**：因果论断但引文无因果 ⇒ causal_overclaim；全称论断但引文无全称范围 ⇒ scope_overclaim；
   主题相关最多 partially_supported。
3. **数值锚三防**：编号锚（Table 1/Fig. 2/[3]）排除；功能词（was/reached/after）回溯跳过；
   单位/倍率锚（1 C/5 nm/25°C）用后置单位——同指标**同量纲分桶**（% 只与 % 比），跨角色对照。

## 好效果

全部结论来自**本机真跑**，一条命令复现：

```bash
python3 "$SKILL_DIR/scripts/make_demo.py"
python3 "$SKILL_DIR/scripts/citation_support_audit.py" --case case.json --review review_cite.json --out out_cite/
python3 "$SKILL_DIR/scripts/numeric_consistency_audit.py" --case case.json --review review_numeric.json --out out_num/
python3 "$SKILL_DIR/scripts/finding_severity_audit.py" --case case.json --review review_find.json --out out_find/ --deliverables-dir deliv/
```

**实测（演示场景：钠离子电池正极论文，摘要 92% vs 表 1 88%、n=120 vs 150、过度推断 ×2）**：

| 项 | 结果 |
|---|---|
| 引用器正例 | marks=4 refs=3 verifications=4 **pass=4 blocking=0（rc=0）** |
| 数值器正例 | metrics=3 conflicts=1 entries=2 **blocking=0（rc=0）** |
| 发现器正例 | findings=3 pass=3 needs_review=1 **blocking=0（rc=0）** |
| 坏例①计数谎报（in_text_total 9≠4） | rc=1，`citation_count_mismatch` 检出 |
| 坏例②过度推断判 fully_supported | rc=1 检出 |
| 空输入 / 损坏 JSON | 退 1（EMPTY_INPUT）/ 退 2（INPUT_UNUSABLE）分层退出 |

**本轮实测驱动修复（真实 bug，非文档改动）**：冒烟演示暴露**孤儿对账口径分裂**——
`cited_in_text` 存 `"[n]"` 带壳编号而 `ref_ids` 存裸 `"n"`，集合差集恒全量误判孤儿
（正例 orphans=0 也会报 `orphan_count_mismatch`）。已修复为统一裸编号口径，
并让 S4/S5 同时接受 `"[3]"` 与 `"3"` 两种 ref 写法；修复后正例 blocking 7→0。

**诚实性声明**：演示材料为自造样例（非官方案例答案）；四级判定的语义比对由模型在运行时完成，
脚本核验的是**对账一致性与证据逐字命中**，不声称理解论文科学内容；
被引内容不在材料内时如实判 unverifiable 并登记 missing_reason，不猜。

### 本轮踩到的坑（已修复并写入实现，归入「好效果」块）

1. **孤儿对账口径分裂**（`[n]` vs `n`）：差集两侧必须同口径，否则正例恒误报——任何
   "集合差集对账"都要先断言两侧元素同一表示域。
2. **中文 claim 锚定**：`[一-鿿]{2,}` 贪心连续匹配把整句中文当一个词，
   set 精确匹配必 miss；演示改用英文正文贴近官方案例形态，中文锚定作为已知边界在 SKILL 登记。
3. **loc_pair 字段形状**：数值器要求两元素列表，演示数据写成 `loc_a/loc_b` 字符串会触发
   `loc_pair_not_two`——契约字段以脚本验收口径为准，不是以自报口径为准。
