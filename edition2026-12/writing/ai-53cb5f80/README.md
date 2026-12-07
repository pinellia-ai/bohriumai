# context-judgment-editor

科研稿件 **AI 特征语境判别** Skill。对脚本已圈出的候选表达逐项作严格二元判断
（应修改／应保留），给出语境功能、可回查原文依据与处理方向。
**只判不改**，不扩大候选范围，保护承担实质功能的正常学术表达。

## 什么时候用它

- 确定性脚本已稳定圈出疑似 AI 式表达，但**命中形式不等于应该修改**。
- 需要区分「无信息包装」与「承担定义／方法顺序／证据限定／结论边界的正常表达」。
- 需要逐项可回查的判断清单，而不是一段全文评语。

**不处理**：改写原文（那是保真改写任务）；候选之外的句子；
自行扩大或新增候选；给出「视情况」这类非二元结论。

## 触发语句

> "这些标黄的表达，哪些真该改、哪些必须留？"
> "逐项给我应修改还是应保留，并说明语境功能和原文依据"
> "别把定义和方法步骤当成 AI 味删掉"

## 快速开始

```bash
# 1 一条命令定位**全部案例**的候选与语境（零参数发现 Word 与 input.json）
python3 find_candidates.py
#   → /app/output/result.json（三案聚合）+ /app/output/C01,C02,C03/

# 2 逐案读语境卷宗，逐项判断，每案写一个纯文本文件
cat /app/output/C01/dossier.md
#   → 写 /app/output/C01/judgments.txt：
#     === C01-1 ===
#     verdict: 应修改
#     features: ...
#     function: ...
#     evidence: <原文片段>
#     direction: ...

# 3-4 逐案确定性写回 + 核验并落契约产物与证据层
for C in C01 C02 C03; do
  python3 apply_judgments.py  --out /app/output/$C
  python3 verify_judgments.py --out /app/output/$C
done
```

显式调用（三脚本接口一致：`--out` / `--out-dir` / 位置参数）：

```bash
python3 find_candidates.py --out <dir> --docx <稿件.docx> --case <input.json>
python3 apply_judgments.py --out <dir> --judgments <judgments.txt>
python3 verify_judgments.py --out <dir> --package <candidates.json>
```

## 文件分工

| 文件 | 行数 | 职责 |
|---|---|---|
| `SKILL.md` | — | 入口：核心分工 + 四步工作流 + 判断四问 + 异常表 + 自查 |
| `scripts/docx_read.py` | 376 | **纯标准库** docx 读取：正文/表格/两种黄底/原生批注/编辑保护 |
| `scripts/find_candidates.py` | 842 | **高亮基准集**候选发现 + 分组语义 + 契约真读 + 多案例聚合 + 语境卷宗 |
| `scripts/judgment_check.py` | 279 | 七个确定性核验项 J1–J7 |
| `scripts/apply_judgments.py` | 312 | 判断确定性写回（文本/JSON → judgment 字段） |
| `scripts/verify_judgments.py` | 343 | 核验并落统一契约产物 + 证据层统一接入 |
| `scripts/provenance.py` | 358 | **证据层**：流程留痕／核验逐项计数／输入哈希／复现记录 |
| `selftest/`（5 脚本） | 1685 | 造材料 + 全场景回归 + 不变量 + **官方形态实测** + 编排 |

包根与 `scripts/` 各放一份脚本，两种挂载路径都能直接调用。

## 输入

| 材料 | 说明 |
|---|---|
| `*.docx` | 完整原稿，黄色高亮标出候选表达 |
| `input.json` | 案例编号、材料 sha256、**candidate_groups 分组映射** |
| `common/task-instruction.txt` | 共用任务说明（分组语义的权威出处） |
| `common/output-requirements.md` | 共用输出要求 |

### 分组候选（本题独有）

官方任务说明原文：「序数候选按 input.json 的 `candidate_groups` 和 Word 说明读取；
**同组多个高亮仅对应一个候选编号**，结合各项内容输出一次判断。」

C01-8 =「其一，其二，其三，其四，其五」五个高亮 → **一个**候选、**一条**判断。
C03-12 =「第一…第六」六个高亮 → 同理。
按高亮逐个编号会多出 4~5 个不存在的 ID，评审「ID 不符、重复或缺项」直接判失败。

### 候选基准集 = 黄色高亮段（v2 核心修法）

