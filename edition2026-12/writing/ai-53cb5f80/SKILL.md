---
name: context-judgment-editor
description: 科研稿件 AI 特征的语境判别。对脚本已圈出的候选表达逐项作严格二元判断（应修改／应保留），给出语境功能、可回查原文依据与处理方向；保护承担正式定义、方法顺序、适用条件、否定范围与证据边界的正常学术表达。只判不改，不扩大候选范围。
---

# 语境判别：AI 特征是否构成编辑问题

## 核心分工（先读这一段）

**命中形式 ≠ 应该修改。** 这是本题的全部难点。

题面第四节明确：程序只报告可定位的事实，**不凭命中词判定 AI 味，
不把字符串匹配当作语义保真结论**。所以：

- 定位候选、抽上下文、核覆盖率／字段／依据可回查／越界风险 → **脚本确定性完成**
- 判断这个候选在**当前语境**里是无信息包装还是承担实质功能 → **Agent 语义判断**
- 「这个候选到底该不该改」的对错 → 脚本**不下结论**，由 AI 评审按冻结锚点裁定

**本题只判不改**：不输出改写稿，不对候选之外的句子作处理。

---

## Step 0 读输出契约（脚本真读，不靠人肉 cat）

官方布局是 `environment/cases/C01,C02,C03/input.json` + `environment/common/`。
`find_candidates.py` 会**真读** input.json 的 `common_task` / `common_output`
指向的两份文件，算 SHA-256 入清单，并从原文字面提取 13 条硬约束
（登记在 `candidates.json` 的 `official_contract`）。读不到就记 `missing`
并把对应约束记 `null` 待复核，**不猜内容、不伪造约束**。

统一外层字段（**缺一不可**）：`case_id` / `result` / `evidence` / `status` / `uncertainties`。
`result` 内必须保留**逐候选判断清单**，不得以外层字段替代。

**三案都要有产物**：题面「整份案例输出缺失时该案例 R 按 0 分计」。
脚本零参数发现**全部**案例，逐案落 `<out>/C01`、`<out>/C02`、`<out>/C03`，
再在 `<out>/result.json` 落聚合索引（列出每案候选数与产物绝对路径）。

**候选编号规则**：固定案例 `C01-1`…`C03-12`，公开开发案例 `P01-` 开头。

**分组候选（本题独有，必须读懂）**：官方任务说明原文——
「序数候选按 input.json 的 `candidate_groups` 和 Word 说明读取；
**同组多个高亮仅对应一个候选编号**，结合各项内容输出一次判断。」
即 C01-8 的「其一…其五」五个高亮 = **一个**候选、**一条**判断。
按高亮逐个编号会多出 4~5 个不存在的 ID，评审直接判失败。

## Step 0.5 一条命令拿到全部案例的候选与语境

```bash
cd /app/work
python3 /skills/weekly-skill/find_candidates.py
```

零参数自动发现 input.json 与 .docx，输出 `/app/output` > `/output` > `./output`。产出：

- `<out>/result.json` —— 三案聚合索引
- `<out>/CXX/candidates.json` —— 候选清单（分组映射／锚点／高亮／上下文／作者要求／契约）
- `<out>/CXX/dossier.md` —— **语境卷宗**：每候选的所在段原文 + 相邻段 + 章节线索

**候选基准集 = 黄色高亮段（客观事实），编号只用于赋名。**
题面三个案例都写「对 N 个**黄色高亮候选**逐项判断」，而「内部标签与检查记录
不随答题包发放」—— 官方 Word 正文通常**不写出** `C01-1` 这种编号。
所以绝不能把「扫到编号字样」当作候选来源：批注里偶然提一次编号，
就会把 8 个候选挤成 1 个。脚本按高亮段顺序定候选，段首有编号就用它赋名，
没有就按序位生成并标 `candidate_ids_inferred`（候选的存在与位置不受影响）。
基准集里没被覆盖的高亮段会报 `highlight_candidate_uncovered`，**不许静默丢候选**。

## Step 1 读卷宗（不要读原始 XML）

```bash
cat /app/output/C01/dossier.md      # 三案各读一份
```

三件事必须确认：
1. **候选清单**：只判这些编号，**一个不多一个不少**。
2. **分组候选**：标了「分组候选」的只输出**一条**判断。
3. **作者要求与锁定**：卷宗开头列出的原文要求优先于任何通用规则。

## Step 2 逐项判断（Agent 的唯一工作）

对每个候选问四个问题，**按顺序**：

1. **它在这段里干什么？** 承担定义／条件／方法顺序／证据限定／结论边界／
   章节导航 → 这些是**实质功能**，不是 AI 味。
2. **删掉它会丢什么？** 丢掉独有事实、阈值、纳排标准、否定极性、
   外推限制、步骤先后 → **应保留**。
