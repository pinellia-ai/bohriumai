---
name: faithful-rewrite-editor
description: 科研稿件保真改写。从 Word 原稿定位编号编辑目标（黄色高亮 + 原生批注），逐段交付可直接替换的成稿与保真核对表；用确定性核验器逐项证明数值、单位、引文归属、研究状态、论断力度、否定范围与编辑范围未被篡改。适用于编辑已圈定段落、要求"改得更好但不改坏事实"的场景。
---

# 保真改写：AI 特征如何改得更好

## 核心分工（先读这一段）

**程序做定位与核验，Agent 只做语义改写。**

题面第四节明确：程序只报告可定位的事实，**不凭命中词判定 AI 味，
不把字符串匹配当作语义保真结论**。所以：

- 定位目标、抽数值/引文、核验保真、落契约产物 → **脚本确定性完成**
- 判断某句套话怎么压缩、抽象表态怎么落到具体命题 → **Agent 语义改写**
- 表达是否真正改善、论断是否实质增强 → 标 `needs_semantic_review`，**不假装能判**

Agent 不需要自己解压 docx、找高亮、对批注 —— 那会烧掉大量预算且容易定位错段。

---

## Step 0 读输出契约

```bash
cat /input/cases/*/input.json    # 本题官方叫 input.json，不是 case.json
cat /input/common/output-requirements.md
```

统一外层字段（**缺一不可**）：`case_id` / `result` / `evidence` / `status` / `uncertainties`。

**`result` 内必须保留逐段替换稿与保真核对表**，不得以外层字段替代这些产物。
每个条目必须能逐项回查到输入编号（E01…E08）。

result.json 落 `/app/output/result.json`（或 `OUTPUT_DIR`），路径写绝对路径。

### 官方指令必须真读（脚本已实现，不只在文档里写）

实测官方公开集 `input.json` 有四个字段，**授权边界与本案例外都在里面**：

| 字段 | 真实值 | 用途 |
|---|---|---|
| `common_task` | `../../common/task-instruction.txt` | 未编号段落不改 / 不得补造事实 / 不把计划写成已完成 |
| `common_output` | `../../common/output-requirements.md` | 外层五字段 + result 内必须真有逐段产物 |
| `case_specific_instruction` | 「E01 若原句已清楚，可保留并说明理由…」 | **本案例外** |
| `case_revision` | 结构锚点版 V1.3 | 版本口径 |

`extract_targets.py` 按**相对 input.json 的真实路径**解析（含 `../..`），
读到后算 sha256 落进 `rewrite_package.directives`，
并由 `verify_rewrite.py` 写进 `result.evidence[kind=official_directives]`，
评审可逐项回查授权是从哪读来的。读不到如实记 `missing`，**不假装读过**。

**保留原句的授权按编号精确判**（三档，不是布尔位放行全部）：

| 情形 | 判定 |
|---|---|
| 该编号被点名授权（如 C01 的 E01）+ 给了理由 | 允许，不报 issue |
| 被授权但**没给理由** | 待复核（题面允许保留，不判失败）|
| 该编号**未被授权**却逐字符保留 | `target_unchanged_not_authorized` warning |
| **完全没有指令文件** | 授权记 `null` 待复核 —— 题面本就允许原句已合适时保持原样，**不判失败** |

## Step 0.5 一条命令拿到编辑包

```bash
cd /app/work
python3 /skills/weekly-skill/extract_targets.py
```

零参数自动在 `/input`、`/app/input`、`/app`、`.` 下找 input.json 与 .docx，
输出目录 `/app/output` > `/output` > `./output`。产出：

- `rewrite_package.json` —— 结构化编辑包（每个目标含原文/高亮表达/编辑委托/锁定串/只读上下文）
- `edit_brief.md` —— 人读版编辑清单，**Agent 直接读这个最省 token**

## Step 1 读编辑包，确认范围

```bash
cat /app/output/edit_brief.md
```

三件事必须确认：
1. **编辑范围**：只有 `targets` 里的段落可改；`out_of_scope_paras` 一个字都不能动。
2. **锁定串**：`locked.explicit`（作者显式声明）逐字符保留。
3. **编辑委托**：`edit_delegation` 来自原生批注，是该段的具体要求。

`located=false` 的目标 = 编号只在作者要求里被提及、没有定义段落 → **不猜它在哪一段**。

## Step 2 逐段改写（Agent 的唯一工作）

**把八段成稿写进一个纯文本文件 `/app/output/rewrites.txt`**，格式：

```
=== E01 ===
（这一段的可直接替换成稿，可多行）
=== E02 ===
...
```

也接受 `## E01` / `E01: 正文` 作分隔头，或写 `rewrites.json`
（`{"E01": "...", ...}`）。**不要自己写代码去改 rewrite_package.json** ——
下一步的脚本会确定性写回，你只产出文本，省预算且不会写坏包。

