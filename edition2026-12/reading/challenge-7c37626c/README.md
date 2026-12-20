# formula-mathml-verify-audit — 公式解析与数学推理（MathML 证据核验版）

波尔产品周赛第 5 期 `challenge-7c37626c`（reading 赛道）参赛作品。
基线为第 4 期 63.33 分版（SKILL.md 127 行、**零脚本**）；本版按本期组织方修订口径逐题重做。

## 用途

对真实论文公式做到题面四问：**认得准**（结构无歧义还原）、**讲得清**（符号定义可指回原文）、
**推得顺**（推导步步可检查）、**算得回**（数值代入复算发现符号/单位/数量级错误）。
核心立场：四问全部做成**可执行判据**，从真实 MathML 节点还原结构而非抄公式目录，
常识猜测冒充原文定义、除零填 0 冒充、数量级错误强行解释都是脚本拦截项。

## 本期输入口径（组织方修订，硬约束）

- **C01/C03**：`artifacts/publisher-source.xml`（出版商 XML 原样副本）+ `artifacts/source-formulas.xml`（实际公式节点 MathML 派生子集，保留分式/上下标/来源 ID）。**公式目录不是线性化答案或推导**。
- **C02**：原快照无公式表示/逐条预测/可复算原始数据——**真实缺失分支**：可核对明确指标与条件；需要缺失对象的推导/复算报 partial 或 insufficient_evidence，**不得反推公式或把未知填 0**。
- 数学对象以实际论文为准，不按旧学科标签补写。缺失/部分完成/有效低分不冒充满分或完整原研究复现。

## 触发语句

「公式转 LaTeX/变量表/推导分步/符号一致性/数值代入核验」「MathML 公式还原」
「公式解析要可复核」「C02 缺失数据怎么处理」等，或平台加载本题固定案例时。

## 文件清单

| 文件 | 作用 |
|---|---|
| `SKILL.md` | 运行契约 + 输入口径 + 四问对策表 + 5 步流水线 + 10 条数字门槛 + 12 行异常表 + 11 项自查 |
| `SUBMISSION.md` | 提交说明：好任务/好作品/好效果三块（题面第 4 节要求） |
| `scripts/mathml_structure_audit.py` | MathML 特征提取（mfrac/msup/msub/msubsup/根式/围栏 + mi/mn/mo token）/LaTeX 结构对照/数字丢项添项拦截/括号配对/来源 ID 覆盖/C02 缺失分支，4 断言 |
| `scripts/variable_provenance_audit.py` | 定义来源三态 original/contextual/common_sense/quote 逐字回核/符号覆盖（下标不拆散）/单位范围缺失注明/多义并列，4 断言 |
| `scripts/numeric_verify.py` | AST 白名单安全求值（纯标准库无 sympy）/SI 量纲代数（7 基本量纲幂次）/自报 vs 复算对照/数量级 5% 阈值/推导步骤假设与依赖审计，5 断言 |

纯 Python3 标准库，无第三方依赖，无网络调用。

## 契约速览（result.json 追加字段）

```json
{
  "case_id": "<原样>", "status": "success|partial|insufficient_evidence|failed",
  "formulas": [{"eq_id": "(1)", "source_id": "f1", "latex": "...", "structure_check": "PASS"}],
  "reconciliation": {"checks": 13, "all_pass": true},
  "deliverables": {"mathml_features": "mathml_features.csv", "...": "共 13 类"},
  "errors_found": [], "gaps": [], "needs_review": [], "uncertainty_notes": []
}
```

正式字段以 `/input/case.json` 的 `output_contract` 为准，逐字段原样落实。

## 关键判据（创新点）

1. **MathML 结构对照**：不是"LaTeX 看起来对"，而是 `\frac` 数==mfrac 数、`^` 数==msup+msubsup、
   `_` 数==msub+msubsup、数字 token 集合一致、单字母标识符覆盖——上下标错位/合并/丢项可执行拦截。
2. **下标不拆散**：R_s 的 s 是下标不是独立符号（原实现把下标内容拆成单字母导致误报 s/c 未覆盖，
   开发中实测修出）；先剥离 `_{...}` 整体再提取标识符。
3. **常识冒充原文拦截**：source=original 的 quote 必须逐字命中真实原文文本；命中失败 ⇒ FAIL。
   原文已有定义却标 common_sense ⇒ FAIL。
4. **SI 量纲代数**：7 基本量纲 (kg,m,s,A,K,mol,cd) 幂次元组；乘=加、除=减、幂=乘、
   加减须同量纲、sqrt 量纲减半（奇数幂次报错）、超越函数须无量纲。单位错可执行发现。
5. **AST 安全求值**：白名单节点（禁 Import/Attribute/Subscript/Lambda），禁任意调用；
   除零/负数开方/未定义符号 ⇒ insufficient_evidence，**不填 0 冒充**。
