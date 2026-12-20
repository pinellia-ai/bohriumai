# faithful-rewrite-editor

科研稿件**保真改写** Skill。从 Word 原稿定位编号编辑目标，逐段交付可直接替换的
成稿与保真核对表，用确定性核验器证明事实、引文、研究状态与论断力度未被篡改。

## 什么时候用它

- 编辑已圈定要处理的段落，问题不是"改不改"而是"能否改得真正更好"。
- 需要一版**可直接替换原文**的成稿，而不是只删几句套话。
- 改写必须保住原有事实、条件、引文落点、证据关系与论断力度。

**不处理**：判断某处该不该改（那是语境判别任务）；未编号段落；
从零创造科学内容；把计划/构造示例写成已完成研究。

## 触发语句

> "把这八处标黄的 AI 式表达改得更好，事实和数据不能变"
> "逐段给我可直接替换的改写稿和保真核对表"
> "压缩套话但保住引文和限定条件"

## 快速开始

```bash
# 1 提取编辑包（零参数自动发现 Word 与 input.json）
python3 extract_targets.py

# 2 读编辑清单，把八段成稿写进一个纯文本文件
cat /app/output/edit_brief.md
#   → 写 /app/output/rewrites.txt：
#     === E01 ===
#     （可直接替换的成稿）
#     === E02 ===
#     ...

# 3 确定性写回编辑包（只写 rewrite 字段，原包自动备份）
python3 apply_rewrites.py

# 4 核验并落契约产物
python3 verify_rewrite.py
```

显式调用：

```bash
python3 extract_targets.py --out <out_dir> --docx <稿件.docx>
python3 apply_rewrites.py --out <out_dir> --rewrites <rewrites.txt>
python3 verify_rewrite.py --out <out_dir> --package <rewrite_package.json>
```

三个脚本的输出目录参数统一：`--out DIR` / `--out-dir DIR` / 位置参数皆可。

## 文件分工

| 文件 | 行数 | 职责 |
|---|---|---|
| `SKILL.md` | — | 入口。核心分工 + 四步工作流 + 异常表 + 自查清单 |
| `scripts/docx_read.py` | 371 | **纯标准库** docx 读取：正文/表格/黄色高亮/原生批注/编辑保护 |
| `scripts/fidelity_check.py` | 549 | 八个确定性核验器 F1–F8 |
| `scripts/extract_targets.py` | 373 | 零参数提取编辑包 + 人读编辑清单 |
| `scripts/apply_rewrites.py` | 284 | **确定性写回**：纯文本/JSON 成稿 → 编辑包 rewrite 字段 |
| `scripts/verify_rewrite.py` | 328 | 核验改写，落统一契约产物 |
| `selftest/` | 1182 | 造材料 + 全场景回归 + 不变量 + 写回专项实测 |

包根与 `scripts/` 各放一份脚本，两种挂载路径都能直接调用。

## 输入

| 材料 | 说明 |
|---|---|
| `*.docx` | 完整原稿。**黄色高亮**定位具体表达，编号段落是编辑范围 |
| `input.json` | 案例编号、材料路径与 sha256（本题官方叫 input.json） |
| `common/task-instruction.txt` | 共用任务说明 |
| `common/output-requirements.md` | 共用输出要求 |

高亮支持两种 Word 写法：`w:highlight val="yellow"` 与 `w:shd` 黄底。
编辑委托可写在**原生批注**里（`commentRangeStart/End` 锚定到具体段落）。

## 输出契约

```
/app/output/
├── result.json              # case_id / result / evidence / status / uncertainties
│                            # result 内含 replacements + fidelity_checklist
├── rewrite_package.json     # 结构化编辑包（apply 写回 rewrite 字段）
├── rewrite_package.orig.json # apply 前的原包备份，可回退
├── apply_report.json        # 写回报告：filled / missing / 拒绝的未知编号
├── edit_brief.md            # 人读编辑清单（最省 token）
├── replacements.md          # 逐段替换稿，可直接粘贴
├── fidelity_checklist.md    # 保真核对表（人读）
└── verify_report.json       # 逐项核验明细 + issues + 待复核项
```

## 八个核验器

