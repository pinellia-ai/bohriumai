# SUBMISSION — 阅读批注与知识沉淀（challenge-c050aaed）

## 好任务

阅读批注的价值在沉淀而不是划线：批注散落各 PDF、页码对不上原文、笔记退化为摘抄、关联变成"都提到 battery"式的过度连接、新版文献一出旧批注全作废。本 Skill 把批注逐条钉回原文页与位置、笔记论断必须独立于引文、关联必须有可核验依据并拦过度连接、跨版本批注迁移基于逐字命中三档裁定。

## 好作品

`SKILL.md` + 4 个纯标准库 Python 审计器（零第三方依赖、无网络），七步流水线：

1. **library_inventory.py** — 真实字节头判类型（不信扩展名）；哈希清点/别名归并/版本血缘；管理性版本注记只登记不越权；canonical 必须是真实文件不能是软链。
2. **annotation_anchor.py** — 批注锚点回链（题面头号失分点）：七级判定（exact/whitespace/cross_page/truncated/wrong_page/paraphrase/mismatch）+ 四类缺料降级；**逐字命中也要查右边界**（truncated 阻断——句子被切断是最隐蔽的锚点残缺）；转述冒充原文（词覆盖≥0.80 非逐字）判 paraphrase 阻断；OCR 置信度<0.85 强制降级；类型必须落具体枚举，笼统"批注"判类型丢失；颜色语义只在有图例时解释。
3. **note_link_retrieve.py** — 笔记防退化+知识关联：schema 槽位判词必须≥30% 自有内容（照抄原文进 conclusion 槽仍判 degraded）；关联边必须有 basis_kind+依据，shares_entity 须≥2 个非停用共享实体且在两端实体域真实出现（停用域含路径碎片 papers/pdf）；contradicts 强制 needs_review；过度连接双判据（平均度>6 主判据+密度自适应，n<12 放宽至 0.60 防小图误报）；检索走词形/标签+中文 2-gram 双通道，零召回记 recall_gap、命中无支撑记 false_recall。
4. **version_merge_repro.py** — 跨版本归并+复现核验：merge 三档裁定全部基于逐字片段在目标版本的实际命中（carried 同页/moved 重映射页码/lost 不迁移待人工），绝不因"同一文献"无条件搬批注；repro 逐文件 sha256+逐行 diff 四档分类（identical/volatile_only/changed/presence_mismatch）+script_version 一致性。

**输入**：/input/case.json + 文件库+批注。**输出**：result.json（含 case_id）+ 12 类对账产物。

## 好效果（本地实测，演示数据由 scripts/make_demo.py 一键生成）

- **正例全绿**：清点 13 文件 10 canonical（重复副本 2 组+软链别名+悬空别名+同名版本差异全如实登记）断言全 PASS；批注 7 条锚点全 exact blocking=0（6 类型 5 颜色+图例）；笔记 5 条 4 关联边 over_link=0、图密度 0.4（5 节点树形自适应放宽），81 索引词 5 问句检索全命中无 false_recall；merge 7 批注 moved 5+lost 2 显式登记待人工（rc=1 诚实语义，不假成功）；repro 12 文件四档分类全 PASS。
- **坏例全检出**：批注坏例 6 blocking（wrong_page 锚点错位/truncated/paraphrase/类型丢失/OCR 降级）；知识坏例 over_link=1+false_recall=4；清点坏例 rc=1；repro 坏例检出 changed+脚本版本不一致 rc=1。
- **退出码分层**：空输入 rc=1、坏 JSON rc=2、目标无文本层 rc=3（unverifiable 诚实降级）；跨种子 PYTHONHASHSEED=1/999 产物 SHA256 一致；make_demo 一键重建后全流水线复跑一致。
- **包卫生**：make_demo 在包内运行会把生成数据写到脚本旁，已改为在临时目录运行验证；提交包内只有脚本无生成物。
