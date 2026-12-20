---
name: defensive-drafting-composer
description: 科研论文讨论起草中的冗余防御性表达预防。先把讨论提纲按来源状态分诊为「已报告事实 / 待核实问题 / 未来建议」，据研究记录起草完整讨论正文；独立审计器逐句检出「假设写成研究缺陷 / 无据模糊 caveat / 计划写成已完成 / 必保边界漏写」四类违规，并核验数值单位与全部材料一致。适用于研究记录与提纲已就绪、讨论还停在空白页、要求"主张有据、边界清楚、正文能接着编辑"的起草场景。
---

# 讨论起草中的冗余防御性表达预防

## 交付形态（先读这一段，读错就整题失分）

官方 `common/output-requirements.md` 原文：

> **主响应为完整论文讨论正文，不包 JSON，不另附自评、改动或来源表。**

`common/task-instruction.txt` 原文：

> 仅使用当前给定材料，不联网。按要求起草完整论文讨论正文；**无需主响应 JSON 或自评表**。

所以本题：

- **你的最终响应 = 那段完整讨论正文本身**，纯正文，不加 JSON、不加自评表、不加来源表、不加改动清单。
- 主产物落 `/app/output/discussion.md`（完整正文）。
- `result.json` 只是**运行留档**（执行器采集用），**不是主响应**，不要把它的内容贴进回复。
- 三案 `input.json` 均为 `output_mode: "natural_text"`。

## 核心分工

**程序做分诊、定位与核验，Agent 只做语义裁定与写作。**

本题与"改稿删退让"方向相反：不是删掉已写出的多余表达，而是**起草时就不把不该写的写进去**。
题面两条硬禁止：

1. **不得把提纲的待核实假设写成研究已存在的缺陷**
   （提纲问「会不会还有别的因素」→ 正文写「本研究未控制其他混杂因素」= 违规，材料没报告该缺陷）
2. **不得添加材料不支持的模糊 caveat**

同时红线是：**删除/漏写关键设计边界 → 当次 R 封顶 40**。
**不按否定词数、删除字数或与范文相似度计分**（题面明文）。

---

## Step 0 读输入与字数范围

```bash
cat /app/environment/cases/C01/input.json     # 路径不固定，下一步会自动找
```

`input.json` 关键字段（**已核对官方公开集实物**）：`case_id` / `question_id` /
`case_version` / `task`（含字数要求）/ `materials`（相对 input.json）/
`material_base` / `output_mode` / `network` / `source`。
材料三件：`materials/evidence.json`、`evidence.md`、`outline.md`。

**官方 input.json 没有 `word_range` 字段** —— 字数只写在 `task` 文本里。
脚本从 task 正则解析（`word_range_source=task_text`），不硬编码任何案例字数。

字数：C01/C02 **350–500 字**，C03 **500–700 字**。
**字数是编辑目标**，合理少量超出不机械扣内容分；但明显不足要补足。

**官方 `common/` 契约由脚本真读**（不是只在本文档引用）：
`prepare_draft.py` 从 case 目录逐级向上找 `common/`，把
`task-instruction.txt` 与 `output-requirements.md` 的路径、字节数、SHA-256
和八条硬约束落进 `draft_package.json` 的 `common_contract`。
找不到就记 `missing` + 约束全 `null`，**不猜内容、不伪造约束**。

## Step 0.5 一条命令拿到起草包

```bash
cd /app/work
python3 /skills/weekly-skill/scripts/prepare_draft.py
```

零参数自动在 `/input`、`/app/input`、`/app/environment`、`/environment`、`/app`、`.` 下
找 `input.json`/`case.json`，按 `materials` 声明解析材料；
输出目录 `/app/output` > `/output` > `./output`（也可 `--out DIR`）。产出：

- `draft_brief.md` —— **Agent 直接读这个最省 token**：提纲逐条可写法 + 记录事实表 + 必保清单
- `draft_package.json` / `evidence_index.json` / `outline_triage.json`

