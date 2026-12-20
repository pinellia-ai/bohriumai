# SUBMISSION｜科研选题与创新性评估审计 Skill（041f89c5）

## 好任务

**面向的任务**：科研选题与创新性评估（research proposal / novelty assessment）的
**可核对性审计**——创新主张是否相对真正的最近邻成立、可行性结论是否逐条前提
支撑、"检索不到"有没有被包装成"无人研究"。适用对象是基金评审、开题答辩、
AI 生成 research proposal 的质量把关。

**典型输入**：`case.json`（output_contract + 9 来源/10 记录语料）、检索筛选表
`records.csv`（record_id/decision/reason/quote/locator）、原始语料目录 `corpus/`
（quote 独立回核用）、前瞻协议 `protocol.json`、可行性前提 `premises.csv`、
创新主张 `claims.csv` 与最近邻 `neighbors.csv`。

**期望产出**：`screening.csv` + `evidence_verify.csv` + `coverage.csv` +
`protocol_status.json` + `counts.json`、`reconciliation.csv`、
`premise_audit.csv` + `risk_register.csv` + `feasibility.json`、
`boundary_matrix.csv` + `novelty_verdict.csv` + `nearest_check.csv` 共
**13 个对账产物** + result.json。

**明确不处理**：不判断选题学术价值高低、不做文献检索本身、不声称全局完备/新颖/
已完成实验（禁则双写进 screening OVERCLAIM 与 novelty BANNED 正则）。

**为什么值得做**：现有 AI 选题评估的三类典型事故：①"检索不到=尚无人研究"——
把检索空白当学界空白，越界表述（首次/填补空白/无人研究）直接写进结论；
②"技术路线可行"——一句空话，前提没来源没验证方式没失效后果；
③创新性评估挑软柿子——拿不相干的旧工作当对照，五维相似度 0.0 也敢说
novel。本 Skill 把三类事故全部变成**脚本真算**：quote 必须在原始语料逐字命中
（七类判定含 truncated 断章取义检测）、前提三态（sourced/assumed/unknown）
各自有硬性要求、创新分级由五维覆盖矩阵算出（方法被覆盖只能判场景迁移）。

## 好作品

**入口与分工**：`SKILL.md` 为唯一入口（309 行）：三器流水线（筛选回链→
可行性前提→创新边界）+ reconcile 对账，全部脚本真实执行，输出契约优先。

| 文件 | 职责 |
|---|---|
| `scripts/screening_audit.py` | 前瞻协议冻结（frozen_at+六要素+时间窗外纳入检出）、逐字回核七类判定（exact/whitespace/truncated/paraphrase/mismatch/missing/too_short——**truncated 检测 quote 是否截断同句续文**）、重复登记须指向首条（虚增证据条数检出）、越界表述拦截、检索为空诚实降级（partial，只登记检索范围内未检出） |
| `scripts/feasibility_premise.py` | 前提三态（sourced 须定位/assumed 须验证方式+失效后果/unknown 不得当满足）、need/have 量化缺口（数字比较，绝不猜数）、硬约束类别（data/ethics）缺口直 hold 不可用假设绕过、裁定由前提状态算出（hold/conditional/go）+ risk_register 按严重度排序 |
| `scripts/novelty_boundary.py` | 五维覆盖矩阵（object/method/data/metric/condition，unknown 显式登记不算不同）、取最严格邻居裁定（不能用最弱邻居抬高创新）、防挑软柿子（最高相似度<0.4 FAIL）、场景迁移硬规则（方法被覆盖+对象/条件不同=application_transfer，自述 method 即越界）、分级由矩阵算出（covered/novel_candidate/incremental/combinatorial/undetermined——unknown≥3 不得默认算创新） |
| `scripts/reconcile.py` | 三种 counts.json 形态对账，无可核项退 2（不假装通过） |
| `scripts/make_demo.py` | 演示生成器：正例六件套 + 坏例三件（各器独立），低资源语言蒸馏压缩 RAG 选题 |

**核心判定规则（决定本题成败）**：
1. **quote 独立回核**：纳入判定必须由原始语料逐字支撑——不是相似、不是转述；
   truncated 判定专打"引用半句改变语义"的断章取义。
