# SUBMISSION — 科研知识库问答（challenge-80dd5ddc）

## 好任务

知识库问答最怕"编通顺答案"：引用与原文对不上、重复副本重复计数、版本语境错配（拿 v1 的结论答 v2 的问题）、零召回硬答。本 Skill 把每个论断钉到具体文件/版本/段落，零召回敢说没有并说明缺什么，不确定性分级可检查。

## 好作品

`SKILL.md` + 3 个纯标准库 Python 审计器（零第三方依赖、无网络）：

1. **kb_index_retrieval.py** — 索引与检索范围（R1-R6）：确定性分块；重复副本归并不重复计数；版本语境匹配（v2 问题不得命中 v1 内容）；零召回问题进 no_evidence.json 而非硬凑引用；不可读文件（扫描件/无权限）如实计入 searched 但不进可检索集。
2. **citation_backlink_audit.py** — 引用回链（C1-C9）：quote 与原文逐字一致；定位（文件/版本/段落偏移）可复算；数字型论断必须被引用文本支持；管理性注记不得引为科学修订证据；"没找到"必须走 no_evidence 路径，硬答拦截。
3. **uncertainty_replay_audit.py** — 不确定性分级与复跑：证据不足/冲突/不可读/权限受限分级提示并说明缺什么；复跑记录锁定输入身份（corpus_digest）+产物 digest 对照，换批重跑结果一致。

**输入**：/input/case.json + 知识库。**输出**：result.json（含 case_id）+ 16 类对账产物（kb_index/retrieval_hits/citation_audit/backlink_verify/uncertainty_audit/replay_verify 等）。

## 好效果（本地实测，演示数据由 scripts/make_demo.py 一键生成）

- **正例全绿**：索引 11 文件（9 可读 2 不可读如实登记）10 分块 5 问题 1 零召回 1 重复组 blocking=0；引用 4 答 1 未答（零召回走 no_evidence）6 引用 5 检查 blocking=0；不确定性 5 问题 3 复跑步 6 检查 blocking=0（1 条 recovery：rerun 对照留待评测侧）。
- **坏例全检出**：索引坏例 3 blocking；引用坏例 13 blocking（引用错位/逐字不符/硬答/越权声称）；不确定性坏例 7 blocking——三组全部 rc=1 优雅判定。
- **退出码分层**：空输入 rc=1、坏 JSON rc=2；跨种子 PYTHONHASHSEED=1/999 产物 SHA256 一致；make_demo（seed=42）一键重建后三器复跑 blocking=0 逐字节一致。
- **诚实性**：2 个不可读文件不进可检索集但计入 searched；零召回问题 1 个如实标 no_evidence；rerun 对照未提供时标 recovery 而非宣称已复跑。
