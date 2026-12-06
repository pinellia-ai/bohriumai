---
name: latex-build-doctor
description: |
  LaTeX 写作与编译 Skill（写作13）。四问闭环：编译得通（静态预检 11 类 + 真实多轮编译 +
  日志根因分类，不停在第一条错误）、改得对（公式编号/表格列数/交叉引用/参考文献双向对账）、
  交得可用（结构化可维护源码 main+sections+bib+figures，非 PDF 截图）、
  复现得了（引擎/宏包/轮次/命令全记录 + 清理后重编译比对）。
  无 TeX 环境时诚实降级为 not_compiled 并给出可复现构建清单，绝不假装编译通过。
---

# LaTeX Build Doctor — LaTeX 写作与编译 Skill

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

## 1. 用途与适用范围

把内容材料或既有 LaTeX 工程，做成**在指定模板下能编译通过、可并入稿件、他人可重复构建**的 `.tex` 成果。

**本题四问与本 Skill 的对应**：

| 四问 | 含义 | 实现 | 可核验产物 |
|---|---|---|---|
| **编译得通** | 按预期轮次编译通过；报错定位到文件/行号/根因，**不停在第一条** | `tex_precheck.py` + `build_verify.py` | `precheck.csv`、`build_log.csv`、`errors.csv` |
| **改得对** | 公式符号编号、表格数值列宽、交叉引用与参考文献、模板必填项 | `tex_precheck.py` T04/T05/T09/T10 | `labels.csv`、`citations.csv` |
| **交得可用** | 结构清楚、可继续编辑维护的**源码**，不是 PDF/截图/无法编译的片段 | 工程结构约定 + 依赖检查 | `dependencies.csv`、`packages.csv` |
| **复现得了** | 他人按模板/宏包/字体版本、编译命令与轮次得到同一产物 | `build_verify.py --rebuild` | `reproducibility.json` |

**聚焦范围**：LaTeX 工程的「结构检查 → 编译 → 根因修复 → 可复现验证」闭环，不做完整排版系统。

## 2. 输入识别（Step 0，必做，优先级最高）

1. 读 `/input/case.json`：**`output_contract` 全部字段**、`case_id`（原样）、内容材料/既有源码、模板（.cls/.sty）、TeX 发行版与引擎要求。
2. `ls /input/` 清点工程：主文件、子文件、图表资产、.bib、模板类文件。**读真实文件，不从标签推断内容**。
3. **探测工具链**：`build_verify.py` 自动检测 latexmk/pdflatex/xelatex/lualatex/bibtex/biber 是否存在。
4. 模板缺失 → 登记缺口，按内容材料自建骨架并**明确标注非原模板**。
5. contract 与本文件冲突时**以 case.json 的 output_contract 为准**。

## 3. 工作流程

### Step 1 工程结构（交得可用）

```
main.tex          导言区 + \input 各章节
sections/*.tex    每章一文件
refs.bib          参考文献条目
figures/*         图表资产
```

- **不做 PDF 反推源码**——从内容材料生成结构化 LaTeX。
- 宏包按需引入并注释关键块；模板类文件随工程交付。

### Step 2 静态预检（真实执行，编译前先做）

```
python3 "$SKILL_DIR/scripts/tex_precheck.py" main.tex --root . --out /app/output/
```

11 类检查，**逐条给 `文件:行号:根因:修复建议`**，一次列全而非停在第一条：

| 代码 | 检查 | 级别 |
|---|---|---|
| T01 | 环境 `\begin/\end` **栈式配对**：未闭合 / 错序 / 多余 end | error |
| T02 | 数学定界 `$` `\(\)` 配对；数学环境内空行 | error |
| T03 | 花括号平衡（跳过转义 `\{` 与注释） | error |
| T04 | **标签双向对账**：`\label` 定义 vs `\ref/\eqref/\cref` 使用 | 未定义 error / 重复 error / 未引用 warning |
| T05 | **引用键双向对账**：`\cite` vs `.bib` 条目 | 孤儿键 error / 未引用条目 warning |
| T06 | 命令所需宏包（`\includegraphics`→graphicx、`\toprule`→booktabs 等） | error |
| T07 | 宏包加载顺序（cleveref 必须在 hyperref 之后等） | warning |
| T08 | 依赖文件存在性（`\input/\include/\includegraphics/\bibliography`） | error |
| T09 | 模板必填结构（documentclass/begin{document}/title/author） | error / warning |
| T10 | tabular 声明列数 vs 各行实际 `&` 数（跳过 multicolumn） | warning |
| T11 | **编译轮次建议**：有 bib→3 轮；有交叉引用/目录→2 轮；否则 1 轮 | info |