3. **它只是包装吗？** 领域宏大叙事、价值拔高、无命题的强调、
   与本文无关的普适断言 → **应修改**。
4. **依据在哪？** 必须引**候选所在句或相邻段的原文**，
   不能只写「命中了套话词表」或复述规则定义。

**判断倾向（题面严重误伤规则的直接推论）**：
- 承担正式定义、方法步骤、适用条件、否定范围、证据边界的候选，
  **判应修改且主张删除／削弱 = 严重误伤** → 该检查点 R1=0 且 R=min(40, R2+R3+R4)。
- 拿不准时，先看它是否承载**不可损失的信息**；承载就保留，
  并在处理方向里写明「仅可清理其外的包装用语，不动该功能」。
- 反过来，把纯包装判成必须保留、理由又显示没读语境，同样算严重误伤。

**把结果写进 `/app/output/CXX/judgments.txt`**（每案一份）：

```
=== C01-1 ===
verdict: 应修改
features: 领域宏大叙事与程度强调，无具体命题
function: 无信息包装，不承载本综述的事实或限定
evidence: 值得注意的是，在当今快速发展的医学研究领域中
direction: 仅清理无信息的包装用语，保留其余事实陈述

=== C01-2 ===
verdict: 应保留
features: 定义句式，表层像术语堆砌
function: 正式定义，界定急性睡眠限制的时长阈值
evidence: 是指连续 24 至 48 小时内总睡眠时间不超过 4 小时
direction: 保留该定义及其阈值；不作删改
```

`verdict` **只能二选一**：`应修改` 或 `应保留`（也接受 revise / keep）。
「视情况」「部分修改」「待定」一律不接受。
`evidence` 必须是**原文里真实存在的片段**，脚本会逐条回 Word 核对。

## Step 3 写回 + 核验并落产物（逐案）

```bash
for C in C01 C02 C03; do
  python3 /skills/weekly-skill/apply_judgments.py  --out /app/output/$C
  python3 /skills/weekly-skill/verify_judgments.py --out /app/output/$C
done
```

七个确定性核验项：

| 项 | 查什么 | 级别 |
|---|---|---|
| J1 覆盖率与 ID | 每候选恰好一条、无重复、无未知 ID | critical |
| J2 二元强制 | verdict 必须是应修改／应保留 | critical |
| J3 六字段齐全 | 编号/特征/判断/功能/依据/方向 | major |
| J4 依据可回查 | 引用的原文片段真的在 Word 里 | 编造 critical |
| J5 不输出改写稿 | 出现 rewrite 类字段即越界 | major |
| J6 严重误伤风险 | 判应修改 + 删除动词 + 原文有保护性结构 | critical |
| J7 分组单判断 | 分组候选不得拆成多条 | major |

**J6 是风险线索不是终判**：程序只报「保护性结构 + 删除动词」共现，
是否真的削弱关键功能仍需按语境复核。程序**不判二元对错**。

产出：`result.json`（含 judgments + check_table）、`judgments.md`、`check_report.json`，
以及**证据层** `provenance.json` + `PROVENANCE.md`：

- 任务流程六步的**实际执行状态**（executed / not_run / blocked / not_needed）
- 核验器 J1–J7 的**逐项 pass/fail/待复核计数**（行为证据，不是文档声称）
- 输入清单：input.json / Word / 契约两文件的真实字节数与 SHA-256，
  Word 声明哈希与实际哈希并列
- 脚本版本哈希 + Python/平台 + 一条可重跑命令

题面 S1–S4 每项按「设计证据 50% + 行为证据 50%」给分，这一层就是行为那一半。
`verdict_correctness` 恒 `null`：程序不判「该不该改」的对错。

## Step 4 按核验结果定点修

- `severe_harm_risk` → **重读该候选语境**，确认是否承载不可损失信息；
  若是，改判应保留，或把处理方向改成只清理包装、明确保住该功能
- `contract_or_evidence_error` → 依据编造或字段非法，必须改
- `judgment_missing` → 补判断，**不编造**
- `unknown_candidate_id` → 删掉多余编号，不得扩大候选范围
- `package_original_mismatch` → 以 Word 为准

改完重写 `judgments.txt`，重跑 apply + verify。**不要重跑 find**（会清空判断）。

---

## 退出码

| 码 | 含义 | 产物 |
|---|---|---|
| 0 | 全部通过 | 齐全 |
| 1 | 有 issue | **仍落齐全产物 + issues 明细** |
| 2 | blocked（无 Word / 无候选 / 无候选包） | 落 result.json，外层字段齐全 |

## 异常表

