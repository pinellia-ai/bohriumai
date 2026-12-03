# library-version-archive-handoff-audit

科研资料库与文件管理（challenge-2bfd9194）第 5 期改造版 v1。
把基线的「清点-去重-分类-索引」通用流程，升级为本期修订口径下的 **真实清点 → 内容哈希版本链 → 批量操作沙箱回滚 → 归档交接三方哈希** 四器可执行审计流水线。

## 用途与触发

- 把一批科研文件按约定目录落库、元数据写进清单、版本与来源记下来，全程可被他人按记录复跑核对。
- 触发语句示例：「整理这批科研文件并保留版本关系」「按内容哈希去重重建版本链」「生成可交接的归档包与清单」「检查整理操作是否可回滚、重跑是否幂等」。
- 聚焦题面三判据：落库目录树与元数据清单与约定一致；重复与版本**按内容判断而非文件名**；全过程可复跑核对。

## 组织方修订口径（本题权威输入身份）

> Organizer-authorized actual 9-document library repair with real files, aliases, administrative version notes, metadata, searches/questions and actual recovery/index operations. No original PDF/private Zotero account/publisher revision or semantic gold answer is invented. Old placeholder/native populations are not this new input profile.

- 真实 9 文档库 + 别名/软链 + **管理性版本注记**（administrative，非出版社修订）+ 元数据 + 检索问题 + 真实恢复/索引操作。
- 不虚构原始 PDF、私有 Zotero 账户、出版社修订、语义金标准。
- 旧占位/旧原生群体不是本期输入身份。

## 与基线（65.0 分包）的差异

| 基线病灶 | 本版改造 |
|---|---|
| 仅 2 个通用小脚本（csv_profile 29 行 + reconcile 26 行），版本链/归档/回滚全靠模型手做 | 4 个审计器：复用已验证的 library_inventory（521 行）+ batch_ops_audit（289 行），新增 version_chain_audit + archive_handoff_audit |
| 「按内容哈希找完全重复」无版本链方向/环/连通判据 | V1-V8：duplicate 哈希全等 / version_chain 哈希互异 / 按内容不按文件名双向拦截 / 链方向 mtime 递增无环无分叉 / keep 规则 / 同名未分组覆盖风险 |
| 版本注记无边界，可能声称科学修订 | admin_note 必须逐字注记+出处；**否定免责语境（not a publisher revision）合规不误报**，肯定性越权才 FAIL；hash_only 不得断言具体改动 |
| 「重命名计划只出计划」无真实执行与回滚 | 沙箱真实执行 move/rename/archive → 哈希对照 → inverse 回滚 → 哈希回原值；delete 一律禁止；幂等重跑全 no_op |
| 无归档交接审计 | A1-A7：zip 真实打开、entries 与 namelist 一一对应、**三方哈希对照（包内/清单/源）**、retention/access/provenance 六类要素、元数据有据、replay 复跑记录 |
| 难处理文件可能静默跳过 | 无权限/扫描件/加密/损坏/中文名/深层路径逐一登记处置与恢复方式 |

## 输出契约速览

result.json 含 case.json `output_contract` 全部字段（原样）+ case_id 原样 + status + deliverables + reconciliation（inventory_checks / version_blocking / ops_blocking / archive_blocking）+ gaps/needs_review/uncertainty_notes。四器 blocking 合计>0 ⇒ status=partial。

## 捆绑脚本用法（全部已本地实测跑通）

| 脚本 | 调用 | 产物 | 判据 |
|---|---|---|---|
| library_inventory.py | `--root DIR [--aliases a.json] [--versions v.json] --out DIR` | inventory.csv / aliases.csv / version_lineage.csv / recovery_plan.csv / inventory_stats.json | 10 项计数断言；别名归并哈希不同不得归并；无权限/损坏/加密如实登记 |
| version_chain_audit.py | `--chain version_chain.json --out DIR` | version_audit.csv / chain_edges.csv / version_summary.json | V1-V8（见 SKILL.md §2 Step 2） |
| batch_ops_audit.py | `--ops ops.json [--ops-rerun r.json] [--sandbox DIR] --out DIR` | ops_audit.csv / rollback_verify.csv / idempotency.csv / failed_items.csv / ops_reconciliation.csv | delete 禁止；前后哈希一致；可回滚；沙箱真实执行+回滚；幂等；失败续跑 |
| archive_handoff_audit.py | `--manifest archive_manifest.json --out DIR` | archive_audit.csv / integrity_verify.csv / handoff_summary.json / handoff_recovery.json | A1-A7（见 SKILL.md §2 Step 4） |

退出码分层：0 全过 / 1 有阻断或空输入 / 2 输入不可用 / 3 能力不可用（sandbox 不可写、zip 不可读）。

## 关键判据设计（创新落点）