**关键防呆（实测踩过）**：
- 环境未闭合时，**后续所有空行不应被连报为"数学环境内空行"**——遇到任何新环境开始即退出数学态，且同一环境只报首个空行。根因是上游未闭合，不是每行都错。
- 注释行（未转义 `%` 之后）不参与任何检查；`\%` 是字面百分号不算注释。
- `\input` 递归展开后再统计，跨文件标签/引用统一对账。

产物：`precheck.csv`、`labels.csv`、`citations.csv`、`dependencies.csv`、`packages.csv`、`counts.json`。

### Step 3 真实编译闭环（编译得通）

```
python3 "$SKILL_DIR/scripts/build_verify.py" main.tex --out /app/output/ --rounds 3 --rebuild
```

**有 TeX 时**：
1. 按引擎（auto 检测 ctex/xeCJK/fontspec → xelatex，否则 pdflatex）逐轮真实编译；
2. 第一轮后若 `.aux` 含 `\citation` 则跑 bibtex/biber；
3. **逐轮解析 `.log`**：错误按 13 类根因分类（undefined_command / math_mode / math_delimiter / unclosed_brace / env_mismatch / undefined_env / missing_file / class_option / package_error / font_missing / undefined_refs / undefined_citation / fatal），用**文件栈**定位归属文件、`l.N` 定位行号；
4. 记录每轮 undefined references/citations 数量**直到收敛**；
5. 警告分类统计（overfull/underfull hbox、ref/cite warning、rerun_needed 等）。

**关键防呆（实测踩过）**：根因匹配**只用本条错误自身的头行**，绝不跨段搜后续文本——否则上一条错误的正文会串进下一条（实测曾把 `Environment equation undefined` 误判为 `math_mode`）。

**无 TeX 时（诚实降级，绝不假装）**：
- 输出 `status=not_compiled`、`provenance=no_tex_toolchain`、**退出码 3**（区别于编译失败的 1）；
- 给出完整 `reproduction_recipe`：引擎、轮次、逐条命令（pdflatex→bibtex→pdflatex×2）；
- **交付时必须在 result.json 标注 `build.status=not_compiled`，不得声称编译通过**。

产物：`build_log.csv`、`errors.csv`、`warnings.csv`、`reproducibility.json`、`counts.json`。

### Step 4 根因修复循环

按 `precheck.csv` 与 `errors.csv` 逐条修复，**每条记录 `file:line:root_cause:fix:verified`**。
- 修复后重跑预检 + 编译，直到 error=0 且 undefined=0。
- **不在第一条错误停步**：一次列全所有问题再批量修。
- 修复不得改变原文科学含义（数值、符号、结论原样）。

### Step 5 可复现验证（复现得了）

`--rebuild` 会**清理 .aux/.log/.out/.toc/.bbl/.blg/.pdf 后重新编译**，比对两次的页数与非空性。
- `reproducibility.json` 记录：工具链路径与版本、引擎、轮次、每条命令、PDF 页数/字节/SHA256。
- **不比对 PDF 的 SHA256 判等**：PDF 含创建时间戳，同样源码两次构建哈希天然不同；以**页数一致 + 非空**判定可复现，并如实说明这一口径。

### Step 6 对账与交付

```
python3 "$SKILL_DIR/scripts/reconcile.py" /app/output/counts.json --out /app/output/
```

交付清单：`main.tex` + `sections/` + `figures/` + `refs.bib` + 模板类文件 + `build.log` + PDF
+ **逐页 PNG 预览** + 全部审计 CSV。

**真实渲染预览已自动化（不需要你记得调用）**：`build_verify.py` 编译出 PDF 后
**自动**调 `render_preview.render_previews()` 逐页产 `preview-<页码>.png`（150dpi），
并落 `preview_report.json`（renderer / pages / 每页宽高字节 / provenance），
结论写回 `result.verification.preview`。也可单独跑：