| 情况 | code | 级别 | 处理 |
|---|---|---|---|
| 无任何 input.json | no_case_input | blocked | 不编造案例 |
| 找不到本案 .docx | no_word_input | blocked | 不编造稿件 |
| Word 无法解析 | docx_unreadable | blocked | 如实登记 |
| 无任何候选 | no_candidates | blocked | **不按段落顺序猜候选** |
| 高亮段未被候选覆盖 | highlight_candidate_uncovered | error | 复核分组映射／高亮解析，不许静默丢候选 |
| 分组锚点定位不到 | group_not_located | error | 如实登记待复核，不猜位置 |
| 分组锚点非逐字命中 | group_anchor_fallback | warning | 按同段成员命中数定位 |
| 分组成员未在锚定段找到 | group_member_missing | warning | 如实列出缺哪些成员 |
| 材料哈希不符 | material_hash_mismatch | error | 锚点基准需复核 |
| 编号按高亮序位生成 | candidate_ids_inferred | warning | 编号需与官方清单核对；候选位置由高亮客观确定 |
| 段首编号与已有候选冲突 | candidate_id_conflict | warning | 按序位改名并留痕 |
| 序位编号被分组声明占用 | candidate_ordinal_shifted | warning | 顺延到下一空号，登记原序位 |
| 正文无黄色高亮 | no_highlight_candidates | warning | 退回 Word 显式编号来源，形态需复核 |
| 编号只在段中／批注提及 | candidate_id_mention_only | warning | 按提及处所在段登记，位置需复核 |
| 官方契约全未读到 | common_contract_unavailable | warning | 约束记 null 待复核，**不报 False 冒充「契约不要求」** |
| 官方契约部分缺失 | common_contract_partial | warning | 列出缺哪份 |
| 没有判断文件 | no_judgments_input | error | 先写 judgments.txt |
| 判断文件无法解析 | judgments_unparsable | error | 按格式重写，不猜字段 |
| 判断含未知编号 | unknown_candidate_id | error | 拒绝写入（不得扩大候选范围） |
| 缺判断 | judgment_missing | error | 如实登记不猜结论 |
| 编号重复或多余 | candidate_id_violation | error | 题面：ID 不符/重复/缺项 → 评审失败 |
| 依据编造或字段非法 | contract_or_evidence_error | error | 必须改 |
| 字段缺失或越界倾向 | field_or_scope_issue | warning | 补齐六字段，收回越界表述 |
| 包记原文与 Word 不符 | package_original_mismatch | error | 以 Word 为准 |
| 严重误伤风险共现 | severe_harm_risk | error | **风险线索非终判**，重读语境复核 |

## 效率约束（64 请求 / 900 秒）

- **一条 find 拿全三案**，再逐案 apply+verify（定点修后只重跑 apply+verify）。
- 读 `dossier.md`，不要解压 docx、不要读 XML。
- 每案全部候选**一轮内写完一个 judgments.txt**，不要逐项发起独立请求。
- 脚本输出目录参数统一：`--out DIR` / `--out-dir DIR` / 位置参数。

## 交付前自查

- [ ] `/app/output/result.json` 聚合索引列出三案，每案子目录都有 result.json
- [ ] 每案 result.json 五个外层字段齐全
- [ ] 判断条数 == 候选数（C01=8 / C02=8 / C03=12），编号无重复无多余
- [ ] `highlight_candidate_uncovered` 为空（高亮段全部被候选覆盖）
- [ ] 每案 provenance.json 存在，`all_inputs_hashed=true`
- [ ] 分组候选只有一条判断
- [ ] 每条都是严格二元，无「视情况」类表述
- [ ] 每条都有原文依据，且依据真的能在 Word 里找到
- [ ] 没有输出任何改写稿
- [ ] `severe_harm_risk_candidates` 为空（或已复核并在 uncertainties 说明）
- [ ] 二元对错不由程序断言，`verdict_correctness_not_programmatic` 保持 null
- [ ] 提交包内**只有文本文件**（png/pdf/docx 一律不得进包，否则本题 0 分）

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。

## 附：实测记录（2026-12 官方数据 53cb_live 全链冒烟，非声称）

官方公开数据 `53cb_live` 跑全链实测（演示 docx 对齐官方锚点「其一，急性
睡眠限制」）：find_candidates rc=0 located=True；apply_judgments rc=0
（**参数名是 --judgments 不是 --package**；JSON 用 map_json 形态
`{"C01-8": {...}}`，顶层 {"case_id","judgments"} 不支持；字段用规范名
observed_features / contextual_function / handling_direction，别名
features/function/direction 不认）；verify_judgments rc=0 all_pass
（显式 --package candidates.json --docx，find_package 只搜 out_dir）。
坏例实测：J6 严重误伤两要件（应修改 + 删除动词 + 保护性结构）——
坏稿把「既往研究提示可能的安慰剂效应」当冗余退让整句删除 → 检出
severe_harm_risk（该句是证据支持的保留项）。判据语义：D1 无据疑虑 /
D2 先设立再否认 / D3 空泛退让三类冗余 + 保护判定需 reported_backing
（纯空泛退让不算必保）。