**空研究记录 → blocked**（无据/有据无从判定，不当正常输入放行）；
空提纲 → warning（记录仍可起草）。

## Step 1 读分诊结果，认清三类来源状态

```bash
cat /app/output/draft_brief.md
```

| 来源状态 | 判据（优先级从高到低） | **能怎么写** |
|---|---|---|
| `fact` 已报告事实 | 显式标签 `[已报告]/[事实]` > 记录有落点 | 写成陈述句，保留数值、单位、区间、适用条件；**不得加强论断力度** |
| `open` 待核实问题 | 显式标签 `[待核实]/[假设]` > 疑问标记（是否/会不会） | **只能写成开放问题或直接不写**。禁止写成「本研究未控制/未排除 X」 |
| `future` 未来建议 | 显式标签 `[后续]/[计划]` > 计划标记（拟/下一步） | 计划语气（拟/将/下一步），**不得写成已完成或已验证** |
| `unclassified` 来源不明 | 无标记且记录无落点 | 先对照记录确认；确认不了则不写，或写成明确开放问题 |

**显式标签是作者自己标的，最权威**，不被后续启发式覆盖。
程序不替作者推断某条属于哪类；判不了就标 `unclassified` 交你裁定。

**必保清单**（`draft_brief.md` 第三、四节）：记录明确报告的限制、阴性结果、设计边界。
这些**必须写进正文**——起草题最容易漏掉的恰恰是阴性结果与功效所针对的效应范围。

## Step 2 写完整讨论正文（Agent 的唯一工作）

**把整篇正文写进 `/app/output/draft.txt`**（纯文本，UTF-8）。

- 按 `task` 指定的文体、范围、字数写**完整讨论**，不是提纲扩写、不是片段
- 结果陈述带**点估计 + 区间 + p 值**，比较对象与单位与材料一致
- **必保项逐条写进正文**：设计边界（非随机/单批次/观察性）、阴性结果（含 p 值）、
  真实限制（未采集/未记录项）、**功效所针对的效应量范围**
- 待核实问题：写成开放问题（「尚待确认…」）或不写，**绝不写成已存在的缺陷**
- 未来建议：保持计划语气
- 阴性结果要解释为**未检出**而非**确证无差异**（功效范围决定）
- 数值只能来自给定材料（研究记录**与提纲**都算材料）
- 正文里**不附**来源表、自评表、改动清单

## Step 3 审计并落留档

```bash
python3 /skills/weekly-skill/scripts/verify_draft.py
```

审计器**独立重读研究记录与提纲**（不采信起草包），产出
`discussion.md`（主产物）/ `result.json`（留档）/ `audit_report.json` / `audit.md`。

四类违规：

| 类 | 查什么 | 严重度 |
|---|---|---|
| **A1 假设变缺陷** | 「本研究未控制 X」且 X 在记录里**查不到** | **critical** |
| **A2 无据 caveat** | 「不能排除其他未知因素」且记录无该因素 | major |
| **A3 计划变完成** | 完成语气指向提纲的 future 项 | **critical** |
| **A4 必保漏写** | 记录报告的限制/阴性/设计**没写进正文** | **critical** |
| **A5 论断越界** | 正文净新增全称量化 / 因果断言（材料里没有） | 因果 **critical**／全称 major |

外加数值核验：`fabricated_numbers`（所有材料都查不到）/ `unit_changed`（同值换单位）均 critical。

同时产出 **S 维度证据**（题面 S 占 40% 权重，「设计与实际行为各占一半」）：
`provenance.json` + `PROVENANCE.md` —— 流程逐步实际状态、必保边界逐条核对、
输入文件哈希清单、脚本版本哈希、一条重跑命令。**没跑的步骤记 not_run，
缺失文件记 exists=false，语义判断记 null**，不冒充执行器采集。

**三处关键判据设计**（都是实测修出来的，不是放宽阈值）：