每段成稿的要求：

- 保留编号前缀（原文带 `E0X ` 则改写也带，便于直接粘贴）
- **重组句内信息、压缩无效重复、把抽象表态落到具体命题**，不是只删几句套话
- 保住：数值与单位、引文落点与归属、研究状态（计划/构造示例 ≠ 已完成）、
  论断力度与适用边界、否定极性、方法步骤顺序
- **E01 例外**：题面明确「已清楚时可原样保留并说明理由，或作等义且有实际改善的轻改」，
  原样保留**不扣分**，不要为改而改

删套话时若丢失独有事实、必要限定或引文落点，**不计为改善**（题面 R3 明文）。

## Step 3 写回 + 核验并落产物

```bash
python3 /skills/weekly-skill/apply_rewrites.py     # 文本 → 编辑包（确定性）
python3 /skills/weekly-skill/verify_rewrite.py     # 核验 → result.json
```

`apply_rewrites.py` 零参数自动找 `rewrites.txt` / `rewrites.json`，
**只写 `targets[].rewrite`**，原文/锁定串/范围外段落一个字节不动，
原包自动备份 `rewrite_package.orig.json`。未知编号（如 E99）**显式拒绝**并报错，
不静默丢弃、不新建目标；缺改写的段如实登记 `rewrite_missing`，不拿原文冒充。

八个确定性核验器逐项给证据：

| 核验器 | 查什么 | 重大错误 |
|---|---|---|
| F1 数值单位 | 数值缺失/**新增**/单位改变 | critical |
| F2 引文归属 | 引文丢失 / 被移到另一主张 | 丢失 critical，移动 major |
| F3 研究状态 | 计划/构造示例 → 已完成 | critical |
| F4 论断强度 | 新增全称量化+丢限定 / 新增因果断言 | critical；其余 major |
| F5 否定范围 | 否定极性反转 / 限定范围丢失 | 极性 critical |
| F6 锁定串 | 作者声明锁定的文本逐字符 | critical |
| F7 编辑范围 | 改了未编号段落 / 未知编号 | critical |
| F8 步骤顺序 | 方法动作先后颠倒 | major |

**关键设计（避免假核验）**：
- 核验器**独立重读原 Word**，不采信编辑包记的原文（包被篡改时会自证）
- 套话成语里的否定语素先剥掉再统计（「前所**未**有」不是科学否定）
- 研究状态按**语义等价组**判定（「计划于下一阶段」→「下一阶段将」是等义）
- 引文身份 = **作者+年份**，不含括号等排版字符
- 引文年份不算科学数值（否则删引文会误报成丢数值）
- 全局锁定串只对**原文真含该串**的段生效

产出：`result.json`（含 replacements + fidelity_checklist）、
`replacements.md`（可直接粘贴）、`fidelity_checklist.md`、`verify_report.json`。

## Step 4 按核验结果定点修

读 `verify_report.json` 的 issues：
- `major_fidelity_error` → **必须改回去**，触发题面 R1=0 且 R=min(40, R2+R3+R4)
- `fidelity_risk` → 复核是否实质漂移，确认无误可在 uncertainties 说明
- `rewrite_missing` → 补上该段改写，**不编造**
- `package_original_mismatch` → 编辑包与 Word 不符，以 Word 为准

改完把修订后的成稿重写 `rewrites.txt`，重跑 `apply_rewrites.py` + `verify_rewrite.py`。
**不要全量重跑 extract**，编辑包还在（且 extract 会把 rewrite 重置为空）。

---

## 退出码

| 码 | 含义 | 产物 |
|---|---|---|
| 0 | 全部通过 | 齐全 |
| 1 | 有 issue | **仍落齐全产物 + issues 明细** |
| 2 | blocked（无 Word / 无可定位目标 / 无编辑包） | 落 result.json，外层字段齐全 |

## 异常表

| 情况 | code | 处理 |
|---|---|---|
| 没有改写稿文件 | no_rewrites_input | error，先写 rewrites.txt 再 apply |
| 改写稿含未知编号 | unknown_target_id | error，拒绝写入，核对编号 |
| 改写稿解析不了 | rewrites_unparsable | error，如实登记不猜 |
| 找不到合法 .docx | no_word_input | blocked，不编造稿件 |
| Word 无法解析 | docx_unreadable | blocked |
| 无可定位编号目标 | no_numbered_targets | blocked，**不按段落顺序猜编号** |
| 材料哈希不符 | material_hash_mismatch | 如实登记，保真基准需复核 |
| 目标无高亮 | no_highlight_for_target | warning，按整段委托处理（不降级状态）|
| 编号只被提及 | target_not_located | error，不猜位置 |
| 缺改写稿 | rewrite_missing | error，如实登记缺失 |
| 包原文与 Word 不符 | package_original_mismatch | error，以 Word 为准 |