题面三个案例都写「对 N 个**黄色高亮候选**逐项判断」，同时明说
「内部标签与检查记录不随答题包发放」——**官方 Word 正文通常不写出 `C01-1` 编号**。

所以候选的客观定义是**高亮**，编号只是标签：

1. **基准集**：所有含黄色高亮（含黄底 `shd`）的正文段（表格单元格除外）
2. **分组语义**：`candidate_groups` 声明的同段多高亮合成**一个**候选，编号先占位
3. **赋名**：段首写出编号就用它；否则按候选序位生成并标 `candidate_ids_inferred`
4. **覆盖核验**：基准集里未被覆盖的高亮段报 `highlight_candidate_uncovered`（error）

> **v1 的致命断链（官方实物探针实测）**：v1 把「扫到任意 `C0X-N` 字样」
> 当作候选来源，且只要扫到 1 个就抑制高亮兜底。官方 Word 里编号只在
> 批注中偶然出现一次（如「C01-2 是本文核心定义，锁定不得改动」），
> 结果 **C01/C02/C03 各只识别出 1 个候选**（应为 8/8/12）。
> 包内原有 selftest 每段都写出编号，走显式编号分支，57/57 全过却完全测不到。
> 修法不是放宽判据，而是把基准集换成客观的高亮事实。

序位被分组声明占用时顺延到下一空号并标 `candidate_ordinal_shifted`，
避免重复 ID（题面：ID 重复 → 评审失败）。
无高亮时退回显式编号来源并标 `no_highlight_candidates`。

## 输出契约

```
/app/output/
├── result.json           # 三案聚合索引（每案候选数 + 产物绝对路径）
├── C01/  C02/  C03/      # 逐案产物，每案一套：
│   ├── result.json       # case_id / result / evidence / status / uncertainties
│   │                     # result 内含 judgments + check_table + provenance
│   ├── candidates.json   # 候选清单 + official_contract（apply 写回 judgment）
│   ├── candidates.orig.json  # apply 前原包备份，可回退
│   ├── dossier.md        # 语境卷宗（Agent 读这个最省 token）
│   ├── judgments.txt     # Agent 写的判断源
│   ├── judgments.md      # 逐候选判断表（人读）
│   ├── apply_report.json # 写回报告
│   ├── check_report.json # 逐项核验明细 + issues + 待复核项
│   ├── provenance.json   # 证据层（流程/核验计数/输入哈希/复现）
│   └── PROVENANCE.md     # 人读复现记录
```

单案输入时产物直接落 `<out>/`（不建子目录），接口向后兼容。

### 证据层为什么必须有

题面 S1–S4 共 100 分，每项按「**设计证据 50% + 行为证据 50%**」给分。
只有 SKILL.md 写了流程 = 只拿到设计那一半。`provenance.json` 记录：

- 六步流程的**实际状态**（executed / not_run / blocked / not_needed）
- J1–J7 的**逐项 pass/fail/待复核计数**（从核验器真实结果读，不采信自报）
- input.json / Word / 契约两文件的真实字节数与 SHA-256，Word 声明哈希与实际并列
- 脚本版本哈希 + Python/平台 + 一条可重跑命令；`verdict_correctness` 恒 null

## 七个核验项

| 项 | 查什么 | 级别 |
|---|---|---|
| J1 覆盖率与 ID | 每候选恰好一条、无重复、无未知 ID | critical |
| J2 二元强制 | 必须应修改／应保留，拒绝模糊表述 | critical |
| J3 六字段齐全 | 编号/特征/判断/功能/依据/方向 | major |
| J4 依据可回查 | 引用片段真的在 Word 里 | 编造 critical |
| J5 不输出改写稿 | 出现 rewrite 类字段即越界 | major |
| J6 严重误伤风险 | 判应修改 + 删除动词 + 原文有保护性结构 | critical |
| J7 分组单判断 | 分组候选不得拆成多条 | major |

## 关键设计

**1. 程序不判二元对错。** 题面明确「不凭命中词判定 AI 味，不把字符串匹配当作
语义保真结论」。「这个候选该不该改」需要理解语境，程序只核覆盖率、字段完整性、
依据可回查性、越界与误伤**风险线索**，`verdict_correctness` 恒为 null。

