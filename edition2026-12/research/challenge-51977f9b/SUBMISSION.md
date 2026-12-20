# SUBMISSION｜系统性文献综述审计 Skill（51977f9b）

## 好任务

**面向的任务**：系统性文献综述（Systematic Review）全流程的**可复核性审计**——
检索协议是否前瞻冻结、筛选计数是否对得上、每条论断是否回链到具体证据。
适用对象是做 Cochrane 式综述的研究者、系统综述方法学审稿人、以及需要把
"AI 帮我做的综述"变成可复跑产物的团队。

**典型输入**：`case.json`（research_question + records 题录/全文/版本链/fixture +
sources 原文引文池 + output_contract）、综述工作产物 `review.json`
（protocol / screening_log / prisma_counts / dedup_log / quality / evidence_table /
synthesis{claims,themes,gaps} / replay）。

**期望产出**：`protocol_audit.csv` + `protocol_summary.json`（Q1-Q7）、
`screening_audit.csv` + `screening_summary.json`（R1-R8）、
`quality_audit.csv` + `quality_summary.json`（G1-G8）共 **6 个对账产物** + result.json。

**明确不处理**：不代做文献检索本身（检索式只审计其留档质量）、不判断临床结论对错、
不做 meta 分析合并效应量、不声称全球完备/新颖/已完成实验（禁则+否定豁免写进脚本）。

**为什么值得做**：现有 AI 综述的三类典型事故：①PRISMA 计数流"看起来对"——
reported=10 篇实际只有 9 条记录，人眼数不出来；②质量评价一句"质量较高"——
五维判断没有逐维锚定原文；③"没检索到相关文献"被当成研究空白——把检索失败
包装成科学发现。本 Skill 把这三类事故变成**脚本真算**：计数流脚本重算对账、
逐维 quote 必须逐字命中全文、gap 措辞禁则（没检索到≠研究空白）。

## 好作品

**入口与分工**：`SKILL.md` 为唯一入口（203 行）：三器流水线（协议→筛选→质量综合），
全部脚本真实执行，输出契约优先。

| 文件 | 职责 |
|---|---|
| `scripts/search_protocol_audit.py` | Q1-Q7：PICO 四要素、检索式留档（布尔/同义词防退化）、纳排条款化 id/kind/rule、版本化+前瞻冻结、中途变更须重判、筛选引用标准号防幻影、优先级 recovery 提示 |
| `scripts/screening_prisma_audit.py` | R1-R8：PRISMA 计数流脚本重算（identified→deduped→title_in→fulltext_in→included）、reported≠recount 检出、全文轮守恒（纳入+排除=题录纳入）、去重同一性（DOI/标题指纹）、排除须标准号+理由、判定人留痕、全文纳入须 basis_loc、漏轮检出、included_set 重算一致 |
| `scripts/quality_synthesis_audit.py` | G1-G8：质量评价覆盖纳入集（漏评/越界评价检出）、五维 grades 受控+逐维 basis.quote 锚定全文、overall 推导规则、influence_on_synthesis、证据表可比字段+key_result 数字回链原文数字池、综合论断三层（material_fact/inference/undetermined）+回链证据、conflict 须并列双方、gap 由纳入边界推导（禁"没检索到"词面）、有界提案+constraints、corpus_digest+protocol_version 复跑要素 |
| `scripts/make_demo.py` | 演示生成器：正例 1 套 + 坏例 3 份（协议/筛选/质量各一份独立 review，互不联动） |

**核心判定规则（决定本题成败）**：
1. **计数流重算而非采信**：PRISMA 五个计数全部由脚本从 records/screening_log/dedup_log
   重算，reported 与 recount 逐项比对——"看起来对"没用，数字对得上才算对。
2. **守恒律**：全文轮（纳入+排除）必须等于题录轮纳入集——题录纳入却全文轮消失的
   记录（漏轮/悄悄丢掉）直接检出。
3. **三层综合论断**：material_fact（多源一致的事实）/ inference（有 basis 的合理推断）/
   undetermined（须写明 missing 什么）——**undetermined 不给 missing 字段就是缺陷**，
   不是可选项；conflict 须并列双方证据，单方冲突=证据不足应降级 partial。
