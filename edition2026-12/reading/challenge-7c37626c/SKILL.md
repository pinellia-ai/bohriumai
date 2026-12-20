---
name: formula-mathml-verify-audit
description: |
  公式解析与数学推理（本期修订口径：C01/C03 提供 publisher-source.xml 原样副本与
  source-formulas.xml MathML 公式派生子集；C02 真实缺失分支不得反推公式或填 0）。
  捆绑三个可运行审计脚本：MathML 结构还原对照（分式/上下标/丢项/括号层级拦截）、
  变量表定义来源三态审计（常识冒充原文拦截、符号覆盖）、纯标准库数值代入核验
  （AST 安全求值 + SI 量纲代数 + 数量级对照 + 推导步骤假设/依赖审计）。
  认得准、讲得清、推得顺、算得回四问全部可执行验收，绝不虚构公式或数值。
---

# 公式解析与数学推理 — MathML 证据核验版 Skill（p5 v1）

## 运行时第一步：定位 Skill 包（**必做，否则脚本调用必然 FileNotFound**）

Skill 包被安装到独立目录（例如 `/skills/weekly-skill`），
**当前工作目录通常不是包目录**，因此直接写 scripts/xxx.py 这样的相对路径会失败。

先确定包根 `SKILL_DIR` = 本 SKILL.md 所在目录：

```bash
# 按序查找包根（含本 SKILL.md 与 scripts/ 的目录）
for d in . ./skill ./skills/* /skills/weekly-skill ..; do
  [ -f "$d/SKILL.md" ] && SKILL_DIR="$(cd "$d" && pwd)" && break
done
echo "$SKILL_DIR"
```

之后**所有脚本一律用绝对路径调用**（包根与 scripts/ 下都有同名入口，二者等价）：

```bash
python3 "$SKILL_DIR/scripts/<脚本名>.py" <参数...>
python3 "$SKILL_DIR/<脚本名>.py" <参数...>      # 等价
```

本文档后续示例中的 `$SKILL_DIR` 均指上面确定的包根。

## 0. 运行契约（最高优先）

1. **Step 0 必做**：读 `/input/case.json` 的 `output_contract`——result.json 字段名与嵌套结构**逐字段原样落实**；`case_id` 原样读取，禁止自造。
2. 过程文件写 `/app/work/`；最终产物写 `/app/output/`（含 result.json 与全部对账产物）。
3. 只依据 `/input/` 实际文件执行；先 `ls /input/` 再读真实内容，**不按旧学科标签补写数学对象**。
4. 预算 64 请求 / 900 秒 / 单响应 16384 token：**先落盘最小可用 result.json（status=partial），再逐步增强**。
5. 不虚构公式、变量定义、数值、实验状态；材料缺失标 insufficient_evidence，**不得反推公式或把未知填 0**。

## 1. 输入口径（本期组织方修订，硬约束）

1. **C01/C03**：`artifacts/publisher-source.xml` 是已提供原始出版商 XML 的**原样副本**；`artifacts/source-formulas.xml` 是其中**实际公式节点的派生子集**，保留 MathML 分式、上下标和来源 ID。**公式目录不是线性化答案或推导**——必须从真实 MathML 节点还原结构，不得把目录当答案抄。
2. **C02**：原快照**没有公式表示、逐条预测或可复算原始数据**，保留这一真实缺失分支：可以核对明确指标与条件；需要缺失对象的推导/复算须报告 **partial 或 insufficient_evidence**，**不得反推公式或把未知填 0**。
3. 以上输入同时提供给基础 Agent 与 Skill Agent；原公开评分分项及分档保持；缺失、部分完成和有效低分**不冒充满分或完整原研究复现**。
4. 数学对象以实际论文为准，不按旧学科标签补写。

## 2. 质量四问 → 可执行判据（本题核心）