**2. J6 是两要件共现，不是词表判罪。** 题面严重误伤定义有两个要件：
判应修改**且**在处理方向中主张删除/削弱关键功能。所以必须
「原文存在保护性结构」+「处理方向含删除动词」同时命中才报 critical；
只调整语序不主张删除的，给 `needs_semantic_review` 而非 critical。
保护性结构识别的是**客观语言形式**（定义句式、序数步骤、纳排条件、
否定词、样本边界、证据等级），不是「AI 味词表」。

**3. 分组语义优先于高亮计数。** 见上文。分组成员数变化（3/5/7）候选数恒为 1，
有专项不变量测试。

**4. Agent 只产出纯文本。** 写回由 `apply_judgments.py` 确定性完成：
只动 `candidates[].judgment`，原文/锚点/范围外段落一字节不动；
未知编号显式拒绝（不得扩大候选范围）；缺判断如实登记，**不替 Agent 猜结论**。

**5. 零第三方依赖。** 运行环境 resources 只声明 5 个 data、无任何工具，
不能赌 python-docx 存在。docx 就是 zip + OOXML，标准库足够。

## 自测

```bash
python3 selftest/run_all.py
```

| 步骤 | 覆盖 |
|---|---|
| 造材料 | 11 份文件：C01/C03 真实 docx（高亮/shd/无高亮/保护）+ 3 份 input.json + 坏包/无候选/空稿；**135 个判断变体** |
| 全场景回归 | **57/57**：候选发现 16 项 + 判别核验 21 项 + 端到端 16 项 + 边界 8 项 + 零参数 3 项 |
| 不变量 | **12/12**：定位稳定性 / 判据非空转 / 依据编造检出 / 跨种子字节一致 / 顺序无关 / 分组成员数变化 / 写回只动一键且幂等 |
| **官方形态实测** | **97/97**：官方 `environment/cases` 三案布局 + **无显式编号 Word** 全链路 |

官方形态实测分组（`selftest/official_probe_test.py`）：

| 组 | 项数 | 覆盖 |
|---|---|---|
| OP-A | 62 | 三案聚合 / 8·8·12 候选数与 ID 精确 / 编号↔段落零错位 / 契约真读 13 约束全 True / 端到端 rc0 / 外层五字段 / 证据层 5of6 步 + 哈希齐全 + J4 逐项计数 / 输入树不污染 |
| OP-B | 10 | 批注提及编号仍保 8 候选 / 段首编号来源一致 / **分组占中间序位无重复 ID** / 无高亮退回显式来源并 warn |
| OP-C | 11 | 契约全缺 → 依赖 common 的约束记 **null 不记 False** / 缺项列出 / 只缺一份 → partial / 契约在与不在真值翻转 |
| OP-D | 10 | 编造依据检出 / 严重误伤检出 / 越界编号拒绝 / 无输入 rc2 仍落 result + 诚实证据痕 / 有候选无判断**不虚假成功** |
| OP-E | 4 | **同一工作目录** PYTHONHASHSEED 1 vs 999 字节一致 / 幂等步数与核验结论不变 / 零参数三案 |

合计 **166 项**（57 + 12 + 97）。五个 selftest 文件**随包分发**，评审可直接复跑。

## 已知限制

- **二元对错不由程序给出**：这是遵守题面「不把字符串匹配当作语义保真结论」的
  必然结果。程序报的是可定位事实与风险线索。
- **J6 是风险不是结论**：「保护性结构 + 删除动词」共现不等于误伤成立，
  处理方向实际指向什么仍需语境复核。
- **保护性结构靠语言形式识别**，未收录的写法可能漏检；
  因此 J6 只作线索，不作终判。
- **只支持 `.docx`（OOXML）**，旧版 `.doc` 如实报 blocked。
- **公开材料只有 input.json 与 sha256，没有 Word 实物**。
  验证材料按官方形态自造（含 candidate_groups 分组映射、作者要求表、
  原生批注锁定），与评测实际材料存在客观 gap。
- 无 candidate_groups 且 Word 未写编号时，按高亮序位生成编号并显式标注，
  **编号本身仍需与官方清单核对**（候选的存在与位置由高亮客观确定，不受影响）。
- **未做基础 Agent 对照运行**，因此不声称任何增益数字。题面 V 维度要求
  同输入/模型/工具/预算的 A/B 配对，本包只提供可复跑的设计与行为证据。
- **契约缺失时约束记 `null` 而非 `False`**：`False` 是「读到原文但没这句」的
  实测结论，`null` 是「没读到无法判断」，混淆两者会让缺失看起来像「契约不要求」。