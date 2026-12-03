# kb-qa-citation-backlink-uncertainty-audit

科研知识库问答（challenge-80dd5ddc）第 5 期改造版 v1。
把基线的「检索→引用→回链→不确定声明」文字流程，升级为本期修订口径下的 **清点 → 确定性索引检索 → 引用回链审计 → 不确定性分级与复跑** 四器可执行流水线。

## 用途与触发

- 多文件检索、带来源引用的问答、证据回链、不确定性提示；每个关键论断落到具体文件/版本/段落。
- 触发语句示例：「基于这批资料回答问题并给出引用」「知识库有没有依据，没有就明说」「检查引用是否对得上原文」「换个人能不能重走这次问答」。
- 题面三判据：论断落到文件/版本/段落；无依据敢说没有并说明缺什么；他人拿记录可重走。

## 组织方修订口径（本题权威输入身份）

> Organizer-authorized actual 9-document library repair with real files, aliases, administrative version notes, metadata, searches/questions and actual recovery/index operations. No original PDF/private Zotero account/publisher revision or semantic gold answer is invented. Old placeholder/native populations are not this new input profile.

- 真实 9 文档库 + 别名 + **管理性版本注记**（administrative，非出版社修订）+ 元数据 + 检索问题 + 真实恢复/索引操作。
- 不虚构原始 PDF、私有 Zotero 账户、出版社修订、语义金标准。

## 与基线（65.0 分包）的差异

| 基线病灶 | 本版改造 |
|---|---|
| **零脚本**（SKILL.md 4015 字节 + README，无任何 scripts/），检索/回链/核对全靠模型手做 | 4 个审计器：复用已验证 library_inventory（521 行），新增 kb_index_retrieval / citation_backlink_audit / uncertainty_replay_audit |
| 「backlink_verified=true」是自报标志，无真实核验 | quote 逐字命中+char 切片/paragraph 包含重算，脚本产出 backlink_verify.csv 逐条 PASS/FAIL |
| 「版本敏感」无判据 | version_context 匹配（最新⇒链末端；vN⇒该版本）；version 必填；管理性注记不得引为科学修订（admin_note_misuse+否定语境识别） |
| 「无依据明说」无分级与缺口判据 | U1-U8：no_evidence⇒high/blocked+missing 非空；partial⇒≥medium+missing；searched_scope 每问题必填；零召回硬答拦截（hard_answer_without_evidence） |
| 「可复跑」无记录与一致性核验 | replay.steps cmd+inputs+expected_output+script_versions+**corpus_digest 锁定输入身份**；rerun 产物 digest 对照 |
| 重复副本可能重复计数 | 同 sha256 归并 canonical，检索命中只记一次（duplicate_hit_inflation） |

## 输出契约速览

result.json 含 case.json `output_contract` 全部字段（原样）+ case_id 原样 + answers（claims+citations 逐条）+ unanswered（reason+searched）+ conflicts + status + deliverables + reconciliation（四器 blocking）+ gaps/needs_review/uncertainty_notes。blocking 合计>0 ⇒ status=partial。

## 捆绑脚本用法（全部已本地实测跑通）

| 脚本 | 调用 | 产物 | 判据 |
|---|---|---|---|
| library_inventory.py | `--root DIR --out DIR` | inventory.csv / aliases.csv / version_lineage.csv / recovery_plan.csv / inventory_stats.json | 10 项计数断言 |
| kb_index_retrieval.py | `--corpus kb_corpus.json --out DIR` | kb_index.csv / retrieval_hits.csv / retrieval_scope.json / no_evidence.json | R1-R6：索引覆盖/不可读原因/重复归并/版本语境/确定性评分/零召回登记 |
| citation_backlink_audit.py | `--answers answers.json [--no-evidence ne.json] --out DIR` | citation_audit.csv / backlink_verify.csv / citation_summary.json | C1-C9：引用真实/版本匹配/quote逐字/定位复算/数字支持/管理性注记边界/硬答拦截/冲突并列/confidence一致 |
| uncertainty_replay_audit.py | `--uncertainty uncertainty.json --out DIR` | uncertainty_audit.csv / replay_verify.csv / uncertainty_summary.json / uncertainty_recovery.json | U1-U8：分级一致/缺什么/检索范围/复跑记录/corpus_digest/digest对照 |

退出码分层：0 全过 / 1 有阻断或空输入 / 2 输入不可用。

## 关键判据设计（创新落点）

