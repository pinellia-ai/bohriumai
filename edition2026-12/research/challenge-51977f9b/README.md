# systematic-review-protocol-prisma-quality-audit — 系统性文献综述（第5期改造版）

> 波尔产品周赛第 5 期（edition 2026-12）· research 赛道 · challenge-51977f9b · Skill 交付包使用与方法说明

## 1. 这是什么

围绕「系统性文献综述」的可调用 Skill：五环节全核验——检索式留档、纳排协议前瞻冻结、
两轮筛选 PRISMA 计数脚本重算对账、质量评价五维锚定原文、证据综合三层回链+冲突并列+
空白由纳入集边界推导+有界提案。平台安装后由官方 DeepSeek Harness 在 3 个固定案例运行
（64 请求/900 秒/16384 token），与不加载 Skill 的基础 Agent 对照评分。

**组织方修订口径（与 f8fb8bda/073af7d3 共用，本题权威）**：9 actual sources/10 records,
concrete domain research questions, prospective screening/search protocols, exact-source
evidence and explicit bounded proposal/constraint scenarios. Original public 16 rubric unchanged.
**Neither global completeness/novelty nor completed experiments are claimed.**

## 2. 基线诊断与本期差异（为什么重做而不是套用）

| 项 | 历史最高分包（67.0，attempt 87775） | 本期改造版 v1 |
|---|---|---|
| 脚本 | **零脚本**（SKILL.md 4641B + README） | 3 个本题专属审计器（纯标准库） |
| PRISMA 对账 | "首尾对账"是文字要求 | R1 脚本重算 identified/deduped/title_in/fulltext_in/included |
| 协议前瞻 | "v1 版本化后才筛选"是文字 | Q4 frozen_before_screening+Q5 中途变更须重判 |
| 检索式 | "全部留档"无核验 | Q2 每条 source/query/fields/time/language/intent+布尔/同义词 |
| 排除理由 | "逐条给标准号+依据"无核验 | R4 排除须 criteria+reason；标准号真实存在（Q6） |
| 质量评价 | "锚定原文"是文字 | G2 五维逐维 quote 锚定全文+overall 推导规则+影响结论 |
| 论断回链 | "回链原文位置"无核验 | G5 三层+papers 回链证据表+key_result 数字池 |
| 空白推导 | "由纳入集边界推导"是文字 | G6 检索失败当空白检出+有界提案+约束 |
| 复跑 | 无输入身份锁定 | G7 corpus_digest+protocol_version+steps |

**本题落点与共用修订段的 f8fb8bda 完全不同**：f8fb8bda=拆解 DAG/工具留痕/证据回链/综合边界
（深度研究 Agent）；本题=综述五环节（检索式/纳排标准/筛选记录/质量评价/可复核综合），
核心是 **PRISMA 计数流脚本重算对账 + 协议前瞻冻结 + 质量评价五维锚定**，未套用 f8fb8bda 脚本。
与 073af7d3（语料年份/主题演化/空白协议）也不同：本题是纳排筛选流程而非主题演化分析。

## 3. 快速调用

- 触发："请按本 Skill 对这个研究问题做系统综述，交付可复核纳入集与综合结论"
- 输入：`/input/case.json`（case_id、research_question、records 题录/全文、output_contract）
- 输出：`/app/output/result.json`（字段以 case.json output_contract 为最高优先）+ `/app/work/` 对账产物

## 4. 捆绑脚本用法（全部已本地实测跑通）

| 脚本 | 字节 | 判据 | 用法 |
|---|---|---|---|
| scripts/search_protocol_audit.py | 7474 | Q1-Q7 | `--case case.json --review review.json --out work/` |
| scripts/screening_prisma_audit.py | 8208 | R1-R8 | 同上 |
| scripts/quality_synthesis_audit.py | 10551 | G1-G8 | 同上 |

退出码分层：0=全部通过；1=有阻断/空输入/证据不足；2=输入不可用（坏 JSON/NaN/缺失文件）；3=能力不可用。
产物：protocol_audit.csv / protocol_summary.json / screening_audit.csv / screening_summary.json /
quality_audit.csv / quality_summary.json（共 6 个）。

## 5. 契约速览

- case_id 原样；status ∈ success|partial|failed；三器 blocking=0 才声称 success。
- protocol：PICO 四要素+search_log（布尔/同义词/intent）+criteria 条款化+criteria_version+
  frozen_before_screening+criteria_changes（重判）。
- prisma_counts：脚本重算对账（reconciled=true）；全文轮守恒；去重同一性。
- screening_log：两轮逐条 decision/criteria/reason/judged_by；全文纳入 basis_loc；缺失 degraded_reason。
- quality：五维 grades+逐维 basis.quote 锚全文+overall_rule+influence_on_synthesis。
- evidence_table：design/n/key_result/conditions/quality 可比字段；key_result 数字有据。
- synthesis：themes 三层回链+conflict 并列双方；gaps 由纳入边界+bounded_proposal+constraints。
- replay：corpus_digest+protocol_version+steps（换人可复跑）。
- 不声称全球完备/新颖/已完成实验；离线快照声明非实时检索。

## 6. 创新判据（相对基础 Agent 的边界与价值）

1. **PRISMA 计数脚本重算**（R1）：identified/deduped/title_in/fulltext_in/included 全部脚本重算，
   自报计数不符即检出；全文轮纳入+排除=题录轮纳入（守恒）——纳入集可追溯可重算。