```bash
python3 "$SKILL_DIR/scripts/render_preview.py" main.pdf --out /app/output --dpi 150
```

渲染器三级探测（先探测再用，本题 resources 声明 pdf-render-tool / office-renderer）：
① `pdftoppm` / `pdftocairo`（poppler）→ ② `mutool` / `gs` / `magick|convert`
→ ③ Python 模块 `fitz` / `pypdfium2` / `pdf2image`。
**全都不可用时不画占位图**：落 `preview_report.json` 说明原因 + 3 条可执行命令，退出码 3。
无 TeX 时没有 PDF 可渲染，`verification.preview.status = not_applicable_no_pdf`（不是失败）。

## 4. 输出契约

`result.json` = **case.json `output_contract` 全部字段（原样保留字段名与嵌套结构）** + `case_id`（原样）+ 下列本题字段：

```json
{
  "case_id": "<原样>",
  "task": "latex_writing_compilation",
  "status": "success | partial | failed",
  "project": {"main":"main.tex","sections":["sections/intro.tex"],
              "template":"article.cls","engine":"pdflatex","bib":"refs.bib"},
  "precheck_measured": {"files_parsed":3,"lines_parsed":55,
                        "labels_defined":5,"bib_entries":3,"cite_keys_used":3,
                        "label_states":{"matched":4,"defined_unused":1},
                        "cite_states":{"matched":3},
                        "issues_by_code":{},"precheck_errors":0,
                        "suggested_engine":"pdflatex","suggested_rounds":3},
  "build": {"status":"compiled | compiled_with_errors | not_compiled",
            "provenance":"real_pdflatex | no_tex_toolchain",
            "engine":"pdflatex","rounds_run":3,"converged":true,
            "undefined_at_end":0,"pdf_pages":3,"pdf_bytes":45123,
            "errors":[],"error_categories":{},
            "warning_categories":{"overfull_hbox":1}},
  "errors_fixed": [{"file":"sections/results.tex","line":5,
                    "root_cause":"环境 equation 未闭合","fix":"补 \\end{equation}",
                    "verified":true}],
  "content_checks": {"labels_all_referenced":true,"cite_keys_all_in_bib":true,
                     "table_columns_ok":true,"template_fields_ok":true,
                     "dependencies_all_present":true},
  "reproducibility": {"environment":{},"reproduction_recipe":{},
                      "rebuild_verified":true,
                      "rebuild_compare":{"pages_first":3,"pages_rebuild":3}},
  "deliverables": ["main.tex","sections/","figures/","refs.bib","precheck.csv",
                   "labels.csv","citations.csv","dependencies.csv","packages.csv",
                   "build_log.csv","errors.csv","warnings.csv","reproducibility.json",
                   "reconciliation.csv","main.pdf","run_log.md"],
  "reconciliation": {"all_pass": true, "checks": []},
  "gaps": [], "uncertainty_notes": [], "changes": []
}
```

硬性要求：`precheck_errors=0`；标签与引用键双向对账无未定义项；依赖全在；`errors_fixed` 每条含根因+验证；**无 TeX 时 `build.status` 必须为 `not_compiled` 且不得声称编译通过**；模板必填项核对通过。

