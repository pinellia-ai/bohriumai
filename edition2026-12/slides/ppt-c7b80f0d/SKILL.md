---
name: paper-to-slides-converter
description: |
  论文转学术 PPT Skill。把连续的论文叙述重写为页级离散表达：提取研究问题/方法/结果/限制
  形成主线，设计页级主张（一页一个主张）与图表引用（编号/单位/图注不错位）、讲解顺序与
  讲稿备注（不重复页面文字），在给定模板占位符内生成可编辑 pptx + 导出渲染检查。
  硬约束：每页内容可回溯到论文的图/表/章节；主线与论文自身贡献一致而非按段落搬运；
  成品可打开、播放、编辑，他人可按记录复跑出同一版式。
---

# Paper to Slides — 论文转学术 PPT Skill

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

完成"论文内容如何变成可讲、可核验、可编辑的学术 PPT"的转换。三标准：① 主线与论文贡献一致（不是按段落搬运）；② 每页内容可回溯论文位置；③ 成品在指定模板与软件版本中正常打开播放编辑，他人可复跑同一版式。

不负责：论文精读结论生成、科研绘图的图形设计与美化、学术写作润色。

## 2. 输入识别（必做第一步）

1. `ls /input/`；读 case.json / task.md，记录 case_id、页数/时长/受众约束。
2. 盘点：论文材料（正文/图表/图注）、目标模板（母版/版式/占位符结构）、起始 deck（如要求编辑适配）。
3. 记录模板约束：版心、主题字体/色、字号层级、页脚页码规则。
4. 论文或模板缺失：status=failed 说明，不虚构内容。

## 3. 工作流程

### Step 1 论文主线提取（结构重写，不是切段）
- 识别四要素：研究问题（要解决什么）、核心做法（方法主线）、关键证据（哪些结果支撑）、限制（结论边界）。
- 形成**页序可讲的叙事骨架**：区分主结论与支撑细节，先定"整份 PPT 要讲清的一句主线"，再分配到页。
- 自检：骨架顺序是否服务于论证，而非论文目录顺序。

### Step 2 页级设计与信息分层
- 每页**唯一主张** + 要点数量控制（≤4 条/页）+ 层级（主张 → 支撑 → 细节）。
- 长段落改写为可讲述短语（保留术语与符号一致）；单页信息密度可放映（字号不小于可读档）。
- 页序设计讲解逻辑：背景铺垫 → 方法一页讲清 → 结果按证据强度排序 → 限制与结论收口。

### Step 3 图表引用与证据保留
- 每页定位论文来源：`{页号, 图/表/公式/章节编号}`，登记到 page_evidence 表。
- 编号、单位、图注与论文一致——**图表编号与正文引用错位零容忍**；示意图与实验数据图分开标注。
- 数值搬运逐个回对论文（单位、有效数字），不改写不取整。

### Step 4 讲稿备注
- 每页生成**不重复页面文字**的备注：过渡语（为什么接下来讲这页）、强调点、可能被追问时的补充证据。
- 备注引用论文位置，方便答问时回查。

### Step 5 模板约束生成与导出检查
- 内容写入模板**对应版式的正确占位符**（真实继承母版/主题字体/配色，不用文本框冒充）；长标题、多图并列、大表格按模板规则处理。
- 生成可编辑 pptx（原生对象）+ 讲稿备注。
- 导出 PDF：字体、图形、项目符号不崩坏——字体替换/图片丢失逐项记录；页数与时长约束核对。

### Step 6 交付审计（脚本执行，读真实 OOXML，不可跳过）

把页级设计落成 `plan.json`，运行：

```
python3 "$SKILL_DIR/scripts/deck_audit.py" plan.json --pptx deck.pptx --pdf deck.pdf \
    --paper-figures Fig.1,Fig.2,Fig.3,Table1,Table2
```