2. **协议前瞻冻结**（Q4/Q5）：frozen_before_screening 防中途悄悄放宽；变更须 from/to_version+
   rejudged_records+reason——纳排标准不是筛选途中随意改的。
3. **检索式意图留档**（Q2）：每条 query 须布尔/同义词+intent，防退化成一个关键词串。
4. **排除可查**（R4/Q6）：排除须标准号+理由，标准号须真实存在（幻影标准号 E99 检出）。
5. **质量评价五维锚定**（G2）：逐维 basis.quote 锚定全文+overall 推导规则+影响结论，
   不是一句"质量较高"。
6. **论断三层回链**（G5）：material_fact/inference/undetermined+papers 回链证据表+
   key_result 数字池——综述论断找不到回链原文位置即检出。
7. **空白由纳入边界**（G6）：检索失败（没检索到）当空白检出；空白须"纳入研究均未覆盖 X"+
   有界提案+约束。
8. **输入身份锁定**（G7）：corpus_digest+protocol_version+steps——换人拿同样输入可复跑。

## 7. 实测记录（自造演示数据，非正式案例答案）

演示：SGLT2 抑制剂 HFrEF 心衰结局系统综述，10 记录/9 来源（r05/r06 版本链、r10 重复导出
fixture、r09 HFpEF 全文缺失），7 纳排条款，2 检索式，15 筛选记录，3 纳入，3 质量评价，
3 证据表，3 主题+1 空白。生成器 `p5/data/demo_51977f9b/make_demo.py`。

| 条件 | 结果 | 退出码 |
|---|---|---|
| 正例协议 | searches=2 criteria=7 version=v1 blocking=0 | 0 |
| 正例筛选 | identified=10 deduped=9 title_in=6 fulltext_in=3 rows=15 pass=15 blocking=0 | 0 |
| 正例质量 | included=3 quality=3 evidence=3 themes=3 gaps=1 blocking=0 | 0 |
| 坏例协议 | blocking=7：PICO缺outcome/无布尔/无意图/未冻结/变更无重判无原因/幻影标准号E99 | 1 |
| 坏例筛选 | blocking=8：PRISMA 12≠10+5≠3/全文轮不守恒/去重无同一性/排除无标准无理由/判定人缺失/漏全文轮 | 1 |
| 坏例质量 | blocking=9：漏评r02/依据非逐字/无推导规则/数字0.99无据/论断无回链/空白来自没检索到/无界提案/无约束/digest缺失 | 1 |
| 空输入×3 | EMPTY_INPUT | 1 |
| NaN JSON / 缺失文件 | INPUT_UNUSABLE | 2 |
| 跨种子 1 vs 999 | 6 产物 SHA256 完全一致 | — |

**实测驱动修复 1 处（数据语义）**：正例 theme3（HFpEF）原标 verdict=conflict 但 layer=undetermined
且 conflict_sides=[]——conflict 须双方证据而 undetermined 是证据不足，语义互斥；HFpEF 在纳入集
边界外无双方证据，改 verdict=partial（**判据有效修数据不放宽**）。
经验：**verdict=conflict 与 layer=undetermined 互斥，冲突须有双方证据，边界外人群标 partial/undetermined**。

## 8. 异常速查

| 情况 | 处置 |
|---|---|
| 研究问题/语料/协议全空 | EMPTY_INPUT 退 1 |
| case.json 损坏/NaN/缺失 | INPUT_UNUSABLE 退 2，status=failed |
| 全文缺失（仅题录） | 全文轮降级+degraded_reason |
| 标准中途变更 | 版本记录+重判受影响项 |
| 重复导出 fixture | 同 DOI 归并+fixture_note |
| 检索零命中 | 如实登记，不当研究空白 |
| 预算不足 | 协议+筛选+对账优先 partial |
| contract 与本文件冲突 | 以 case.json output_contract 为准 |

## 9. 复用与生态

- 三器与演示生成器可直接复用于其他系统综述任务：换 research_question/records/criteria 即可。
- PICO 四要素、纳排条款 kind 枚举、PRISMA 计数流、质量五维（design/sample/control/statistics/bias）、
  综合三层（material_fact/inference/undetermined）、主题裁定（consistent/partial/conflict）
  均在脚本头部常量，可作综述标注指南复用。
- 演示含版本链/重复导出/全文缺失/边界外人群等场景，每条筛选带标准号+理由+判定人，
  质量评价逐维锚原文，可作系统综述教学样例（PRISMA 式）。
- 纯 Python3 标准库（json/csv/re/os/hashlib），无第三方依赖，无版本漂移。

## 10. 边界声明

- 词面锚定与计数重算，**不是深层语义纳排判定**；纳排/质量/综合的语义判断由模型完成，
  脚本核验计数对账/锚定逐字/回链/前瞻冻结/有界提案。
- 有限快照口径：不声称实时数据库检索、全球完备性、新颖性或已完成实验。
- 空白由纳入集边界推导，不把"没检索到"当研究空白。
- 演示数据为自造文本，非正式案例答案；正式案例由平台提供。

## 11. 版本

- v1（第 5 期改造版，2026-12）：三器流水线 + 6 对账产物 + 跨种子确定性验证 + 1 处数据语义修复。
- 历史基线：第 4 期 systematic-review-workflow（67.0，零脚本描述性框架）。