---
name: bilingual-term-library
description: 专业领域中英术语库的建设、核验与维护。读取案例 input.json，按 audit（核对旧表）/ build（建新表）/ maintain（执行公开变更请求）三模式工作，产出 terms/pending/sources/evidence/changes/run-log/summary 七件套。核心纪律：关键词出现不等于定义已核实；编者转述不得进 quote；同一论文的不同入口不重复计数；不为凑数编造。适用于科研写作中需要可回查术语表的场景。
---

# 专业领域中英术语库建设 Skill

## 交付形态（先读这一段）

本 Skill 的交付物是**落盘文件**，不是对话里的文字。每个案例必须在其输出目录下产出
官方 `common/output-requirements.md` 规定的**七个文件，一个都不能少**：

| 文件 | 顶层键 | 内容 |
|---|---|---|
| `terms.json` | `library_version` + `terms` | 收录表 |
| `pending.json` | `terms` | 待补证表，`status=pending` |
| `sources.json` | `sources` | 来源（已按作品去重） |
| `evidence.json` | `evidence` | 逐条证据 |
| `changes.json` | `changes` | 变更前后与理由 |
| `run-log.json` | — | 模型/工具/模式/网络/起止/限制 |
| `summary.md` | — | 完成情况与未完成部分 |

每条术语字段：`term_id、zh、en、subfield、definition、usage_boundary、
aliases、evidence_ids、status、status_reason`。
每条证据字段：`evidence_id、term_id、source_id、excerpt_id、quote、locator、
support_type、concept_note`。`support_type` 只能是
**term_usage / definition / bilingual_mapping** 三者之一。

**没有待补证或变更也要保留空数组文件。原始自动输出另存 `raw/`。
人工修订必须写明 `actor=human` 并保留自动原始输出。**

## 一条命令跑完

```bash
python3 scripts/emit_terms.py --out /app/output
```

零参数即可运行：自动发现 `cases/C0X/input.json`，逐案处理，
产物落到各案 `output_directory`（**相对 input.json 所在目录**解析）。
退出码：`0` 全部 ready / `1` 部分 ready / `2` 全部阻塞。

独立核验（**不采信产物自报值**）：

```bash
python3 scripts/verify_terms.py --case <input.json> --out <产物目录>
```

## Step 0 · 先读契约，再动手

1. 读案例 `input.json`，确认 `mode` ∈ {audit, build, maintain}。
2. **真读** `instructions` / `output_requirements` 指向的官方文件
   （相对 input.json 解析，如 `../../common/task-instruction.txt`），
   **以它为准**，不以本文件为准。`prepare_terms.py` 的 `find_contract()`
   实际读取并把路径/字节数/SHA-256 登记进 `official_contract`，
   再从原文字面提取 14 条硬约束（`contract_constraints`）；
   字段缺失时按目录约定向上找 `common/`，找不到如实记 missing，
   **不猜内容、不伪造约束**。`scoring-overview.md` 一并按约定读取。
3. 确认 `target_term_count` 与 `quantity_policy`。题面明文：
   **「目标为范围控制，不得为凑数编造；允许不足并说明原因。」**
4. 确认 `network_policy`。参考套件是 `offline_materials_only`，
   **不得声称已完成联网检索**。
5. 读 `submission_binding`（申报领域冻结约束）与 `run_profile`
   （预算/模型记录要求），原样带入任务包与 run-log。

### 材料到位性判定（本题最容易翻车的地方）

官方公开包的 `resources` 只声明 6 个 data 文件 + 1 个 task-public-data 数据集，
**`materials/` 实物不随包分发**（题面第三节明说「全文未随包分发」）。
因此必须按下面的顺序取材料，**并如实标注来源**：

1. 案例 `input.json` 声明的 `source_index` / `existing_library` /
   `evidence_file` / `change_requests` / `brief`（相对 input.json 解析）。
2. **声明材料缺失时按角色回落**到本包自带的冻结材料
   `resources/frozen_materials/materials/`（真实公开文献的有限摘录，
   已提前公开于 GitHub）。回落逐项登记 `fallback_roles`，
   `origin=case_with_frozen_fallback` —— **官方案例输入 + 自带材料**，
   绝不冒充官方案例材料。
3. 找不到任何案例输入时，回落到包内冻结任务（三案同结构），
   `origin=bundled_frozen_materials`。
4. 两者都不可用 → `status=blocked`，但**仍然落齐七产物**（诚实空表 + 阻塞说明），
   核验器对空表标 `V00_empty_input_blocked`（退出码 3，不虚假报 0）。

`run-log.json` 的 `material_provenance.origin` 三档区分
`case_provided` / `case_with_frozen_fallback` / `bundled_frozen_materials`。

