# SUBMISSION｜公式解析与数学推理（MathML 证据核验版）

赛题：`challenge-7c37626c`（reading 赛道 · 公式解析与数学推理）

## 好任务

**面向的任务**：读取真实论文公式（MathML），完成结构还原 → 变量表 → 推导拆解 →
数值代入核验的全链路审计。输入是 `artifacts/publisher-source.xml`（出版商 XML 原样副本）、
`artifacts/source-formulas.xml`（实际公式节点的 MathML 派生子集）与论文文本；
产出是结构对照 CSV、变量审计 CSV、量纲检查、数值核验记录与 result.json。

**为什么值得做**：基础 Agent 转公式的高频失败是「看起来对」：
上下标错位、丢项、希腊字母张冠李戴、把常识当原文定义、数量级错了强行解释。
这些错误人眼复核极慢——本题把题面四问（认得准/讲得清/推得顺/算得回）
全部做成**可执行判据**，脚本拦截、Agent 只做语义裁定。

**明确不处理**：C02 原快照没有公式表示/逐条预测/可复算原始数据——
保留这一**真实缺失分支**：可核对明确指标与条件；需要缺失对象的推导/复算
报 partial 或 insufficient_evidence，**不得反推公式或把未知填 0**。
不按旧学科标签补写数学对象；不联网。

## 好作品

**分工**：程序做结构/来源/量纲/数值的确定性核验，Agent 只做语义裁定与 LaTeX 转写。

| 文件 | 职责 |
|---|---|
| `SKILL.md` | 运行契约 + 输入口径 + 四问对策表 + 5 步流水线 + 数字门槛 + 异常表 + 自查 |
| `scripts/mathml_structure_audit.py` | MathML 特征提取/LaTeX 结构对照/数字丢项添项拦截/括号配对/来源 ID 覆盖/C02 缺失分支 |
| `scripts/variable_provenance_audit.py` | 定义来源三态（original/contextual/common_sense）/quote 逐字回核/符号覆盖/单位范围缺失注明 |
| `scripts/numeric_verify.py` | 纯标准库 AST 安全求值（白名单节点）/量纲幂次比对/数量级 flag/推导步骤审计 |

**主要判断规则**

- **认得准**：mfrac/msup/msub/msubsup/根式/围栏计数 + mi/mn/mo token 集合与转写 LaTeX 对照；
  `\frac` 数==mfrac、`^` 数==msup+msubsup；数字 token 集合必须一致（丢项/添项拦截）。
- **讲得清**：每符号 source 三态；`original` 的 quote 必须**逐字命中**真实原文（命中失败=常识冒充 FAIL）；
  公式 LaTeX 标识符必须全部进变量表（下标作为符号一部分，不拆散 R_s）。
- **推得顺**：推导每步 {n, action, uses, assumption, boundary, result}；assumption 缺失 FAIL；
  uses/depends_on 必须指向已登记公式（依赖断裂 FAIL）。
- **算得回**：AST 白名单安全求值真实复算（不信自报 computed）；
  量纲幂次字典逐维比对（expr_dim vs claimed_dim）；数量级相对偏差 flag。
- **两段式转写（实测坑）**：XML 节点若无 id 属性，审计器按文档序生成 formula-1/2/...；
  先跑审计器拿真实 source_id 映射，再按映射写 transcribed.json——凭空自造 f1 判幻影 FAIL。

## 好效果

**实际做过的验证**（纯标准库，无第三方依赖，三脚本 + 自造 MathML/变量/核验输入）：

- **结构审计正例**：自造 source-formulas.xml（E = m c²，msup 结构）+ 按 inventory 映射的
  transcribed.json → rc0、4 checks 全 PASS（覆盖/无幻影/特征一致/对照通过）。
- **结构审计对齐拦截**：transcribed 自造 `source_id=f1`（XML 实际生成 formula-1）→
  missing=1 phantom=1、blocking=2、rc1，`transcribed_phantom_source_id` 正确报出。
- **变量审计正例**：E/m/c 三变量（original + 逐字 quote + defined_at 定位 + meaning + range）→
  rc0、4 checks 全 PASS（符号覆盖 3/3、无 quote 造假）。
- **变量审计坏例**：漏登记 m/c → `formula_identifiers_covered` FAIL、
  `variable:E missing` 等正确报出；缺 meaning/range 无注明 → 对应 issue 正确触发。
- **数值核验正例+坏例**：V1 `m*c**2` rc 复算 8.988e+16 与 reported/paper 三方一致 PASS；
  V2 `m*c*2`（把 **2 写成 *2）→ 量纲不匹配（expr_dim (1,1,-1) vs claimed (1,2,-2)）+
  数量级 rel_dev=1.0 flag，FAIL 正确报出。
- **诚实边界**：C02 缺失分支按 partial/insufficient_evidence 退出，登记缺失不反推；
  语义类判断（定义是否合理）标 needs_review，不写 pass=true。
  以上全部来自自造样例实测，非官方基准分数。

**限制**：MathML 深嵌套（>3 层 mfrac 套 msup）的特征对照粒度是计数级而非树同构级；
希腊字母别名表有限（约 24 个常用名）；量纲表内置常用单位，冷门单位需 SI 幂次字典直写。

## v3 增补（2026-12-20）：make_demo 收编进包（SELFTEST_OUT 纪律）

演示生成器收编为 `scripts/make_demo.py`（产物走 SELFTEST_OUT/临时目录，
包内零二进制），收编版复测：good 三器 rc=0（M 器 source=3 transcribed=3
missing=0 phantom=0 checks=4；N 器 checks=5 blocking=0；V 器 variables=9
missing=0 recovery=1）；bad 三器 rc=1 全检出。最小调用示例随包交付。
