# latex-build-doctor — LaTeX 写作与编译 Skill（写作13）

## 用途

把内容材料或既有 LaTeX 工程，做成**在指定模板下能编译通过、可并入稿件、他人可重复构建**的 `.tex` 成果。

| 四问 | 本 Skill 的做法 | 可核验产物 |
|---|---|---|
| **编译得通** | 编译前 11 类静态预检 + 真实多轮编译 + 日志 13 类根因分类，**一次列全不停在第一条** | `precheck.csv`、`build_log.csv`、`errors.csv` |
| **改得对** | 标签与引用键**双向对账**、表格列数核对、模板必填项检查 | `labels.csv`、`citations.csv` |
| **交得可用** | 结构化源码 main+sections+bib+figures，依赖存在性逐个核实 | `dependencies.csv`、`packages.csv` |
| **复现得了** | 引擎/版本/轮次/命令全记录 + **清理后重编译比对** | `reproducibility.json` |

聚焦「结构检查 → 编译 → 根因修复 → 可复现验证」闭环，不做完整排版系统。

## 触发语句示例

- "这份 LaTeX 稿编译不过，帮我把所有错误定位到文件和行号，别只看第一条。"
- "把这篇稿子迁到期刊模板，检查必填项和参考文献对不对。"
- "帮我确认这份工程别人能不能重复构建出同样的 PDF。"

## 输入清单

| 输入 | 说明 | 缺失时 |
|---|---|---|
| `/input/case.json` | `case_id`、`output_contract`、材料/源码、模板、TeX 发行版要求 | 必需 |
| `main.tex` | 主文件 | 不存在 → **退出 2** |
| `sections/*.tex` | 子文件（`\input` 递归展开） | 缺失 → T08 error |
| `refs.bib` | 参考文献条目 | 缺失 → T08 error |
| `figures/*` | 图表资产（支持 .pdf/.png/.jpg/.eps 后缀自动探测） | 缺失 → T08 error |
| 模板 .cls/.sty | 期刊/会议/学位论文模板 | 登记缺口，自建骨架并**标注非原模板** |
| TeX 工具链 | latexmk/pdflatex/xelatex/lualatex/bibtex/biber | **无 → 退出 3，status=not_compiled** |

## 调用步骤

1. **Step 0**：`ls /input/` → 读 `case.json` 的 `output_contract` 与 `case_id`；探测工具链。
2. 组织工程结构（main + sections + refs.bib + figures）。
3. 跑 `tex_precheck.py` → 11 类静态检查，一次列全所有问题。
4. 跑 `build_verify.py --rounds 3 --rebuild` → 真实编译 + 日志根因 + 可复现验证。
5. 按 `precheck.csv` / `errors.csv` 逐条修复，记录 `file:line:root_cause:fix:verified`，重跑至 error=0。
6. 跑 `reconcile.py` 对账。
7. 按 SKILL.md §4 汇总 `result.json`；交付源码 + PDF 预览 + 全部审计 CSV。

## 捆绑脚本（已本地实测跑通）