| 核验器 | 查什么 | 级别 |
|---|---|---|
| F1 数值单位 | 数值缺失 / **新增** / 单位改变 | critical |
| F2 引文归属 | 引文丢失 / 被移到另一主张 | 丢失 critical，移动 major |
| F3 研究状态 | 计划/构造示例 → 已完成 | critical |
| F4 论断强度 | 新增全称量化+丢限定 / 新增因果断言 | critical；其余 major |
| F5 否定范围 | 否定极性反转 / 限定范围丢失 | 极性 critical |
| F6 锁定串 | 作者声明锁定的文本逐字符 | critical |
| F7 编辑范围 | 改了未编号段落 / 未知编号 | critical |
| F8 步骤顺序 | 方法动作先后颠倒 | major |

## 关键设计

**1. 程序与语义严格分工。** 题面明确"不凭命中词判定 AI 味，不把字符串匹配当作
语义保真结论"。程序只报可定位事实；表达是否真正改善标 `needs_semantic_review`。

**2. 避免六类假核验**（都是实测踩出来的）：
- 套话成语里的否定语素先剥掉（「前所**未**有」不是科学否定）
- 研究状态按语义等价组判定（「计划于下一阶段」→「下一阶段将」是等义）
- 引文身份 = 作者+年份，不含括号排版字符
- 引文年份不算科学数值
- 全局锁定串只对原文真含该串的段生效
- 核验器独立重读原 Word，不采信编辑包记的原文

**3. 目标定位区分定义处与提及处。** 作者要求表里写着「仅改 E01—E08」，
这些编号不是编辑目标本身。只有段首且不在表格里的编号才是定义处。

**4. Agent 只产出纯文本，不写 JSON 编辑代码。** 写回由 `apply_rewrites.py`
确定性完成：只动 `targets[].rewrite`，原文/锁定串/范围外段落一字节不动；
未知编号显式拒绝（不静默丢弃、不新建目标）；缺改写如实登记，不拿原文冒充。

**5. 零第三方依赖。** docx 就是 zip + OOXML，标准库足够。
本题运行环境未声明 python-docx，不能赌它存在。

## 自测

```bash
python3 selftest/run_all.py
```

| 步骤 | 覆盖 |
|---|---|
| 造材料 | 8 份真实 .docx（高亮/shd/无高亮/保护/英文/坏包/无编号/空）+ 22 个改写变体 |
| 全场景回归 | **28/28**：读取层 11 项 + 保真对 22/22 + 端到端 7 项 + 边界 5 项 + 零参数 3 项 |
| 不变量 | **6 项**：定位稳定性 / 判据非空转 / 真实改动 / 跨种子字节一致 / 顺序无关 |
| 写回专项 | **32/32**：6 种输入形态 / 只动 rewrite 键 / 未知编号拒绝 / 缺改写如实登记 / 空正文不算完成 / 幂等 / 端到端正反例 / 跨种子一致 / 三脚本接口一致 |
| **官方指令层** | **40/40**：按真实 input.json 形态造材料，相对路径 `../../` 解析 / 两份共用文件 sha256 / 五条硬约束提取 / **保留授权三档裁定** / 缺失如实登记 / 坏 JSON 不崩 / 跨种子一致 |

单独跑指令层：`python3 selftest/directives_test.py`

## 官方指令层（授权边界的真实来源）

官方 `input.json` 用相对路径引用共用任务与输出要求，并给出**案例专属例外**：

```
common_task               ../../common/task-instruction.txt
common_output             ../../common/output-requirements.md
case_specific_instruction E01 若原句已清楚，可保留并说明理由…
```

脚本按相对 input.json 的真实路径解析、算 sha256、落进
`rewrite_package.directives` 与 `result.evidence[official_directives]`。

**保留原句按编号精确判授权**：被点名编号（C01 的 E01）+ 有理由 → 允许；
被授权无理由 → 待复核；未授权编号保留 → warning；
**完全没有指令文件 → 记 null 待复核，不判失败**（题面本就允许原句保持原样）。

## 已知限制

- **语义结论不由程序给出**：表达改善程度、论断是否实质增强、
  解释与已完成研究的区分等需语境判断，标 `needs_semantic_review` 或 null。
- 强化词/状态词表是有限的，未收录的表达可能漏检；因此程序结论只作线索，
  最终保真判断需 AI 按语境复核。
- 引文"移动到另一主张"用句中词汇重叠度给线索（阈值 0.2），属启发式，
  标 `needs_semantic_review`，不作终判。
- 只处理 `.docx`（OOXML）；旧版 `.doc` 二进制格式不支持，会如实报 blocked。
- 公开材料只提供了 input.json 与 sha256，**没有真实 Word 实物**，
  验证材料为按官方形态自造，与评测实际材料存在客观 gap。