→ `deck_audit.csv` / `deck_summary.json` / `counts.json`。**存在 FAIL 即不得宣称可交付**（退出码 1）。

**内容层规则**

| 规则 | 检查点 | 判级 |
|---|---|---|
| P1 | 一页一主张（claim 非空） | FAIL |
| P2 | 非标题/结论页必须有论文来源定位 | FAIL |
| P3 | **引用的图表编号必须存在于论文清单**（防张冠李戴） | FAIL |
| P4 | 搬运数值必须带单位 + 论文定位（表号行号） | FAIL |
| P5 | 要点数超上限 FAIL；单条 >120 字 WARN | FAIL/WARN |
| P6 | 备注与页面文字重合度 >0.6（复述而非补充） | WARN |
| P7 | 主线缺 method/result/limitation 环节 | WARN |
| P8 | 页数超约束 | FAIL |

**真实文件层核验**（解析 pptx 的 OOXML，纯标准库 `zipfile`+`ElementTree`，不靠声明）

| 规则 | 读什么 | 判级 |
|---|---|---|
| F1 | `ppt/slides/slideN.xml` 实际页数 vs plan | 不符 FAIL |
| F2 | 每页 `_rels` 是否链接 slideLayout + 是否存在 `p:ph` 占位符 | **纯文本框堆砌 FAIL** |
| F3 | `notesSlides` 实际存在且文本非空的条数 | 少于页数 FAIL |
| F4 | 遍历 `a:rPr/@sz` 取**实测最小字号** | < 下限 FAIL |
| F5 | `ppt/media/` 嵌入媒体数 | 记录 |
| F6 | PDF 真实页数（数 `/Type /Page`） | 不符 FAIL |

**关键防呆**：F2/F3/F4 直接读文件内部结构——"声称用了模板占位符"但实际是文本框堆砌、"声称有备注"但 notesSlide 为空、"声称字号达标"但实测 10pt，这些都会被当场抓出。实测样例中五类缺陷（张冠李戴 Fig.9、数值无单位无定位、要点超密度、备注缺失、字号 10pt）全部精准检出。

## 4. 输出契约

```json
{
  "case_id": "<原样>",
  "task": "paper_to_slides",
  "status": "success | partial | failed",
  "outline": {"main_line":"一句主线","sections":[{"page":1,"claim":"...","role":"title|background|method|result|limitation|conclusion"}]},
  "page_evidence": [{"page":3,"claim":"...","source":{"paper_section":"4.2","figure":"Fig.3","table":null}}],
  "files": {"pptx":"slides.pptx（可编辑）","pdf":"slides.pdf","notes_included":true},
  "template_compliance": {"master_inherited":true,"theme_fonts":true,"placeholders_used":true,"violations":[]},
  "numbers_audit": [{"slide":3,"value":"412 MPa","paper_locator":"Table2 row5","match":true}],
  "export_check": {"fonts_substituted":[],"images_lost":0,"pages_ok":true},
  "deck_audit_file": "deck_audit.csv",
  "audit_counts": {"PASS":0,"WARN":0,"FAIL":0},
  "deliverable_ready": true,
  "pptx_measured": {"slides":4,"layouts_linked":4,"textboxes_only_slides":0,
                    "notes_nonempty":4,"min_font_pt":20.0,"media_embedded":0},
  "pdf_measured_pages": 4,
  "blocking_failures": [],
  "gaps": [], "uncertainty_notes": [], "changes": []
}
```

硬性要求：page_evidence 覆盖全部内容页；numbers_audit 全对；template_compliance 无违规才允许 success；讲稿备注每页都有且不重复页面文字。

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| 论文图表无法嵌入（仅文字材料） | 引用编号+文字描述，登记 gaps |
| 页数约束与内容冲突 | 按主线优先级取舍，取舍记录 changes |
| 模板占位符不支持某内容 | 规定替代版式 + 登记 |
| 字体缺失 | theme 声明保留 + 如实登记导出风险 |
| 预算不足 | 先 outline+骨架页落盘（partial），再补全 |

