# term-paragraph-relation-translation-audit — 文献翻译（第5期改造版）

> 波尔产品周赛第 5 期（edition 2026-12）· reading 赛道 · product-arena-01-5a9928c1（阅读03｜文献翻译）· Skill 交付包使用与方法说明

## 1. 这是什么

围绕「文献翻译」的可调用 Skill：四问全核验——**术语稳**（术语表被真正执行而非写在提示里）、
**段落全**（跨页跨栏不漏不重不错位）、**关系准**（数字/单位/公式/引用/否定/指代保真）、
**可核验**（双语对照逐字回查+译法依据+自报与实测对账）。平台安装后由官方 DeepSeek Harness
在 3 个固定案例运行（64 请求/900 秒/16384 token），与不加载 Skill 的基础 Agent 对照评分。

**本题无组织方修订段**（题面 grep Organizer-authorized/Concrete organizer/revision 均 0 命中，
b2_revisions.json rev 为空）——按本期题面四问口径直接改造。运行时契约：读实际文件不从标签
假设来源内容；PDF 解析拿到真实 PDF 无预提取答案层；不依据错误领域标签补造数据。

## 2. 基线诊断与本期差异（为什么重做而不是套用）

| 项 | 历史最高分包（66.67，attempt 87687） | 本期改造版 v1 |
|---|---|---|
| 脚本 | **零脚本**（SKILL.md 4688B + README 2268B） | 3 个本题专属审计器（纯标准库） |
| 术语一致性 | "脚本可执行"是文字承诺，无脚本 | T4 逐处出现核验 17 处，变体逐处定位 |
| 首现位置 | first_seen 是自报字符串 | T2 可复算且须全文最早出现段 |
| 段落对账 | "count 对账"无核验器 | P1/P2 漏段/重段/幻影段/幻影映射全检出 |
| 跨页归并 | "保留两端定位"是文字 | P5 两端定位+异页核验，src=源段按序拼接 |
| 双语对照 | src 可被改写冒充对照 | P4 逐字一致核验（归并段拼接规范化） |
| 数字/引用保真 | "原样保留"无核验 | F1-F5 数字池/单位/公式/引用/图表编号逐项对照 |
| 否定/指代 | relations_audit 自报 ok | F6/F8 真实核验 + **自报与实测对账**（冲突阻断） |
| 图表编号 | 无中英对应判据 | F5 Fig. 2↔图 2 规范化 (kind,num) 对照 |

本题落点是**翻译四问的可复核核验**，与已完成的 reading 赛道题（09-0e8befd4 Nanopublication
断言粒度/证据对齐、7c37626c、10-760d1a0b）完全不同，未套用其脚本。

## 3. 快速调用

- 触发："请按本 Skill 翻译这篇文献并交付双语对照+术语表+核验记录"
- 输入：`/input/case.json`（case_id、paragraphs 带 para/page/role/src、target_language、output_contract）
- 输出：`/app/output/result.json`（字段以 case.json output_contract 为最高优先）+ `/app/work/` 对账产物

## 4. 捆绑脚本用法（全部已本地实测跑通）

| 脚本 | 字节 | 判据 | 用法 |
|---|---|---|---|
| scripts/term_consistency_audit.py | 8654 | T1-T7 | `--case case.json --translation translation.json --out work/` |
| scripts/paragraph_alignment_audit.py | 9119 | P1-P7 | 同上 |
| scripts/relation_fidelity_audit.py | 10569 | F1-F8 | 同上 |

退出码分层：0=全部通过；1=有阻断/空输入/证据不足；2=输入不可用（坏 JSON/NaN/Infinity/缺失文件）；3=能力不可用。
产物：term_audit.csv / term_summary.json / paragraph_audit.csv / paragraph_summary.json /
relation_audit.csv / relation_summary.json（共 6 个）。

## 5. 契约速览

- case_id 原样；status ∈ success|partial|failed；三器 blocking=0 才声称 success。
- term_table：en/zh/first_seen/source∈original|contextual|common_sense/rejected_variants。
- bilingual：src 逐字等于原文（归并段=源段按序拼接）；tgt 非空；translation_note 译法依据非空；
  src_loc page/para 可回查；未译段须 untranslated_reason。
- paragraph_map：全覆盖；跨页归并 merged_from+src_loc_both_ends。
- relations_audit：指代句须 reference 条目+antecedent；自报 ok=true 与实测一致。
- 数字/单位/公式/化学式/引用/图表编号原样保留（Fig. 2↔图 2 规范化对应）。
- gaps/uncertainty_notes 诚实登记；不编造原文/译名/引用。

## 6. 创新判据（相对基础 Agent 的边界与价值）

1. **术语表真实执行核验**（T4）：逐处出现回查锁定译名，含标题/图注/结论；rejected_variants
   出现即检出——术语表不是写在提示里而是被脚本强制执行。
2. **首现最早性**（T2）：first_seen 须可复算且是全文最早出现段——防术语表首现位置自报错误。
3. **跨页归并全链核验**（P4/P5+T4 映射）：归并段双语 src=源段按序拼接、两端定位保留、
   术语核验查归并后译文——跨页跨栏不漏不重。