| 脚本 | 用法 | 退出码 |
|---|---|---|
| `tex_precheck.py` | `python3 scripts/tex_precheck.py main.tex [--root DIR] [--out DIR]` | 0 无 error / 1 有 error / **2 输入不可用** |
| `build_verify.py` | `python3 scripts/build_verify.py main.tex [--engine auto\|pdflatex\|xelatex\|lualatex] [--rounds 3] [--rebuild] [--timeout 120] [--out DIR]` | 0 通过且收敛 / 1 失败或未收敛 / 2 输入不可用 / **3 无 TeX（未编译，非失败）** |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json [--out DIR]` | 0 全 PASS / 1 有 FAIL / 2 无可核项 |

全部仅依赖 Python 标准库。**TeX 为外部可选依赖，缺失时诚实降级而非假装编译**。

## 静态预检 11 类

| 代码 | 检查 | 级别 |
|---|---|---|
| T01 | 环境 `\begin/\end` 栈式配对（未闭合/错序/多余 end） | error |
| T02 | 数学定界配对；数学环境内空行 | error |
| T03 | 花括号平衡（跳过转义与注释） | error |
| T04 | 标签双向对账（定义 vs 引用） | 未定义/重复 error；未引用 warning |
| T05 | 引用键双向对账（`\cite` vs `.bib`） | 孤儿键 error；未引用条目 warning |
| T06 | 命令所需宏包是否加载 | error |
| T07 | 宏包加载顺序（cleveref 在 hyperref 后等） | warning |
| T08 | 依赖文件存在性 | error |
| T09 | 模板必填结构 | error / warning |
| T10 | tabular 列数 vs 实际 `&` 数 | warning |
| T11 | 编译轮次建议（bib→3 / 交叉引用→2 / 否则 1） | info |

## 编译日志 13 类根因

`undefined_command`（缺宏包或拼写）/ `math_mode`（数学符号用在文本模式）/ `math_delimiter` / `unclosed_brace` / `env_mismatch` / `undefined_env` / `missing_file` / `class_option` / `package_error` / `font_missing` / `undefined_refs` / `undefined_citation` / `fatal`。

每条给 **归属文件（日志文件栈）+ 行号（`l.N`）+ 根因 + 修复建议**。

## 本地实测行为（演示数据，非正式案例答案）

演示工程：钠电正极空气稳定性论文，`main.tex` + 2 个 sections + `refs.bib`（3 条）+ 真实 PDF 图（纯标准库手写）。

**正例预检**：
```
[PRECHECK] files=3 lines=55 labels=5 bib=3 cites=3
[LEDGER] labels={'matched': 4, 'defined_unused': 1} cites={'matched': 3}
[ISSUES] {'T04': 1} severity={'warning': 1}
[BUILD] engine=pdflatex rounds=3
[RESULT] ALL PASS
```
对账 **ALL PASS（8 断言）**：标签台账=定义∪引用、引用台账=引用∪bib、状态计数和一致、未定义标签=0、缺失 bib 键=0、缺失依赖=0、预检 error=0。

**坏例（8 类注入错误全部检出，一次列全）**：
| 注入缺陷 | 检出 |
|---|---|
| 删 `\usepackage{graphicx}` | T06「使用了 \includegraphics 但未加载宏包 graphicx」 |
| cleveref 放在 hyperref 前 | T07「宏包加载顺序：cleveref 应在 hyperref 之后」 |
| `\input{sections/missing.tex}` | T08「依赖文件缺失」 |
| 删图文件 | T08「figures/retention.pdf 缺失」 |
| `\label{sec:intro}` 重复 | T04「标签重复定义（首见于 intro.tex:3）」 |
| `\cref{sec:nonexistent}` | T04「引用了未定义的标签」 |
| `\cite{ghost2099}` | T05「.bib 中不存在的键」 |
| 删 `\end{equation}` | T01「环境 equation 未闭合」 |
| 数学环境内空行 | T02（**只报首个，不级联**） |
| 表格行少一列 | T10「表格行有 2 列，声明为 3 列」 |

结果：`severity={'error': 8, 'warning': 6}`，**8 类注入一一对应 8 个 error**，全部带文件:行号:根因:修复。

**日志根因分类器实测**（用真实 pdflatex 日志格式夹具，本机无 TeX 也能验证解析逻辑）：
```
[undefined_command] ./sections/intro.tex:6  :: 命令未定义：缺宏包或拼写错误
[undefined_env]     ./sections/intro.tex:12 :: 环境未定义：缺宏包
[math_mode]         ./sections/intro.tex:18 :: 数学符号用在文本模式
[missing_file]      ./sections/intro.tex:30 :: 依赖文件缺失
[fatal]             ./sections/intro.tex:0  :: 致命错误导致中止
```
警告日志解析：`undefined_refs=1 undefined_cites=1`，`overfull_hbox / underfull_hbox / ref_warning / cite_warning / package_warning / rerun_needed` 各 1，全部正确归类。

**无 TeX 诚实降级实测**（本机确实无 TeX 发行版）：
```
[BUILD] status=not_compiled provenance=no_tex_toolchain
[DISCLOSE] 无 TeX 发行版，未真实编译；须在交付中如实标注，不得声称编译通过
退出码 3
```
`reproducibility.json` 仍给出完整可复现清单：
```
engine=pdflatex  rounds=3
  pdflatex -interaction=nonstopmode -halt-on-error main.tex
  bibtex main
  pdflatex -interaction=nonstopmode -halt-on-error main.tex
  pdflatex -interaction=nonstopmode -halt-on-error main.tex
tools={latexmk:absent, pdflatex:absent, xelatex:absent, ...}
```

**健壮性与自适应**：主文件不存在 → 退出 2；单文件无 bib 无交叉引用工程 → **轮次自动降为 1**（不盲目跑 3 轮）。

## 实测中发现并修复的真实缺陷

1. **数学空行级联误报**：`\end{equation}` 被删后，脚本认为后续一直在数学环境，把第 8/9/10 行三个空行全报为 error（实际只有第 8 行在环境内）→ 遇到**任何新环境开始即退出数学态**，且同一环境只报首个空行。error 数从 10 降为真实的 8。
2. **日志根因跨段误判**：初版用 `re.search(pat, seg[:400])` 匹配，上一条错误的正文串进下一条，把 `Environment equation undefined` 误判为 `math_mode` → 改为**只用本条错误自身头行**匹配，头行不足时才看紧邻续行且不跨越下一个 `! `。
3. **正则引号拼接语法错误**：`r'...([^']+)' + r"' not found"` 写法导致 `SyntaxError` → 改用双引号原始字符串。
4. **PDF 哈希判等口径错误**：PDF 含创建时间戳，同样源码两次构建 SHA256 天然不同，用它判可复现会永远 FAIL → 改为**页数一致 + 非空**判定，并在 `reproducibility.json` 如实说明这一口径。

