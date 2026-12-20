# SUBMISSION — Academic Manuscript Auditor（学术论文写作与四问审计）

赛题：`challenge-308a6fdc`（writing 赛道：从科研材料写论文）

## 好任务

**面向的任务**：从给定科研材料起草**可修改的章节稿**，并保证「写得实 / 数对得
上 / 引得对 / 改得动」四问可核验——每条事实性论断绑定材料定位（fact_source_map）、
数值逐条溯源（fabricated/unit_mismatch 阻断）、引用双向对账（orphan/uncited
检出）、章节用真实标题样式且 docx 无编辑保护（作者可直接续改）。

**为什么值得做**：AI 写论文的高频失败是「数值凭印象补全」（材料里没有 94%
硬写 96%）、「单位错配」（mAh vs mAh/g）、「装饰性引用」（文献表列了正文从不
引、正文引了文献表没有）、「提纲式输出不可编辑」。本题把四问全部做成**可执行
判据**：numeric_provenance 六类判定 / citation_audit 台账三态+绑定四态 /
structure_editable 七项检查，三个审计器硬核验，Agent 只做撰写与语义裁决。

**明确不处理**：文献区年份卷期/引用标记/图表编号/化学式数字不作科学数值溯源
（防误报）；相关性不写成因果；材料缺图注不补造；DOI 只校验格式不联网核实。

## 好作品

**分工**：程序做确定性核验（量值+单位精确匹配/词元交集引用对账/OOXML 结构解
析），Agent 只做章节稿撰写与冲突语义裁决。

| 文件 | 职责 |
|---|---|
| `SKILL.md` | 运行契约（包定位 + output_contract Step 0）+ 三器判据表 + 六步流程 + 输出契约 |
| `scripts/numeric_provenance.py` | 写得实：稿件数值绑定 (量值,单位,上下文) 回材料逐条溯源；六类 verdict；显著性无离散度/相关写成因果句级核查 |
| `scripts/citation_audit.py` | 引得对：双向台账（matched/orphan/uncited）+ 绑定四态（bound/bound_shared/mismatch/orphan）+ 范围引用展开 + DOI 格式与重复 |
| `scripts/structure_editable.py` | 改得动：S1–S7（模板章节/五声明/图表编号连续唯一/双向对账/参考文献/无保护+真实样式/层级不跳级）；docx 走 python-docx 或纯标准库 OOXML 兜底 |
| `scripts/reconcile.py` | 对账：counts.json 断言复验；v4 落盘 reconciliation.json 含三件套 |

**v4 对账三件套（已下沉脚本，agent 无需手填）**：三审计器 `counts.json` 即
evidence 同源摘要；`reconcile.py` 落盘 `reconciliation.json`（checks/all_pass/
fails + `artifacts` 产物绝对路径映射排除自身 + `sources` 输入与产物 SHA256 +
`evidence` 断言明细）；counts 无可核断言退 1（EMPTY_INPUT 不虚报）。组装
result.json 时合并进顶层，status 与 evidence 强一致。

## 好效果

**实际做过的验证**（纯标准库；合成演示稿 manuscript.md + materials 46 条 +
6 个坏例变体，明示非正式案例答案，非官方基准分数）：

- **正例三器全 PASS**：数值溯源 `numbers=18 material_items=46 verdicts=
  {sourced:18} fabricated=0 unit_mismatch=0 blocking=0`；引用 `in_text=7
  references=4 orphan=0 uncited=0 critical_high=0`；结构/可编辑 ALL PASS；
  reconcile 6 checks ALL PASS。
- **坏例全检出**：manuscript_bad 数值+引用+结构三器全退 1（fabricated/
  unit_mismatch/critical_high=2）；manuscript_mismatch 引用错位 cite 退 1
  （citation_mismatch high）；manuscript_uncited 装饰性引用 cite 退 1。
- **reconcile 四态**：good rc0 / FAIL rc1 / 空断言 rc1（EMPTY_INPUT 落盘
  blocked，不虚报）/ 缺文件 rc2。
- **v4 三件套断言**：reconciliation.json 的 artifacts 全绝对路径真实存在、
  自身不入映射、sources 含输入 counts SHA256；good/bad/empty 三态均落盘。
- **判据演进记录**：并列引用单条 overlap 低但句级并集支撑 → bound_shared
  放过（实测防误报）；一句 >3 引用报 over_citation（medium 不阻断）。