4. **幻影映射检出**（P2）：paragraph_map 登记但译文段实际缺失同样算漏段——防映射表冒充覆盖。
5. **数字池逐段对照**（F1）：原文数字⊆译文数字；新增数字须在译法依据中解释——防改写换算。
6. **图表编号规范化**（F5）：Fig. 2↔图 2 视为同一编号 (figure,2)——中英编号对应不误报。
7. **否定保真**（F6）：原文否定词⇒译文须有否定标记——防把 did not 译丢。
8. **自报与实测对账**（F8 尾）：relations_audit ok=true 但该段实测失败⇒self_report_conflict
   阻断——自报标志不得替代真实核验。

## 7. 实测记录（自造演示数据，非正式案例答案）

演示：钙钛矿湿度稳定性论文 8 段（含跨页段 6+7 归并）、4 术语（含 rejected_variants）、
数字单位/化学式/引用/Fig. 2/否定/限定/因果/让步/指代全覆盖。
生成器 `p5/data/demo_01_5a9928c1/make_demo.py`。

| 条件 | 结果 | 退出码 |
|---|---|---|
| 正例术语 | terms=4 occurrences=17 consistent=17 violations=0 blocking=0 recovery=2 | 0 |
| 正例段落 | src=8 tgt=7 merges=1 pass=7 blocking=0 | 0 |
| 正例关系 | paras=7 checks=56 blocking=0 recovery=1 | 0 |
| 坏例术语 | blocking=6：首现非最早/缩写格式/来源guessed/图注变体/结论变体×2 | 1 |
| 坏例段落 | blocking=6：重段/幻影映射/漏段para5/src改写/依据空/归并定位缺失 | 1 |
| 坏例关系 | blocking=12：数字丢失+无解释新增/单位丢失/引用丢失/否定译丢/指代未登记×2/自报冲突×4 | 1 |
| 空输入×3 | EMPTY_INPUT | 1 |
| Infinity JSON / 缺失文件 | INPUT_UNUSABLE | 2 |
| 跨种子 1 vs 999 | 6 产物 SHA256 完全一致 | — |

**实测驱动修复 4 处**：
①术语核验漏跨页归并段（para7 术语报 untranslated）→按 merged_from 映射查归并后译文；
②双语 src 逐字核验不支持归并拼接→归并段 expect=源段按序拼接（空白规范化）；
③Fig. 2↔图 2 被误报 figref_lost→编号规范化 (kind,num) 对照；
④漏段判据只看 map 登记不看译文实际存在→补幻影映射检出。
另补演示 para6 指代登记（These results 先行词）——**判据有效修数据不放宽**。
经验：**跨页归并是翻译审计的必测路径，术语/段落/关系三器都须支持归并映射；
中英编号对应须规范化后比较，不能字面匹配**。

## 8. 异常速查

| 情况 | 处置 |
|---|---|
| 原文/术语表/译文全空 | EMPTY_INPUT 退 1 |
| case.json 损坏/NaN/Infinity/缺失 | INPUT_UNUSABLE 退 2，status=failed |
| 原文语病/乱码 | 最合理解读+note 记录，不擅自修复事实 |
| 术语无既定译名 | common_sense 显式标注 |
| 跨页跨栏 | merged_from+两端定位+拼接核验 |
| 译不准部分 | untranslated_reason 明确标注 |
| 高频词未入表/逻辑词面缺失 | recovery 升级人工确认 |
| 预算不足 | 术语表+摘要+核心章节 partial 先落盘 |
| contract 与本文件冲突 | 以 case.json output_contract 为准 |

## 9. 复用与生态

- 三器与演示生成器可直接复用于其他翻译任务：换 paragraphs/term_table/bilingual 即可。
- 术语来源三档（original/contextual/common_sense）、rejected_variants 机制、
  段落角色枚举（title/abstract/body/caption/conclusion/table_header/reference）、
  否定/限定/因果/让步中英词表均在脚本头部常量，可作翻译标注指南复用。
- 演示 8 段含跨页归并/图注/结论/指代/否定等边界场景，每段 translation_note 示范译法依据写法，
  可作翻译教学样例。
- 纯 Python3 标准库（json/csv/re/os），无第三方依赖，无版本漂移。

## 10. 边界声明

- 词面匹配与数字池对照，**不是语义翻译质量评估**；限定/因果/让步强度须人工确认（F7 recovery）。
- 术语译名按学科惯例（common_sense 显式标注），不冒充材料既定译名。
- 有限快照口径：不声称实时检索；演示数据为自造文本，非正式案例答案；正式案例由平台提供。
- 原文语病按最合理解读翻译并记录，不擅自"修复"事实。

## 11. 版本

- v1（第 5 期改造版，2026-12）：三器流水线 + 6 对账产物 + 跨种子确定性验证 + 4 处实测修复。
- 历史基线：第 4 期 term-table-translator（66.67，零脚本描述性框架）。