冻结材料的内容与核验方式见 `resources/frozen_materials/README.md`。

### 产物落盘确定性（评测机定位的关键）

- 产物**一律落到本次输出根** `--out`（默认 `/app/output`）下的 `CXX/`，
  **不写回输入目录树**（官方 `output_directory` 字段原样记录在
  `output_directory_declared`，但实际落盘位置与输入位置解耦）。
- `result.json` 落在输出根，`cases[].output_dir` 与 `files[]` 给**绝对路径**。
- blocked 也落最小可用产物（七件套 + raw/ + provenance），中断也有可核验留痕。

## Step 0.5 · 工具探测

本 Skill **只依赖 Python 3 标准库**，无需第三方包、无需网络、无需渲染器。
`run-log.json` 的 `tools` 字段如实记录实际用到的工具。
若运行环境提供了额外工具，不影响本流程，也不需要它们。

## Step 1 · 逐条重新取证（三模式共同的地基）

**不采信旧表自报的 `status`，也不采信旧证据自报的 `quote` 与 `support_type`。**
对每一条证据依次做四件事：

1. `source_id` 是否在来源索引里 → 否则 `V04_source_unknown`
2. `excerpt_id` 是否真存在于该来源 → 否则 `V04_excerpt_unknown`
3. `quote` 拿回**原始材料**逐字回查（归一化空白后）→ 查不到 `V02_quote_not_verbatim`
4. `quote` 是否含编者转述框架（「该文献指出」「作者认为」…）→ `V03_paraphrase_in_quote`

通过的证据再**重新分类** `support_type`，与自报值不符 → `V05_support_type_mismatch`。

### support_type 的四种定义形态（缺一不可）

判据不是「有没有出现关键词」，而是**这句话是不是在给这个术语下定义**：

| 形态 | 例子 | 判定 |
|---|---|---|
| 系动词框架 | `X is defined as …` / `X 是指 …` | definition |
| 词条式名词短语 | `Pore with width not exceeding about 2.0 nm (20 Å).` | definition |
| 括注单位 + 分词限定 | `Specific surface area (m2kg−1) determined from …` | definition |
| 条件式（句首主语即术语） | `Adsorption hysteresis arises when …` | definition |
| 中英同现括注对应 | `孔径分布（pore size distribution, PSD）…` | bilingual_mapping |
| 只是出现了这个词 | `The hysteresis loop of the sample was classified as H2 type.` | **term_usage** |

**关键防误收**：定义句里出现了某术语，不等于它定义的就是该术语。
`Porosity is defined as the ratio of the total pore volume to …`
定义的是 porosity，**不是** total pore volume。
`defines_this_term()` 要求术语处于**被定义主语位置**（句首主语 / 词条中心词 /
`are called X` 命名式），句中出现一律不算。

### 词形与变体匹配

- 单复数：`micropore` ↔ `micropores`（逐词单数化后按序匹配，不做模糊匹配）
- 专名展开式：`Brunauer–Emmett–Teller surface area` ↔
  `the Brunauer, Emmett, and Teller model`
  （要求**全部**专名命中 + 中心词组命中，只提部分人名不算）

### status 由证据档位决定

- 至少一条 `definition` 或 `bilingual_mapping`，且无未解冲突 → `collected`
- 只有 `term_usage` / 无证据 / 有冲突 → **`pending`**，并写明缺口

**`collected` 是整理者收录状态，不等于第三方评审通过。**

## Step 2 · 按模式执行

### audit（核对旧表）

1. 逐条重判 → 状态变化写 `changes.json`（`status_revision`，含 before/after）
2. 被剔除的旧证据**留痕不静默丢弃**（`evidence_rejected`）
3. 找重复词形候选 → **只报候选，不擅自合并**
4. 英文表达在材料中无出处 → 标 `mapping_unverified`，转待补证

### build（建新表）

1. 按 `brief.json` 的 `concept_topics` 逐个定位候选
2. `find_excerpts` 在来源里找真实原句（短探测词按独立词匹配，避免子串误收）
3. **`definition` 只填材料里真实的定义性原句；没有就留空并说明，绝不编造**
4. 达不到目标条数 → 记 `below_target_count`，如实少收

### maintain（执行公开变更请求）

先跑一遍 audit 的重判（**不能跳过核验直接改**），再逐项执行：

| kind | 动作 | 硬约束 |
|---|---|---|
| `verify_mapping` | 核对中英对应 | 材料里找不到就转 pending，不自造译名 |
| `merge_forms` | 合并重复词形 | **先确认同一概念**；记录 `merged_from`/`merged_into` |
| `dedupe_source` | 处理同论文不同入口 | 归到规范入口，保留 `original_source_id` 可回查 |
| `verify_boundary` | 核对边界 | 用原文替代旧转述；无原文支撑则转 pending |
| `add_term` | **尝试**新增 | 有定义级原文才动；既有条目补证据而非新建重复条目 |
| `explain_limit` | 说明访问限制 | 四种状态不混用 |