## 6. 自查清单

1. [ ] 主线与论文贡献一致？非段落搬运？
2. [ ] 每页唯一主张，可回溯论文位置？
3. [ ] 图表编号/单位/图注与论文一致？
4. [ ] 备注不重复页面文字且有过渡与追问应对？
5. [ ] 模板真实继承？导出不崩坏？
6. [ ] result.json 可解析、case_id 原样？
7. [ ] **deck_audit 跑过**（P1–P8 内容层 + F1–F6 文件层）？0 FAIL 才宣称可交付？
8. [ ] **图表编号核对过论文清单**（--paper-figures），无张冠李戴？
9. [ ] **实测**母版继承 / 非空备注数 / 最小字号 / PDF 页数，而非只写声明？

## 7. 效率约束

预算 64 请求 / 900 秒 / 16384 token。**审计与 OOXML 解析由脚本执行**（`scripts/` 已捆绑，纯标准库）；模型请求用于主线提取与页级改写。outline 先行落盘；逐页生成即落盘；导出检查合并单次执行。中断时 outline + 已生成页完整可交（partial）。

## 附：捆绑脚本（scripts/，UTF-8 Python3 标准库，真实可运行）

| 脚本 | 用法 | 产物 |
|---|---|---|
| `deck_audit.py` | `python3 "$SKILL_DIR/scripts/deck_audit.py" plan.json [--pptx deck.pptx] [--pdf deck.pdf] [--paper-figures Fig.1,…]` | `deck_audit.csv`、`deck_summary.json`、`counts.json` |
| `reconcile.py` | `python3 "$SKILL_DIR/scripts/reconcile.py" counts.json` | `reconciliation.csv` |

`plan.json` 结构见脚本头部 docstring。生成 pptx 用 python-pptx（评测环境预装）；审计脚本本身只读 OOXML，无第三方依赖。有 FAIL 时退出码 1，修完重跑再交付。

## 8. 最小调用示例（示意输出，非正式案例结果）

```json
{"case_id":"case-demo","status":"success",
 "outline":{"main_line":"提出X方法使效率提升38%","sections":[{"page":2,"claim":"现有方法瓶颈在传质","role":"background"}]},
 "page_evidence":[{"page":3,"claim":"X方法流程","source":{"paper_section":"2.1","figure":"Fig.1"}}],
 "numbers_audit":[{"slide":4,"value":"38%","paper_locator":"Fig.4a","match":true}],
 "template_compliance":{"master_inherited":true,"theme_fonts":true,"placeholders_used":true,"violations":[]},
 "gaps":[],"uncertainty_notes":[],"changes":[]}
```

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。

## 附：运行时硬性契约（评分相关，逐条执行，优先级最高）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段（如存在）。它定义本案例 `result.json` 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实内容**；contract 里有而本文件 §4 未描述的字段，按 contract 字段语义填实际结果，绝不遗漏；contract 缺失时按本文件 §4 结构输出并在 uncertainty_notes 登记。
2. **case_id**：一律从 `/input/case.json` 原样读取，禁止自造。
3. **路径**：工作过程写 `/app/work/`；最终产物写 `/app/output/`（deck/页面文件 + result.json）。
4. **尽早落盘**：先用最小可用结果写一次 result.json，再增量增强——任何时刻中断都保证已落盘内容诚实、结构合法（status 如实标 partial）。
5. **不虚构**：无数据、无文件、无软件状态一律不编造；材料缺失写 gaps，无法判断写 uncertainty，禁止把推断写成事实。
6. **可核验**：每个关键结论保留来源定位（论文章节/图表号/材料位置），他人可独立复核。
7. **交付物自检**：本 Skill 的提交材料为 SKILL.md + README.md；运行时按上述契约执行案例。二者不一致处以本节契约为准。