4. **空白措辞禁则**：gap.basis 含"没检索到/not found"词面 → FAIL；须由纳入集边界推导
   （"纳入研究均未覆盖 X"）+ bounded_proposal + constraints（有界提案）。

## 好效果

全部结论来自**本机真跑**，两条命令复现：

```bash
python3 "$SKILL_DIR/scripts/make_demo.py"
python3 "$SKILL_DIR/scripts/search_protocol_audit.py" --case case.json --review review.json --out out_p/
python3 "$SKILL_DIR/scripts/screening_prisma_audit.py" --case case.json --review review.json --out out_s/
python3 "$SKILL_DIR/scripts/quality_synthesis_audit.py" --case case.json --review review.json --out out_q/
```

**实测（演示：SGLT2 抑制剂 HFrEF 心衰结局系统综述，10 记录/9 来源，
7 纳排条款，2 检索式，15 筛选记录，3 纳入 r01/r02/r06）**：

| 项 | 结果 |
|---|---|
| 正例协议器 | searches=2 criteria=7 version=v1 **blocking=0**（rc=0） |
| 正例筛选器 | identified=10 deduped=9 title_in=6 fulltext_in=3 rows=15 **pass=15 blocking=0**（rc=0） |
| 正例质量器 | included=3 quality=3 evidence=3 themes=3 gaps=1 **blocking=0**（rc=0） |
| 坏例协议器（PICO 缺要素/检索式退化/无意图/未冻结/变更无重判无原因/幻影标准号 E99） | **blocking=7 全检出**（rc=1） |
| 坏例筛选器（计数 12≠10+5≠3/守恒破坏 r09/去重无同一性/排除无标准无理由/判定人缺失/漏轮） | **blocking=8 全检出**（rc=1） |
| 坏例质量器（漏评 r02/依据非逐字/无推导规则/数字 0.99 无据/论断无回链/没检索到当空白/提案无界无约束/digest 缺失） | **blocking=9 全检出**（rc=1） |
| 空输入×3 器 | 全部 rc=1（EMPTY_INPUT，不假成功） |
| NaN/坏 JSON×3 器 | 全部 rc=2（INPUT_UNUSABLE） |
| 缺失文件×3 器 | 全部 rc=2 |
| 跨哈希种子 PYTHONHASHSEED=1 vs 999 | **6 产物目录 SHA256 完全一致** |

**诚实性声明**：演示语料是自造的 SGLT2i/HFrEF RCT 语料（模拟 DAPA-HF/EMPA-KIDNEY/
SOLOIST 形态），坏例的"错"是构造进 review 的真实缺陷（计数错位、漏轮、漏评、
无据数字），每一条都对应脚本的一条判据，不是编造的失败；审计器不采信自报——
一切计数与锚定均脚本重算。

### 本轮踩到的坑（已修复并写入实现，归入「好效果」块）

1. **schema 以脚本验收口径为准**：criteria 条目是 id/kind/rule（不是 criterion_id/text）、
   screening_log 的 criteria 是**单字符串标准号**（不是列表）、判定人字段名 **judged_by**
   （不是 reviewer）、质量条目须 influence_on_synthesis（不是 influence）、theme 须
   topic/verdict/layer 三字段、undetermined layer **必须给 missing 字段**、gap 字段名
   就是 gap（不是 statement）且 basis 须含纳入/边界词面、replay 须 corpus_digest。
   每一条都是实测报错驱动修正，不是猜的。
2. **verdict 与 layer 语义互斥**：verdict=conflict 但 layer=undetermined 是矛盾构造——
   conflict 须双方证据（conflict_sides≥2），undetermined 是证据不足；边界外人群标
   partial/undetermined 而非 conflict。判据有效时**修数据不放宽判据**。
3. **集合差集对账两侧必须同一表示域**：守恒检查的两侧集合从同一轮次定义推导，
   避免表示差异造成恒误判（如引号壳/裸编号口径分裂）。