| 题面四问 | 审计器 | 拦截的高频错误 |
|---|---|---|
| 认得准：结构符号完整无歧义还原 | `mathml_structure_audit.py` | 上下标错位/合并/丢项、括号层级错、希腊字母丢失 |
| 讲得清：符号定义可指回原文 | `variable_provenance_audit.py` | 常识猜测冒充原文定义、单位/范围缺失不标注、漏符号 |
| 推得顺：推导拆成可检查步骤 | `numeric_verify.py`（推导部分） | 步骤无假设、依赖断裂、"为什么成立"不可检查 |
| 算得回：数值代入复算 | `numeric_verify.py`（核验部分） | 符号错、单位错、数量级错、除零填 0 冒充 |

## 3. 执行流水线（真实执行，逐步留痕）

### Step 1 公式清点与 MathML 结构还原（认得准）
```
python3 "$SKILL_DIR/scripts/mathml_structure_audit.py" --formulas-xml /input/artifacts/source-formulas.xml \
    --transcribed transcribed.json --out /app/work
```
- 解析真实 MathML 节点（m:math），提取结构特征：mfrac/msup/msub/msubsup/msqrt/mroot/mfenced 计数 + mi/mn/mo token 集合。
- 转录 LaTeX 对照：`\frac` 数==mfrac、`^` 数==msup+msubsup、`_` 数==msub+msubsup、`\sqrt` 数==根式数；**数字 token 集合必须一致**（丢项/添项拦截）；希腊字母与单字母标识符覆盖。
- 括号配对：`{}` 与 `\left \right` 必须平衡。
- 来源 ID 保留：转录必须携带 source_id 指回 XML 节点；漏登记/幻影 ID ⇒ FAIL。
- **两段式转写（实测坑）**：XML 节点若无 id 属性，审计器按文档序生成
  `formula-1/2/...` 并落 `formula_inventory.json`。先跑一次审计器拿到真实
  source_id 映射，**再按映射写 transcribed.json**；凭空自造 `f1` 这类 ID
  会被判 phantom（幻影 ID ⇒ FAIL）。transcribed 的 latex 必须逐字对应同一节点。
- **C02 缺失分支**：XML 不存在或无 math 节点 ⇒ `insufficient_evidence` 退出 1，登记缺失，不反推。

### Step 2 变量表（讲得清）
```
python3 "$SKILL_DIR/scripts/variable_provenance_audit.py" --variables variables.json \
    --formulas transcribed.json --texts texts.json --out /app/work
```
- 每符号 source 三态：`original`（quote 逐字命中真实原文 + defined_at 定位）/ `contextual`（inference_basis 必填）/ `common_sense`（显式标注，原文已有定义却标常识 ⇒ FAIL）。
- **quote 命中失败 = 常识冒充原文 FAIL**（题面点名误判）。
- 单位缺失须 unit_missing_reason；范围 null 须 range_missing_noted；多义符号并列登记两处定义与位置。
- 符号覆盖：公式 LaTeX 标识符（下标作为符号一部分，不拆散 R_s 误报 s）必须全部进变量表；漏符号 ⇒ FAIL。

### Step 3 推导拆解（推得顺）
- 每步 {n, action, uses, assumption, boundary, result}；assumption 缺失 ⇒ FAIL（"为什么成立"必须可检查）。
- uses/depends_on 必须指向已登记公式（依赖断裂 ⇒ FAIL）；步骤号从 1 连续。
- 跨公式依赖显式（如 Eq.3 依赖 Eq.1 的理想 Randles 近似）。

### Step 4 数值核验（算得回）
```
python3 "$SKILL_DIR/scripts/numeric_verify.py" --verify verification.json --formulas transcribed.json \
    --derivations derivations.json --out /app/work
```
- **纯标准库 AST 安全求值**（白名单节点，禁 import/属性/lambda；无 sympy 依赖），脚本真实复算，不信自报 computed。
- 自报 computed 与复算偏差 >1e-6 相对 ⇒ computed_mismatch FAIL。
- **SI 量纲代数**：每个 input 带 unit，表达式量纲由 AST 推导（乘=加幂/除=减幂/幂=乘幂/加减须同量纲/sqrt 量纲减半/超越函数须无量纲），与 result_unit 对照；不一致 ⇒ unit_mismatch FAIL。
- **数量级检查**：paper_value 非 null 时相对偏差 >0.05 ⇒ magnitude_flag 登记 errors_found，不强行解释为合理误差；paper_value=null ⇒ match=null 诚实标注。
- 代入无解（除零/负数开方/未定义符号）⇒ insufficient_evidence 登记，**不得填 0 冒充**。