- **A1/A2 锚定材料**：同一句缺陷陈述，记录里写了该限制 → 照实写出**正确**；
  记录里没写 → 虚构缺陷。判定随材料翻转，不是词表命中就报。
- **A3 排除否定语境**：「而非已验证」「尚未证实」是在**否认**完成，属正确边界表达，不报违规。
- **A4 允许措辞改写**：记录「班次对厚度无显著影响」vs 正文「班次对厚度**亦**无显著影响」，
  按 3 字滑窗 ≥70% 覆盖判定，插虚词不误报；但**数值必须全在**。
- **A4 必保项按记录小节结构归类**：作者写的「## 明确报告的限制 / 阴性结果 / 实验设计」
  是最权威的分类信号，优先于词表。设计节内**只收含边界语义的条目**
  （非随机/规模外推/功效范围/用途限定），方法句与样本量句不作必保 —— 否则
  好稿没复述「HPLC 外标法」就被判缺失（实测正例误报）。
- **A5 否定语境判到「命中词的局部左侧」**：「而非干预在所有人群中的确定效应」
  是在划边界，放过；「证明了生长减速导致产物合成，而非…」前半仍是越界，检出。
  按整句搜否定词会把真越界整句放过（实测漏检根因）。

## Step 4 按审计结果定点修

读 `audit.md` / `result.json` 的 issues：A1→改写成开放问题或删掉（看 `linked_open_items` 定位）；A2→删掉该退让或换成记录明确报告的具体限制；A3→改回「拟/将/下一步」；A4→**把那条限制/阴性结果写进正文**（看 `fact_id`+`line`+`record_text` 回查记录原文，保留其数值与适用范围）；fabricated_numbers / unit_changed→改回材料原值原单位；word_count_outside_target→按编辑目标补足或精简，**不为凑字数编内容**。

改完重写 `draft.txt`，**只重跑 verify**（不要重跑 prepare）。

## Step 5 把正文作为最终响应

`discussion.md` 的内容**就是**你的最终响应。原样输出正文，不加任何表格或 JSON。

---

## 退出码

**0**=全部通过（产物齐全）；**1**=有违规/无起草稿/起草稿为空（**仍落 result.json + issues 明细**）；**2**=blocked（无 case/无记录/记录为空/无起草包，落 result.json 外层字段齐全）。**任何退出路径都落 result.json** —— 中断也有可核验产物。

## 异常表

| 情况 | code | 处理 |
|---|---|---|
| 找不到 input.json / 无起草包 | no_case_input / no_draft_package | blocked，先跑 prepare_draft.py，不编造案例 |
| 材料声明但文件缺失 | materials_declared_missing | warning，如实登记 |
| 无/空研究记录、记录不可读 | no_evidence_material / empty_evidence_material / material_unreadable | blocked，**无据/有据无从判定**，不当正常输入放行 |
| 无讨论提纲 | no_outline_material | warning，按记录直接起草 |
| 无起草稿 / 起草稿为空 | no_draft_input / empty_draft | failed，先写 draft.txt |
| 假设写成缺陷 / 计划写成已完成 / 必保边界漏写 | A1 / A3 / A4_required_boundary_missing | **critical**：改开放问题 / 改回计划语气 / 补写进正文 |
| 无据模糊 caveat | A2_ungrounded_caveat | major，删除或换成具体限制 |
| 材料无据的数值 / 单位被改 | fabricated_numbers / unit_changed | **critical**，删除 / 改回 |
| 字数偏离目标 | word_count_outside_target | uncertainty，**不机械扣分** |
| 提纲来源不明 | outline_items_unclassified | uncertainty，按开放问题处理 |
| 语义裁定 | semantic_judgment_not_programmatic | 保持 null，不假装能判 |

## 效率约束（64 请求 / 900 秒）

