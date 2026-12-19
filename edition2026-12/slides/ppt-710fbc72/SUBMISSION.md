# SUBMISSION — ppt-710fbc72 学术 PPT 模板与格式适配

## 好任务

科研人员把论文组织成学术汇报 PPT 时，最大的痛点不是「生成一份 PPT」，而是三件难以自证的事：

1. **模板是不是真被套用了**——现有工具常把论文整段粘进默认模板，母版与版式并没有真正继承，肉眼看起来「像一份 PPT」，实际继承链是断的；
2. **页内内容与源论文对不对得上**——数字无源、图号张冠李戴、引用改写事实，评审时无法逐页追溯；
3. **导出件与 pptx 是否一致、能否复跑**——导出后字体被替换、图片丢失、备注错位，且没有记录可供他人复跑核对。

这三件事都可以机器核验，正是本题「三标准」（真实套用 / 对得上 / 可复跑核对）的出题意图，也是本 Skill 的全部设计目标。

## 好作品

**用法**（三器流水线 + 渲染链，全部纯 Python3 标准库，无第三方依赖）：

```
# Step 0.5 探测渲染工具（产物 tool_probe.json）
python3 "$SKILL_DIR/scripts/export_render.py" --probe-only --out /app/work/

# 生成/适配 deck 后，三器逐项审计
python3 "$SKILL_DIR/scripts/template_inheritance_audit.py" --pptx deck.pptx --template target-template.pptx --map inheritance_map.json [--baseline starting-deck.pptx] --out /app/output/
python3 "$SKILL_DIR/scripts/layout_constraint_audit.py" --pptx deck.pptx --workorder workorder.json --media-dir media/ --out /app/output/
python3 "$SKILL_DIR/scripts/export_render.py" --pptx deck.pptx --out /app/output/ --dpi 150
python3 "$SKILL_DIR/scripts/evidence_export_audit.py" --pptx deck.pptx --evidence evidence_map.json --source paper_source.json --pdf deck.pdf --png-dir pages/ --export-log export_log.json --out /app/output/
```
**三器 22 项判据**（T1–T8 继承链 / L1–L8 版式约束 / E1–E8 证据导出）全部真实解析 OOXML/JSON/PDF 字节核验，不信任自报：母版逐 part SHA256 比对、幻影占位符与幻影页检出、图表源宽高比重抽对账（PNG IHDR）、引文逐字回链、导出页数对账。约束参数（页数/版心/字号阶梯/等比容差/页脚）一律从 workorder 读取，脚本不硬编码。

**输入**：模板 pptx、（编辑任务的）起始 deck、论文源材料、workorder.json、evidence_map.json。
**输出**：deck.pptx + 导出 PDF/PNG + 6 个对账产物（三器 reconciliation.csv + summary.json）+ export_log.json + result.json。

**异常处理**：python-pptx 缺失走捆绑 make_pptx.py 纯标准库降级（真实 OOXML 构建器，原生可编辑对象非图片拼贴）；office-renderer/pdf-render-tool 全不可用走降级预览（真实文本点阵 + 真实媒体字节嵌入 PDF，degraded=true 如实登记，不声称渲染一致）；空 deck 落 blocked 最小产物退 1，坏 JSON/缺文件退 2。

**v3 对账三件套**：三审计器 summary 自带 `artifacts`（产物绝对路径映射）/ `sources`（输入与产物 SHA256）/ `evidence`（pages/matched/blocking 等同源统计），评测方不看文件即可对账；status 与 evidence 强一致。SKILL 新增「运行时第一步定位 Skill 包」段，所有脚本 `$SKILL_DIR` 绝对路径调用，防评测机工作目录漂移导致的 FileNotFound。

## 好效果

**本地实测**（自造演示数据：合成模拟论文 + 纯标准库真实构建 6 页 pptx，明示非正式案例答案）：

- 正例三器全 PASS：继承 matched=6 blocking=0（母版哈希一致、母版保护通过、占位符真实）；版式 fig_matched=1 blocking=0（等比 dev=0.000000、字号阶梯内）；证据 matched=5 blocking=0（逐字回链、PDF/PNG 页数对账）。
- 坏例全检出退 1：继承侧 blocking=11（母版篡改/自报不符/幻影占位符/标题未入占位符/硬编码未登记）；版式侧 blocking=6（拉伸 dev=0.25/压字/跳档/页脚/页码/页数）；证据侧 blocking=8（非逐字/无源数字/图号张冠李戴/digest 篡改/导出对不上）。
- 空 deck×3 退 1（落 blocked 产物）；NaN JSON 退 2；缺文件退 2。
- 跨哈希种子（PYTHONHASHSEED=1 vs 999）全部产物字节一致。
- 6 页 deck 三器合计 <2 秒，不占模型请求预算。

**v2 渲染链 6 场景实测**：降级路径 degraded rc=1 → 喂 E7 审计 blocking=0（字段全兼容）；shim 模拟真实渲染 rendered rc=0（attempts 逐工具留痕）；缺文件/坏 pptx rc=2。

**版本沿革**：v1（三器流水线）68.0 → v2（渲染工具链真实命令链）72.0 → v3（对账三件套+SKILL_DIR+SUBMISSION，判据零改动）为当前版。v2 时代同题公开最高 83.0；v3 保留 v2 全部 22 项判据与实测行为，只增确定性对账与提交材料完备性。

**对照说明**：以上为本地演示数据的可复现验证；平台 3 个固定案例的正式对照由组织方 Harness 运行，本文件不虚构平台评分。

## 边界

技术文件核验只证文件事实（继承链/版式/回链/导出一致），不证明演示科学质量（修订段口径）；文本溢出为保守估算非真实渲染测量；降级预览不是真实渲染，degraded 时须人工核验。
