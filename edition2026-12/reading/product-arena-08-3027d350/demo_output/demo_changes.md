# PDF 结构化解析记录

- 输入：/tmp/rd08_test/doc.pdf
- 提取路径：pypdf_visitor_text（extract_run_log.json 逐路径留痕）
- 页数 4，栏数 1，保留段落 4，剔除 0（removed.csv 逐条+规则）
- 章节 0，表格 0（单元格 0，inferred=x_gap_grid），公式 0
- 缺失/降级如实登记 gaps；未编造任何文字。

## 待办核验

- verbatim_verify.py 全量逐字回核（独立重抽原文基准）
- reconcile.py 计数对账；两者结论写回 result.verification