**保留 term_id**：除去有合并留痕的，旧 ID 一个都不能丢（`V09`）。

### 不把不同概念强行合并

`DISTINCT_CONCEPT_PAIRS` 是**合并禁止清单**，例如：

- `specific surface area`（上位）vs `BET surface area`（下位测定量）
- `micropore` / `mesopore` / `macropore`（IUPAC 分类中互斥）
- `pore volume`（体积量）vs `pore size distribution`（分布函数）

命中即拒绝合并并记 `merge_refused_distinct_concept`。

### 四种「读不到」状态不混用

| 状态 | 含义 |
|---|---|
| `missing` | 未提供该内容 |
| `unread` | 已有但未读取 |
| `access_failed` | 访问失败 |
| `concept_mismatch` | **概念确实不对应才用**，且须有依据 |

是否取得全文按三档显式判定：来源显式声明 > scope 说「整条/整篇读完」>
scope 说「仅/摘要/有限摘录」> 其余记 `null`（未知，不臆断）。
**不能靠「scope 里有没有『全文』二字」来推断。**

## Step 3 · 落盘

`emit_terms.py` 写七产物 + `raw/auto-result.json` + `raw/input-package.json`
+ `term_package.json` / `term_brief.md`（准备层留痕）。
包内冻结材料的产物**不写回包内**，一律落到本次运行的输出根，避免污染 Skill 包。

**证据层统一接入**（`attach_provenance`，任何退出路径都留痕，含 blocked）：
落盘后先跑一次独立核验 → `verify_report.json`（真实核验明细），
再建 `provenance.json` + `PROVENANCE.md`：
- 任务流程：Step 0–4 逐项实际执行状态（blocked 案例的取证/执行步如实记 blocked，
  不谎报 executed）
- 核验边界：从核验器真实结果读逐条结论（空表标 `empty_input`，不冒充核验通过）
- 输入清单：每个真实读到的文件（含官方契约）的路径/字节/SHA-256；
  声明但缺失的材料登记 exists=false
- 复现记录：全部脚本版本哈希 + 一条可重跑命令

## Step 4 · 独立核验

`verify_terms.py` **重新从原始材料建回查池**，不用产物自报的 `sources.json`。
这一点是防「假核验」的关键：若拿产物自报的来源当基准，
产物把 quote 和 source 一起改写就会自证通过。

## 异常与退出码

### verify_terms.py 退出码

| 码 | 含义 |
|---|---|
| 0 | 全部通过 |
| 1 | 有 critical |
| 2 | 输入不可用（缺参数 / 案例不可读 / 产物不可解析） |
| 3 | 只有 warning |

### 核验判据（V01–V17）

| code | 触发条件 | 级别 |
|---|---|---|
| `V00_empty_input_blocked` | 案例阻塞、产物为诚实空表，无实质核验对象（退出码 3，不得虚假报 0） | warning |
| `V01_outputs_incomplete` | 七产物缺失或不可解析 | critical |
| `V02_quote_not_verbatim` | 引文在原始材料中逐字查不到 | critical |
| `V03_paraphrase_in_quote` | 引文含编者转述框架 | critical |
| `V04_source_unknown` | source_id 不在来源索引中 | critical |
| `V04_excerpt_unknown` | excerpt_id 在该来源中不存在 | critical |
| `V05_support_type_mismatch` | 自报档位与重新分类不一致 | critical |
| `V06_status_mismatch` | 收录状态与证据档位不一致 | critical |
| `V07_dangling_evidence_ref` | 术语引用了不存在的证据 | critical |
| `V07_evidence_backref_mismatch` | 证据反向指回别的术语 | critical |
| `V07_orphan_evidence` | 证据指向不存在的术语 | critical |
| `V08_source_double_counted` | 同一作品被重复计数 | critical |
| `V08_work_count_mismatch` | 自报作品数与重算不符 | critical |
| `V08_baseline_not_comparable` | 产物为阻塞空表而本次重建材料含回落来源，数量基准不可比，跳过核对（如实记录） | warning |
| `V09_term_id_silently_dropped` | 旧 term_id 无留痕消失 | critical |
| `V10_merge_without_trace` | 合并未记录去向 | critical |
| `V11_revision_without_before_after` | 修订缺 before/after 键 | critical |
| `V11_revision_before_null` | 修订的 before 为空 | critical |
| `V12_unknown_access_state` | 状态不在五种枚举内 | critical |
| `V12_access_state_altered` | 输出状态与材料不一致 | critical |
| `V12_concept_mismatch_unjustified` | 用 concept_mismatch 但无依据 | critical |
| `V13_collected_without_definition` | 标 collected 却无定义正文 | critical |
| `V14_pending_without_reason` | 待补证未写明缺口 | critical |
| `V15_raw_output_missing` | 缺 raw/auto-result.json | critical |
| `V16_distinct_concepts_merged` | 不同概念被强行合并 | critical |
| `V17_network_policy_violated` | 离线任务声称已联网 | critical |
| `V17_run_log_empty` | run-log 无内容 | critical |