1. **按内容不按文件名（双向）**：同基名去版本尾缀后相同但哈希不同⇒必须 version_chain；基名不同但哈希全等⇒必须 duplicate。filename_based_grouping 两个方向都拦截。
2. **管理性注记边界 + 否定语境识别**：administrative note 只登记原文与出处；OVERCLAIM 命中前检查前 24 字符否定语境（not a / 非 / 不是 / 不声称），合规免责标注不误报——这是实测修出的真实缺陷（正例注记含 "not a publisher revision" 曾被误报）。
3. **三方哈希对照**：归档包内重哈希 == 清单 sha256 == 源文件重哈希，任何一环不符显式 FAIL，损坏/篡改不得静默；源缺失标 source_unverifiable 不冒充通过。
4. **沙箱真实回滚**：不是结构核验 inverse 存在性，而是真实 move/copy → 哈希对照 → 回滚 → 哈希回原值 + 路径回原位；未提供 sandbox 时显式登记「回滚仅结构核验」局限。
5. **diff_evidence 分级**：byte_size / hash_only / text_diff；hash_only 时 diff_summary 不得声称「修改了/新增了」具体内容（diff_overclaim）——只有哈希不同不能断言改了什么。
6. **复跑记录**：replay.steps 每步 cmd+expected_output + script_versions，他人可据此独立复跑核对。

## 本地实测记录（自造演示数据，非正式案例答案）

演示：9 文档真实库（期刊 PDF v1/v2、预印本 md、会议 txt、学位论文 docx、补充材料 docx、中文名数据集 CSV、扫描件无文本层、无权限文件）+ 软链别名 + 重复下载副本 + 深层中文路径 = 12 个文件系统条目；归档包 handoff.zip 固定时间戳（1980-01-01）；mtime 固定基准；random.seed(42)。

| 测试 | 结果 |
|---|---|
| 正例清点 | files=12 readable=11 canonical=10 alias_merged=2 dup_groups=2 version_candidates=1 notes=1，10 断言全 PASS，退出 0 |
| 正例版本链 | files=11 groups=2 edges=1 blocking=0（g1 duplicate 同哈希、g2 version_chain admin_note 否定语境合规），退出 0 |
| 正例归档 | entries=9 archive_files=9 pass=10（9 条目+REPLAY）blocking=0 recovery=2（中文名/深层路径兼容提示），退出 0 |
| 正例操作 | ops=3 done=3 rollback=3 rerun=3 checks=7 blocking=0（沙箱回滚 3/3 真实执行、幂等 3/3 no_op），退出 0 |
| 坏例版本链（同哈希判版本/不同哈希判重复/链方向反/越权注记/hash_only断言改动） | blocking=6，退出 1，全部埋点检出 |
| 坏例归档（哈希篡改/枚举外/来源缺/missing填值/幻影条目/replay缺） | blocking=9，退出 1，全部埋点检出 |
| 坏例操作（delete/移动改内容/不可回滚） | blocking=3，退出 1，全部埋点检出 |
| 空输入（version_chain/archive_manifest） | 均退出 1 + empty_input summary |
| 坏 JSON | 退出 2 INPUT_UNUSABLE |
| 跨哈希种子（PYTHONHASHSEED=1 vs 999，每轮重生成演示） | 18 产物 SHA256 完全一致 |

正例合计 18 个对账产物（清点 5 + 版本 3 + 归档 4 + 操作 6）。

## 实测暴露并修复的缺陷（2 处）

1. **管理性注记否定语境误报**：正例注记 "administrative re-filing, not a publisher revision" 含 OVERCLAIM 关键词 "publisher revision" 被误报 admin_note_overclaim；改为命中前检查前 24 字符否定语境（not a / 非 / 不是 / 不声称 / without / no），合规免责标注放行，肯定性越权（坏例 "publisher revision: 科学修订已验证"）仍正确检出。**修判据不放宽**。
2. **坏例硬编码索引漂移**：archive_manifest_bad 用 entries[7] 定位扫描件，排序后索引漂移导致 missing_field_filled 埋点未命中（实测扫描件 PASS 漏检）；改按 path 字典定位（by_path_bad['scans/instrument_log_scan.pdf']），修复后正确检出 missing_without_reason + missing_field_filled:title。与 666fefb0 同类缺陷同法修复。

## 复用与生态

- library_inventory.py / batch_ops_audit.py 为已验证通用资产（c050aaed / 666fefb0 实测跑通），可直接嵌入其他资料库流水线。
- version_chain_audit.py / archive_handoff_audit.py 输入输出均为约定 JSON/CSV，判据 docstring 齐全，可独立复用。
- 目录规范、字段字典、命名规则见 SKILL.md §2 与脚本 docstring；演示生成器 make_demo.py 可作题集模板（固定时间戳/seed 保证可复现）。

## 边界声明

- 审计器核验结构合规、哈希一致、操作可回滚、元数据有据，不替代领域专家对文件科学价值的判断。
- 演示数据为自造（钠电/钙钛矿领域），非任何真实案例答案；正式案例以平台 /input/ 为准。
- 管理性版本注记不是出版社修订证据；本 Skill 不声称内容层面的科学修订。
- 无权限文件不猜测内容；扫描件元数据待人工补录；归档三方对照源缺失时标 source_unverifiable 不冒充通过。
- 不虚构私有 Zotero 账户、原始 PDF、语义金标准（组织方修订明确禁止）。

## 版本

p5 v1（2026-12）。基线：第 4 期 65.0 分包。修订段来源：题面 content 内嵌 Organizer-authorized 段（b2_revisions.json rev 字段为空，以题面全文为准）。