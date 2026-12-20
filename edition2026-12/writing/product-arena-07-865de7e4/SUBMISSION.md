# SUBMISSION — LaTeX Authoring and Compilation（LaTeX 写作与编译闭环）

赛题：`product-arena-07-865de7e4`（Writing 13 · LaTeX 编译与修复）

## 好任务

**面向的任务**：把内容材料或既有 LaTeX 工程，做成**在指定模板下能编译通过、
可并入稿件、他人可重复构建**的 `.tex` 成果——编译得通（报错定位到
文件/行号/根因，不停在第一条）、改得对（公式符号编号/表格列宽/交叉引用/
参考文献/模板必填项）、交得可用（结构清楚可继续编辑的源码，不是 PDF 截图）、
复现得了（他人按记录的引擎/轮次/命令得到同一产物）。

**为什么值得做**：LaTeX 编译报错是级联的——第一条错误引发后面一连串误导性
报错，基础 Agent 常停在第一条、或把上一条错误的正文串进下一条的根因判断。
人肉查宏包文档、反复编译极慢。本题把四问做成**可执行闭环**：静态预检 11 类
（编译前拦截）→ 真实编译 13 类根因分类 → 修复循环 → 清理重建可复现验证。

**明确不处理**：不做 PDF 反推源码（从内容材料生成结构化 LaTeX）；不做完整
排版系统；修复不改变原文科学含义（数值/符号/结论原样）；无 TeX 发行版时
诚实标 `not_compiled`，**绝不虚构编译成功**。

## 好作品

**分工**：程序做结构检查/编译/日志解析/预览渲染的确定性执行，Agent 只做
源码修复与语义裁决。

| 文件 | 职责 |
|---|---|
| `SKILL.md` | 运行契约 + 四问对策 + 六步流程 + T01–T11 判据表 + 输出契约 + 异常表 |
| `scripts/tex_precheck.py` | 静态预检 11 类：环境栈式配对/数学定界/花括号/标签与引用键双向对账/宏包需求与顺序/依赖存在性/模板必填/表格列数/轮次建议；逐条给 文件:行号:根因:修复建议 |
| `scripts/build_verify.py` | 真实编译闭环：引擎 auto 检测/逐轮编译/bibtex 触发/.log 逐轮解析（13 类根因+文件栈定位）/收敛判定/清理重建比对 |
| `scripts/render_preview.py` | PDF 逐页 PNG 预览：三级渲染器探测（pdftoppm→mutool/gs→fitz/pypdfium2），无渲染器零 PNG 不造假 |
| `scripts/reconcile.py` | counts.json 对账：编译收敛/错误清零/PDF 产出逐项断言 |

**关键防呆（实测踩过）**：环境未闭合时不连报下游"数学环境内空行"（遇新环境
即退出数学态）；根因匹配只用本条错误头行（防跨段串扰）；`--rebuild` 可复现
判定用页数一致+非空（PDF 哈希含时间戳天然不同，如实说明口径）。

**result.json 由脚本确定性组装**（v1 手拼组装不完整失分）：precheck 写初版 +
统一约定四件（sources/uncertainty/changes/case_id），build_verify 合并写回编译
结论，reconcile 写回对账，早期失败 `_early_blocked` 仍落诚实 result.json。

## 好效果

**实际做过的验证**（纯标准库四脚本；演示工程为自造 3 文件 LaTeX 工程
含 main/sections/refs.bib/figures；全部来自自造样例实测，非官方基准分数）：

- **预检正例**：good 工程 rc=0 `ALL PASS`（labels_defined=5/labels_referenced=4/
  bib_entries=3/cite_keys_used=3 全对账，唯一 warning 是 defined_unused 冗余标签）。
- **预检坏例**：bad 工程 rc=1 检出 8 errors——环境未闭合/数学定界/引用缺失
  宏包 graphicx/cleveref 加载顺序/未引用 bib 条目等，逐条文件:行号:根因:修复。
- **预览渲染真图证据**：真实 4 页 PDF → 4/4 页 PNG（1275×1651 Letter@150dpi，
  renderer=pypdfium2）；**全图 247 灰阶级、209 级抗锯齿过渡、暗笔画游程
  1–11px 连续**（点阵假字只会是固定 5/6px 硬边）——渲染真实性有像素级证据。
- **坏例边界**：缺 PDF rc=2 blocked；屏蔽全部渲染器 rc=3 零 PNG + 3 条可执行
  补救命令（不画占位图冒充预览）；跨种子 `PYTHONHASHSEED=1` vs `999`
  产物字节一致；good/bad/solo 三场景回归与日志解析（errors=6/warnings=6 类）
  不变。
- **对账三件套（本轮 v5）**：`tex_precheck.py`/`build_verify.py` 落盘
  **artifacts 绝对路径映射**（排除 result.json 自身）与 **evidence 同源统计**
  （files_parsed/lines_parsed/precheck_errors/labels/bib 计数/build 状态/
  verification 三项/contract 计数），评审不看文件也能对账。

**限制**：本机与评测环境若无 TeX 发行版，编译环节诚实降级
`not_compiled`（给完整 reproduction_recipe），静态预检与可复现清单仍是真实
交付；预览保真度依赖可用渲染器（pdftoppm/pypdfium2 均为完整渲染，无降级）；
模板特有必填项以 T09 通用结构为准，冷门模板类需按模板文档人工补充。