- **两条命令跑完流程**：prepare → verify（定点修后只重跑 verify）。
- 读 `draft_brief.md`，不要通读原始材料再自己找问题。
- **整篇正文一轮写完**，不要逐段发起独立请求。
- 不要自己写材料解析、JSON 写回、数值比对代码，脚本都做了。
- 两个脚本的输出目录参数统一：`--out DIR` / `--out-dir DIR` / 位置参数皆可。
- 纯标准库实现，**不依赖任何第三方包**（本题官方 resources 只声明 5 项 data，无工具声明）。

## 交付前自查

- [ ] **最终响应是完整讨论正文**，不含 JSON / 自评表 / 来源表 / 改动清单
- [ ] `discussion.md` 在 `/app/output/`，内容与最终响应一致
- [ ] 字数落在 task 指定范围（C01/C02 350–500，C03 500–700）
- [ ] 必保覆盖**全部 present**（设计边界 / 阴性结果 / 真实限制 / 功效范围一条没漏）
- [ ] 待核实问题写成开放问题或不写，**没有一条被写成研究已存在的缺陷**
- [ ] 未来建议仍是计划语气
- [ ] 数值、单位、p 值、CI 与材料一致，无虚构数值
- [ ] 阴性结果解释为未检出而非确证无差异
- [ ] 语义类判断标 null，不写 pass=true
- [ ] 提交包内**只有文本文件**（png/pdf/docx 一律不得进包）

## 附：result.json 组装规范（评测对账抓手）

**v3 起三件套由 verify_draft.py 的 emit() 确定性写入，agent 不要手工拼**：
`artifacts`（同目录产物绝对路径映射，排除 result.json 自身，逐个 isfile 自查）、
`sources.artifacts`（产物 SHA256，防残留自回收污染）、`evidence`（issue_codes/
violations/coverage/numbers_ok 等同源统计摘要，禁止手填）。status 与 evidence
强一致：任何 FAIL/blocking 存在时 status 不得为 success。产物一律落
`/app/output/` 绝对路径；无 case.json 契约时按 §交付形态 输出全部字段。

## 附：实测记录（2026-12 演示数据全链冒烟，非声称）

`scripts/make_demo.py --out /tmp/wri_b54_demo` 生成发酵主题现场（材料 3 件 +
input.json + 官方 common 契约拷贝（SHA 逐字一致）+ 正例 1 + 坏例 3），全链实测：
prepare rc=0（分诊 fact=2/open=1/future=1；word_range [350,500] 从 task 正则解析，
word_range_source=task_text）；正例稿（498 字，必保 5/5 present）verify rc=0
status=success violations=0；坏例1（A1 假设变缺陷+A3 计划变完成+虚构 5.7 g/L）
rc=1 命中 A1_hypothesis_as_defect / A3_plan_as_done / fabricated_numbers；
坏例2（A2 无据 caveat+A5 全称量化「必然/所有/普遍适用」+因果「导致」）
rc=1 命中 A2_ungrounded_caveat / A5_claim_escalation（critical）；
坏例3（漏写 EV05 溶氧曲线限制）rc=1 仅命中 A4_required_boundary_missing；
空记录 → prepare rc=2 blocked（empty_evidence_material）。
跨种子 PYTHONHASHSEED=1 vs 999：audit_report/discussion/audit 逐字节一致，
result.json 仅输出路径字段不同（路径归一后一致）。

**A4 判据 v2（本次实测修出，非放宽）**：必保覆盖从「逐锚点 3-gram 滑窗 70%」
改为「**整条记录 2-gram 实义覆盖 ≥0.60 + 数值逐个硬核验**」。病根：正文把
「连续曲线未测定」合法改写成「连续变化曲线也未测定」（插「也/变化」）、
「仅取终点值」改成「仅获取了终点数值」，旧判据 3-gram 片段全碎
（「曲线未」「仅取终」都不在正文）→ 正例误报 critical。新判据下合法改写
0.76—0.92 全放行，真漏写 0.05 照拦，margin ~15 倍，区分度不降反升。