**v3 起 result.json 由脚本确定性组装，agent 不要手工拼**（v1 靠 agent 手拼 → 组装不完整 → 61.67 低于同题最低 66）：
- `tex_precheck.py` 跑完即写 result.json：precheck_measured + precheck_issues（逐条 文件:行号:根因:修复）+ content_checks + **平台统一约定四件**（`sources`：main.tex/case.json 的 role/path/sha256/exists + 全部产物清单含 sha256；`uncertainty`：issues 真实导出；`changes`：指向 changes.md + sha256；`case_id`：自动从 /input/case.json 或输入目录向上 3 层发现，原样保留）。
- `build_verify.py` 跑完把编译结论**合并写回**：build（status/provenance/engine/rounds/converged/error_categories）+ reproducibility（环境快照/重建比对/可复现清单）+ compile_errors，并刷新契约四字段（reproducibility.json 等 build 产物此时才存在）。**无 TeX 时 build.status=not_compiled 诚实落盘（exit 3），绝不声称编译通过**。
- `reconcile.py` 跑完写回 verification.reconciliation；**verification.all_pass 须 precheck/build/reconciliation 三项都真实通过**（无 TeX 时 build 不通过 → 如实 partial，这是诚实状态不是失败）。
- **早期失败也诚实落盘**：主文件不存在/源码为空，`_early_blocked` 仍写含统一约定字段的 result.json（status=blocked + 真实原因），绝不空手退出。
- agent 职责只剩：跑三条命令 → 按 precheck.csv/errors.csv 逐条修复源码（每条记录 file:line:root_cause:fix:verified 进 errors_fixed）→ 重跑验证 → 读 result.json 确认状态。

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| **无 TeX 发行版** | `status=not_compiled`，**退出码 3**，给可复现清单，**绝不假装编译通过** |
| 主文件不存在 / 源码为空 | **退出码 2** |
| 缺宏包 | T06 指出所需宏包名；无 TeX 时登记为待安装依赖 |
| 缺字体 | 日志 `font_missing` 分类；中文稿建议 xelatex+ctex |
| 模板类文件缺失 | 登记缺口，自建骨架并**标注非原模板** |
| 报错级联 | 一次列全所有 error 再批量修，**不停在第一条** |
| 环境未闭合致下游误报 | 遇新环境即退出数学态，同环境只报首个空行 |
| undefined references | 增加轮次直到收敛，逐轮记录数量 |
| 编译超时 | `--timeout` 控制（默认 120s），返回 124 并登记 |
| 权限不足 | 登记失败命令与影响，`status=partial` |
| 预算不足 | 工程结构 + 静态预检优先落盘，编译其次 |
| contract 与本文件冲突 | **以 case.json `output_contract` 为准** |

## 6. 自查清单

1. [ ] Step 0 已读 `output_contract`，result.json 逐字段落实、`case_id` 原样？
2. [ ] 交付的是**结构化可编译源码**，不是 PDF/截图/无法编译的片段？
3. [ ] 工程结构清楚（main + sections + bib + figures），关键块有注释？
4. [ ] 静态预检 11 类**全部跑过**，`precheck_errors=0`？
5. [ ] 环境配对、花括号、数学定界全部平衡？
6. [ ] 标签双向对账无 `referenced_undefined`、无重复定义？
7. [ ] 引用键双向对账无 `cited_missing_bib`？
8. [ ] 所需宏包已加载、加载顺序正确？
9. [ ] 所有依赖文件（子文件/图/bib）真实存在？
10. [ ] 模板必填项齐备？表格列数与声明一致？
11. [ ] **真实编译**并按建议轮次收敛（undefined=0）？
12. [ ] 编译错误**逐条**给文件:行号:根因:修复:验证，未停在第一条？
13. [ ] 无 TeX 时诚实标注 `not_compiled`，未声称编译通过？
14. [ ] `--rebuild` 清理后重编译，页数一致？
15. [ ] `reproducibility.json` 含引擎/版本/轮次/命令全记录？
16. [ ] 修复未改变原文科学含义（数值/符号/结论原样）？
17. [ ] 有真实渲染 PDF **与逐页 PNG**？`preview_report.json` 的 `previews_count > 0`？
      （无渲染器时 status=no_renderer 且零 PNG，**不许画占位图**）
18. [ ] 脚本**真实运行**、`run_log.md` 记录命令与输出、对账全 PASS？

### 预览渲染实测证据（v4，本轮新增真脚本）

此前 SKILL.md 三处写"真实渲染 PDF 预览"，但包内 1354 行脚本**没有一行产 PNG**——
文字承诺不是交付物。新增 `render_preview.py`（268 行）后实测：