### 输入准备与处理期 code

| code | 含义 | 级别 |
|---|---|---|
| `unknown_mode` | mode 不是 audit/build/maintain | blocked |
| `source_index_missing` | 来源索引缺失 | blocked |
| `sources_unparsable` | 来源索引无法解析 | blocked |
| `change_requests_missing` | maintain 缺变更请求 | blocked |
| `no_case_input` | 找不到案例且冻结材料不可用 | blocked |
| `source_cards_missing` | 未找到来源卡（回查仅靠 excerpts） | warning |
| `existing_library_missing` | 声明的旧表缺失 | warning |
| `existing_evidence_missing` | 声明的旧证据缺失 | warning |
| `evidence_not_verbatim` | 旧证据被剔除 | warning |
| `duplicate_form_candidate` | 重复词形候选 | warning |
| `mapping_unverified` | 中英对应无出处 | warning |
| `topic_without_probe` | 主题无内置定位线索 | warning |
| `topic_no_material` | 材料中未见该概念 | warning |
| `no_definition_sentence` | 来源无独立定义句，已留空 | warning |
| `request_target_missing` | 请求指向的术语不存在 | warning |
| `request_kind_unsupported` | 不支持的请求类型 | warning |
| `below_target_count` | 未达目标条数（如实少收） | info |
| `merge_refused_distinct_concept` | 拒绝合并不同概念 | info |
| `add_request_declined` | 证据不足，未新增 | info |

## 自查清单（交付前逐条过）

1. 七产物齐全，空数组也留了文件？
2. `raw/` 有自动原始输出？人工修订写了 `actor=human`？
3. 每条 quote 都能在**原始材料**里逐字找到？
4. 没有编者转述混进 quote？
5. `support_type` 是重新判的，不是照抄旧表？
6. 只有 term_usage 的条目都在 pending？
7. 每条 pending 都写明了缺什么？
8. 每条 collected 都有非空 definition，且取自原文？
9. 同一论文的不同入口合并计数了？合并去向记了？
10. 旧 term_id 除了有合并留痕的，都保住了？
11. 每项修订都有 before 与 after？
12. 没有把上位/下位概念强行合并？
13. 四种读不到状态用对了，没拿 concept_mismatch 当挡箭牌？
14. 条数不足时如实说明了，没编造凑数？
15. `network_used=false`，没声称联网检索？
16. `material_provenance` 如实标了材料来源？
17. 跑过 `verify_terms.py` 且退出码 0？

## 效率约束

参考套件预算：每案 40 个 Agent 步骤、20 分钟。本 Skill 的确定性部分
（取证、分类、去重、落盘、核验）全部下沉到脚本，**一次命令完成**，
Agent 只需处理脚本标出的 `warning`/`info` 与人工裁定项，不逐条手工查文献。

**增益主张的边界**：本题评分明文要求「主张增益须提供相同输入、模型、工具和预算下的
基础 Agent 对照；没有对照，仍可评价成果和能力，不据此声称增益」。
本 Skill **未做该对照实验，因此不声称任何质量或效率增益倍数**。
可核验的是：判据实现、实测通过率、以及一次命令产出全套契约产物这一事实。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。

## 附：实测记录（2026-12 官方数据 4ca_live 全链冒烟，非声称）

官方公开数据 `4ca_live`（C01/C02/C03 三案）跑全链实测：
prepare_terms rc=0（材料发现+术语清单落盘）；emit_terms audit 模式 rc=0
（旧证据逐字回查重判，collected=0 pending=2 如实登记——不采信旧表自报
status）；verify_terms rc=0 all_pass（**--out 须指到产物子目录**
outputs/C01/C01，指到 outputs/C01 会误报产物不全）。
坏例实测：S1 证据内容替换后 T001/T002 全 pending 检出（quote 逐字回查，
旧表写 pass=true 不被采信）。audit 三模式（新增/引用/重判）以 emit_terms
audit 的实际行为为准：旧证据不在当前材料中 → 如实标 pending，不伪造 pass。
