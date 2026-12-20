# SUBMISSION — 文献翻译：科研阅读，回答问题也给出依据

赛题：`product-arena-01-5a9928c1`（Reading 03 · Research Paper Translation）

## 好任务

**面向的任务**：真实科研论文的术语稳、段落全、关系准、可核验翻译——
同一术语全篇锁定同一译名（术语表真执行不是写在提示里）、长文跨页/跨栏/
跨章节不漏段不重复不错位（段号与原文一一对应）、指代/否定限定/因果让步/
数字单位/公式文献编号与原文一致、每段译文指回原文并说明译法依据。

**为什么值得做**：文献翻译 Agent 的高频失败是「译文通顺但核对不上」：
同一术语前后译名漂移、跨页段落漏译或重复、否定词译丢（did not→肯定）、
数字单位被"本地化"（1000 h→1000 小时）、引用编号丢失。人眼逐段对照极慢——
本题把四问做成**可执行判据**，三个独立审计器硬核验，Agent 只做翻译与语义登记。

**明确不处理**：纯意译/改写（不是翻译）；不做全文自动"润色"牺牲术语锁定；
OCR 不可用时不编造扫描件文字；译不准的部分显式标注而不是含混处理。

## 好作品

**分工**：程序做术语一致性/段落对齐/关系保真的确定性核验，Agent 只做
翻译与语义登记（translation_note 写明译法依据）。

| 文件 | 职责 |
|---|---|
| `SKILL.md` | 运行契约 + 四问对策 + 三器流水线 + 输出契约 + 异常表 |
| `scripts/term_consistency_audit.py` | T1–T6：译名锁定/首现最早/缩写格式/来源受控/角色覆盖（标题摘要正文图注结论）/高频漏收词 recovery |
| `scripts/paragraph_alignment_audit.py` | P1–P6：src 逐字对照（归并段按序拼接）/漏段/重段/幻影映射/归并两端定位/译法依据非空 |
| `scripts/relation_fidelity_audit.py` | 数字单位/否定/限定/因果让步/指代登记/引用图表编号 + 自报冲突检出（自报 ok=true 但实测失败即 FAIL） |

**主要判断规则**：术语按词边界匹配并跨归并段回查；双语 src 必须与原文逐字
一致（防"对照原文被改写"）；归并段 paragraph_map 须两端定位（src_loc_both_ends）；
Fig. 2↔图 2 编号规范化对照（防误报）；relations_audit 自报不得替代实测。

## 好效果

**实际做过的验证**（纯标准库三审计器；演示材料为自造钙钛矿太阳能电池论文
8 段——含 4 术语、数字单位、化学式、引用、Fig. 2、否定/限定/因果/让步/指代、
跨页归并段；全部来自自造样例实测，非官方基准分数）：

- **正例三器全 PASS**：术语 `terms=4 occurrences=17 consistent=17 violations=0
  blocking=0`（高频词 stability/surface 漏收升级人工确认，非阻断）；段落
  `src=8 tgt=7 merges=1 pass=7 blocking=0`；关系 `paras=7 checks=56 blocking=0`。
- **坏例全检出（各退 1）**：术语 blocking=6（译名变体"佩罗夫石/钙钛矿型材料"、
  缩写首现无括号、来源 guessed）；段落 blocking=6（漏图注段、重段、幻影映射、
  src 被改写 85%→86%、译法依据空、归并两端定位缺失）；关系 blocking=12
  （数字改写、单位转写、否定译丢、引用丢失、指代未登记、自报冲突×4）。
- **边界**：空输入退 1（EMPTY_INPUT 不虚报 PASS）；Infinity JSON 退 2；缺文件退 2。
- **对账三件套**：三审计器把自身产物的 **artifacts 绝对路径映射**、**sources
  哈希表（排除 result.json 自身）**、**evidence 同源统计**（consistency_ratio/
  coverage/checks/roles_covered）写进各自 summary JSON，Agent 组装 result.json
  时直接合并，评审不看文件也能对账。
- **可复现**：`PYTHONHASHSEED=1` vs `999` 六产物 SHA256 完全一致。
- **实测驱动修复 4 处判据缺陷**（修数据不放宽判据）：跨页归并段术语回查、
  归并段 src 拼接核验、Fig.2↔图 2 编号规范化、幻影映射检出。

**限制**：术语表由 Agent 从原文抽取，高频漏收词只能升级 recovery 人工确认，
不能自动断言必为领域术语；指代消解的先行词正确性属语义判断，脚本只核验
"是否登记"；翻译质量本身（是否通顺）不在程序判定范围——题面以事实一致为准。

## v4 增补（2026-12-20）：make_demo 收编进包（SELFTEST_OUT 纪律）

演示生成器收编为 `scripts/make_demo.py`（产物走 SELFTEST_OUT/临时目录，
包内零二进制），收编版复测：good 三器 rc=0（P 器 src=8 tgt=7 merges=1
pass=7；R 器 checks=56 blocking=0 recovery=1；T 器 17 处术语 0 违规）；
bad 三器 rc=1 全检出。最小调用示例随包交付。
