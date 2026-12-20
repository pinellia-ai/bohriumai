# SUBMISSION｜研究前沿与趋势分析审计 Skill（073af7d3）

## 好任务

**面向的任务**：研究前沿与趋势分析（research frontier / trend analysis）的
**可核对性审计**——趋势主张是否由可复算的年度分布支撑、主题演化是否说清
何时因何变化、代表作是否覆盖各阶段且选择口径可说明、研究空白是否有排除
证据链。适用对象是做文献计量/技术路线图的研究者、撰写 trend report 的
分析师、以及需要审计 AI 调研报告可信度的团队。

**典型输入**：`case.json`（output_contract + 9 来源/10 记录语料）、语料表
`corpus.json`（record_id/source_id/year/year_basis/topics/text）、趋势主张
`claims`、主题演化 `topics.json`（canonical/homonyms/events）、代表作
`reps.json`（stages/picks）、空白 `gaps.json`、前瞻协议 `protocol.json`、
有界提案 `proposals.json`。

**期望产出**：corpus 器 6 产物（corpus.csv/yearly.csv/yearly_by_basis.csv/
inflections.csv/trend_audit.csv/year_reconciliation.csv/identity.json）、
topic 器 5 产物（topic_yearly.csv/evolution_audit.csv/rep_coverage.csv/
rep_audit.csv/topic_reconciliation.csv）、gap 器 6 产物（gap_audit.csv/
gap_exclusions.csv/protocol_audit.csv/screening_log.csv/proposal_audit.csv/
gap_reconciliation.csv）共 **17 个对账产物** + result.json。

**明确不处理**：不做文献检索本身、不预测未来趋势、不判断主题学术价值、
不声称全局完备/新颖/已完成实验（禁则写进 gap 器，FORBIDDEN_CLAIMS 正则）。

**为什么值得做**：现有 AI 趋势分析的三类典型事故：①"X 是新兴趋势"——
年度分布表里 X 去年就有 5 篇（把术语换了说法当新兴，把延续当爆发）；
②"代表作"= 引用数最高的几篇——2023 年的方法首创工作被淹没，纯被引排序
是廉价模仿；③"该方向尚存空白"——没有检索范围、没有排除记录清单，
本质是"我没搜到"。本 Skill 把三类事故全部变成**脚本真算**：趋势主张的
start_count/end_count 必须与年度表逐格复算一致；appear 事件检查事件年前
该主题产出（prior>0 = 术语漂移误报）；纯被引排序直接 FAIL；空白须逐条
排除范围内记录。

## 好作品

**入口与分工**：`SKILL.md` 为唯一入口（230 行）：三器流水线（语料年份→
主题演化→空白协议），全部脚本真实执行，输出契约优先。

| 文件 | 职责 |
|---|---|
| `scripts/corpus_year_audit.py` | 语料身份（重复 id/缺来源检出）、年份口径三分（online/print/preprint）、年度统计表、波动 vs 拐点（方向连续≥2 年且幅度≥max(2, 0.5×前值)）、趋势主张复算（direction 由窗口两端计数推出、numbers 与年度表逐格核对、emerging 须起点为 0、逐字证据回链）、口径敏感性（no_preprint 与 all 方向翻转=basis_sensitive，须显式 noted） |
| `scripts/topic_evolution_audit.py` | 别名归并（collision 检出）、同名异义登记（surface 不得同时是单一别名）、记录主题归属、演化五型事件（appear/merge/split/decline/drift；merge 须 2+前集、split 须 2+后集、appear 反漂移检查 prior 产出、decline 须 tail<head、证据不得晚于事件年）、代表作（每阶段覆盖、criterion 枚举、first_method 须"首次/first"类逐字证据、纯被引排序拦截）、长尾首创未入选登记 recovery |
| `scripts/gap_protocol_audit.py` | 前瞻协议（六要素+frozen_before_run+amendments 须时间与理由）、筛选日志全覆盖（漏筛/幻影/规则未登记检出）、空白三型（repeated_open 须≥2 独立来源、method_failure 须对象限定+逐字证据、conflict_open 须双方证据且未裁决）、排除证据链（范围内记录逐条处置，不能只写"没检索到"）、有界提案（claims+constraints 显式+禁则正则） |
| `scripts/make_demo.py` | 演示生成器：正例七件套 + 坏例九件（按器分组互不联动），RAG 2019-2024 演化弧线 |