2. **裁定不由自述决定**：可行性 verdict 由前提状态+缺口算出（硬约束 unknown/short
   → hold 不可绕过）；创新 grade 由覆盖矩阵算出（自述 method 但方法被覆盖 →
   越界分级 FAIL）。
3. **防挑软柿子**：所有邻居五维相似度都 <0.4 = 没找真正相近的工作，FAIL；
   分级取**最严格**邻居（covered 最多）做基准。
4. **unknown 的纪律**：信息不足的维显式登记 undetermined（须补材料），
   不得默认算创新——这是本题最容易失分的地方。

## 好效果

全部结论来自**本机真跑**，两条命令复现：

```bash
python3 "$SKILL_DIR/scripts/make_demo.py"
python3 "$SKILL_DIR/scripts/screening_audit.py" records.csv --corpus corpus --protocol protocol.json --out out_s/
python3 "$SKILL_DIR/scripts/feasibility_premise.py" premises.csv --out out_f/
python3 "$SKILL_DIR/scripts/novelty_boundary.py" claims.csv neighbors.csv --out out_n/
```

**实测（演示：低资源语言知识蒸馏压缩 RAG 模型，9 来源/10 记录/2 最近邻/6 前提/2 主张）**：

| 项 | 结果 |
|---|---|
| 正例筛选器 | records=10 sources=9 exact=10 **ALL PASS**，协议 frozen=True issues=0（rc=0） |
| 正例 reconcile | 7 checks 全 PASS（rc=0） |
| 正例可行性 | 6 前提 sourced=3 assumed=3，**conditional**（风险登记 2 high：GPU 预算缺口/IRB 待批），裁定由状态算出非自述（rc=0） |
| 正例创新边界 | claims=2 cells=20：c1=application_transfer（方法被 n1 覆盖+对象不同）+ c2=novel_candidate（3 维实质不同）**ALL PASS**（rc=0） |
| 坏例筛选器（quote 转述/越界表述/重复未登记/无理由/无定位/窗外纳入/幻影 duplicate） | **5 FAIL + 协议 1 issue 全检出**（rc=1） |
| 坏例可行性（ethics unknown 硬约束/sourced 无定位/assumed 无验证/非法类别/缺口无缓解） | **verdict=hold + 4 FAIL 全检出**（rc=1） |
| 坏例创新边界（自述 method 被覆盖越界/禁用词"填补空白"/无证据定位/非法 claim_type） | **4 FAIL 全检出**（rc=1） |
| reconcile 边界态 | 可核项 FAIL → rc=1；无可核项 → rc=2（不假装通过） |
| 空表头/坏输入 | 全部 rc=2 |
| 跨哈希种子 PYTHONHASHSEED=1 vs 999 | **全部产物 SHA256 完全一致** |

**诚实性声明**：演示语料是自造的低资源语言 NLP 文献形态（模拟 distillation/
cross-lingual/benchmark 文献），坏例的"错"是构造进输入的真实缺陷（转述冒充
引用、ethics 拿 unknown 顶、自述 method 抬级），每一条都对应审计器的一条判据，
不是编造的失败；正例 feasibility 的 conditional 是裁定器按 3 项 assumed 算出的
带条件结论，不是"全绿应付"——risk_register 里每个条件都有验证方式与失效后果。

### 本轮踩到的坑（已修复并写入实现，归入「好效果」块）

1. **相似度阈值 0.40 是硬门槛**：c1 与 n1 五维词面只共享 method 维时最高相似度
   仅 0.2 → "疑似挑软柿子" FAIL。最近邻的构造必须五维词面真实贴近
   （把 object/data/metric/condition 逐步对齐到 0.4 才过）——这正是该判据
   的设计意图：没有真正相近的对照就没有资格谈 novel。
2. **duplicate 判定按标题归一匹配**：r09b 标题带"(mirror)"后缀时找不到同题
   首条 → FAIL。假去重检测靠标题严格相等，重复记录必须与首条同题。
3. **ethics unknown 直接 hold**：硬约束类别（data/ethics）状态 unknown 时
   不可视为满足、不可用假设绕过——正例初版 p6 标 unknown 导致 hold，
   演示 conditional 需把前提改为"assumed+验证方式+失效后果"齐备。
4. **premises.csv 列数须与表头严格一致**：行尾多余空字段会生成 None 键，
   生成器必须截断到 10 列——CSV 输入以脚本验收口径为准。