### Step 5 汇总交付
全部 CSV/JSON 移入 `/app/output/`，写 result.json（§4），run_log.md 记录每步真实命令/输入/输出摘要/计数。

## 4. 输出契约

result.json 顶层含 output_contract **全部字段**（原样字段名），并追加：

```json
{
  "case_id": "<原样>", "status": "success | partial | insufficient_evidence | failed",
  "formulas": [{"eq_id": "(1)", "source_id": "f1", "latex": "...",
                "location": {"file": "artifacts/publisher-source.xml", "node": "f1"},
                "structure_check": "PASS", "variables": ["..."]}],
  "deliverables": {
    "mathml_features": "mathml_features.csv", "latex_compare": "latex_compare.csv",
    "variable_audit": "variable_audit.csv", "symbol_coverage": "symbol_coverage.csv",
    "numeric_verify": "numeric_verify.csv", "dimension_check": "dimension_check.csv",
    "derivation_audit": "derivation_audit.csv", "errors_found": "errors_found.json",
    "reconciliation": ["structure_reconciliation.csv", "variable_reconciliation.csv",
                       "verify_reconciliation.csv"],
    "run_log": "run_log.md"
  },
  "reconciliation": {"checks": 13, "all_pass": true},
  "errors_found": [], "gaps": [], "needs_review": [], "uncertainty_notes": []
}
```

（示意结构；正式字段以 output_contract 为准。C02 缺失分支 status=insufficient_evidence 或 partial，formulas 为空并说明缺失对象。）

## 5. 数字门槛（交付前必须全部通过）

1. source-formulas.xml 每个 math 节点都被转录登记；无幻影 source_id。
2. 每公式 LaTeX 与 MathML 结构特征对照一致（frac/sup/sub/sqrt/数字集合/标识符）。
3. 括号 100% 配对；希腊字母无丢失。
4. 变量表 source 三态齐全；original 的 quote 100% 逐字命中原文；常识冒充 0。
5. 公式标识符覆盖率 100%；单位/范围缺失全部显式注明。
6. 推导每步有 assumption；依赖全部指向已登记公式；步骤号连续。
7. 数值核验脚本真实复算；自报与复算偏差 ≤1e-6；量纲一致率 100%。
8. 数量级偏差 >0.05 全部登记 errors_found；paper_value=null 诚实标 match=null。
9. 除零/无解登记 insufficient_evidence，填 0 冒充 0 个。
10. C02 缺失分支不反推公式；三组对账全 PASS（或 FAIL 显式登记 + partial）。

任一门槛未过：能修则修；不能修则 gaps/needs_review 登记 + status=partial/insufficient_evidence，**不得带病宣称 success**。

## 6. 异常处理

| 情况 | 处置 |
|---|---|
| C02 无公式表示/无原始数据 | insufficient_evidence 退出 1；核对明确指标与条件，缺失对象不反推不填 0 |
| source-formulas.xml 缺失/损坏 | 退出 2（输入不可用）或 insufficient_evidence；登记缺失文件 |
| 图像模糊/公式截断 | 用 pdf-render 渲染查看；仍不可读登记 gaps，不猜测公式内容 |
| 符号严重歧义（多义） | 两处定义并列登记 quote+位置，不静默取舍 |
| 单位缺失 | unit_missing_reason 显式登记；量纲检查跳过该变量并标注局限 |
| 代入无解（除零/负数开方） | insufficient_evidence 登记，不得填 0；errors_found 留痕 |
| 论文数值与复算不符 | magnitude_flag 登记 errors_found，不修改论文公式不强行解释 |
| 自报 computed 与复算不符 | computed_mismatch FAIL；以脚本复算为准 |
| MathML 节点无 id | 按文档序编号并 recovery 登记（不自造冒充来源 ID） |
| 非数值参数无法代入 | 该公式跳过核验记 uncertainty_notes，不虚构数值 |
| 脚本依赖不可用 | 纯标准库无第三方依赖；pypdf 仅 PDF 文本层用，缺失时降级登记 |
| 预算不足 | 先落盘公式转录+变量表（最小可用），再补推导与核验；status=partial |