6. **数量级 5% 阈值**：paper_value 非 null 时相对偏差 >0.05 ⇒ magnitude_flag 登记 errors_found，
   不强行解释为合理误差；paper_value=null ⇒ match=null 诚实标注。
7. **推导可检查**：每步 assumption 必填（"为什么成立"）；uses/depends_on 指向已登记公式，
   依赖断裂 ⇒ FAIL；步骤号从 1 连续。
8. **C02 缺失分支**：XML 无 math 节点 ⇒ insufficient_evidence 退出 1 + formula_inventory.json
   登记 reason，不反推公式。

## 异常与退出码

| 退出码 | 含义 |
|---|---|
| 0 | 全部断言通过 |
| 1 | 有阻断项 / 证据不足（insufficient_evidence）/ 空输入 |
| 2 | 输入不可用（文件缺失/JSON/XML 损坏） |
| 3 | 能力不可用（依赖缺失，降级登记） |

C02 缺失/图像模糊/符号歧义/单位缺失/代入无解/数量级不符/自报复算不符/MathML 无 id/
非数值参数/预算不足等 12 类处置见 SKILL.md §6。

## 实测记录（演示数据，示意非正式案例答案）

演示：电化学阻抗与扩散领域 3 公式（f1 Randles 阻抗实部含分式+5 下标+3 上标、
f2 扩散系数 D=L²/(2τ)、f3 特征频率 f_c=1/(2πR_ct·C_dl)），真实 MathML XML + 出版商 XML 风格原文。

| 测试 | 结果 |
|---|---|
| 结构审计正例 | source=3 transcribed=3 missing=0 phantom=0，4 断言全 PASS |
| 变量审计正例 | variables=9 formula_ids=6 missing=0，4 断言全 PASS（pi 无量纲登记 recovery） |
| 数值审计正例 | checks=3 derivations=1 errors_found=0，5 断言全 PASS；v1 真实复算 3.92308 vs 论文 4.0 偏差 1.9% match=True；v3 论文未报告 match=None 诚实标注 |
| 坏例结构 | f1 丢 C_dl² 项（sup_mismatch 2vs3 + identifier_missing:C）、f2 上标错位 L²→L_2（sup 0vs1/sub 1vs0）、幻影 f9 ⇒ 全检出退出 1 |
| 坏例变量 | quote 不命中（常识冒充）、contextual 无 inference_basis、单位缺失无说明、漏 tau ⇒ 全检出 |
| 坏例数值 | 自报 39.23 vs 复算 3.923（computed_mismatch）、result_unit 声称 J 量纲错（unit_mismatch）、除零填 0（eval_error:division_by_zero）、推导依赖 (99) 断裂 + 步骤无假设 ⇒ 全检出 |
| C02 缺失分支 | 空 formula-set ⇒ insufficient_evidence 退出 1，formula_inventory.json reason=no math nodes；缺失文件退出 1 |
| 空输入 | variables_empty/verification_empty 退出 1 不报 ALL PASS |
| 坏输入 | 缺失 JSON 退出 2 |
| 可复现 | PYTHONHASHSEED=1 vs 999：13 产物 SHA256 完全一致 |

## 开发中修出的缺陷（真实记录）

1. **下标拆散误报**：identifiers_of 原把 `R_{s}` 的 s、`f_{c}` 的 c 当独立标识符，
   误报 symbol_uncovered:s/c；改为先剥离 `_{...}` 与 `_\w` 整体再提取（下标是符号的一部分）。
2. **单位表缺 m^2/s**：扩散系数 result_unit=m^2/s 不在 UNIT_TABLE ⇒ result_unit_unknown 误报；
   补 m^2/s、m^2、m^3、cm^2、s^-2、kg/m^3、A/m^2、S/m、F/m、J/mol、W/m^2、N/m 等常用组合单位。
3. **docstring 转义警告**：`\s` `\l` 在普通字符串 docstring 触发 SyntaxWarning；改 raw docstring（r"""）。

## 复用方式

1. 换论文：准备 source-formulas.xml（MathML 节点带 id）+ 原文文本 texts.json。
2. 转录 transcribed.json（每公式 eq_id/source_id/latex/location）。
3. 变量表 variables.json（source 三态 + quote + defined_at + unit + range）。
4. 核验 verification.json（expression + inputs 带 unit + computed + paper_value）+ derivations.json。
5. 三器命令行见各脚本 docstring；`--out` 指定产物目录；全部 CSV 可进 Excel/pandas 复核。

## 边界与不适用

- 不开发完整公式解析系统（题面允许聚焦一个子场景）；本包聚焦 MathML 结构还原 + 变量证据 + 数值核验主线。
- 图像型公式（无 MathML/无文本层）不在本包 OCR 范围；环境有渲染工具时另走并登记，不猜测。
- 量纲表覆盖常用 SI 组合单位；非常规单位须用幂次字典显式给出，否则 unknown_unit 登记。
- 不联网、不发明出版商状态；C02 缺失对象一律 insufficient_evidence，不反推不填 0。
