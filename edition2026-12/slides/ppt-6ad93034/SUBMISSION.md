# SUBMISSION — ppt-6ad93034 学术 PPT 生成与编辑

## 好任务

科研人员要把同一份研究材料反复「翻译」成幻灯片：组会、开题、答辩、基金评审。难点在取舍与重排——哪些结果单独占页、方法压到几条、图几先出现。现有工具的失败高度集中：整段塞文本框、数字按印象取整、模板字体配色被覆盖、**改一页顺手改坏母版和后面所有页**、多轮迭代后回不到上一版、说不清哪版是交付版。

最后一个失败（版本失控）是纯机器可核验的：每轮改动有记录、每个版本有真实快照、回退路径真实可用、交付版明确——本题「编辑史+版本回退」审计正是把这个高频痛点变成硬判据。

## 好作品

**用法**（工单四要素+编辑史+版本快照落成结构化文件后，一键审计）：

```bash
python3 "$SKILL_DIR/scripts/edit_track_audit.py" workorder.json --history edit_history.csv \
    --versions versions/ --pptx presentation.pptx \
    --baseline starting-deck.pptx --template target-template.pptx \
    --pdf presentation.pdf --terms terms.json
python3 "$SKILL_DIR/scripts/reconcile.py" counts.json
```

**13 项判据全部读真实文件，不信任自报**：

- 工单与内容层 W1–W6：requested mode 合法（edit/template_adapt 必须有真实可读的 starting-deck/target-template）、**实测 OOXML 页数 vs 工单硬约束**、must_keep 项在成稿正文实测命中、**母版 SHA256 与模板/起点比对**（母版真的没被动）+ 每页 `p:ph` 占位符真实存在、实测最小字号、notesSlides 非空条数≥页数；
- 编辑迭代与回退层 E1–E5：每轮编辑 page/change/reason 三要素齐全、**每轮编辑有对应 versions/ 真实非空快照**、delivery_version 已声明且快照可用、**每个版本目录回退路径真实可用**、锁定术语在成稿与各版本保持一致；
- F1：PDF 真实页数（数 `/Type /Page`）与 pptx 页数一致。

**输入三件套**：case.json + material.json + artifacts/slide-workorder.json（工单四要素：requested mode / total slide count / source preservation / template inheritance）。
**输出**：presentation.pptx（指定文件名，原生可编辑）+ PDF + edit_audit.csv / edit_summary.json / counts.json / reconciliation.csv + result.json（artifacts 绝对路径 + evidence 同源统计）。

**关键防呆（本地实测发现的真实缺陷）**：`_rels` 链接 slideLayout 是 python-pptx **无条件写入**的——把占位符全删改用文本框后链接仍在。因此 W4 只认 `p:ph` 真实存在，不认 layout 链接，「纯文本框堆砌冒充模板继承」被当场抓出。

**异常处理**：源材料与指令冲突按最小扩写处理登记；图表只有截图标 original_image 不伪造重绘；改坏母版立即回退快照重新隔离改动；读取不到的文件标 WARN/FAIL 绝不凭声明判 PASS；预算不足 outline+核心页先落盘。

## 好效果

**本地实测**（自造演示数据，明示非正式案例答案）：

- **正例**（4 页、20pt、有备注、v1/v2 真实快照）：12 项检查 11 PASS + 1 WARN（未提供 PDF），deliverable_ready=true，退出码 0；W4 实测 4/4 页真实使用 p:ph，母版 SHA256 与 target-template 一致。
- **坏例 9 个 FAIL 全部精准检出**（退出码 1）：页数 5≠工单 4、must_keep 未命中、无占位符、备注 0 条、字号 10pt、快照缺失、交付版快照为空、v3 不可回退、锁定术语丢失——每项 FAIL 对应真实文件证据。
- `reconcile.py` 对账闭合：检查数=PASS+WARN+FAIL、实测页数=工单页数、PDF 页数=pptx 页数。

**工作流分工**：模型做内容取舍与四类编辑指令执行（压缩/扩写/换受众/换语言，术语表锁定），脚本做全部文件核验（页数/母版哈希/占位符/字号/备注/快照可用性），审计不占模型请求预算。

**对照说明**：以上为本地演示数据的可复现验证；平台 3 个固定案例的正式对照由组织方 Harness 运行（同输入同模板同版本），本文件不虚构平台评分。

## 边界

文件核验证明的是文件事实（页数/母版哈希/占位符/快照可用性），不证明演示科学质量（取舍是否得当、讲解是否清晰须人工复核）；版本快照以文件结构记录（页级 XML 与母版），不含渲染像素级比对；PDF 页数正则计数在压缩流不可见时如实 recovery。