## 7. 自查清单

1. [ ] output_contract 全部字段逐字段落实？case_id 原样？
2. [ ] 从真实 MathML 节点还原（非抄公式目录）？source_id 指回 XML？
3. [ ] 每公式结构对照 PASS（frac/sup/sub/数字/标识符）？括号配对？
4. [ ] 变量 source 三态？original quote 逐字命中？无常识冒充？
5. [ ] 符号覆盖 100%？单位/范围缺失注明？多义并列？
6. [ ] 推导每步有 assumption+boundary？依赖无断裂？步骤号连续？
7. [ ] 数值脚本真实复算？量纲一致？数量级偏差登记？
8. [ ] paper_value=null 诚实标 match=null？除零不填 0？
9. [ ] C02 缺失分支报 insufficient_evidence/partial，不反推不冒充满分？
10. [ ] errors_found 逐条有核验依据？三组对账全 PASS（或显式登记）？
11. [ ] run_log.md 真实命令与输出？status 诚实？

## 8. 效率约束

- 结构对照/量纲推导/数值复算一律脚本执行（纯 Python3 标准库，AST 安全求值，无 sympy 依赖）。
- 文本抽取一次完成；同一公式特征缓存复用。
- 模型请求优先用于 LaTeX 转录与变量语义解释，机械对照交给脚本。
- 3 公式规模三器全跑 <5 秒；预算主要留给转录校对与推导写作。

## 9. 最小调用示例（示意，非正式结果）

输入：`/input/case.json`（含 output_contract）+ `artifacts/source-formulas.xml`（MathML）+ 原文文本。
调用：§3 Step 1→5 → `/app/output/result.json` + 13 类对账产物 + run_log.md。
示意输出片段：`{"case_id":"demo","status":"partial","formulas":[{"eq_id":"(1)","source_id":"f1","structure_check":"PASS"}],"reconciliation":{"checks":13,"all_pass":true},"gaps":["示例缺口"]}`（仅示意接口）。

## 附：捆绑脚本（scripts/，真实可运行，纯标准库）

- `scripts/mathml_structure_audit.py` — MathML 特征提取/LaTeX 结构对照/丢项拦截/C02 缺失分支（4 断言）
- `scripts/variable_provenance_audit.py` — 定义来源三态/quote 逐字回核/符号覆盖/多义并列（4 断言）
- `scripts/numeric_verify.py` — AST 安全求值/SI 量纲代数/数量级对照/推导步骤审计（5 断言）

退出码统一：0 全过 / 1 有阻断或证据不足 / 2 输入不可用 / 3 能力不可用。
确定性：集合遍历一律 sorted()；PYTHONHASHSEED 1 vs 999 实测 13 产物字节一致。
用法与输出以脚本头部 docstring 为准；产物写 --out 目录后移入 /app/output/。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。

## 附：v3 make_demo 收编实测（2026-12-20，合成演示非正式案例答案）

`scripts/make_demo.py`（产物走 SELFTEST_OUT/临时目录，包内零二进制）：
source-formulas.xml（3 公式 MathML）+ 转写/数值核验/变量溯源全件+ bad/empty
变体。good 三器 rc=0（3 公式 0 missing 0 phantom；5 数值核验 0 blocking；
9 变量 recovery=1）；bad 三器 rc=1 全检出。最小调用示例随包交付。