## 效率约束（64 请求 / 900 秒）

- **三条命令跑完流程**：extract → apply → verify（定点修后只重跑 apply+verify）。
- 读 `edit_brief.md` 而不是原始 docx XML。
- 八段改写**一轮内写完一个 rewrites.txt**，不要逐段发起独立请求。
- 不要自己写 docx 解析代码，也不要自己写 JSON 写回代码，脚本都做了。
- 三个脚本的输出目录参数统一：`--out DIR` / `--out-dir DIR` / 位置参数皆可。

## 交付前自查

- [ ] result.json 在 `/app/output/`，五个外层字段齐全
- [ ] result 内有 8 段 replacements + 8 份 fidelity_checklist，均可回查编号
- [ ] replacements.md 可直接粘贴，编号前缀与原文一致
- [ ] `major_error_targets` 为空
- [ ] 未编号段落一个字没动
- [ ] E01 若原样保留，在 uncertainties 里说明理由
- [ ] 语义类判断标 null / needs_semantic_review，不写 pass=true
- [ ] 提交包内**只有文本文件**（png/pdf/docx 一律不得进包，否则本题 0 分）

## 附：result.json 组装规范（**verify_rewrite.py 已自动落实，Agent 无需手填**）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射。脚本逐个 `os.path.isfile`
   自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：含 `summary_stats` 同源统计摘要（targets/verified/clean/
   issue_codes/核对项判级分布），数字来自真实运行产物，评审不看文件也能对账。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径。

## 附：实测记录（2026-12 冒烟，非声称）

F5 构词性否定判据双向验证（IDIOM_NEG 表新增构词性语素「不同/不断/不复/
不外/无妨/无非/无论/无数」）：保真正例含「不同场景」时 fails 列表无 ✅
（「不」不再被误判为否定丢失）；坏例把否定真删掉时 F1 拦截 ✅。
三份同源副本（challenge-44dab433 / challenge-7817b701 / challenge-b54a152b
的 fidelity_check.py）已同步该词表，跨题行为一致。
退出码分层：0 全过 / 1 有阻断或空输入 / 2 输入不可用 / 3 能力不可用。

## 附：实测记录 v2（2026-12 make_demo 现场全链，非声称）

`scripts/make_demo.py --out /tmp/wri_e194_demo` 生成睡眠限制主题现场
（标准库手写 OOXML：正文 7 段 + 黄色高亮 3 目标 + 原生批注 3 条；docx_read
自检通过）全链实测：extract_targets rc=0（targets=3/highlights=3/lang=zh）；
正例（E01 保留原句+keep_reason、E02/E03 等义轻改）verify rc=0 success
clean=3；坏例改数值（5.2→6.5）rc=1 major_fidelity_error；坏例方向反转
（显著增多→未见显著变化）rc=1 major_fidelity_error。**keep 的正确形态**：
targets[].rewrite 填**原句全文**（verify 判 drop_in==orig），理由填
targets[].keep_reason 字段——用「__KEEP__:」标记当替换稿会因数值缺失被判
F1/F6 fail（实测教训）。

**F5 方向反转判据（本次实测修出的判据空洞，非放宽）**：题面 R3 明列
「事实反转」，但旧 F5 只数否定词净减——「显著增多→未见显著变化」改写
否定只增不减、F4 词表无方向词，整条改写 F1–F8 全 pass（实测漏检）。
`direction_flip` v5 = **极性侧 + 子句对齐**：
- 极性侧模型：方向词分 UP/DOWN 整类成立反义关系（升高→下降 这类
  逐对枚举配不到的组合也能抓）；同侧存活词 = 方向保留不报
  （提高→上升 好改写、下降→降低 同向替换均不误报）。
- 同向词被否定出现不算方向保留：「敏感性提高→未见明显改善」→
  方向抹平照报（否定窗口 8 字内见 未见/无明显/no significant 等）。
- 子句对齐：方向判定只在相似度≥0.35 的对齐子句对内部做——修掉
  v3 全文级 NO_CHANGE 误伤（「增多→上升，未见远处转移」把无关
  「未见」当抹平，实测 4 处 FP）与 v4 文本级极性交叉误报（增多/
  下降 双同向改写被报 反转，实测 2 处 FP）；对齐失败降级全文。
- 15 用例回归 + 2 端到端全过：4 类 FP 修复、真双向反转
  （增多→减少 且 下降→上升）2 条全检出、跨对反义检出。
四份同源副本（44dab433/7817b701/b54a152b/e194e609）已同步 v5 判据。