**核心判定规则（决定本题成败）**：
1. **趋势主张逐格复算**：claim.numbers.start_count/end_count 与年度表
   逐年核对，方向必须由两端计数推出——"我觉得在涨"过不了这一关。
2. **appear 反漂移**：新主题在事件年前已有产出 → appear_but_prior_output
   （术语漂移不是新兴）；词面撞另一主题别名 → 同名冲突检出。
3. **decline 可否证**：事件年前后产出对比 tail<head 才支持衰退主张。
4. **空白排除证据链**：scope 内语料记录逐条处置（support/excluded/双方），
   未处置记录点名（in_scope_records_unhandled）——把"没搜到"包装成
   研究空白直接被抓。

## 好效果

全部结论来自**本机真跑**，两条命令复现：

```bash
python3 "$SKILL_DIR/scripts/make_demo.py"
python3 "$SKILL_DIR/scripts/corpus_year_audit.py" --corpus corpus.json --claims claims.json --out out_c/
python3 "$SKILL_DIR/scripts/topic_evolution_audit.py" --corpus corpus.json --topics topics.json --reps reps.json --out out_t/
python3 "$SKILL_DIR/scripts/gap_protocol_audit.py" --corpus corpus.json --gaps gaps.json --protocol protocol.json --proposals proposals.json --out out_g/
```

**实测（演示：RAG 演化 2019-2024，9 来源/10 记录，r03 preprint 用于口径敏感性）**：

| 项 | 结果 |
|---|---|
| 正例语料器 | 9 sources/10 records claims=2 checks=7 **blocking=0**（recovery=1：k2 口径敏感性登记 all=rising vs no_preprint=flat）（rc=0） |
| 正例主题器 | topics=6 events=4 stages=3 picks=5 checks=7 **blocking=0**（rc=0） |
| 正例空白器 | gaps=2 proposals=1 screening=10 checks=6 **blocking=0**（rc=0） |
| 坏例语料器（重复 id/缺来源/年份非整数/方向与计数矛盾/计数与表错位/证据非逐字） | **blocking=5 组 FAIL 全检出**（rc=1） |
| 坏例主题器（别名碰撞/主题未归并/同名单 sense/事件类型非法/appear 有 prior/纯被引排序/阶段失覆盖） | **blocking=7 组 FAIL 全检出**（rc=1） |
| 坏例空白器（协议未冻结/漏筛/幻影筛选/规则未登记/空白类型非法/冲突单方/已裁决矛盾/禁则主张/提案无 claims 无 constraints 无证据） | **blocking=6 组 FAIL 全检出**（rc=1） |
| 空输入×3 器 | 全部 rc=1（EMPTY_INPUT，不假成功） |
| 坏 JSON×3 器 | 全部 rc=2（INPUT_UNUSABLE） |
| 跨哈希种子 PYTHONHASHSEED=1 vs 999 | **全部产物 SHA256 完全一致** |

**诚实性声明**：演示语料是自造的 RAG 演化弧线（模拟 DPR/RAG-论文/multi-hop/
agentic 文献形态，事件与主题归属由脚本重算），坏例的"错"是构造进输入的
真实缺陷（计数错位、别名碰撞、纯被引挑选、冲突单方），每一条都对应审计器
的一条判据，不是编造的失败。

### 本轮踩到的坑（已修复并写入实现，归入「好效果」块）

1. **claims 计数必须先跑年度表再填**：正例初版凭弧线直觉填 2019=2，
   实表 2019=1 → start_count_mismatch。趋势主张的数字是**从年度表复算
   出来的**，不是叙事先行再找数。
2. **decline 判据 tail<head 的归属细节**：r09 同时挂 active retrieval+
   agentic RAG 两主题时 tail=head=1 判据不过——衰退主张要求事件年后
   该主题产出严格少于年前，主题归属要按年度表设计，不能按语义直觉。
3. **homonym surface 不得是任何单一主题别名**：正例初版把
   "retrieval-augmented generation" 同时登记为 homonym surface 和 t2
   别名 → homonym_surface_also_single_alias。同名异义须用真歧义词面
   （如 transformer），登记与别名两套体系互斥。
