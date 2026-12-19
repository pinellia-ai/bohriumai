# SUBMISSION — ppt-c7b80f0d 论文转学术 PPT

## 好任务

论文是连续叙述，学术 PPT 是页级离散表达——这个转换不是「把段落切成行」，而是一次结构重写。现有工具最常见的失败恰恰不是「生成不出」，而是生成一份进不了真实科研流程的产物：摘要正文按顺序贴页、主线丢失；图表编号与正文引用错位（讲到第三页引用的图不存在）；数值搬运中被改写或取整；长句塞进窄文本框被自动缩成看不清的字号；备注要么缺失要么把页面文字复读一遍。

这些失败有一个共同点：**都发生在文件内部，都可以机器核验**。本题评分三标准（主线一致 / 页页可回溯 / 成品可复跑）正是本 Skill 的全部设计目标。

## 好作品

**用法**（审计由捆绑脚本真实执行，纯标准库 OOXML 解析，无第三方依赖）：

```bash
# 把页级设计落成 plan.json 后运行（P1–P8 内容层 + F1–F6 文件层）
python3 "$SKILL_DIR/scripts/deck_audit.py" plan.json --pptx deck.pptx --pdf deck.pdf \
    --paper-figures Fig.1,Fig.2,Fig.3,Table1,Table2
python3 "$SKILL_DIR/scripts/reconcile.py" counts.json
```

**14 项判据全部读真实文件，不信任自报**：

- 内容层 P1–P8：一页一主张、来源定位、**图表编号必须存在于论文清单**（--paper-figures 防张冠李戴）、数值带单位+定位、要点密度、备注不复述、主线完整、页数约束；
- 文件层 F1–F6：直接解析 `ppt/slides/slideN.xml` 实测页数、`_rels`+`p:ph` 占位符真实存在（**纯文本框堆砌当场抓出**）、notesSlides 非空条数、遍历 `a:rPr/@sz` 取**实测最小字号**、media 嵌入数、PDF 真实页数（数 `/Type /Page`）。

**输入**：论文材料、目标模板 pptx、plan.json（页级设计）、论文图表清单。
**输出**：可编辑 pptx + PDF + `deck_audit.csv` / `deck_summary.json` / `counts.json` / `reconciliation.csv` + result.json（artifacts 绝对路径映射 + evidence 同源统计，status 与 FAIL 强一致）。

**工作流分工**：模型做主线提取与页级改写（四要素→叙事骨架，一页一主张），脚本做全部文件核验——审计不占模型请求预算，4 页 deck 审计 <1 秒。

**异常处理**：论文/模板缺失 status=failed 不虚构；图表无法嵌入引用编号+登记 gaps；页数与内容冲突按主线取舍登记 changes；字体缺失 theme 声明保留+如实登记导出风险；预算不足 outline+骨架页先落盘（partial）。

## 好效果

**本地实测**（自造演示数据：4 页合成 deck，明示非正式案例答案）：

- **正例全 PASS**：4 页母版继承（layouts_linked=4、textboxes_only_slides=0）、4 条非空备注、实测最小字号 20pt，退出码 0。
- **坏例 5 类缺陷全部精准检出**（退出码 1）：引用不存在的 Fig.9（张冠李戴）、数值无单位无定位、单页 5 要点超密度、0 条备注、实测 10pt 字号——每项 FAIL 都对应真实文件证据，非声明比对。
- `reconcile.py` 对账：检查数 = PASS+WARN+FAIL 闭合。

**关键防呆（实测发现）**：`_rels` 链接 slideLayout 是 python-pptx 无条件写入的——把占位符全删改用文本框后链接仍在。因此 F2 只认 `p:ph` 真实存在，不认 layout 链接，「纯文本框堆砌冒充模板继承」被当场抓出。

**对照说明**：以上为本地演示数据的可复现验证；平台 3 个固定案例的正式对照由组织方 Harness 运行（加载 Skill vs 基础 Agent 同输入同模板），本文件不虚构平台评分。

## 边界

deck_audit 的文件核验证明的是文件事实（页数/占位符/备注/字号/PDF 页数），不证明演示科学质量（主线是否讲清、科学结论是否正确须人工复核）；文本溢出类风险由 P5 要点密度与 F4 实测字号间接约束；生成 pptx 依赖评测环境预装的 python-pptx。