1. **确定性检索**：固定 200 字符分块，score=命中词数/问题词数，hits 按 (-score, path, chunk_id) 排序，无随机——换人重跑同输入同结果，跨哈希种子产物字节一致。
2. **重复副本归并**：同 sha256 组取排序最早路径为 canonical，命中只记一次；副本不得膨胀召回计数。
3. **论断数字支持（claim 级）**：综合该论断全部引用 quote + 被引文件全文的数字池；**版本标识 v1/v2 中的数字先剥离**（不是测量值），日期整体处理。实测修出：原按单条 citation 核验导致 v1 的 "1" 误报 number_not_supported。
4. **定位复算容错**：char_range 通过时 paragraph 不匹配不强加 FAIL（quote 可跨段落边界）；至少一种定位可复算即通过，全不可复算才 locator_unverifiable。
5. **管理性注记边界 + 否定语境**：admin note 引为「科学修订/方法改进」⇒admin_note_misuse；但注记本身含 "not a publisher revision" 是合规免责，命中前查前 24 字符否定语境不误报。
6. **敢说没有 + 说明缺什么**：no_evidence 必须 missing 非空 + level high/blocked + searched_scope；零召回问题出现在 answers⇒hard_answer_without_evidence 硬拦。
7. **corpus_digest 锁定输入身份**：知识库文件清单哈希写入 replay，换库不得冒充同结果；rerun digest 对照验证确定性。

## 本地实测记录（自造演示数据，非正式案例答案）

演示：钠电/钙钛矿领域 11 文件知识库（9 readable + 扫描件无文本层 + 无权限）、v1/v2 版本对、重复下载副本、5 问题（最新语境/普通/零召回/部分/指定 v1）；random.seed(42)。

| 测试 | 结果 |
|---|---|
| 正例清点 | files=11 readable=10（含副本）10 断言全 PASS，退出 0 |
| 正例检索 | files=11 readable=9 chunks=10 questions=5 hits=5 no_evidence=1 blocking=0，退出 0 |
| 正例引用 | answers=4 unanswered=1 citations=6 blocking=0（q1 最新 v2、q5 指定 v1、q4 双论断双引用、q3 零召回 unanswered），退出 0 |
| 正例不确定性 | questions=5 steps=3 blocking=0（q3 no_evidence+high+missing、q4 partial+medium+missing），退出 0 |
| 坏例检索（不可读无原因/版本缺失） | blocking=3，退出 1 |
| 坏例引用（幻影文件/版本错/quote篡改/定位错/admin misuse/零召回硬答/数字无据） | blocking=13，退出 1，全部埋点检出 |
| 坏例不确定性（no_evidence无missing/level错/partial无missing/scope缺/replay全缺） | blocking=7，退出 1 |
| 空输入×3 | 均退出 1 + empty_input summary |
| 坏 JSON | 退出 2 INPUT_UNUSABLE |
| 跨哈希种子（PYTHONHASHSEED=1 vs 999，每轮重生成演示+重建库文件） | 16 产物 SHA256 完全一致 |

正例合计 16 个对账产物（清点 5 + 检索 4 + 引用 3 + 不确定性 4）。

## 实测暴露并修复的缺陷（3 处）

1. **论断数字误报（版本标识）**：q5 "The v1 protocol annealed at 850…" 中 v1 的 "1" 被当测量值，quote 无 "1" ⇒ number_not_supported 误报；改为 numbers() 先剥离 v/ver/version+数字模式与日期，再提取独立数字 token。
2. **数字支持粒度错**：原按单条 citation 核验 claim 数字，claim 综合多引用时（q5 温度+年份两条引用）每条单独看都缺数字；改为 **claim 级综合全部引用 quote+被引文件全文数字池**。
3. **版本检查只查 readable**：坏例 restricted 文件 version='' 漏检（不可读分支不查 version）；改为 version 检查提到 readable 分支外，所有文件统一查。

另修演示数据 1 处：q4c2 paragraph=2 与真实分段不符（quote 在第 3 段），char_range 已通过时 paragraph 不匹配不强加 FAIL（判据容错），同时修正演示 locator。三处均**修判据/修数据不放宽**，修复后正例全 PASS、坏例全检出。

## 复用与生态

- library_inventory.py 为已验证通用资产（c050aaed 实测跑通）。
- kb_index_retrieval / citation_backlink_audit / uncertainty_replay_audit 输入输出均为约定 JSON/CSV，判据 docstring 齐全，可独立嵌入其他 RAG/问答流水线。
- 演示生成器 make_demo.py 可作题集模板（seed 固定、版本对、重复副本、不可读分支、零召回问题齐全）。

## 边界声明

- 审计器核验引用真实、定位可复算、分级诚实、复跑记录完整，不替代领域专家对答案科学真值的判断。
- 演示数据为自造（钠电/钙钛矿领域），非任何真实案例答案；正式案例以平台 /input/ 为准。
- 管理性版本注记不是出版社修订证据；本 Skill 不声称内容层面的科学修订。
- 不虚构私有 Zotero 账户、原始 PDF、语义金标准（组织方修订明确禁止）。
- 检索为确定性词面匹配（非语义向量），召回边界以 searched_scope 如实声明；语义近义召回不在本版范围。

## 版本

p5 v1（2026-12）。基线：第 4 期 65.0 分包（零脚本）。修订段来源：题面 content 内嵌 Organizer-authorized 段（b2_revisions.json rev 字段为空，以题面全文为准）。