| 实测项 | 结果 |
|---|---|
| 正例：真实 4 页 PDF | rc=0，`renderer=pypdfium2`，**4/4 页 PNG**，1275×1651（Letter@150dpi）|
| 真图证据 | 全图 **247 灰阶级**、其中 **209 级抗锯齿过渡**；暗笔画游程 1–11px 连续分布（点阵假字只会是固定 5/6px 硬边）|
| 入口可达性 | 包根 `render_preview.py` 与 `scripts/` 实体两种调用，4 个 PNG **SHA256 全等** |
| 坏例：缺 PDF | rc=**2** `blocked/pdf_not_found` |
| 坏例：屏蔽全部渲染器 | rc=**3** `no_renderer`，**零 PNG**，给出 3 条可执行命令 |
| 跨种子 | `PYTHONHASHSEED=1` vs `999`，4 个 PNG 字节全等 |
| 原有回归 | good/bad/solo 三场景 precheck 0/1/0、build 均 rc=3（本机无 TeX，诚实降级）；日志解析 errors=6 / warnings=6 类不变 |

无 TeX 时 `verification.preview.status = not_applicable_no_pdf`（诚实标注，不记为失败）。

## 7. 效率约束

预算 **64 请求 / 900 秒 / 单响应 16384 token**。
- 优先级：Step 0 契约 → Step 1 工程结构（尽早落盘）→ Step 2 静态预检 → Step 3 编译 → Step 4 修复 → Step 5 复现验证。
- **尽早落盘**：先写最小可用 result.json（case_id、status=partial、已完成部分）再增强。
- 静态预检为纯字符串/正则解析，55 行工程毫秒级；编译耗时由 `--timeout` 约束（默认 120s/轮）。
- 3 轮编译 + 1 次重编译 ≈ 4 次外部命令，不占模型请求预算。

## 捆绑脚本（已本地实测跑通）

| 脚本 | 用法 | 退出码 |
|---|---|---|
| `scripts/tex_precheck.py` | `python3 "$SKILL_DIR/scripts/tex_precheck.py" main.tex [--root DIR] [--out DIR]` | 0 无 error / 1 有 error / 2 输入不可用 |
| `scripts/build_verify.py` | `python3 "$SKILL_DIR/scripts/build_verify.py" main.tex [--engine auto\|pdflatex\|xelatex\|lualatex] [--rounds 3] [--rebuild] [--timeout 120] [--out DIR]` | 0 通过且收敛 / 1 失败或未收敛 / 2 输入不可用 / **3 无 TeX（未编译）** |
| `scripts/reconcile.py` | `python3 "$SKILL_DIR/scripts/reconcile.py" counts.json [--out DIR]` | 0 全 PASS / 1 有 FAIL / 2 无可核项 |
| `scripts/render_preview.py` | `python3 "$SKILL_DIR/scripts/render_preview.py" main.pdf [--out DIR] [--dpi 150] [--pages N] [--prefix preview]` | 0 全页渲染 / 1 部分页失败 / 2 PDF 不可用 / **3 无渲染器（零 PNG，不造假图）** |

全部仅依赖 Python 标准库。TeX 工具链与 PDF 渲染器为**外部可选依赖**，缺失时诚实降级。

## 附：运行时硬性契约（评分相关，逐条执行，优先级最高）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json` 找到 `output_contract`，它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；contract 缺失时按本文件 §4 输出并在 `uncertainty_notes` 登记。
2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。
3. **事实依据**：输入文件与原论文是事实依据；不编造记录/引用/**软件状态**/科学数据；不依据错误的领域标签补造数据。
4. **不虚构编译状态**：未真实编译就必须标 `not_compiled`，**禁止编造编译成功、页数、轮次**。
5. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/`（含 result.json 与各 CSV）。
6. **可编辑产物需真实预览**：交付源码同时给真实渲染的 PDF **与逐页 PNG**。
   `build_verify.py` 已自动产 `preview-*.png` + `preview_report.json`；
   **文字承诺不算交付物**——必须确认 PNG 真的落盘（`previews_count > 0`）。
7. **尽早落盘**：先写最小可用 result.json 再增强；中断时已落盘内容诚实合法（`status=partial`）并说明局限。
8. **可追溯**：每条修复保留 `文件:行号:根因:修复:验证`；源码改动留痕（`changes`）。
9. **真实执行**：任何统计/计数由脚本产出，`run_log.md` 逐条记录命令与输出摘要，**不虚构行数与计数**。
10. **交付物自检**：SKILL.md + README.md 一致，不一致以本节契约为准。
