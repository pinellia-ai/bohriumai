# 笔记 Schema — 可复用资源

本目录交付阅读批注知识沉淀的统一数据结构（`note_schema.json`），
覆盖四类对象的字段约定与判定规则：

- **annotation**：批注类型受控枚举 8 类 + 颜色语义规则
- **note**：结构化笔记槽位（question/method/conclusion/reusable/doubt）
  + 判词独立性判据（自有内容 ≥30%，照抄原文=套壳）
- **link**：知识关联五类依据（supports/contradicts/extends/shares_entity/same_source）
  + 过度连接拦截（shares_entity 须 ≥2 非停用共享实体且两端实体域真实出现）
- **anchor**：七级锚点判定 + blocking 判据（wrong_page/truncated/missing）

按此 schema 产出的 notes.json / links.json / anchors.csv 可直接被本包
三个审计脚本核验入库，也可作为其他文献管理工具的导入格式复用。