## 输出契约速览

`result.json` = case.json `output_contract` 全部字段（原样）+ `case_id`（原样）+ `project` + **`precheck_measured`** + **`build`**（含 status/provenance/converged/undefined_at_end/pdf_pages）+ `errors_fixed`（逐条根因+验证）+ `content_checks` + **`reproducibility`** + `deliverables` + `reconciliation` + `gaps/uncertainty_notes/changes`。

**v3 起由脚本确定性组装（agent 不手拼）**：`tex_precheck.py` 落盘 result.json（precheck 实测 + 统一约定四件 sources/uncertainty/changes/case_id）；`build_verify.py` 合并编译结论并刷新契约四字段（无 TeX 时 build.status=not_compiled 诚实落盘，exit 3）；`reconcile.py` 写回 verification.reconciliation；总 all_pass 须 precheck/build/reconciliation 三项都真实通过。早期失败 `_early_blocked` 诚实落盘。

## 异常速查

| 情况 | 处置 |
|---|---|
| **无 TeX 发行版** | `not_compiled` + **退出 3** + 可复现清单，**绝不假装编译通过** |
| 主文件不存在/源码空 | **退出 2** |
| 缺宏包 / 缺字体 | T06 指出宏包名；日志 `font_missing`；中文稿建议 xelatex+ctex |
| 模板类文件缺失 | 登记缺口，自建骨架并**标注非原模板** |
| 报错级联 | 一次列全再批量修，**不停第一条** |
| undefined references | 增轮次至收敛，逐轮记录数量 |
| 编译超时 | `--timeout` 默认 120s，返回 124 并登记 |
| 权限不足 | 登记失败命令与影响，`partial` |
| 预算不足 | 工程结构 + 静态预检优先落盘 |
| contract 冲突 | **以 case.json `output_contract` 为准** |

## 边界声明

实际输入文件与原论文是事实依据；不编造记录、引用、**软件状态**与科学数据。**未真实编译绝不声称编译通过**——无 TeX 时输出 `not_compiled` 并给可复现清单。静态预检不替代真实编译，其结论仅为静态判定。可复现性以页数+非空判定，不声称字节级完全一致（PDF 时间戳导致哈希天然不同）。修复不得改变原文科学含义。

## 复用说明

- `tex_precheck.py` 可独立用作**无依赖 LaTeX 工程体检工具**（CI 中批量校验投稿包、学位论文模板合规检查），11 类检查覆盖绝大多数结构性编译错误。
- `build_verify.py` 的「日志文件栈定位 + 头行根因分类 + 逐轮收敛记录」框架可迁移到**任何构建日志诊断**场景（编译器错误分类、CI 失败归因）。
- 无 TeX 时的「诚实降级 + 可复现清单」模式可复用于所有依赖外部工具链的 Skill：**缺工具不等于失败，但必须如实标注未执行**。

## 版本

第 5 期（edition 2026-12）改造版。基线为历史最高分 **61.3333** 的包：89 行 SKILL.md + README，**零可运行脚本**，四问全是"应该逐条定位根因""应该多轮收敛""应该可重复构建"的描述性要求，无任何可执行检查与真实产物。本期新增 `tex_precheck.py`（11 类静态检查）+ `build_verify.py`（真实编译闭环 + 13 类日志根因 + 可复现验证）+ `reconcile.py`，实测中发现并修复 **4 处真实缺陷**。自查清单见 SKILL.md §6（18 条）。

- v1（2026-12-03）：三脚本改造版，attempt 139906 出分 61.67（同题 min 66 / med 70）——脚本能跑但 result.json 靠 agent 手拼，统一约定字段不完整。
- **v3（2026-12-06）：result.json 脚本确定性组装**——precheck 落盘统一约定四件（sources/uncertainty/changes/case_id 自动发现）+ precheck_measured/issues 全量内嵌；build_verify 合并编译结论 + 刷新契约（reproducibility.json 等 build 产物此时才存在）；无 TeX 诚实 not_compiled（exit 3）+ reproduction_recipe；reconcile 写回 verification；早期失败 blocked 落盘。实测：正例 precheck ALL PASS（仅 1 条合理 warning）+ 无 TeX 诚实降级链 rc=0/3/1 分层；坏例 8 error 全检出（T01/T02/T06 等）status=partial；logfixture 根因分类 6 错误 + 6 警告正确归属文件:行号；带 case.json 契约 4/4 satisfied；跨种子 10 文件字节一致。
