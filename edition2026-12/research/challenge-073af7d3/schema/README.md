# 输入数据 Schema — 可复用资源

研究前沿与趋势分析四段流水线的输入结构约定（`input_schemas.json`）：

- **corpus**：语料记录（year_basis 三态分层是年度复算的关键口径）
- **topics**：主题词表（canonical + aliases + 同名异义拆分规则）
- **trend_claims**：趋势主张（方向四型 + 可复算窗口 + 口径敏感性）
- **gaps**：研究空白（scope + 排除条件 + 逐条处置）

按此 schema 产出即可被本包三器（corpus_year_audit / topic_evolution_audit /
gap_protocol_audit）直接核验复算；主题词表与切片口径可作为其他文献计量
工具的导入格式复用。
